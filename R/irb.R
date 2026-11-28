# Basel IRB retail capital (CRE31.14-31.16), the same formula as crx/irb.py.
irb_corr <- function(pd, cls) {
  if (cls == "mortgage") return(rep(0.15, length(pd)))
  if (cls == "qrre") return(rep(0.04, length(pd)))
  w <- (1 - exp(-35 * pd)) / (1 - exp(-35))
  0.03 * w + 0.16 * (1 - w)
}
irb_k <- function(pd, lgd, cls) {
  r <- irb_corr(pd, cls)
  k <- lgd * pnorm(qnorm(pd) / sqrt(1 - r) + sqrt(r / (1 - r)) * qnorm(0.999)) - pd * lgd
  ifelse(pd >= 1, 0, k)
}
