"""근거 도구 (a): Bridgewater 13F 자산군·업종 배분 변화 서술 통계 (읽기 전용).

도구 이름: dalio_13f_allocation
- 입력: as_of(YYYY-MM-DD, 선택) — 이 날짜까지 '공시된' 13F 중 최신 분기를 씀(PIT). quarter(YYYY-Qn, 선택)로 직접 지정 가능.
- 출력: JSON(dict). 출처·기준일·공시일·표본 수·단서 포함. 점수·추천 없음.

사용: python src/dalio_allocation.py --as-of 2026-12-01
"""
from __future__ import annotations

import argparse
import json
from functools import lru_cache

import pandas as pd

from dalio_common import DATA, SRC_13F

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "dalio_13f_allocation",
        "description": "레이 달리오가 세운 Bridgewater의 미국 13F 공시에서 자산군(개별주식·주식ETF·금ETF·채권ETF)과 업종 배분, "
                       "직전 분기·1년 전 대비 변화, 회전율, 분산 정도를 서술 통계로 돌려준다. 예측·추천이 아니라 과거 공시 사실이다.",
        "parameters": {
            "type": "object",
            "properties": {
                "as_of": {"type": "string", "description": "기준일 YYYY-MM-DD. 이 날짜까지 공시된 최신 13F를 사용. 생략 시 데이터의 최신 분기."},
                "quarter": {"type": "string", "description": "분기 직접 지정(예: 2026-Q2). as_of보다 우선."},
            },
        },
    },
}

CAVEATS = [
    "13F는 미국 상장 주식·ETF의 분기말 롱 포지션만 담는다. Bridgewater의 핵심인 채권·통화·원자재 선물, 공매도, 해외 직접 보유는 빠져 있어 '올웨더'·'퓨어알파' 전체 배분이 아니다.",
    "달리오는 2022년 Bridgewater 경영에서 물러났다. 13F는 회사 전체의 보유이며 달리오 개인의 판단과 같지 않을 수 있다.",
    "2020년 이후 개별 종목이 수백~1,000개로 넓게 분산돼 있고 대부분 0.1% 미만이다. 개별 종목 하나의 편입을 '확신'으로 해석하면 안 된다.",
    "13F는 분기 종료 후 최대 45일 뒤 공시된다. 기준일(분기말)과 공시일을 구분할 것.",
    "업종은 SEC SIC 기반 CUSIP 매핑(우드 패키지 공유표)이며 연결되지 않은 종목은 '업종미확인'이다.",
]


@lru_cache(maxsize=1)
def _load():
    q = pd.read_csv(DATA / "dalio_13f_quarterly.csv", encoding="utf-8-sig")
    a = pd.read_csv(DATA / "dalio_13f_allocation.csv", encoding="utf-8-sig")
    t = pd.read_csv(DATA / "dalio_13f_top20.csv", encoding="utf-8-sig")
    return q, a, t


def _pick_quarter(q: pd.DataFrame, as_of: str | None, quarter: str | None) -> str:
    if quarter:
        if quarter not in set(q.quarter):
            raise ValueError(f"데이터에 없는 분기: {quarter} (범위 {q.quarter.iloc[0]}~{q.quarter.iloc[-1]})")
        return quarter
    if as_of:
        ok = q[pd.to_datetime(q.filed) <= pd.to_datetime(as_of)]
        if ok.empty:
            raise ValueError(f"{as_of}까지 공시된 13F가 없음")
        return ok.quarter.iloc[-1]
    return q.quarter.iloc[-1]


def _shift(qs: list[str], cur: str, k: int) -> str | None:
    i = qs.index(cur) - k
    return qs[i] if i >= 0 else None


def _r(x, n=4):
    return None if x is None or pd.isna(x) else round(float(x), n)


def dalio_13f_allocation(as_of: str | None = None, quarter: str | None = None) -> dict:
    q, a, t = _load()
    qs = q.quarter.tolist()
    cur = _pick_quarter(q, as_of, quarter)
    prev, yago = _shift(qs, cur, 1), _shift(qs, cur, 4)
    row = q.set_index("quarter").loc[cur]

    def table(level: str, within_stocks: bool = False, top: int | None = None):
        sub = a[a.level == level].pivot_table(index="bucket", columns="quarter", values="weight", aggfunc="sum").fillna(0)
        nn = a[(a.level == level) & (a.quarter == cur)].set_index("bucket")["n_positions"]
        if within_stocks:  # 개별주식 합을 1로 다시 나눔 → ETF 비중 변화의 영향 제거
            sub = sub / sub.sum()
        out = []
        for b in sub[cur].sort_values(ascending=False).index:
            w = sub.at[b, cur]
            if w <= 0:
                continue
            out.append({"bucket": b, "weight": _r(w), "n_positions": int(nn.get(b, 0)),
                        "chg_vs_prev_q": _r(w - sub.at[b, prev]) if prev else None,
                        "chg_vs_4q_ago": _r(w - sub.at[b, yago]) if yago else None})
        return out[:top] if top else out

    hist = q.set_index("quarter")
    kr = a[(a.level == "etf_detail") & (a.bucket == "한국")].set_index("quarter")["weight"]
    kr_hist = kr.reindex(qs[: qs.index(cur) + 1]).fillna(0)
    top5 = t[t.quarter == cur].head(5)

    ac = {d["bucket"]: d for d in table("asset_class")}
    etf_w, stock_n = float(row.etf_w), int(row.n_stocks)
    facts = [
        f"Bridgewater {cur} 13F(분기말 {row.as_of}, 공시 {row.filed})에는 {int(row.n_positions)}개 포지션이 있고, 그중 개별 종목이 {stock_n}개다.",
        f"주식 평가액 중 ETF 비중은 {etf_w:.0%}이고, 개별 종목의 {row.stock_share_lt_0p1pct:.0%}가 포트폴리오의 0.1% 미만이다.",
        f"상위 {int(row.pos_for_50pct)}개 포지션이 평가액의 절반을 차지한다.",
        f"이 분기 신규 편입 {int(row.new_n)}개, 전량 매도 {int(row.exit_n)}개, 회전율 {row.turnover:.0%}였다.",
    ]
    if yago:
        facts.append(f"1년 전({yago}) ETF 비중은 {hist.at[yago, 'etf_w']:.0%}였다.")
    if kr_hist.iloc[-1] > 0:
        facts.append(f"한국 ETF(EWY) 비중은 {kr_hist.iloc[-1]:.2%}이며, 지금까지 {int((kr_hist > 0).sum())}개 분기에 보유가 공시됐다.")

    return {
        "tool": "dalio_13f_allocation",
        "source": SRC_13F,
        "pit_rule": "as_of 이전에 공시된(공시일 ≤ as_of) 최신 분기만 사용",
        "as_of_request": as_of,
        "quarter": cur, "period_end": row.as_of, "filed": row.filed, "accession": row.accession,
        "compare": {"prev_quarter": prev, "year_ago_quarter": yago},
        "sample": {"n_positions": int(row.n_positions), "n_individual_stocks": stock_n, "n_etf": int(row.n_etf),
                   "total_equity_usd": int(row.total_usd), "n_quarters_available": len(qs)},
        "asset_class": list(ac.values()),
        "sector_within_individual_stocks": table("sector", within_stocks=True),
        "etf_detail": table("etf_detail"),
        "concentration_turnover": {
            "top10_weight": _r(row.top10_w), "hhi": _r(row.hhi), "positions_for_50pct": int(row.pos_for_50pct),
            "positions_for_80pct": int(row.pos_for_80pct), "stock_position_weight_median": _r(row.stock_w_median, 6),
            "stock_share_below_0p1pct": _r(row.stock_share_lt_0p1pct), "turnover": _r(row.turnover),
            "new_positions": int(row.new_n), "exited_positions": int(row.exit_n),
            "new_position_weight_median": _r(row.new_w_median, 6), "avg_holding_quarters": _r(row.avg_holding_q, 2),
        },
        "top5_positions": [{"ticker": r.ticker if isinstance(r.ticker, str) else None, "name": r.name,
                            "asset_class": r.asset_class, "weight": _r(r.weight)} for r in top5.itertuples()],
        "history": {
            "etf_weight_mean_2013_2019": _r(hist.loc[[x for x in qs if x < "2020" and x <= cur], "etf_w"].mean()),
            "etf_weight_mean_2020_to_now": _r(hist.loc[[x for x in qs if "2020" <= x <= cur], "etf_w"].mean()) if cur >= "2020" else None,
            "korea_etf_quarters_held": int((kr_hist > 0).sum()),
        },
        "facts_ko": facts,
        "caveats": CAVEATS,
        "usage_rule": "과거 공시 사실로만 인용. 매수·매도·목표가 표현 금지.",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of")
    ap.add_argument("--quarter")
    a = ap.parse_args()
    print(json.dumps(dalio_13f_allocation(a.as_of, a.quarter), ensure_ascii=False, indent=1))
