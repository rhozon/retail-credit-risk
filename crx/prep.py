"""Raw files to tidy parquet tables (DuckDB), with simple data contracts.

Personal fields (borrower names and addresses in the SBA files, free text in Lending Club) are never
read into the working tables.
"""
import json
import zipfile
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

EMP = {"< 1 year": 0, "1 year": 1, "2 years": 2, "3 years": 3, "4 years": 4, "5 years": 5, "6 years": 6,
       "7 years": 7, "8 years": 8, "9 years": 9, "10+ years": 10}

CONTRACTS = {
    "lc": {"loan_amnt": (500, 40000), "fico_n": (600, 850), "dti_n": (-1, 1000), "revenue": (0, 1e8),
           "default": (0, 1)},
    "taiwan": {"limit_bal": (1, 1e7), "age": (18, 100), "pay_0": (-2, 9), "default": (0, 1)},
    "sba": {"gross": (1, 1e6), "term": (1, 600), "rate": (0, 30)},
}


def contract_report(df: pd.DataFrame, name: str) -> dict:
    """Share missing and share outside the agreed range, per column."""
    out = {"rows": int(len(df)), "columns": {}}
    for col, (lo, hi) in CONTRACTS[name].items():
        x = pd.to_numeric(df[col], errors="coerce")
        out["columns"][col] = {"missing": float(x.isna().mean()),
                               "out_of_range": float(((x < lo) | (x > hi)).mean()),
                               "min": float(x.min()), "max": float(x.max())}
    return out


def prep_lc(raw: Path, work: Path) -> pd.DataFrame:
    d = pd.read_csv(raw / "LC_loans_granting_model_dataset.csv",
                    usecols=["id", "issue_d", "revenue", "dti_n", "loan_amnt", "fico_n", "emp_length", "purpose",
                             "home_ownership_n", "addr_state", "Default"])
    d["issue"] = pd.to_datetime(d["issue_d"], format="%b-%Y")
    d["year"] = d["issue"].dt.year
    d["emp_years"] = d["emp_length"].map(EMP)            # 'NI' (not informed) stays missing
    d = d.rename(columns={"Default": "default", "home_ownership_n": "home"})
    d = d.drop(columns=["issue_d", "emp_length"])
    d.to_parquet(work / "lc.parquet", index=False)
    return d


def prep_taiwan(raw: Path, work: Path) -> pd.DataFrame:
    with zipfile.ZipFile(raw / "uci_default_credit_card.zip") as z:
        name = [n for n in z.namelist() if n.endswith(".xls")][0]
        with z.open(name) as f:
            d = pd.read_excel(f, header=1)
    d.columns = [c.lower() for c in d.columns]
    d = d.rename(columns={"default payment next month": "default"})
    d.to_parquet(work / "taiwan.parquet", index=False)
    return d


def prep_sba(raw: Path, work: Path) -> pd.DataFrame:
    """7(a) loans approved FY2000-2019 up to US$ 1 million, disbursed (not cancelled or undisbursed)."""
    files = [str(raw / "FOIA_7a_FY2000_FY2009.csv").replace("\\", "/"),
             str(raw / "FOIA_7a_FY2010_FY2019.csv").replace("\\", "/")]
    con = duckdb.connect()
    q = f"""
    SELECT TRY_CAST(GrossApproval AS DOUBLE) AS gross, TRY_CAST(SBAGuaranteedApproval AS DOUBLE) AS guaranteed,
           TRY_CAST(ApprovalDate AS DATE) AS approval, TRY_CAST(ApprovalFY AS INT) AS fy,
           TRY_CAST(InitialInterestRate AS DOUBLE) AS rate, FixedorVariableInterestInd AS rate_type,
           TRY_CAST(TermInMonths AS DOUBLE) AS term, LEFT(CAST(NaicsCode AS VARCHAR), 2) AS naics2,
           ProjectState AS state, BusinessType AS btype, BusinessAge AS bage,
           REPLACE(LoanStatus, ' ', '') AS status, TRY_CAST(PaidInFullDate AS DATE) AS pif_date,
           TRY_CAST(ChargeOffDate AS DATE) AS co_date, TRY_CAST(GrossChargeOffAmount AS DOUBLE) AS co_amount,
           CASE WHEN TRIM(RevolverStatus) IN ('1', 'Y') THEN 1 ELSE 0 END AS revolver, CollateralInd AS collateral, TRY_CAST(AsOfDate AS DATE) AS asof
    FROM read_csv({files}, header=true, all_varchar=true)
    WHERE CAST(GrossApproval AS DOUBLE) <= 1000000
      AND REPLACE(LoanStatus, ' ', '') IN ('PIF', 'CHGOFF', 'EXEMPT')
    """
    d = con.execute(q).df()
    d.to_parquet(work / "sba.parquet", index=False)
    return d


def load_sgs(raw: Path) -> pd.DataFrame:
    """Monthly BCB series as columns, indexed by month."""
    cols = {}
    for f in sorted((raw / "sgs").glob("*.json")):
        code, name = f.stem.split("_", 1)
        s = pd.DataFrame(json.loads(f.read_text(encoding="utf-8")))
        s["data"] = pd.to_datetime(s["data"], format="%d/%m/%Y")
        s["valor"] = pd.to_numeric(s["valor"], errors="coerce")
        s = s.set_index("data")["valor"]
        cols[name] = s.resample("MS").last() if name == "selic_meta" else s.groupby(s.index.to_period("M")).last().to_timestamp()
    return pd.DataFrame(cols).sort_index()


def load_fred(fred_dir: Path) -> pd.DataFrame:
    a = pd.read_csv(fred_dir / "quarterly.csv", parse_dates=["observation_date"])
    b = pd.read_csv(fred_dir / "quarterly,_end_of_period.csv", parse_dates=["observation_date"])
    return a.merge(b, on="observation_date", how="outer").set_index("observation_date").sort_index()


def load_nyfed_flow90(raw: Path) -> pd.DataFrame:
    """Page 14: annualised share of balance moving into 90+ days delinquent, by loan type (percent)."""
    x = pd.read_excel(raw / "nyfed_hhdc_2026q3.xlsx", sheet_name="Page 14 Data", header=None)
    hdr = x.index[x.iloc[:, 1:].astype(str).apply(lambda r: r.str.contains("CC|Credit Card|Auto", case=False)).any(axis=1)][0]
    df = x.iloc[hdr + 1:].copy()
    df.columns = ["quarter"] + [str(c).strip() for c in x.iloc[hdr, 1:]]
    df = df[df["quarter"].astype(str).str.match(r"^\d{2}:Q\d$")]
    yy = df["quarter"].str[:2].astype(int)
    year = np.where(yy > 50, 1900 + yy, 2000 + yy)
    q = df["quarter"].str[-1].astype(int)
    df.index = pd.PeriodIndex.from_fields(year=year, quarter=q, freq="Q").to_timestamp()
    return df.drop(columns="quarter").apply(pd.to_numeric, errors="coerce")
