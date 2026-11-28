"""Download the public data for the retail credit case (no account needed).

    python -I tools/fetch_data.py ~/data/credit-retail/raw [--scr]

* UCI Default of Credit Card Clients (Yeh and Lien 2009) and South German Credit (UCI 522), CC BY 4.0;
* Lending Club 2007-2018 loans prepared for granting models (Zenodo 10.5281/zenodo.11295916), CC BY 4.0
  as declared by the uploader;
* SBA 7(a) FOIA loan files FY2000-2009 and FY2010-2019 and the data dictionary (U.S. Government Works);
* Banco Central do Brasil: SGS series, Focus expectations and, with --scr, SCR.data 2012-2026 (ODbL);
* IBGE SIDRA table 6381 (PNAD Contínua unemployment);
* FRED charge-off and delinquency rates (fredgraph.csv) and the New York Fed Household Debt and Credit
  Report workbook.
"""
import sys
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "retail-credit-risk data fetch"}
SBA = "https://data.sba.gov/sites/default/files/uploaded_resources/"
FILES = {
    "uci_default_credit_card.zip": "https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip",
    "uci_south_german_credit.zip": "https://archive.ics.uci.edu/static/public/522/south+german+credit.zip",
    "LC_loans_granting_model_dataset.csv": "https://zenodo.org/api/records/11295916/files/LC_loans_granting_model_dataset.csv/content",
    "sba_7a_504_data_dictionary.xlsx": SBA + "7a_504_foia_data_dictionary.xlsx",
    "FOIA_7a_FY2000_FY2009.csv": SBA + "FOIA_7a_FY2000_FY2009_asof_260930.csv",
    "FOIA_7a_FY2010_FY2019.csv": SBA + "FOIA_7a_FY2010_FY2019_asof_260930.csv",
    "fred_consumer.csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CORCCACBS,DRCCLACBS,CORCACBS,DRCLACBS",
    "sidra_6381.json": "https://apisidra.ibge.gov.br/values/t/6381/n1/all/v/4099/p/all",
    "nyfed_hhdc_2026q3.xlsx": "https://www.newyorkfed.org/medialibrary/interactives/householdcredit/data/xls/hhd_c_report_2026q3.xlsx",
    "focus_anuais.json": "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
                         "?$top=20000&$format=json&$filter=Data%20ge%20'2026-10-01'",
}
SGS = {21127: "cartao_rotativo_90", 21128: "cartao_parcelado_90", 21114: "pessoal_nao_consignado_90",
       21119: "consignado_90", 21121: "veiculos_90", 21084: "pf_total_90", 432: "selic_meta",
       4390: "selic_mensal", 433: "ipca_mensal", 13522: "ipca_12m", 24369: "desocupacao"}


def save(url: str, path: Path) -> None:
    """Stream to disk, resuming with an HTTP Range request when the server cuts the transfer."""
    if path.exists() and path.stat().st_size > 0:
        print("have", path.name)
        return
    part = path.with_suffix(path.suffix + ".part")
    total = None
    for attempt in range(30):
        have = part.stat().st_size if part.exists() else 0
        hdr = dict(UA, **({"Range": f"bytes={have}-"} if have else {}))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=300) as r:
                if have and r.status != 206:
                    part.unlink()
                    have = 0
                if total is None:
                    cl = r.headers.get("Content-Length")
                    total = (int(cl) + have) if cl else None
                with open(part, "ab") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
            if total is None or part.stat().st_size >= total:
                part.rename(path)
                print("got", path.name, path.stat().st_size)
                return
        except Exception as e:  # network cut: resume
            print("retry", path.name, attempt, type(e).__name__, e)
            time.sleep(min(60, 5 * (attempt + 1)))
    raise RuntimeError(f"failed: {url}")


def sgs(code: int, path: Path) -> None:
    """Monthly SGS series in ten-year windows (the API limits the span of one query)."""
    if path.exists() and path.stat().st_size > 0:
        print("have", path.name)
        return
    rows = []
    for a, b in [("01/01/2000", "31/12/2009"), ("01/01/2010", "31/12/2019"), ("01/01/2020", "31/12/2026")]:
        url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json"
               f"&dataInicial={a}&dataFinal={b}")
        for attempt in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                    txt = r.read().decode("utf-8")
                break
            except Exception as e:
                if getattr(e, "code", None) == 404:  # no data in this window
                    txt = "[]"
                    break
                print("retry sgs", code, attempt, e)
                time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f"sgs {code} failed")
        txt = txt.strip()
        if txt.startswith("["):
            rows.append(txt[1:-1].strip())
    path.write_text("[" + ",".join(r for r in rows if r) + "]", encoding="utf-8")
    print("got", path.name)


def main() -> None:
    out = Path(sys.argv[1]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        save(url, out / name)
    (out / "sgs").mkdir(exist_ok=True)
    for code, name in SGS.items():
        sgs(code, out / "sgs" / f"{code}_{name}.json")
    if "--scr" in sys.argv:
        (out / "scrdata").mkdir(exist_ok=True)
        for year in range(2012, 2027):
            save(f"https://www.bcb.gov.br/pda/desig/scrdata_{year}.zip", out / "scrdata" / f"scrdata_{year}.zip")


if __name__ == "__main__":
    main()
