# Retail credit risk: scorecards, expected credit loss and capital

The credit risk work of a bank, a fintech, a credit union or a retailer that sells on credit, end to
end and on public data, in R and Python:

1. **Application score.** A scorecard in R (optimal binning, weight of evidence, logistic regression,
   points) against a monotonic LightGBM challenger in Python, out of time, with the DeLong test, the
   calibration tests a validator asks for, and the money each model makes at the cut-off.
2. **Reject inference with a known truth.** Every Lending Club loan was approved, so a declined group
   can be simulated and its outcome checked: ignoring rejects, augmentation, parcelling, fuzzy
   augmentation and a Heckman bivariate probit.
3. **Behaviour score and arrears.** A behaviour score and a Markov chain between arrears buckets on a
   card book, the credit conversion factor of the undrawn limit, and a fairness check by sex and age
   (never inputs of the model).
4. **Lifetime PD and LGD.** A discrete-time hazard model with a macro covariate, Cox and competing
   risks on SBA 7(a) loans; LGD bounds, a beta regression and a two-part model; card LGD in aggregate
   from US charge-offs and flows into 90+ days.
5. **Expected credit loss in three stages** (IFRS 9; in Brazil, CMN Resolution 4,966): significant
   increase in credit risk, lifetime ECL, the minimum provision for defaulted assets of BCB Resolution
   352, and three scenarios from a satellite model on Banco Central do Brasil data and the Focus survey.
6. **Basel IRB capital** for retail, point in time against through the cycle, and a stress table.
7. **Monitoring and serving.** A monthly report (PSI, CSI, calibration, traffic lights), a scoring API
   with reason codes in a Docker image tested in CI, and a model card.
8. **The Brazilian system as the reference.** SCR.data, every credit operation reported to the Banco
   Central, aggregated in DuckDB from 171 monthly files: household delinquency and problem assets by product,
   type of institution, income band and state, with the series breaks of the methodology.

The page with the results and an app that runs in the browser:
[rhozon.github.io/portfolio/retail-credit-risk.html](https://rhozon.github.io/portfolio/retail-credit-risk.html).

## Data

All public and downloaded by `tools/fetch_data.py`, with no account. Files stay outside the repository;
`tests/fixtures` holds a 5,000-loan Lending Club sample for the R tests.

| Source | What it is used for | Licence |
|---|---|---|
| [Default of Credit Card Clients](https://doi.org/10.24432/C55S3H) (Yeh, UCI) | Card book: behaviour score, Markov chain, CCF, fairness, ECL | CC BY 4.0 |
| [Lending Club loans for granting models](https://doi.org/10.5281/zenodo.11295916) (Ariza-Garzón et al., Zenodo) | 1,347,681 loans 2007-2018: scorecard, challenger, reject inference, monitoring, instalment book | CC BY 4.0, as declared by the uploaders; derived from a public copy of the Lending Club data |
| [SBA 7(a) FOIA](https://data.sba.gov/dataset/7a-504-foia) (US Small Business Administration) | Term loans up to US$ 1 million, FY2000-2019: survival, charge-off amounts | US Government work |
| Banco Central do Brasil: SGS and Focus | 90+ delinquency by product, Selic, IPCA, unemployment; market expectations for 2027 | ODbL |
| [Banco Central do Brasil: SCR.data](https://dadosabertos.bcb.gov.br/dataset/scr_data), version 2 | Monthly credit by institution segment, product, income band and state, 2012-2026 | ODbL |
| [FRED](https://fred.stlouisfed.org/) (Federal Reserve Bank of St. Louis) | Charge-off and delinquency rates on US cards and consumer loans | Public domain, cite FRED |
| New York Fed Household Debt and Credit Report, 2026 Q3 | Flow into 90+ days delinquency by product | New York Fed Consumer Credit Panel / Equifax |
| IBGE SIDRA, table 6381 (PNAD Contínua) | Check of the SGS unemployment series | Fonte: IBGE |
| [South German Credit](https://doi.org/10.24432/C5X89F) (UCI 522) | 1,000 loans: end-to-end R test of the scorecard with a 5:1 cost matrix (`tests/fixtures`) | CC BY 4.0 |

Personal fields in the SBA files (names, addresses) and the free text in the Lending Club file are never
read. Sex, age and marital status never enter a model; they are used only in the fairness check.

## Layout

| Path | What it does |
|---|---|
| `crx/prep.py` | Raw files to parquet with DuckDB; data contracts and a quality report |
| `R/scorecard.R` | Champion scorecard (`scorecard` package): binning, IV, logistic regression, PDO 20 and 600 points at 50:1 |
| `crx/application.py` | WoE parity Python against R, LightGBM with monotone constraints, isotonic and Platt recalibration, DeLong, bootstrap, profit at the cut-off, reason codes (points lost against SHAP) |
| `crx/reject.py`, `R/heckman.R` | Reject inference with a known truth |
| `crx/behaviour.py` | Behaviour score, Markov chain, CCF, fairness |
| `crx/survival.py`, `R/survival.R`, `R/lgd.R` | Hazard model, Cox, cumulative incidence with payoff as a competing risk, LGD models, card LGD in aggregate |
| `crx/macro.py` | Satellite model and scenarios |
| `sql/vintage_*.sql`, `sql/transitions_taiwan.sql`, `crx/vintage.py` | Vintage curves (SBA by months on book, Lending Club by quarter and FICO band) and arrears transitions in DuckDB SQL; the SQL Markov chain is tested against the Python one |
| `crx/checks.py` | The card Markov chain against the New York Fed flow into 90+; SGS unemployment against IBGE SIDRA |
| `sql/scr_month.sql`, `crx/scr.py` | SCR.data: one month at a time in DuckDB, household credit by product group, segment, income band and state |
| `crx/ecl.py`, `crx/portfolio.py` | Stages, lifetime ECL, BCB 352 floors, scenarios, SICR sensitivity, stress |
| `crx/irb.py`, `R/irb.R` | Basel IRB retail formula (CRE31.14-31.16) |
| `crx/monitor.py` | Monthly monitoring report |
| `crx/api.py`, `Dockerfile` | FastAPI `/score`: PD, points, band and three reasons; a slim image with the scorecard table only |
| `app/core.js` | The app's calculations in JavaScript, checked against Python in CI |
| `docs/model_card.md` | Model card and validation summary |

## Run

```bash
pip install -e ".[dev,ml]"
python -I tools/fetch_data.py ~/data/credit-retail/raw --scr
python -m crx.cli all --data ~/data/credit-retail      # R 4.4 with scorecard, sampleSelection, survival, cmprsk, betareg, arrow
pytest -v                                              # Python, and the JavaScript against Python (Node 18+)
Rscript -e 'testthat::test_dir("R/tests")'
uvicorn crx.api:app --port 8000
docker build -t retail-credit-risk-api . && docker run --rm -p 8000:8000 retail-credit-risk-api
```

CI runs 33 Python tests (with the JavaScript parity checks), 5 R tests (one runs the scorecard end to end on
South German Credit), and builds the Docker image and
calls the API inside it, on every push.

## Limits

No public, account-free data set has Brazilian household loans with defaults and recoveries by contract,
so the Brazilian data enter through the macro scenarios and the page illustrates the method of CMN
Resolution 4,966 and Basel; it is not a provision or a capital figure for any institution and makes no
claim of regulatory compliance. The card book is from Taiwan in 2005; the instalment book has no term and
no interest rate in the source (36 months and 13% a year are assumptions); SBA borrowers are small
businesses, which Basel treats as other retail when small; the SBA file gives the balance charged off,
not the balance at default nor recoveries afterwards, so LGD is reported as bounds.

## Licence

MIT for the code. Data under the licences above.
