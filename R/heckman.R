# Bivariate probit with sample selection (Van de Ven and Van Praag) for reject inference.
#   Rscript R/heckman.R <dir with train.parquet and score.parquet>
# Selection: approved or not, on the applicant's data plus renting (the exclusion restriction: it moved
# the old score and is left out of the outcome equation). Outcome: default, observed for approved only.
suppressPackageStartupMessages({library(sampleSelection); library(arrow); library(jsonlite)})
dir <- commandArgs(trailingOnly = TRUE)[1]
tr <- as.data.frame(read_parquet(file.path(dir, "train.parquet")))
sc <- as.data.frame(read_parquet(file.path(dir, "score.parquet")))
tr$default[tr$accepted == 0] <- NA
out_vars <- setdiff(names(sc), character(0))
f_out <- as.formula(paste("default ~", paste(out_vars, collapse = " + ")))
f_sel <- as.formula(paste("accepted ~", paste(c(out_vars, "rent"), collapse = " + ")))
tr$accepted <- tr$accepted == 1
fit <- selection(f_sel, f_out, data = tr, method = "ml")
b <- coef(fit, part = "outcome")
X <- cbind(1, as.matrix(sc[, out_vars]))
pd <- pnorm(as.vector(X %*% b[c("(Intercept)", out_vars)]))
write_parquet(data.frame(pd = pd), file.path(dir, "heckman_pd.parquet"))
rho <- unname(coef(fit)["rho"])
write_json(list(rho = rho, n = nrow(tr), converged = fit$code <= 2), file.path(dir, "heckman.json"),
           auto_unbox = TRUE, digits = 8)
cat("heckman rho", rho, "\n")
