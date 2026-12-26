r"""PC 수집 원본(DART 연간 재무, KRX 월말 시가총액·PER·PBR) → 서비스 적재용 csv.gz (PC에서 실행, AI 연산 없음).

  cd $HOME\Documents\alpha-local-check\backend
  $HOME\Documents\alpha_quant\.venv\Scripts\python pc\make_fundamentals.py $HOME\Documents\alpha_quant

결과: data_init\financials.csv.gz, data_init\metrics.csv.gz → batch\load_fundamentals.py 로 적재한다.
단위·통화가 의심되는 값은 추측해서 고치지 않고 뺀다(화면에는 '자료 없음'으로 나온다).
"""
import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "data_init"
FROM_YEAR = 2018        # 일봉이 2021-11부터라 그 시점의 최근 3개 사업연도까지
FROM_DATE = "2021-09-01"


def clean_financials(f: pd.DataFrame) -> pd.DataFrame:
    f = f[~f.code.str.startswith("9")].copy()       # 해외 기업(900·950)은 외화 재무제표가 섞여 있다
    for c in ("revenue", "assets", "capex", "ppe"):
        f.loc[f[c] <= 0, c] = None
    f = f[f.assets >= 1e9]                          # 총자산 10억 원 미만 = 천원·백만원·외화 단위로 본다
    r = f.assets / f.groupby("code").assets.transform("median")
    f = f[(r > 0.02) & (r < 50)].copy()             # 같은 회사 중앙값과 50배 넘게 차이 = 단위·통화 오류
    r = f.revenue / f.groupby("code").revenue.transform("median")
    f.loc[(r < 0.01) | (r > 100), "revenue"] = None
    f["rcept_date"] = pd.to_datetime(f.rcept_dt, format="%Y%m%d")
    return f


def main(src):
    src = Path(src)
    codes = set(pd.read_csv(OUT / "stocks.csv", dtype=str, encoding="utf-8-sig").code)
    f = pd.read_parquet(src / "dart_out" / "fin.parquet")
    f = f[f.code.isin(codes) & (f.year >= FROM_YEAR)]
    n = len(f)
    f = clean_financials(f)
    cols = ["code", "year", "rcept_date", "fs_div", "revenue", "assets", "capex", "ppe"]
    for c in cols[4:]:
        f[c] = f[c].round().astype("Int64")
    f[cols].sort_values(["code", "year"]).to_csv(OUT / "financials.csv.gz", index=False, date_format="%Y-%m-%d")
    print(f"재무 {len(f):,}행 ({f.code.nunique():,}종목, 단위·통화 의심 등으로 제외 {n - len(f):,}행)")

    m = pd.read_parquet(src / "krx_out" / "marcap.parquet")
    p = pd.read_parquet(src / "krx_out" / "pbr.parquet")
    m = m.merge(p, on=["code", "date"], how="left").rename(columns={"PER": "per", "PBR": "pbr", "BPS": "bps"})
    m = m[m.code.isin(codes) & (m.date >= FROM_DATE)]
    for c in ("per", "pbr", "bps"):
        m.loc[m[c] <= 0, c] = None                  # KRX의 0 = 값 없음(적자·미산출)
    m[["code", "date", "marcap", "shares", "per", "pbr", "bps"]].sort_values(["code", "date"]).to_csv(
        OUT / "metrics.csv.gz", index=False, date_format="%Y-%m-%d")
    print(f"월말 지표 {len(m):,}행 ({m.code.nunique():,}종목, {m.date.min():%Y-%m-%d}~{m.date.max():%Y-%m-%d})")


if __name__ == "__main__":
    main(sys.argv[1])
