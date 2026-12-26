"""Bridgewater 13F → 분기별 자산군·업종 배분표와 데이터 요약.

사용: python scripts/data/build_dalio_13f_tables.py
출력:
  data/13f/dalio_13f_quarterly.csv   분기 1행: 종목 수, 자산군 비중, 집중도, 회전, 분산 지표, 공시일
  data/13f/dalio_13f_allocation.csv  (분기, 수준[asset_class|sector|etf_detail], 구분, 비중, 종목 수)
  data/13f/dalio_13f_summary.json    전체 기간 요약(README 수치 출처)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "src"))
from dalio_common import ASSET_CLASS_ORDER, DATA, SRC_13F, load_13f


def build() -> dict:
    d = load_13f()
    h, c, filings, qs = d["hold"], d["chg"], d["filings"], d["qstats"]
    DATA.mkdir(parents=True, exist_ok=True)

    # 1) 배분 long 표
    rows = []
    for lvl, col, mask in [("asset_class", "asset_class", slice(None)),
                           ("sector", "sector", h["asset_class"].str.startswith("개별주식")),
                           ("etf_detail", "asset_detail", ~h["asset_class"].str.startswith("개별주식"))]:
        g = h.loc[mask].groupby(["분기", col]).agg(weight=("비중", "sum"), n=("CUSIP", "nunique")).reset_index()
        g.columns = ["quarter", "bucket", "weight", "n_positions"]
        g.insert(1, "level", lvl)
        rows.append(g)
    alloc = pd.concat(rows).sort_values(["quarter", "level", "weight"], ascending=[True, True, False])
    alloc["weight"] = alloc["weight"].round(6)
    alloc.to_csv(DATA / "dalio_13f_allocation.csv", index=False, encoding="utf-8-sig")

    top = h.sort_values(["분기", "비중"], ascending=[True, False]).groupby("분기").head(20)
    top = top[["분기", "티커", "종목명(공시)", "asset_class", "asset_detail", "sector", "비중"]]
    top.columns = ["quarter", "ticker", "name", "asset_class", "asset_detail", "sector", "weight"]
    top.to_csv(DATA / "dalio_13f_top20.csv", index=False, encoding="utf-8-sig", float_format="%.6f")

    # 2) 분기 지표
    ac = alloc[alloc.level == "asset_class"].pivot(index="quarter", columns="bucket", values="weight").fillna(0)
    ac = ac.reindex(columns=[x for x in ASSET_CLASS_ORDER if x in ac.columns])
    stock = h[h["asset_class"].str.startswith("개별주식")]

    def disp(g: pd.DataFrame) -> pd.Series:
        w = np.sort(g["비중"].to_numpy())[::-1]
        cum = np.cumsum(w)
        return pd.Series({
            "n_positions": len(g),
            "n_stocks": int(g["asset_class"].str.startswith("개별주식").sum()),
            "n_etf": int((~g["asset_class"].str.startswith("개별주식")).sum()),
            "pos_for_50pct": int(np.searchsorted(cum, 0.5) + 1),
            "pos_for_80pct": int(np.searchsorted(cum, 0.8) + 1),
        })

    q = h.groupby("분기").apply(disp, include_groups=False)
    sq = stock.groupby("분기")["비중"].agg(stock_w_median="median", stock_w_max="max",
                                         stock_share_lt_0p1pct=lambda s: (s < 0.001).mean())
    # 개별주식 안에서의 비중 기준 HHI(개별 종목 판단의 집중도)
    sq["stock_hhi_within"] = stock.groupby("분기")["비중"].apply(lambda s: ((s / s.sum()) ** 2).sum())
    # NEW 편입 포지션의 평균 비중(신규 매수의 크기)
    newc = c[c["변화"] == "NEW"].groupby("분기")["이번 비중"].agg(new_n="count", new_w_sum="sum", new_w_median="median")
    exitc = c[c["변화"] == "EXIT"].groupby("분기").agg(exit_n=("CUSIP", "count"), exit_w_sum=("직전 비중", "sum"))
    meta = qs.set_index("분기")[["기준일", "주식 평가액 합(USD)", "상위10 비중", "HHI(집중도)", "회전율", "평균 보유 분기"]]
    meta.columns = ["as_of", "total_usd", "top10_w", "hhi", "turnover", "avg_holding_q"]
    fil = filings.set_index("분기")[["공시일", "SEC 접수번호"]].rename(columns={"공시일": "filed", "SEC 접수번호": "accession"})
    out = meta.join(fil).join(q).join(ac.add_prefix("w_")).join(sq).join(newc).join(exitc)
    out["etf_w"] = 1 - out[[c_ for c_ in out.columns if c_.startswith("w_개별주식")]].sum(axis=1)
    out = out.reset_index().rename(columns={"분기": "quarter"})
    out.to_csv(DATA / "dalio_13f_quarterly.csv", index=False, encoding="utf-8-sig", float_format="%.6f")

    # 3) 보유 기간(EXIT 시점의 보유 분기 수) 분포: 단타성 확인
    ex = c[c["변화"] == "EXIT"]["보유 분기 수"].dropna()
    # 개별주식 중 13F에 1분기만 등장한 비율
    life = stock.groupby("CUSIP")["분기"].nunique()

    sector_cov = 1 - (stock.loc[stock.sector == "업종미확인", "비중"].sum() / stock["비중"].sum())
    last = out.iloc[-1]
    summ = {
        "source": SRC_13F,
        "period": f"{out.quarter.iloc[0]}~{out.quarter.iloc[-1]}",
        "n_quarters": int(len(out)),
        "n_rows_holdings": int(len(h)),
        "n_unique_cusip": int(h["CUSIP"].nunique()),
        "n_unique_stock_cusip": int(stock["CUSIP"].nunique()),
        "positions_per_quarter": {"min": int(out.n_positions.min()), "median": float(out.n_positions.median()),
                                  "max": int(out.n_positions.max()), "last": int(last.n_positions)},
        "etf_weight": {"mean": round(float(out.etf_w.mean()), 4), "min": round(float(out.etf_w.min()), 4),
                       "max": round(float(out.etf_w.max()), 4), "last": round(float(last.etf_w), 4),
                       "mean_2013_2019": round(float(out[out.quarter < "2020"].etf_w.mean()), 4),
                       "mean_2020_2026": round(float(out[out.quarter >= "2020"].etf_w.mean()), 4)},
        "turnover": {"mean": round(float(out.turnover.mean()), 4), "median": round(float(out.turnover.median()), 4),
                     "mean_2013_2019": round(float(out[out.quarter < "2020"].turnover.mean()), 4),
                     "mean_2020_2026": round(float(out[out.quarter >= "2020"].turnover.mean()), 4)},
        "new_positions_per_quarter_median": float(out.new_n.median()),
        "new_position_weight_median": float(c.loc[c["변화"] == "NEW", "이번 비중"].median()),
        "stock_position_weight_median_last": float(last.stock_w_median),
        "stock_share_lt_0p1pct": {"mean": round(float(out.stock_share_lt_0p1pct.mean()), 4),
                                  "last": round(float(last.stock_share_lt_0p1pct), 4)},
        "pos_for_50pct_last": int(last.pos_for_50pct),
        "holding_q_at_exit": {"median": float(ex.median()), "share_le_2q": round(float((ex <= 2).mean()), 4), "n": int(len(ex))},
        "stock_cusip_seen_1q_share": round(float((life == 1).mean()), 4),
        "sector_map_coverage_by_weight": round(float(sector_cov), 4),
        "last_quarter": str(last.quarter), "last_filed": str(last.filed),
    }
    (DATA / "dalio_13f_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    return summ


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1))
