# Cox model for charge-off and cumulative incidence with payoff as a competing risk (SBA 7(a) sample).
#   Rscript R/survival.R <dir with loans.parquet>
suppressPackageStartupMessages({library(survival); library(cmprsk); library(arrow); library(jsonlite)})
dir <- commandArgs(trailingOnly = TRUE)[1]
d <- as.data.frame(read_parquet(file.path(dir, "loans.parquet")))
d$co <- as.integer(d$event == 1)
cox <- coxph(Surv(months, co) ~ log_amt + term_y + guar_share + new_bus + corp + collat + strata(vint), data = d)
hr <- exp(coef(cox))
ci <- cuminc(ftime = d$months, fstatus = d$event, group = d$vint, cencode = 0)
tp <- timepoints(ci, times = c(12, 24, 36, 60, 84, 120))$est
km <- survfit(Surv(months, co) ~ vint, data = d)  # one minus Kaplan-Meier treats payoff as censoring
km_s <- summary(km, times = c(60, 120), extend = TRUE)
naive <- data.frame(strata = as.character(km_s$strata), time = km_s$time, one_minus_km = 1 - km_s$surv)
write_json(list(hazard_ratio = as.list(hr), concordance = unname(cox$concordance["concordance"]),
                cif_times = c(12, 24, 36, 60, 84, 120),
                cif = lapply(split(as.data.frame(tp), rownames(tp)), function(r) as.numeric(r)),
                one_minus_km = naive, n = nrow(d)),
           file.path(dir, "survival.json"), auto_unbox = TRUE, digits = 6)
cat("survival done\n")
