library(testthat); suppressPackageStartupMessages({library(scorecard); library(arrow); library(data.table)})
root <- normalizePath(file.path("..", ".."))  # testthat runs from R/tests

test_that("scorecard WoE matches the definition ln(bad share / good share) on the sample", {
  d <- as.data.table(read_parquet(file.path(root, "tests", "fixtures", "lc_sample.parquet")))
  b <- woebin(d[, .(default, fico_n)], y = "default", x = "fico_n", breaks_list = list(fico_n = c(680, 720)),
              print_step = 0)$fico_n
  cut_ <- cut(d$fico_n, c(-Inf, 680, 720, Inf), right = FALSE)
  bad <- tapply(d$default, cut_, sum); n <- tapply(d$default, cut_, length); good <- n - bad
  woe <- log((bad / sum(bad)) / (good / sum(good)))
  expect_equal(as.numeric(b$woe), as.numeric(woe), tolerance = 1e-9)
})

test_that("points scale gives 600 at odds 50:1 and 20 points per doubling", {
  pts <- function(p) (600 - 20 / log(2) * log(50)) + 20 / log(2) * log((1 - p) / p)
  expect_equal(pts(1 / 51), 600, tolerance = 1e-9)
  expect_equal(pts(1 / 101) - pts(1 / 51), 20 * log2(100 / 50), tolerance = 1e-9)
})
