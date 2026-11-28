/* Calculations of the page's app, ported from the Python package crx and checked against it in CI
   (tests/test_js_port.py). Works in the browser (window.CRX) and in Node (module.exports). */
(function (root) {
  "use strict";

  // standard normal cdf (West 2005, double precision version of Hart 1968)
  function normCdf(x) {
    var z = Math.abs(x), c;
    if (z > 37) { c = 0; } else {
      var e = Math.exp(-z * z / 2);
      if (z < 7.07106781186547) {
        var n = (((((0.0352624965998911 * z + 0.700383064443688) * z + 6.37396220353165) * z +
          33.912866078383) * z + 112.079291497871) * z + 221.213596169931) * z + 220.206867912376;
        var d = ((((((0.0883883476483184 * z + 1.75566716318264) * z + 16.064177579207) * z +
          86.7807322029461) * z + 296.564248779674) * z + 637.333633378831) * z + 793.826512519948) * z + 440.413735824752;
        c = e * n / d;
      } else {
        var f = z + 1 / (z + 2 / (z + 3 / (z + 4 / (z + 0.65))));
        c = e / f / 2.506628274631;
      }
    }
    return x > 0 ? 1 - c : c;
  }

  // standard normal quantile (Acklam), refined with one Halley step
  function normInv(p) {
    var a = [-39.6968302866538, 220.946098424521, -275.928510446969, 138.357751867269, -30.6647980661472, 2.50662827745924];
    var b = [-54.4760987982241, 161.585836858041, -155.698979859887, 66.8013118877197, -13.2806815528857];
    var c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184, -2.54973253934373, 4.37466414146497, 2.93816398269878];
    var d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742];
    var q, r, x;
    if (p < 0.02425) {
      q = Math.sqrt(-2 * Math.log(p));
      x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    } else if (p <= 1 - 0.02425) {
      q = p - 0.5; r = q * q;
      x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
    } else {
      q = Math.sqrt(-2 * Math.log(1 - p));
      x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    var e = normCdf(x) - p, u = e * Math.sqrt(2 * Math.PI) * Math.exp(x * x / 2);
    return x - u / (1 + x * u / 2);
  }

  var G999 = normInv(0.999);

  // Basel IRB retail (CRE31.14-31.16)
  function irbCorr(pd, cls) {
    if (cls === "mortgage") return 0.15;
    if (cls === "qrre") return 0.04;
    var w = (1 - Math.exp(-35 * pd)) / (1 - Math.exp(-35));
    return 0.03 * w + 0.16 * (1 - w);
  }
  function irbK(pd, lgd, cls) {
    if (pd >= 1) return 0;
    var p = Math.max(pd, 1e-12), r = irbCorr(p, cls);
    return lgd * normCdf(normInv(p) / Math.sqrt(1 - r) + Math.sqrt(r / (1 - r)) * G999) - p * lgd;
  }
  function riskWeight(pd, lgd, cls) { return 12.5 * irbK(pd, lgd, cls); }

  // expected credit loss
  function marginalFromCum(cum) {
    var out = [], prev = 0;
    for (var i = 0; i < cum.length; i++) { out.push(cum[i] - prev); prev = cum[i]; }
    return out;
  }
  function eclAmount(marg, ead, lgd, rate, horizon) {
    var n = horizon == null ? marg.length : Math.min(horizon, marg.length), s = 0;
    for (var t = 1; t <= n; t++) s += marg[t - 1] * lgd * ead[t - 1] * Math.pow(1 + rate, -t / 12);
    return s;
  }
  function balanceFactor(rateAnnualPct, term, age) {
    var r = rateAnnualPct / 1200, k = Math.min(age, term);
    if (r > 0) return Math.max(0, Math.min(1, (Math.pow(1 + r, term) - Math.pow(1 + r, k)) / (Math.pow(1 + r, term) - 1)));
    return Math.max(0, 1 - k / term);
  }
  var BCB352_C5 = [0.50, 0.534, 0.568, 0.602, 0.636, 0.67, 0.704, 0.738, 0.772, 0.806, 0.84, 0.874, 0.908, 0.942, 0.976, 1.0];
  function floorC5(msd) { return BCB352_C5[Math.max(0, Math.min(15, Math.round(msd)))]; }

  function cardCellEcl(cumState, m, hr, ead, lgd, rate, stage) {
    var cum = cumState.map(function (c) { return 1 - Math.pow(1 - c, m * hr); });
    var marg = marginalFromCum(cum), e = marg.map(function () { return ead; });
    return eclAmount(marg, e, lgd, rate, stage === 1 ? 12 : null);
  }
  function instCellEcl(pdLife, hr, ead0, lgd, rate, term, stage) {
    var marg = [], e = [];
    for (var t = 0; t < term; t++) {
      marg.push(Math.pow(1 - pdLife, hr * t / term) - Math.pow(1 - pdLife, hr * (t + 1) / term));
      e.push(ead0 * balanceFactor(rate * 100, term, t));
    }
    return eclAmount(marg, e, lgd, rate, stage === 1 ? 12 : null);
  }

  // card book: cells {state_orig, state_now, late30, m, n, ead}; defaulted cells {msd, n, ead}
  function cardBook(cells, def, cum, hr, multiple, lgd, rate) {
    var out = { ecl: { 1: 0, 2: 0, 3: 0 }, n: { 1: 0, 2: 0, 3: 0 }, ead: { 1: 0, 2: 0, 3: 0 } };
    for (var i = 0; i < cells.n.length; i++) {
      var sn = cells.state_now[i], so = cells.state_orig[i], m = cells.m[i], cs = cum[String(sn)];
      var pd12now = 1 - Math.pow(1 - cs[11], m * hr);
      var pd12orig = so < 2 ? cum[String(so)][11] : 1;
      var st = (cells.late30[i] === 1 || pd12now > multiple * pd12orig) ? 2 : 1;
      out.ecl[st] += cells.n[i] * cardCellEcl(cs, m, hr, cells.ead[i] / cells.n[i], lgd, rate, st);
      out.n[st] += cells.n[i]; out.ead[st] += cells.ead[i];
    }
    for (var j = 0; j < def.n.length; j++) {
      out.ecl[3] += Math.max(lgd, floorC5(def.msd[j])) * def.ead[j];
      out.n[3] += def.n[j]; out.ead[3] += def.ead[j];
    }
    out.total = out.ecl[1] + out.ecl[2] + out.ecl[3];
    return out;
  }
  function instBook(cells, hr, multiple, lgd, rate, term) {
    var out = { ecl: { 1: 0, 2: 0 }, n: { 1: 0, 2: 0 } };
    for (var i = 0; i < cells.n.length; i++) {
      var p = cells.pd[i];
      var now = 1 - Math.pow(1 - p, hr * 12 / term), orig = 1 - Math.pow(1 - p, 12 / term);
      var st = now > multiple * orig ? 2 : 1;
      out.ecl[st] += cells.n[i] * instCellEcl(p, hr, cells.ead[i] / cells.n[i], lgd, rate, term, st);
      out.n[st] += cells.n[i];
    }
    out.total = out.ecl[1] + out.ecl[2];
    return out;
  }
  function cardCapital(cells, cum, hr, lgd) {
    var k = 0;
    for (var i = 0; i < cells.n.length; i++) {
      var pd12 = 1 - Math.pow(1 - cum[String(cells.state_now[i])][11], cells.m[i] * hr);
      k += irbK(pd12, lgd, "qrre") * cells.ead[i];
    }
    return k;
  }
  function instCapital(cells, hr, lgd, term) {
    var k = 0;
    for (var i = 0; i < cells.n.length; i++) k += irbK(1 - Math.pow(1 - cells.pd[i], hr * 12 / term), lgd, "other") * cells.ead[i];
    return k;
  }

  // scorecard scaling (PDO 20, 600 points at 50:1) and stability
  var FACTOR = 20 / Math.log(2), OFFSET = 600 - FACTOR * Math.log(50);
  function pointsFromPd(p) { p = Math.min(Math.max(p, 1e-12), 1 - 1e-12); return OFFSET + FACTOR * Math.log((1 - p) / p); }
  function pdFromPoints(s) { return 1 / (1 + Math.exp((s - OFFSET) / FACTOR)); }
  function psiFromShares(e, a) {
    var s = 0;
    for (var i = 0; i < e.length; i++) { var ei = Math.max(e[i], 1e-6), ai = Math.max(a[i], 1e-6); s += (ai - ei) * Math.log(ai / ei); }
    return s;
  }
  // approve points >= cut: approval, bad rate and realised profit on the test histogram
  function cutoff(hist, cut, gain, loss) {
    var n = 0, bad = 0, tot = 0;
    for (var i = 0; i < hist.points.length; i++) {
      tot += hist.n[i];
      if (hist.points[i] >= cut) { n += hist.n[i]; bad += hist.bads[i]; }
    }
    return { approval: n / tot, badRate: n ? bad / n : 0, profit: gain * (n - bad) - loss * bad, approved: n, bads: bad };
  }

  var CRX = { normCdf: normCdf, normInv: normInv, irbCorr: irbCorr, irbK: irbK, riskWeight: riskWeight,
    marginalFromCum: marginalFromCum, eclAmount: eclAmount, balanceFactor: balanceFactor, floorC5: floorC5,
    cardCellEcl: cardCellEcl, instCellEcl: instCellEcl, cardBook: cardBook, instBook: instBook,
    cardCapital: cardCapital, instCapital: instCapital, pointsFromPd: pointsFromPd, pdFromPoints: pdFromPoints,
    psiFromShares: psiFromShares, cutoff: cutoff };
  if (typeof module !== "undefined" && module.exports) module.exports = CRX; else root.CRX = CRX;
})(this);
