# Application scorecard (champion): optimal binning, weight of evidence, logistic regression, points.
#   Rscript R/scorecard.R <work dir> <results dir>
# Train on Lending Club loans issued 2007-2013; the PD is applied to every loan for later validation.
suppressPackageStartupMessages({library(scorecard); library(arrow); library(data.table); library(jsonlite)})

args <- commandArgs(trailingOnly = TRUE)
work <- if (length(args) > 0) args[1] else "work"
out <- if (length(args) > 1) args[2] else "results"
dir.create(out, showWarnings = FALSE, recursive = TRUE)

vars <- c("fico_n", "dti_n", "revenue", "loan_amnt", "emp_years", "purpose", "home", "addr_state")
d <- as.data.table(read_parquet(file.path(work, "lc.parquet")))
d[, `:=`(home = as.character(home), purpose = as.character(purpose), addr_state = as.character(addr_state))]
train <- d[year <= 2013, c("default", vars), with = FALSE]

set.seed(21)
bins <- woebin(train, y = "default", x = vars, method = "tree", bin_num_limit = 8, count_distr_limit = 0.03,
               no_cores = 1, print_step = 0)
iv <- rbindlist(lapply(bins, function(b) data.table(variable = b$variable[1], iv = b$total_iv[1])))[order(-iv)]
keep <- iv[iv >= 0.02, variable]

train_woe <- woebin_ply(train[, c("default", keep), with = FALSE], bins[keep], print_step = 0)
fit <- glm(default ~ ., family = binomial(), data = train_woe)
card <- scorecard(bins[keep], fit, points0 = 600, odds0 = 1 / 50, pdo = 20)

all_woe <- woebin_ply(d[, c("id", keep), with = FALSE], bins[keep], print_step = 0)
pd <- predict(fit, newdata = all_woe, type = "response")
pts <- scorecard_ply(d[, keep, with = FALSE], card, only_total_score = TRUE, print_step = 0)
# the same logistic regression on all eight variables, to separate the effect of the variables from the model
fit_all <- glm(default ~ ., family = binomial(), data = woebin_ply(train[, c("default", vars), with = FALSE], bins, print_step = 0))
pd_all <- predict(fit_all, newdata = woebin_ply(d[, vars, with = FALSE], bins, print_step = 0), type = "response")
write_parquet(data.table(id = d$id, year = d$year, issue = d$issue, default = d$default, pd_sc = pd, pd_sc_all = pd_all,
                         points = pts$score), file.path(work, "lc_scorecard_pred.parquet"))

tab <- rbindlist(lapply(keep, function(v) {
  b <- bins[[v]]; p <- card[[v]]
  data.table(variable = v, bin = b$bin, breaks = b$breaks, count = b$count, badprob = b$posprob, woe = b$woe,
             bin_iv = b$bin_iv, points = p$points[match(b$bin, p$bin)])
}))
fwrite(tab, file.path(out, "scorecard_bins.csv"))
co <- coef(fit)
write_json(list(iv = iv, kept = keep, coef = as.list(co), base_points = card$basepoints$points,
                n_train = nrow(train), bad_rate_train = mean(train$default),
                aic = AIC(fit)), file.path(out, "scorecard_r.json"), auto_unbox = TRUE, digits = 10)
cat("scorecard done:", length(keep), "variables\n")
