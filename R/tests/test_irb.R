library(testthat); library(jsonlite)
root <- normalizePath(file.path("..", ".."))  # testthat runs from R/tests
source(file.path(root, "R", "irb.R"))

test_that("R capital equals the Python reference values", {
  ref <- fromJSON(file.path(root, "tests", "fixtures", "irb_ref.json"))
  for (i in seq_len(nrow(ref))) {
    expect_equal(irb_k(ref$pd[i], ref$lgd[i], ref$cls[i]), ref$k[i], tolerance = 1e-10)
  }
})

test_that("other retail correlation runs from 0.16 to 0.03", {
  expect_equal(irb_corr(1e-9, "other"), 0.16, tolerance = 1e-6)
  expect_equal(irb_corr(0.9999, "other"), 0.03, tolerance = 1e-6)
})
