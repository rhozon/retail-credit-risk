# Model card: application scorecard (champion) and LightGBM challenger

Written in the spirit of the US agencies' Revised Guidance on Model Risk Management (SR 26-2, April 2026,
which replaced SR 11-7): purpose, data, design, limits, tests and the plan to monitor the model. It
documents a demonstration on public data, not a model in use at any institution.

## Purpose and use

- **Decision supported:** approve or decline an unsecured personal loan application; set the cut-off.
- **Output:** PD over the life of the loan (default or charge-off), points (PDO 20, 600 points at odds
  50:1), risk band A to E, and the three variables that cost the applicant most points.
- **Not for:** pricing, limit setting, collections, other products or populations; any decision about a
  real person.

## Data

Lending Club loans prepared for granting models (Zenodo, CC BY 4.0 as declared by the uploaders):
1,347,681 loans issued 2007-2018 with a final status. Training 2007-2013 (230,702 loans, 15.6% bad),
recalibration and cut-off 2014 (223,102, 18.4% bad), test 2015-2016 (668,600, 21.5% bad). Loans issued in
2017-2018 that were still running are missing from the source, so those years are used only for stability.
The source has no grade or interest rate (no leakage from the lender's own price) and no term.

Inputs: FICO score, debt to income, annual income, loan amount, years employed, purpose, home ownership
and state. The scorecard keeps the five with an information value of 0.02 or more.

## Design

- Champion: `scorecard::woebin` (tree binning), weight of evidence, logistic regression, points; logistic
  recalibration on 2014.
- Challenger: LightGBM, monotone in FICO (down), debt to income (up), income (down) and amount (up);
  isotonic recalibration on 2014.
- Reason codes: points lost against the best bin (scorecard) and the largest SHAP contributions to the PD
  (challenger).

## Performance (test, 2015-2016)

| | Scorecard | Scorecard, all 8 inputs | LightGBM |
|---|---|---|---|
| AUC | 0.634 | 0.641 | 0.657 |
| KS | 0.193 | | 0.223 |
| Brier | 0.164 | | 0.161 |

DeLong: LightGBM minus scorecard 0.023 (z = 46); minus the 8-input scorecard 0.016 (z = 36). Realised
profit at the cut-off chosen on 2014 (gain 1 per good, loss 4 per bad): 69,326 against 91,494 (+32%).

**Calibration fails out of time for both models:** the bad rate rose from 18.4% (2014) to 21.5%; mean PD
18.2% and 18.3%; Hosmer-Lemeshow and Spiegelhalter reject; the binomial and Jeffreys tests reject in every
band but the best one.

## Fairness

Not testable here (the source has no protected attributes). Checked on the card behaviour score instead:
impact ratios by sex and age group between 0.94 and 1.04.

## Limits

US platform loans from 2007-2018; five or eight inputs, far fewer than a bureau file; no term or rate; the
2017-2018 vintages are truncated. The PDs need recalibration before any use on another population.

## Monitoring plan

Monthly: PSI of the score and CSI of each input (amber 0.10, red 0.25), observed bad rate against mean PD
(amber beyond 10% relative, red beyond 20%). Red calibration for two consecutive months triggers
recalibration; red stability triggers a review of the population and the inputs. In the test years the
population was stable (PSI below 0.10 in 55 of 60 months) while calibration turned red from April 2016.
