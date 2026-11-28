# LGD models on charged-off SBA term loans: segment mean, beta regression and a two-part model.
#   Rscript R/lgd.R <dir with lgd.parquet>; train on loans approved before FY2010, test on 2010 and later.
suppressPackageStartupMessages({library(betareg); library(arrow); library(jsonlite)})
dir <- commandArgs(trailingOnly = TRUE)[1]
d <- as.data.frame(read_parquet(file.path(dir, "lgd.parquet")))
d$naics <- factor(d$naics)
tr <- d[d$vint_test == 0, ]; te <- d[d$vint_test == 1, ]
# Smithson and Verkuilen (2006) squeeze of [0, 1] into (0, 1)
squeeze <- function(y) (y * (length(y) - 1) + 0.5) / length(y)
f <- ~ log_amt + term_y + guar_share + new_bus + corp + collat + naics
# segment mean (collateral x new business)
seg <- aggregate(lgd ~ collat + new_bus, data = tr, FUN = mean)
p_seg <- merge(te, seg, by = c("collat", "new_bus"), suffixes = c("", "_seg"), sort = FALSE)
# beta regression on (0,1)
tr$y <- squeeze(tr$lgd)
bf <- betareg(update(f, y ~ .), data = tr)
p_beta <- predict(bf, newdata = te, type = "response")
# two-part: chance of a near-zero loss (below 10%), then beta regression on the rest
tr$small <- as.integer(tr$lgd < 0.10)
lg <- glm(update(f, small ~ .), family = binomial(), data = tr)
big <- tr[tr$lgd >= 0.10, ]
big$y <- squeeze(big$lgd)
bb <- betareg(update(f, y ~ .), data = big)
p_two <- (1 - predict(lg, newdata = te, type = "response")) * predict(bb, newdata = te, type = "response") +
  predict(lg, newdata = te, type = "response") * mean(tr$lgd[tr$small == 1])
score <- function(p, y) list(mae = mean(abs(p - y)), rmse = sqrt(mean((p - y)^2)),
                             r2 = 1 - sum((y - p)^2) / sum((y - mean(y))^2))
write_json(list(n_train = nrow(tr), n_test = nrow(te), mean_train = mean(tr$lgd), mean_test = mean(te$lgd),
                overall_mean = score(rep(mean(tr$lgd), nrow(te)), te$lgd),
                segment_mean = score(p_seg$lgd_seg, p_seg$lgd), beta = score(p_beta, te$lgd),
                two_part = score(p_two, te$lgd), beta_coef = as.list(coef(bf))),
           file.path(dir, "lgd.json"), auto_unbox = TRUE, digits = 6)
cat("lgd done\n")
