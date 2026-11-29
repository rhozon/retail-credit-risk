library(testthat); suppressPackageStartupMessages({library(scorecard); library(data.table)})
root <- normalizePath(file.path("..", ".."))  # testthat runs from R/tests

# South German Credit (UCI 522, the corrected German Credit data, CC BY 4.0): the whole scorecard on an
# independent book of 1,000 loans, with the cost matrix the data come with (a bad loan approved costs 5,
# a good one declined costs 1). Personal status and sex, age and foreign worker stay out of the model.
test_that("the scorecard pipeline works end to end on South German Credit", {
  d <- fread(file.path(root, "tests", "fixtures", "south_german_credit.asc"))
  d[, bad := as.integer(kredit == 0)][, kredit := NULL]
  d[, c("famges", "alter", "gastarb") := NULL]
  set.seed(522)
  idx <- sample(nrow(d), 700)
  tr <- d[idx]; te <- d[-idx]
  bins <- woebin(tr, y = "bad", method = "tree", print_step = 0)
  iv <- sapply(bins, function(b) b$total_iv[1])
  keep <- names(iv)[iv >= 0.02]
  fit <- glm(bad ~ ., family = binomial(), data = woebin_ply(tr[, c("bad", keep), with = FALSE], bins[keep], print_step = 0))
  p_tr <- predict(fit, type = "response")
  p_te <- predict(fit, newdata = woebin_ply(te[, keep, with = FALSE], bins[keep], print_step = 0), type = "response")
  auc <- function(y, s) { r <- rank(s); n1 <- sum(y == 1); n0 <- sum(y == 0); (sum(r[y == 1]) - n1 * (n1 + 1) / 2) / (n1 * n0) }
  cost <- function(y, p, cut) 5 * sum(p < cut & y == 1) + 1 * sum(p >= cut & y == 0)
  grid <- seq(0.02, 0.9, by = 0.01)
  cut <- grid[which.min(sapply(grid, function(c) cost(tr$bad, p_tr, c)))]
  a <- auc(te$bad, p_te)
  cat(sprintf("\nSouth German: %d variables, holdout AUC %.3f, cut %.2f, cost %d against %d approving all\n",
              length(keep), a, cut, cost(te$bad, p_te, cut), cost(te$bad, p_te, 1.01)))
  expect_gt(a, 0.70)
  expect_lt(cost(te$bad, p_te, cut), cost(te$bad, p_te, 1.01))
  expect_lt(abs(cut - 1 / 6), 0.15)   # the Bayes cut-off for costs 5:1 is a PD of 1/6
})
