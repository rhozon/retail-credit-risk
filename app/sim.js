/* Interactive part of the retail credit risk case. Plain JavaScript + Chart.js, from data.json
   (python -m crx.cli all; results/site.json). Calculations in core.js, checked against Python in CI. */
(function () {
  'use strict';
  var root = document.getElementById('crr-app');
  if (!root || !window.CRX) return;
  var C = window.CRX;
  var PT = (document.documentElement.lang || '').toLowerCase().indexOf('pt') === 0;
  var LOC = PT ? 'pt-BR' : 'en-US';
  var COL = ['#0f766e', '#b45309', '#6d28d9', '#475569', '#be123c', '#0369a1'];
  var T = PT ? {
    tabs: ['Escore e corte', 'Campeão x desafiante', 'Rejeitados', 'PD no tempo e LGD', 'Perda esperada', 'Capital', 'Estresse e monitoramento', 'Sistema brasileiro (SCR.data)'],
    loading: 'Carregando...', failed: 'Não foi possível carregar os dados. Recarregue a página para tentar de novo.', noW: 'dê peso a pelo menos um cenário',
    cut: 'Corte (aprova a partir de, em pontos)', gain: 'Lucro de um bom pagador', loss: 'Perda com um mau pagador (em lucros de um bom)',
    appr: 'Aprovados', badA: 'Taxa de mau entre aprovados', profit: 'Lucro realizado', best: 'Corte de maior lucro', pts: 'pontos',
    profT: 'Lucro realizado por corte (teste 2015-2016, 668.600 empréstimos)', profAx: 'Lucro (em lucros de um bom)', cutAx: 'Corte (pontos)',
    cutNote: 'Os pontos vêm do scorecard em R. O lucro usa os desfechos reais do teste: cada bom aprovado vale 1, cada mau aprovado custa a perda escolhida. Aprovar todos daria prejuízo com perda 4.',
    tblT: 'Tabela de pontos do scorecard', tblH: ['Variável', 'Faixa', 'Empréstimos (treino)', 'Taxa de mau', 'WoE', 'Pontos'],
    base: 'Pontos de base', vars: {fico_n: 'FICO', dti_n: 'Dívida / renda', revenue: 'Renda anual', loan_amnt: 'Valor', purpose: 'Finalidade', emp_years: 'Anos de emprego', home: 'Moradia', addr_state: 'Estado'},
    sc: 'Scorecard (R)', sc8: 'Scorecard, 8 variáveis', gbm: 'LightGBM monotônico', rocT: 'Curva ROC no teste', fpr: 'Bons recusados (taxa)', tpr: 'Maus recusados (taxa)',
    calT: 'Calibração por decil de PD (teste)', pred: 'PD prevista', obs: 'Taxa de mau observada',
    metH: ['Modelo', 'AUC', 'KS', 'Brier', 'PD média', 'Corte (PD)', 'Aprovação', 'Mau aprovado', 'Lucro'],
    delong: 'DeLong: LightGBM menos scorecard {d} de AUC (z = {z}); menos o scorecard de 8 variáveis {d8} (z = {z8}). Intervalo de 95% por bootstrap da diferença de KS: {k1} a {k2}.',
    bandT: 'Calibração do scorecard por faixa de pontos (teste)', bandH: ['Faixa', 'Empréstimos', 'Mau observado', 'PD prevista', 'p binomial', 'p Jeffreys'],
    exT: 'Cliente exemplo', exH: ['', 'Scorecard', 'LightGBM'], reasons: 'Três motivos da recusa', pdL: 'PD', outcome: 'Desfecho real', bad: 'inadimpliu', good: 'pagou',
    ex: ['Bom risco', 'Perto do corte', 'Alto risco'],
    rjT: 'Viés da PD média na região recusada, contra a verdade conhecida (pontos percentuais)', rjH: ['Método', 'PD média na região recusada', 'Viés (p.p.)', 'Viés contra o modelo com todos os desfechos (p.p.)', 'AUC na região recusada', 'AUC em todos'],
    rjNote: 'O escore antigo (safras 2007-2012) recusa 30% das propostas de 2013 e 2014, com exceções ao acaso. Taxa de mau em 2014: {a} entre os aprovados, {r} entre os recusados. A PD de todos os métodos fica abaixo da verdade porque 2014 foi pior que 2013; a comparação justa é com o modelo que viu todos os desfechos.',
    heck: 'O probit bivariado com seleção (Heckman) não convergiu: a correlação foi para a fronteira (rho = 1). A variável de exclusão (morar de aluguel) move pouco a seleção, o problema conhecido desse método.',
    cifT: 'Baixa acumulada por safra, com a quitação antecipada como risco concorrente (SBA 7(a))', months: 'Meses desde a aprovação', cifAx: 'Baixas acumuladas',
    ootT: 'Modelo de risco por trimestre: baixa em 5 anos prevista e observada (safras fora da amostra)', fy: 'Ano fiscal de aprovação',
    lgdT: 'Perda sobre o valor original nos empréstimos baixados (limite inferior da LGD)', lgdAx: 'Empréstimos', share: 'Perda / valor original',
    cardT: 'LGD agregada de cartão nos EUA: perda líquida sobre o fluxo para 90+ dias', ratio: 'Perda líquida / fluxo para 90+',
    mkT: 'Cadeia de Markov do cartão (mensal, abril a setembro de 2005)', mkH: ['De / para', 'Em dia', '1-2 meses', '3+ meses'],
    mkS: ['Em dia', '1-2 meses de atraso', '3+ meses (default)'],
    vT: 'Curvas de safra do SBA (SQL): baixas acumuladas por meses desde a aprovação', vM: 'Medida', vMs: {count: 'Empréstimos baixados', loss: 'Perda sobre o valor original'},
    lcT: 'Lending Club (SQL): taxa de mau por trimestre de emissão e faixa de FICO', quarter: 'Trimestre de emissão', badRate: 'Taxa de mau',
    nyT: 'Cadeia de Markov contra o Fed de Nova York: saldos de cartão que chegam a 90+ dias em um ano', nyUS: 'EUA: fluxo anual para 90+ (NY Fed)', nyTW: 'Taiwan, set/2005: pela cadeia de Markov',
    nyNote: 'A cadeia de Markov leva {f} dos saldos da carteira de Taiwan a três meses de atraso em um ano, contra {u} dos saldos de cartão nos EUA em 2005 e um pico de {m} no fim de 2009. A cadeia calculada em SQL dá a mesma matriz da calculada em Python.',

    book: 'Carteira', card: 'Cartão (Taiwan, 30.000 contas)', inst: 'Parcelado (Lending Club 2015-2016)', mult: 'Aumento significativo: PD de 12 meses acima de x vezes a original',
    wB: 'Peso do cenário base', wA: 'Peso do adverso', wO: 'Peso do otimista', lgd: 'LGD',
    ecl: 'Perda esperada ponderada', cov: 'Cobertura (perda / exposição)', st2: 'Contas no estágio 2', jump: 'Salto do estágio 1 para o 2',
    jumpS: 'perda por unidade de exposição, estágio 2 sobre estágio 1',
    eclT: 'Perda esperada por estágio em cada cenário', stg: ['Estágio 1 (12 meses)', 'Estágio 2 (vida inteira)', 'Estágio 3 (inadimplido)'],
    scn: {base: 'Base (Focus)', adverse: 'Adverso', optimistic: 'Otimista'},
    eclNote: 'Cenários: Selic e IPCA de 2027 da Focus de {d} (base), Selic +3 p.p. e IPCA +2 p.p. (adverso), Selic -2 p.p. e IPCA -1 p.p. (otimista). Razão de risco do cartão {hb}, {ha} e {ho}. Estágio 3: o maior entre a LGD e o piso do Anexo I da Resolução BCB 352 (carteira C5).',
    pd: 'PD de 12 meses', cls: 'Classe de varejo', clsN: {qrre: 'Rotativo qualificado (R = 0,04)', other: 'Outros varejo (R de 0,03 a 0,16)', mortgage: 'Hipotecário (R = 0,15)'},
    k: 'Capital por unidade (K)', rw: 'Peso de risco IRB', std: 'Padronizado (varejo regulatório)', rwT: 'Peso de risco IRB por PD, LGD escolhida', rwAx: 'Peso de risco', pdAx: 'PD de 12 meses (escala log)',
    bookT: 'Capital das carteiras no cenário base', bookH: ['Carteira', 'Exposição', 'Ativos ponderados IRB', 'Peso IRB', 'Ativos ponderados padronizado'],
    pitT: 'Capital IRB ao longo do ciclo brasileiro, PD no ponto do ciclo, em % do capital com PD de ciclo inteiro', pitAx: '% do capital de ciclo inteiro',
    sel: 'Choque na Selic (p.p.)', ipca: 'Choque no IPCA (p.p.)', ovl: 'Ajuste gerencial (log-odds)',
    hr: 'Razão de risco', strH: ['', 'Cartão', 'Parcelado'], strR: ['Razão de risco', 'Perda esperada', 'Variação contra sem choque', 'Contas no estágio 2', 'Capital IRB (K)', 'Variação do capital'],
    satT: 'Inadimplência 90+ no Brasil: observada e ajustada pelo modelo satélite', prod: 'Produto',
    psiT: 'Estabilidade do escore por mês de emissão (PSI contra 2007-2013)', calMT: 'Taxa de mau observada e PD média por mês de emissão',
    monNote: 'Semáforo de estabilidade: PSI de 0,10 (amarelo) e 0,25 (vermelho). Calibração: amarelo acima de 10% de diferença relativa, vermelho acima de 20%. Os empréstimos de 2017-2018 ainda em curso não estão na base, por isso a taxa de mau cai no fim.',
    rjM: {'ignore rejects': 'ignorar os rejeitados', 'augmentation': 'aumento por pesos', 'parcelling': 'parcelamento', 'fuzzy augmentation': 'aumento difuso', 'Heckman selection': 'seleção de Heckman', 'all outcomes known (benchmark)': 'todos os desfechos conhecidos (referência)'},
    prodN: {cartao_rotativo_90: 'cartão, rotativo', pessoal_nao_consignado_90: 'crédito pessoal não consignado', pf_total_90: 'total pessoa física', veiculos_90: 'veículos'},
    scrT: 'Crédito às pessoas físicas no Brasil, {m}', scrC: ['Carteira de pessoas físicas', 'Inadimplência (90+ dias)', 'Ativo problemático', 'Parcelas de 15 a 90 dias'],
    scrM: 'Medida', scrMs: {inadimplencia: 'Inadimplência (90+ dias)', ativo_problematico: 'Ativo problemático', vencido_15_90: 'Parcelas vencidas de 15 a 90 dias'},
    scrP: 'Por produto, mês a mês', scrS: 'Por tipo de instituição, {m}', scrI: 'Inadimplência por faixa de renda: {m} e cinco anos antes ({p})', scrU: 'Por estado, {m}',
    scrUH: ['Estado', 'Carteira', 'Inadimplência', 'Ativo problemático'], scrSH: ['Instituição', 'Carteira', 'Inadimplência', 'Ativo problemático', '15 a 90 dias'],
    scrNote: 'Fonte: SCR.data do Banco Central (ODbL), {n} meses de {a} a {b}, só pessoas físicas. Inadimplência: saldo das operações com alguma parcela em atraso acima de 90 dias sobre a carteira. Quebras de série declaradas na metodologia: até maio de 2016 entram operações acima de R$ 1.000, depois acima de R$ 200; a partir de 2025, ativo problemático é só o que a instituição classifica assim (Resolução CMN 4.966).',
    scrChk: 'Conferência: a inadimplência do crédito pessoal não consignado no SCR.data e na série 21114 do SGS, usada no modelo satélite, tem correlação de {c} em {k} meses (médias de {x}% e {y}%).',
    prodS: {card: 'Cartão de crédito', personal_non_payroll: 'Pessoal não consignado', payroll: 'Consignado', vehicles: 'Veículos', housing: 'Habitacional', overdraft: 'Cheque especial', rural: 'Rural', other: 'Outros'},
    segS: {}, incS: {}, tn: 'tri',
    lights: 'Meses por semáforo', stab: 'Estabilidade', calib: 'Calibração', green: 'verde', amber: 'amarelo', red: 'vermelho'
  } : {
    tabs: ['Score and cut-off', 'Champion and challenger', 'Rejected applicants', 'PD over time and LGD', 'Expected credit loss', 'Capital', 'Stress and monitoring', 'Brazilian system (SCR.data)'],
    loading: 'Loading...', failed: 'The data could not be loaded. Reload the page to try again.', noW: 'give weight to at least one scenario',
    cut: 'Cut-off (approve from, in points)', gain: 'Profit on a good loan', loss: 'Loss on a bad loan (in profits of a good one)',
    appr: 'Approved', badA: 'Bad rate among approved', profit: 'Realised profit', best: 'Most profitable cut-off', pts: 'points',
    profT: 'Realised profit by cut-off (test 2015-2016, 668,600 loans)', profAx: 'Profit (in profits of a good loan)', cutAx: 'Cut-off (points)',
    cutNote: 'Points come from the R scorecard. Profit uses the real outcomes of the test years: each good loan approved is worth 1, each bad loan approved costs the loss chosen. Approving everyone loses money at a loss of 4.',
    tblT: 'Scorecard points table', tblH: ['Variable', 'Bin', 'Loans (training)', 'Bad rate', 'WoE', 'Points'],
    base: 'Base points', vars: {fico_n: 'FICO', dti_n: 'Debt to income', revenue: 'Annual income', loan_amnt: 'Amount', purpose: 'Purpose', emp_years: 'Years employed', home: 'Home', addr_state: 'State'},
    sc: 'Scorecard (R)', sc8: 'Scorecard, 8 inputs', gbm: 'Monotonic LightGBM', rocT: 'ROC curve on the test years', fpr: 'Goods declined (rate)', tpr: 'Bads declined (rate)',
    calT: 'Calibration by decile of PD (test)', pred: 'Predicted PD', obs: 'Observed bad rate',
    metH: ['Model', 'AUC', 'KS', 'Brier', 'Mean PD', 'Cut-off (PD)', 'Approval', 'Bad approved', 'Profit'],
    delong: 'DeLong: LightGBM minus scorecard {d} of AUC (z = {z}); minus the 8-input scorecard {d8} (z = {z8}). 95% bootstrap interval of the KS difference: {k1} to {k2}.',
    bandT: 'Scorecard calibration by points band (test)', bandH: ['Band', 'Loans', 'Observed bad', 'Predicted PD', 'Binomial p', 'Jeffreys p'],
    exT: 'Example applicant', exH: ['', 'Scorecard', 'LightGBM'], reasons: 'Three reasons for a decline', pdL: 'PD', outcome: 'Real outcome', bad: 'defaulted', good: 'repaid',
    ex: ['Good risk', 'Near the cut-off', 'High risk'],
    rjT: 'Bias of the mean PD in the declined region, against the known truth (percentage points)', rjH: ['Method', 'Mean PD in declined region', 'Bias (p.p.)', 'Bias against the model with every outcome (p.p.)', 'AUC in declined region', 'AUC on all'],
    rjNote: 'The old score (2007-2012 vintages) declines 30% of the 2013 and 2014 applicants, with random overrides. Bad rate in 2014: {a} among approved, {r} among declined. Every method sits below the truth because 2014 was worse than 2013; the fair comparison is with the model that saw every outcome.',
    heck: 'The bivariate probit with selection (Heckman) did not converge: the correlation went to the boundary (rho = 1). The exclusion variable (renting) moves selection little, the known weakness of the method.',
    cifT: 'Cumulative charge-off by vintage, with early payoff as a competing risk (SBA 7(a))', months: 'Months since approval', cifAx: 'Cumulative charge-offs',
    ootT: 'Quarterly hazard model: predicted and observed 5-year charge-off (vintages out of sample)', fy: 'Fiscal year of approval',
    lgdT: 'Loss over the original amount on charged-off loans (lower bound of LGD)', lgdAx: 'Loans', share: 'Loss / original amount',
    cardT: 'US card LGD in aggregate: net charge-offs over the flow into 90+ days', ratio: 'Net charge-offs / flow into 90+',
    mkT: 'Card Markov chain (monthly, April to September 2005)', mkH: ['From / to', 'Current', '1-2 months', '3+ months'],
    mkS: ['Current', '1-2 months late', '3+ months (default)'],
    vT: 'SBA vintage curves (SQL): cumulative charge-offs by months since approval', vM: 'Measure', vMs: {count: 'Loans charged off', loss: 'Loss over the original amount'},
    lcT: 'Lending Club (SQL): bad rate by quarter of issue and FICO band', quarter: 'Quarter of issue', badRate: 'Bad rate',
    nyT: 'Markov chain against the New York Fed: card balances that reach 90+ days within a year', nyUS: 'US: annual flow into 90+ (NY Fed)', nyTW: 'Taiwan, Sep 2005: from the Markov chain',
    nyNote: 'The Markov chain sends {f} of the Taiwan book\'s balances to three months late within a year, against {u} of US card balances in 2005 and a peak of {m} at the end of 2009. The chain computed in SQL gives the same matrix as the one in Python.',

    book: 'Book', card: 'Card (Taiwan, 30,000 accounts)', inst: 'Instalment (Lending Club 2015-2016)', mult: 'Significant increase: 12-month PD above x times the original',
    wB: 'Weight of the base scenario', wA: 'Weight of the adverse', wO: 'Weight of the optimistic', lgd: 'LGD',
    ecl: 'Weighted expected loss', cov: 'Coverage (loss / exposure)', st2: 'Accounts in stage 2', jump: 'Jump from stage 1 to 2',
    jumpS: 'loss per unit of exposure, stage 2 over stage 1',
    eclT: 'Expected loss by stage in each scenario', stg: ['Stage 1 (12 months)', 'Stage 2 (lifetime)', 'Stage 3 (defaulted)'],
    scn: {base: 'Base (Focus)', adverse: 'Adverse', optimistic: 'Optimistic'},
    eclNote: 'Scenarios: Selic and IPCA for 2027 from the Focus survey of {d} (base), Selic +3 p.p. and IPCA +2 p.p. (adverse), Selic -2 p.p. and IPCA -1 p.p. (optimistic). Card hazard ratio {hb}, {ha} and {ho}. Stage 3: the larger of LGD and the floor in Annex I of BCB Resolution 352 (portfolio C5).',
    pd: '12-month PD', cls: 'Retail class', clsN: {qrre: 'Qualifying revolving (R = 0.04)', other: 'Other retail (R from 0.03 to 0.16)', mortgage: 'Residential mortgage (R = 0.15)'},
    k: 'Capital per unit (K)', rw: 'IRB risk weight', std: 'Standardised (regulatory retail)', rwT: 'IRB risk weight by PD, at the chosen LGD', rwAx: 'Risk weight', pdAx: '12-month PD (log scale)',
    bookT: 'Capital of the books in the base scenario', bookH: ['Book', 'Exposure', 'IRB risk-weighted assets', 'IRB weight', 'Standardised risk-weighted assets'],
    pitT: 'IRB capital through the Brazilian cycle, point-in-time PD, as % of the capital with a through-the-cycle PD', pitAx: '% of through-the-cycle capital',
    sel: 'Selic shock (p.p.)', ipca: 'IPCA shock (p.p.)', ovl: 'Management overlay (log-odds)',
    hr: 'Hazard ratio', strH: ['', 'Card', 'Instalment'], strR: ['Hazard ratio', 'Expected loss', 'Change against no shock', 'Accounts in stage 2', 'IRB capital (K)', 'Change in capital'],
    satT: 'Brazilian 90+ delinquency: observed and fitted by the satellite model', prod: 'Product',
    psiT: 'Score stability by month of issue (PSI against 2007-2013)', calMT: 'Observed bad rate and mean PD by month of issue',
    monNote: 'Stability light: PSI 0.10 (amber) and 0.25 (red). Calibration: amber beyond a 10% relative gap, red beyond 20%. Loans issued in 2017-2018 that were still running are not in the source, so the bad rate falls at the end.',
    scrT: 'Household credit in Brazil, {m}', scrC: ['Household credit', 'Delinquency (90+ days)', 'Problem assets', 'Instalments 15 to 90 days late'],
    scrM: 'Measure', scrMs: {inadimplencia: 'Delinquency (90+ days)', ativo_problematico: 'Problem assets', vencido_15_90: 'Instalments 15 to 90 days late'},
    scrP: 'By product, month by month', scrS: 'By type of institution, {m}', scrI: 'Delinquency by income band: {m} and five years earlier ({p})', scrU: 'By state, {m}',
    scrUH: ['State', 'Portfolio', 'Delinquency', 'Problem assets'], scrSH: ['Institution', 'Portfolio', 'Delinquency', 'Problem assets', '15 to 90 days'],
    scrNote: 'Source: Banco Central SCR.data (ODbL), {n} months from {a} to {b}, households only. Delinquency: balance of operations with an instalment more than 90 days late over the portfolio. Series breaks stated in the methodology: up to May 2016 operations above R$ 1,000, then above R$ 200; from 2025, problem assets are only those the institution classifies as such (CMN Resolution 4,966).',
    scrChk: 'Check: delinquency on non-payroll personal loans in SCR.data and in SGS series 21114, used by the satellite model, correlate at {c} over {k} months (means {x}% and {y}%).',
    prodS: {card: 'Credit card', personal_non_payroll: 'Personal, not payroll', payroll: 'Payroll loans', vehicles: 'Vehicles', housing: 'Housing', overdraft: 'Overdraft', rural: 'Rural', other: 'Other'},
    segS: {'Banco': 'Banks', 'Cooperativa': 'Credit unions', 'Financeira': 'Finance companies', 'Fintech': 'Fintechs', 'Instituição de pagamento': 'Payment institutions', 'Desenvolvimento/Fomento': 'Development banks', 'Arrendamento': 'Leasing', 'Outros': 'Other'},
    incS: {'Sem rendimento': 'No income', 'Até 1 salário mínimo': 'Up to 1 minimum wage', 'Mais de 1 a 2 salários mínimos': '1 to 2 minimum wages', 'Mais de 2 a 3 salários mínimos': '2 to 3', 'Mais de 3 a 5 salários mínimos': '3 to 5', 'Mais de 5 a 10 salários mínimos': '5 to 10', 'Mais de 10 a 20 salários mínimos': '10 to 20', 'Acima de 20 salários mínimos': 'Above 20'}, tn: 'tn',
    rjM: {}, prodN: {},
    lights: 'Months by light', stab: 'Stability', calib: 'Calibration', green: 'green', amber: 'amber', red: 'red'
  };

  var NF = {};   // one Intl.NumberFormat per number of decimals: building one per call is slow in some browsers
  function fmt(x, d) {
    if (x == null || isNaN(x)) return 'n/a';
    d = d || 0;
    if (!NF[d]) NF[d] = new Intl.NumberFormat(LOC, {minimumFractionDigits: d, maximumFractionDigits: d});
    return NF[d].format(Number(x));
  }
  function pct(x, d) { return fmt(100 * x, d == null ? 1 : d) + '%'; }
  function money(x, cur) { var a = Math.abs(x), s; s = a >= 1e9 ? fmt(x / 1e9, 2) + (PT ? ' bi' : ' bn') : a >= 1e6 ? fmt(x / 1e6, 1) + (PT ? ' mi' : ' m') : fmt(x, 0); return (cur ? cur + ' ' : '') + s; }
  function sub(s, o) { return s.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
  function el(h) { var d = document.createElement('div'); d.innerHTML = h; return d; }
  function ctl(id, label, attrs) { return '<label class="crr-ctl"><span>' + label + '</span><input type="range" id="' + id + '" ' + attrs + '><output id="' + id + '-o"></output></label>'; }
  function sel(id, label, opts) { return '<label class="crr-ctl"><span>' + label + '</span><select id="' + id + '">' + opts.map(function (o) { return '<option value="' + o[0] + '">' + o[1] + '</option>'; }).join('') + '</select></label>'; }
  function card(l, v, s) { return '<div class="crr-card"><div class="crr-card-l">' + l + '</div><div class="crr-card-v">' + v + '</div>' + (s ? '<div class="crr-card-s">' + s + '</div>' : '') + '</div>'; }
  function table(h, rows) { return '<table class="crr-table"><thead><tr>' + h.map(function (x) { return '<th>' + x + '</th>'; }).join('') + '</tr></thead><tbody>' + rows.map(function (r) { return '<tr>' + r.map(function (x) { return '<td>' + x + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>'; }
  function canvas(id) { return '<div class="crr-chart"><canvas id="' + id + '"></canvas></div>'; }
  var charts = {};
  function chart(id, cfg) {
    if (charts[id]) charts[id].destroy();
    cfg.options = cfg.options || {};
    cfg.options.locale = LOC; cfg.options.responsive = true; cfg.options.maintainAspectRatio = false; cfg.options.animation = false;
    charts[id] = new Chart(document.getElementById(id), cfg);
    return charts[id];
  }
  function axis(title, extra) { var a = {title: {display: true, text: title}, grid: {color: 'rgba(127,127,127,.15)'}}; for (var k in extra || {}) a[k] = extra[k]; return a; }
  function $(id) { return document.getElementById(id); }
  function val(id) { return Number($(id).value); }

  var D;
  root.innerHTML = '<p class="crr-note">' + T.loading + '</p>';
  var started = false;
  function start() {
    if (started) return;
    started = true;
    fetch(root.getAttribute('data-src')).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { D = d; build(); }, function () { root.innerHTML = '<p class="crr-note">' + T.failed + '</p>'; });
  }
  // build the app when it comes near the screen, or 3 s after the page has loaded, whichever is first,
  // so that it never competes with the page load and still starts where visibility is not reported
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); start(); }
    }, {rootMargin: '800px 0px'});
    io.observe(root);
  }
  if (document.readyState === 'complete') setTimeout(start, 3000);
  else window.addEventListener('load', function () { setTimeout(start, 3000); });

  function build() {
    root.innerHTML = '';
    var tabs = el('<div class="crr-tabs">' + T.tabs.map(function (t, i) { return '<button data-i="' + i + '">' + t + '</button>'; }).join('') + '</div>').firstChild;
    var body = document.createElement('div');
    root.appendChild(tabs); root.appendChild(body);
    var fns = [tabCut, tabModels, tabReject, tabLife, tabEcl, tabCapital, tabStress, tabScr];
    function show(i) {
      Object.keys(charts).forEach(function (k) { charts[k].destroy(); delete charts[k]; });
      [].forEach.call(tabs.children, function (b, j) { b.className = j === i ? 'on' : ''; });
      body.innerHTML = ''; fns[i](body);
    }
    tabs.addEventListener('click', function (e) { if (e.target.dataset.i) show(Number(e.target.dataset.i)); });
    show(0);
  }

  // 1. score and cut-off
  function tabCut(b) {
    var h = D.application.points_hist, sc = D.scorecard;
    var lo = h.points[0], hi = h.points[h.points.length - 1];
    var p0 = Math.round((Math.log(sc.cut / (1 - sc.cut)) - sc.platt.a) / sc.platt.b);
    b.innerHTML = '<div class="crr-ctls">' + ctl('c-cut', T.cut, 'min="' + lo + '" max="' + hi + '" step="1" value="' + p0 + '"') +
      ctl('c-g', T.gain, 'min="0.5" max="3" step="0.1" value="1"') + ctl('c-l', T.loss, 'min="1" max="10" step="0.5" value="4"') + '</div>' +
      '<div class="crr-cards" id="c-cards"></div><h4>' + T.profT + '</h4>' + canvas('c-ch') + '<p class="crr-note">' + T.cutNote + '</p>' +
      '<h4>' + T.tblT + '</h4><p class="crr-note">' + T.base + ': ' + sc.base_points + '</p>' +
      table(T.tblH, sc.bins.map(function (r) { return [T.vars[r.variable] || r.variable, r.bin, fmt(r.count), pct(r.badprob), fmt(r.woe, 3), fmt(r.points)]; }));
    function upd() {
      var cut = val('c-cut'), g = val('c-g'), l = val('c-l');
      $('c-cut-o').textContent = cut + ' ' + T.pts; $('c-g-o').textContent = fmt(g, 1); $('c-l-o').textContent = fmt(l, 1);
      var r = C.cutoff(h, cut, g, l), xs = [], ys = [], best = [lo, -Infinity];
      for (var c = lo; c <= hi; c++) { var q = C.cutoff(h, c, g, l); xs.push(c); ys.push(q.profit); if (q.profit > best[1]) best = [c, q.profit]; }
      $('c-cards').innerHTML = card(T.appr, pct(r.approval), fmt(r.approved)) + card(T.badA, pct(r.badRate)) + card(T.profit, fmt(r.profit)) +
        card(T.best, best[0] + ' ' + T.pts, fmt(best[1]));
      chart('c-ch', {type: 'line', data: {labels: xs, datasets: [
        {label: T.profit, data: ys, borderColor: COL[0], borderWidth: 2, pointRadius: 0},
        {label: T.cut, data: xs.map(function (x) { return x === cut ? ys[x - lo] : null; }), borderColor: COL[1], backgroundColor: COL[1], pointRadius: 6, showLine: false}]},
        options: {plugins: {legend: {display: false}}, scales: {x: axis(T.cutAx, {ticks: {maxTicksLimit: 10}}), y: axis(T.profAx)}}});
    }
    ['c-cut', 'c-g', 'c-l'].forEach(function (i) { $(i).addEventListener('input', upd); });
    upd();
  }

  // 2. champion and challenger
  function tabModels(b) {
    var a = D.application, t = a.test, e = a.economic;
    var rows = [['scorecard', T.sc], ['gbm', T.gbm]].map(function (m) {
      var x = t[m[0]], ec = e[m[0]];
      return [m[1], fmt(x.auc, 3), fmt(x.ks, 3), fmt(x.brier, 4), pct(x.mean_pd), fmt(ec.cut, 3), pct(ec.approval), pct(ec.bad_rate), fmt(ec.profit)];
    });
    rows.splice(1, 0, [T.sc8, fmt(t.scorecard_all_vars_auc, 3), '', '', '', '', '', '', '']);
    b.innerHTML = table(T.metH, rows) + '<p class="crr-note">' + sub(T.delong, {d: fmt(a.delong.diff, 3), z: fmt(a.delong.z, 1), d8: fmt(a.delong_all_vars.diff, 3), z8: fmt(a.delong_all_vars.z, 1), k1: fmt(a.ks_diff_ci[0], 3), k2: fmt(a.ks_diff_ci[1], 3)}) + '</p>' +
      '<div class="crr-split"><div><h4>' + T.rocT + '</h4>' + canvas('m-roc') + '</div><div><h4>' + T.calT + '</h4>' + canvas('m-cal') + '</div></div>' +
      '<h4>' + T.bandT + '</h4>' + table(T.bandH, a.calibration_sc_bands.map(function (r) { return [r.band, fmt(r.n), pct(r.observed), pct(r.predicted), r.binomial_p < 1e-4 ? '< 0,0001'.replace(',', PT ? ',' : '.') : fmt(r.binomial_p, 4), r.jeffreys_p < 1e-4 ? '< 0,0001'.replace(',', PT ? ',' : '.') : fmt(r.jeffreys_p, 4)]; })) +
      '<h4>' + T.exT + '</h4><div class="crr-ctls">' + sel('m-ex', T.exT, T.ex.map(function (x, i) { return [i, x]; })) + '</div><div id="m-exo"></div>';
    var rc = a.roc;
    chart('m-roc', {type: 'line', data: {datasets: [
      {label: T.sc, data: rc.scorecard.fpr.map(function (x, i) { return {x: x, y: rc.scorecard.tpr[i]}; }), borderColor: COL[0], borderWidth: 2, pointRadius: 0},
      {label: T.gbm, data: rc.gbm.fpr.map(function (x, i) { return {x: x, y: rc.gbm.tpr[i]}; }), borderColor: COL[1], borderWidth: 2, pointRadius: 0},
      {label: '', data: [{x: 0, y: 0}, {x: 1, y: 1}], borderColor: 'rgba(127,127,127,.5)', borderDash: [4, 4], borderWidth: 1, pointRadius: 0}]},
      options: {parsing: false, plugins: {legend: {labels: {filter: function (l) { return l.text; }}}}, scales: {x: axis(T.fpr, {type: 'linear', min: 0, max: 1}), y: axis(T.tpr, {min: 0, max: 1})}}});
    var cd = a.calibration_deciles;
    chart('m-cal', {type: 'scatter', data: {datasets: [
      {label: T.sc, data: cd.scorecard.pred.map(function (x, i) { return {x: x, y: cd.scorecard.obs[i]}; }), backgroundColor: COL[0], pointRadius: 5},
      {label: T.gbm, data: cd.gbm.pred.map(function (x, i) { return {x: x, y: cd.gbm.obs[i]}; }), backgroundColor: COL[1], pointRadius: 5, pointStyle: 'triangle'},
      {label: '', type: 'line', data: [{x: 0, y: 0}, {x: 0.6, y: 0.6}], borderColor: 'rgba(127,127,127,.5)', borderDash: [4, 4], borderWidth: 1, pointRadius: 0}]},
      options: {plugins: {legend: {labels: {filter: function (l) { return l.text; }}}}, scales: {x: axis(T.pred, {min: 0, max: 0.6}), y: axis(T.obs, {min: 0, max: 0.6})}}});
    function ex() {
      var x = a.examples[val('m-ex')], rows = [];
      Object.keys(x.values).forEach(function (k) { var v = x.values[k]; rows.push([T.vars[k] || k, typeof v === 'number' ? fmt(v, k === 'dti_n' ? 1 : 0) : (v || 'n/a'), x.points_by_var[k] != null ? fmt(x.points_by_var[k]) + ' ' + T.pts : '']); });
      $('m-exo').innerHTML = table(['', '', T.sc], rows) + table(T.exH, [
        [T.pts, fmt(x.points), ''], [T.pdL, pct(x.pd_scorecard), pct(x.pd_gbm)],
        [T.reasons, x.reasons_scorecard.map(function (k) { return T.vars[k]; }).join(', '), x.reasons_gbm.map(function (k) { return T.vars[k]; }).join(', ')],
        [T.outcome, x['default'] ? T.bad : T.good, '']]);
    }
    $('m-ex').addEventListener('change', ex); ex();
  }

  // 3. reject inference
  function tabReject(b) {
    var r = D.reject, bench = r.methods.filter(function (m) { return m.method.indexOf('benchmark') >= 0; })[0];
    var ms = r.methods.filter(function (m) { return m.method.indexOf('Heckman') < 0; });
    b.innerHTML = '<h4>' + T.rjT + '</h4>' + canvas('r-ch') + table(T.rjH, r.methods.map(function (m) {
      return [T.rjM[m.method] || m.method, pct(m.pd_rejected), fmt(m.bias_rejected_pp, 2), fmt(100 * (m.pd_rejected - bench.pd_rejected), 2), fmt(m.auc_rejected, 3), fmt(m.auc_all, 3)];
    })) + '<p class="crr-note">' + sub(T.rjNote, {a: pct(r.bad_rate_approved_2014), r: pct(r.bad_rate_rejected_2014)}) + '</p><p class="crr-note">' + T.heck + '</p>';
    chart('r-ch', {type: 'bar', data: {labels: ms.map(function (m) { return T.rjM[m.method] || m.method; }), datasets: [{label: T.rjT, data: ms.map(function (m) { return m.bias_rejected_pp; }),
      backgroundColor: ms.map(function (m) { return m === bench ? COL[3] : COL[0]; }), borderRadius: 4}]},
      options: {indexAxis: 'y', plugins: {legend: {display: false}}, scales: {x: axis('p.p.'), y: {grid: {display: false}}}}});
  }

  // 4. lifetime PD and LGD
  function tabLife(b) {
    var s = D.survival, rs = s.r_survival, bh = D.behaviour.markov;
    var vint = Object.keys(rs.cif).filter(function (k) { return / 1$/.test(k); });
    b.innerHTML = '<h4>' + T.cifT + '</h4>' + canvas('l-cif') + '<h4>' + T.ootT + '</h4>' + canvas('l-oot') +
      '<div class="crr-split"><div><h4>' + T.lgdT + '</h4>' + canvas('l-lgd') + '</div><div><h4>' + T.cardT + '</h4>' + canvas('l-card') + '</div></div>' +
      '<h4>' + T.mkT + '</h4>' + table(T.mkH, bh.P.map(function (r, i) { return [T.mkS[i]].concat(r.map(function (x) { return pct(x, 1); })); })) +
      (D.checks ? '<h4>' + T.nyT + '</h4>' + canvas('l-ny') + '<p class="crr-note">' + sub(T.nyNote, {f: pct(D.checks.markov_vs_nyfed.taiwan_2005_balance_flow_12m),
        u: pct(D.checks.markov_vs_nyfed.nyfed_cc_2005), m: pct(D.checks.markov_vs_nyfed.nyfed_cc_max)}) + '</p>' : '') +
      (D.vintage ? '<h4>' + T.vT + '</h4><div class="crr-ctls">' + sel('l-vm', T.vM, [['count', T.vMs.count], ['loss', T.vMs.loss]]) + '</div>' + canvas('l-vin') +
        '<h4>' + T.lcT + '</h4>' + canvas('l-lc') : '');
    chart('l-cif', {type: 'line', data: {labels: rs.cif_times, datasets: vint.map(function (k, i) {
      return {label: k.replace(/ 1$/, ''), data: rs.cif[k], borderColor: COL[i], borderWidth: 2, pointRadius: 3}; })},
      options: {scales: {x: axis(T.months), y: axis(T.cifAx, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    var o = s.oot_vintages;
    chart('l-oot', {type: 'bar', data: {labels: o.map(function (x) { return x.fy; }), datasets: [
      {label: T.pred, data: o.map(function (x) { return x.predicted_5y; }), backgroundColor: COL[1], borderRadius: 4},
      {label: T.obs, data: o.map(function (x) { return x.observed_5y; }), backgroundColor: COL[0], borderRadius: 4}]},
      options: {scales: {x: axis(T.fy), y: axis(T.cifAx, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    var L = s.lgd;
    chart('l-lgd', {type: 'bar', data: {labels: L.edges.slice(0, -1).map(function (e, i) { return fmt(e, 2) + '-' + fmt(L.edges[i + 1], 2); }),
      datasets: [{label: T.lgdAx, data: L.hist, backgroundColor: COL[0], borderRadius: 3}]},
      options: {plugins: {legend: {display: false}}, scales: {x: axis(T.share, {ticks: {maxTicksLimit: 6}}), y: axis(T.lgdAx)}}});
    var cl = s.card_lgd.series;
    chart('l-card', {type: 'line', data: {labels: cl.date.map(function (d) { return d.slice(0, 4); }), datasets: [
      {label: T.ratio, data: cl.nco.map(function (x, i) { return x / cl.flow90[i]; }), borderColor: COL[0], borderWidth: 2, pointRadius: 0}]},
      options: {plugins: {legend: {display: false}}, scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis(T.ratio, {min: 0, max: 1.2})}}});
    if (D.checks) {
      var ny = D.checks.markov_vs_nyfed;
      chart('l-ny', {type: 'line', data: {labels: ny.series.date.map(function (d) { return d.slice(0, 4); }), datasets: [
        {label: T.nyUS, data: ny.series.flow, borderColor: COL[0], borderWidth: 2, pointRadius: 0},
        {label: T.nyTW, data: ny.series.flow.map(function () { return ny.taiwan_2005_balance_flow_12m; }), borderColor: COL[1], borderDash: [6, 4], borderWidth: 2, pointRadius: 0}]},
        options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis('', {min: 0, ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    }
    if (D.vintage) {
      var V = D.vintage, fys = ['2000', '2003', '2005', '2007', '2009', '2011', '2013', '2015', '2017', '2019'].filter(function (f) { return V.sba.count[f]; });
      var vin = function () {
        var k = $('l-vm').value;
        chart('l-vin', {type: 'line', data: {labels: V.sba.mob, datasets: fys.map(function (f, i) {
          return {label: f, data: V.sba[k][f], borderColor: COL[i % COL.length], borderDash: i >= COL.length ? [5, 3] : [], borderWidth: f === '2007' ? 3 : 1.5, pointRadius: 0}; })},
          options: {scales: {x: axis(T.months, {ticks: {maxTicksLimit: 10}}), y: axis(T.vMs[k], {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
      };
      $('l-vm').addEventListener('change', vin); vin();
      var bands = ['below 680', '680-719', '720-759', '760 and above'];
      chart('l-lc', {type: 'line', data: {labels: V.lc.quarters.map(function (q) { return q.slice(0, 7); }), datasets: bands.map(function (bd, i) {
        return {label: 'FICO ' + bd.replace('below', PT ? 'abaixo de' : 'below').replace('and above', PT ? 'ou mais' : 'and above'), data: V.lc.bad_rate[bd], borderColor: COL[i], borderWidth: 2, pointRadius: 0}; })},
        options: {scales: {x: axis(T.quarter, {ticks: {maxTicksLimit: 8}}), y: axis(T.badRate, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    }
  }

  // 5. expected credit loss
  function tabEcl(b) {
    var P = D.portfolio, cl = P.cells, A = P.assumptions, M = D.macro;
    b.innerHTML = '<div class="crr-ctls">' + sel('e-book', T.book, [['card', T.card], ['inst', T.inst]]) +
      ctl('e-mult', T.mult, 'min="1.1" max="4" step="0.05" value="' + A.multiple + '"') + ctl('e-lgd', T.lgd, 'min="0.3" max="1" step="any" value="' + A.card.lgd + '"') +
      ctl('e-wb', T.wB, 'min="0" max="1" step="0.05" value="0.6"') + ctl('e-wa', T.wA, 'min="0" max="1" step="0.05" value="0.25"') + ctl('e-wo', T.wO, 'min="0" max="1" step="0.05" value="0.15"') +
      '</div><div class="crr-cards" id="e-cards"></div><h4>' + T.eclT + '</h4>' + canvas('e-ch') +
      '<p class="crr-note">' + sub(T.eclNote, {d: PT ? M.focus.date.split('-').reverse().join('/') : M.focus.date, hb: fmt(P.scenarios.base.hr_card, 3), ha: fmt(P.scenarios.adverse.hr_card, 3), ho: fmt(P.scenarios.optimistic.hr_card, 3)}) + '</p>';
    function run(name, mult, lgd) {
      var s = P.scenarios[name];
      return $('e-book').value === 'card' ? C.cardBook(cl.card, cl.card_default, cl.markov_cum, s.hr_card, mult, lgd, A.card.eir)
        : C.instBook(cl.instalment, s.hr_inst, mult, lgd, A.instalment.eir, A.instalment.term_months);
    }
    function upd() {
      var mult = val('e-mult'), lgd = val('e-lgd'), w = {base: val('e-wb'), adverse: val('e-wa'), optimistic: val('e-wo')};
      var ws = w.base + w.adverse + w.optimistic;
      ['e-mult', 'e-lgd', 'e-wb', 'e-wa', 'e-wo'].forEach(function (i) { $(i + '-o').textContent = fmt(val(i), 2); });
      var isCard = $('e-book').value === 'card', cur = isCard ? 'NT$' : 'US$';
      var ead = isCard ? P.card.ead_total : P.instalment.ead_total;
      var res = {}, tot = 0;
      ['base', 'adverse', 'optimistic'].forEach(function (k) { res[k] = run(k, mult, lgd); if (ws) tot += w[k] / ws * res[k].total; });
      var rb = res.base, e1 = rb.ecl[1], e2 = rb.ecl[2];
      var ead1 = isCard ? rb.ead[1] : null, ead2 = isCard ? rb.ead[2] : null;
      var jump = isCard && ead2 ? (e2 / ead2) / (e1 / ead1) : null;
      $('e-cards').innerHTML = (ws ? card(T.ecl, money(tot, cur)) + card(T.cov, pct(tot / ead, 2), money(ead, cur)) : card(T.ecl, 'n/a', T.noW) + card(T.cov, 'n/a', T.noW)) +
        card(T.st2, fmt(rb.n[2]), pct(rb.n[2] / (rb.n[1] + rb.n[2] + (rb.n[3] || 0)))) + (jump ? card(T.jump, fmt(jump, 1) + 'x', T.jumpS) : '');
      var names = ['base', 'adverse', 'optimistic'];
      chart('e-ch', {type: 'bar', data: {labels: names.map(function (k) { return T.scn[k]; }), datasets: [1, 2, 3].filter(function (s) { return isCard || s < 3; }).map(function (s) {
        return {label: T.stg[s - 1], data: names.map(function (k) { return res[k].ecl[s]; }), backgroundColor: COL[s - 1], borderRadius: 3, stack: 's'}; })},
        options: {scales: {x: {stacked: true, grid: {display: false}}, y: axis(cur, {stacked: true, ticks: {callback: function (v) { return money(v); }}})}}});
    }
    ['e-mult', 'e-lgd', 'e-wb', 'e-wa', 'e-wo'].forEach(function (i) { $(i).addEventListener('input', upd); });
    $('e-book').addEventListener('change', upd);
    upd();
  }

  // 6. capital
  function tabCapital(b) {
    var P = D.portfolio, A = P.assumptions, pt = P.pit_ttc;
    b.innerHTML = '<div class="crr-ctls">' + ctl('k-pd', T.pd, 'min="-3.3" max="-0.3" step="0.01" value="-1.5"') + ctl('k-lgd', T.lgd, 'min="0.1" max="1" step="0.01" value="0.73"') +
      sel('k-cls', T.cls, [['qrre', T.clsN.qrre], ['other', T.clsN.other], ['mortgage', T.clsN.mortgage]]) + '</div><div class="crr-cards" id="k-cards"></div>' +
      '<h4>' + T.rwT + '</h4>' + canvas('k-ch') + '<h4>' + T.bookT + '</h4><div id="k-book"></div><h4>' + T.pitT + '</h4>' + canvas('k-pit');
    var sb = P.scenarios.base;
    $('k-book').innerHTML = table(T.bookH, [
      [T.card, money(P.card.ead_total, 'NT$'), money(12.5 * sb.card_capital_k, 'NT$'), pct(12.5 * sb.card_capital_k / (P.card.ead_total - (sb.card.ead ? sb.card.ead['3'] : 0)), 0), money(P.standardised.card_rwa, 'NT$')],
      [T.inst, money(P.instalment.ead_total, 'US$'), money(12.5 * sb.inst_capital_k, 'US$'), pct(12.5 * sb.inst_capital_k / P.instalment.ead_total, 0), money(P.standardised.inst_rwa, 'US$')]]);
    chart('k-pit', {type: 'line', data: {labels: pt.date.map(function (d) { return d.slice(0, 7); }), datasets: [
      {label: T.card, data: pt.card_pit_k.map(function (k) { return 100 * k / pt.card_ttc_k; }), borderColor: COL[0], borderWidth: 2, pointRadius: 0},
      {label: T.inst, data: pt.inst_pit_k.map(function (k) { return 100 * k / pt.inst_ttc_k; }), borderColor: COL[1], borderWidth: 2, pointRadius: 0}]},
      options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis(T.pitAx)}}});
    function upd() {
      var pd = Math.pow(10, val('k-pd')), lgd = val('k-lgd'), cls = $('k-cls').value;
      $('k-pd-o').textContent = pct(pd, 2); $('k-lgd-o').textContent = pct(lgd, 0);
      var k = C.irbK(pd, lgd, cls);
      $('k-cards').innerHTML = card(T.k, pct(k, 2)) + card(T.rw, pct(12.5 * k, 0)) + card(T.std, '75%') + card('R', fmt(C.irbCorr(pd, cls), 3));
      var xs = [], i;
      for (i = 0; i <= 60; i++) xs.push(Math.pow(10, -3.3 + 3 * i / 60));
      chart('k-ch', {type: 'line', data: {datasets: ['qrre', 'other', 'mortgage'].map(function (c, j) {
        return {label: T.clsN[c], data: xs.map(function (x) { return {x: x, y: 12.5 * C.irbK(x, lgd, c)}; }), borderColor: COL[j], borderWidth: c === cls ? 3 : 1.5, pointRadius: 0}; }).concat([
        {label: T.std, data: [{x: xs[0], y: 0.75}, {x: xs[xs.length - 1], y: 0.75}], borderColor: COL[3], borderDash: [5, 4], borderWidth: 1.5, pointRadius: 0},
        {label: '', data: [{x: pd, y: 12.5 * k}], borderColor: COL[4], backgroundColor: COL[4], pointRadius: 6, showLine: false}])},
        options: {parsing: false, plugins: {legend: {labels: {filter: function (l) { return l.text; }}}},
          scales: {x: axis(T.pdAx, {type: 'logarithmic', ticks: {callback: function (v) { var l = Math.log10(v); return Math.abs(l - Math.round(l)) < 1e-9 ? pct(v, v < 0.01 ? 1 : 0) : ''; }}}),
            y: axis(T.rwAx, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    }
    ['k-pd', 'k-lgd'].forEach(function (i) { $(i).addEventListener('input', upd); }); $('k-cls').addEventListener('change', upd);
    upd();
  }

  // 7. stress and monitoring
  function tabStress(b) {
    var P = D.portfolio, cl = P.cells, A = P.assumptions, M = D.macro, mo = D.monitor.rows, sm = D.monitor.summary;
    var prods = Object.keys(M.products);
    b.innerHTML = '<div class="crr-ctls">' + ctl('s-sel', T.sel, 'min="-3" max="8" step="0.5" value="3"') + ctl('s-ipca', T.ipca, 'min="-2" max="5" step="0.5" value="0"') +
      ctl('s-ovl', T.ovl, 'min="0" max="1" step="0.05" value="0"') + '</div><div id="s-tab"></div>' +
      '<h4>' + T.satT + '</h4><div class="crr-ctls">' + sel('s-prod', T.prod, prods.map(function (k) { return [k, T.prodN[k] || M.products[k].label]; })) + '</div>' + canvas('s-sat') + '<p class="crr-note" id="s-satn"></p>' +
      '<h4>' + T.psiT + '</h4>' + canvas('s-psi') + '<h4>' + T.calMT + '</h4>' + canvas('s-cal') +
      table([T.lights, T.stab, T.calib], ['green', 'amber', 'red'].map(function (k) { return ['<span class="crr-dot ' + k[0] + '"></span> ' + T[k], sm.psi_lights[k] || 0, sm.cal_lights[k] || 0]; })) +
      '<p class="crr-note">' + T.monNote + '</p>';
    var base = {card: C.cardBook(cl.card, cl.card_default, cl.markov_cum, 1, A.multiple, A.card.lgd, A.card.eir),
      inst: C.instBook(cl.instalment, 1, A.multiple, A.instalment.lgd, A.instalment.eir, A.instalment.term_months),
      kc: C.cardCapital(cl.card, cl.markov_cum, 1, A.card.lgd), ki: C.instCapital(cl.instalment, 1, A.instalment.lgd, A.instalment.term_months)};
    function upd() {
      var ds = val('s-sel'), di = val('s-ipca'), ov = val('s-ovl');
      $('s-sel-o').textContent = fmt(ds, 1); $('s-ipca-o').textContent = fmt(di, 1); $('s-ovl-o').textContent = fmt(ov, 2);
      var bc = cl.macro_beta.card, bi = cl.macro_beta.instalment;
      var hc = Math.exp(bc.selic_meta * ds + bc.ipca_12m * di + ov), hi = Math.exp(bi.selic_meta * ds + bi.ipca_12m * di + ov);
      var c = C.cardBook(cl.card, cl.card_default, cl.markov_cum, hc, A.multiple, A.card.lgd, A.card.eir);
      var i = C.instBook(cl.instalment, hi, A.multiple, A.instalment.lgd, A.instalment.eir, A.instalment.term_months);
      var kc = C.cardCapital(cl.card, cl.markov_cum, hc, A.card.lgd), ki = C.instCapital(cl.instalment, hi, A.instalment.lgd, A.instalment.term_months);
      $('s-tab').innerHTML = table(T.strH, [
        [T.strR[0], fmt(hc, 3), fmt(hi, 3)], [T.strR[1], money(c.total, 'NT$'), money(i.total, 'US$')],
        [T.strR[2], pct(c.total / base.card.total - 1), pct(i.total / base.inst.total - 1)], [T.strR[3], fmt(c.n[2]), fmt(i.n[2])],
        [T.strR[4], money(kc, 'NT$'), money(ki, 'US$')], [T.strR[5], pct(kc / base.kc - 1), pct(ki / base.ki - 1)]]);
    }
    ['s-sel', 's-ipca', 's-ovl'].forEach(function (x) { $(x).addEventListener('input', upd); });
    upd();
    function sat() {
      var p = M.products[$('s-prod').value];
      chart('s-sat', {type: 'line', data: {labels: p.series.date.map(function (d) { return d.slice(0, 7); }), datasets: [
        {label: T.obs, data: p.series.obs, borderColor: COL[0], borderWidth: 2, pointRadius: 0},
        {label: PT ? 'Ajustado' : 'Fitted', data: p.series.fit, borderColor: COL[1], borderWidth: 2, borderDash: [5, 3], pointRadius: 0}]},
        options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis('% 90+')}}});
      $('s-satn').textContent = 'R² ' + fmt(p.r2, 2) + '. Selic (t-6): ' + fmt(p.coef.selic_meta, 3) + ' (p ' + fmt(p.p.selic_meta, 3) + '); IPCA (t-3): ' + fmt(p.coef.ipca_12m, 3) +
        ' (p ' + fmt(p.p.ipca_12m, 3) + '). ' + (PT ? 'Com a desocupação (t-3): coeficiente ' : 'With unemployment (t-3): coefficient ') + fmt(p.with_unemployment.coef.desocupacao, 3) +
        ' (p ' + fmt(p.with_unemployment.p.desocupacao, 3) + ').';
    }
    $('s-prod').addEventListener('change', sat); sat();
    chart('s-psi', {type: 'line', data: {labels: mo.month, datasets: [
      {label: 'PSI', data: mo.psi, borderColor: COL[0], borderWidth: 2, pointRadius: 0},
      {label: '0,10'.replace(',', PT ? ',' : '.'), data: mo.month.map(function () { return 0.1; }), borderColor: '#d97706', borderDash: [4, 4], borderWidth: 1, pointRadius: 0},
      {label: '0,25'.replace(',', PT ? ',' : '.'), data: mo.month.map(function () { return 0.25; }), borderColor: '#b91c1c', borderDash: [4, 4], borderWidth: 1, pointRadius: 0}]},
      options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis('PSI', {min: 0, max: 0.3})}}});
    chart('s-cal', {type: 'line', data: {labels: mo.month, datasets: [
      {label: T.obs, data: mo.observed, borderColor: COL[0], borderWidth: 2, pointRadius: 0},
      {label: T.pred, data: mo.predicted, borderColor: COL[1], borderWidth: 2, pointRadius: 0}]},
      options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis(T.obs, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
  }
  // 8. the Brazilian household credit system (SCR.data)
  function tabScr(b) {
    var S = D.scr;
    if (!S) { b.innerHTML = '<p class="crr-note">n/a</p>'; return; }
    var m = S.last_month.slice(0, 7), L = S.last, prods = Object.keys(S.by_product.inadimplencia);
    var order = ['Sem rendimento', 'Até 1 salário mínimo', 'Mais de 1 a 2 salários mínimos', 'Mais de 2 a 3 salários mínimos', 'Mais de 3 a 5 salários mínimos',
      'Mais de 5 a 10 salários mínimos', 'Mais de 10 a 20 salários mínimos', 'Acima de 20 salários mínimos'];
    function brl(x) { return 'R$ ' + (x >= 1e12 ? fmt(x / 1e12, 2) + ' ' + T.tn : fmt(x / 1e9, 0) + (PT ? ' bi' : ' bn')); }
    function band(o) { return T.incS[o] || o.replace(' salários mínimos', ' SM').replace(' salário mínimo', ' SM'); }
    b.innerHTML = '<h4>' + sub(T.scrT, {m: m}) + '</h4><div class="crr-cards">' + card(T.scrC[0], brl(L.total.carteira_ativa)) + card(T.scrC[1], pct(L.total.inadimplencia, 2)) +
      card(T.scrC[2], pct(L.total.ativo_problematico, 2)) + card(T.scrC[3], pct(L.total.vencido_15_90, 2)) + '</div>' +
      '<h4>' + T.scrP + '</h4><div class="crr-ctls">' + sel('q-m', T.scrM, Object.keys(T.scrMs).map(function (k) { return [k, T.scrMs[k]]; })) + '</div>' + canvas('q-ts') +
      '<h4>' + sub(T.scrS, {m: m}) + '</h4>' + table(T.scrSH, L.segment.slice().sort(function (x, y) { return y.carteira_ativa - x.carteira_ativa; }).map(function (r) {
        return [T.segS[r.segmento] || r.segmento, brl(r.carteira_ativa), pct(r.inadimplencia, 2), pct(r.ativo_problematico, 2), pct(r.vencido_15_90, 2)]; })) +
      '<h4>' + sub(T.scrI, {m: m, p: S.income_prev.month.slice(0, 7)}) + '</h4><div class="crr-ctls">' + sel('q-p', T.prod, prods.map(function (k) { return [k, T.prodS[k] || k]; })) + '</div>' + canvas('q-inc') +
      '<h4>' + sub(T.scrU, {m: m}) + '</h4>' + table(T.scrUH, L.state.slice().sort(function (x, y) { return y.inadimplencia - x.inadimplencia; }).map(function (r) {
        return [r.uf, brl(r.carteira_ativa), pct(r.inadimplencia, 2), pct(r.ativo_problematico, 2)]; })) +
      '<p class="crr-note">' + sub(T.scrNote, {n: S.months, a: S.first_month.slice(0, 7), b: m}) + '</p>' +
      (S.check_sgs_personal && S.check_sgs_personal.corr != null ? '<p class="crr-note">' + sub(T.scrChk, {c: fmt(S.check_sgs_personal.corr, 2), k: S.check_sgs_personal.months,
        x: fmt(S.check_sgs_personal.mean_scr, 1), y: fmt(S.check_sgs_personal.mean_sgs, 1)}) + '</p>' : '');
    $('q-p').value = 'card';
    function ts() {
      var k = $('q-m').value, ser = S.by_product[k];
      chart('q-ts', {type: 'line', data: {labels: S.dates.map(function (d) { return d.slice(0, 7); }), datasets: prods.map(function (p, i) {
        return {label: T.prodS[p] || p, data: ser[p], borderColor: COL[i % COL.length], borderDash: i >= COL.length ? [5, 3] : [], borderWidth: p === 'card' || p === 'personal_non_payroll' ? 2.5 : 1.5, pointRadius: 0}; })},
        options: {scales: {x: axis('', {ticks: {maxTicksLimit: 8}}), y: axis(T.scrMs[k], {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    }
    function inc() {
      var p = $('q-p').value, now = {}, prev = {};
      L.income.forEach(function (r) { if (r.product === p) now[r.porte] = r.inadimplencia; });
      S.income_prev.rows.forEach(function (r) { if (r.product === p) prev[r.porte] = r.inadimplencia; });
      chart('q-inc', {type: 'bar', data: {labels: order.map(band), datasets: [
        {label: S.income_prev.month.slice(0, 7), data: order.map(function (o) { return prev[o]; }), backgroundColor: COL[3], borderRadius: 3},
        {label: m, data: order.map(function (o) { return now[o]; }), backgroundColor: COL[0], borderRadius: 3}]},
        options: {scales: {x: {grid: {display: false}, ticks: {maxRotation: 60, minRotation: 30}}, y: axis(T.scrMs.inadimplencia, {ticks: {callback: function (v) { return pct(v, 0); }}})}}});
    }
    $('q-m').addEventListener('change', ts); $('q-p').addEventListener('change', inc);
    ts(); inc();
  }
})();
