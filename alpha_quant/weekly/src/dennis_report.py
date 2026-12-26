"""데니스 백테스트 성격 분석 + 포트폴리오 시뮬레이션 → reports/dennis_backtest.json, CSV.

성격 지표(실제 터틀과 비교): 승률, 손익비(평균이익/평균손실), 이익 기여 집중도(상위 10% 거래),
연도별 성과와 지수 추세 강도의 관계, 필터(직전 이익 시 건너뜀) 적용판 비교, 비용 2배 민감도.
포트폴리오: 거래당 위험 1%(2N 손실 시 자산의 1%), 종목당 최대 10%, 총 노출 100% 이하, 동시 신호는 돌파 강도 순.
"""
from __future__ import annotations
import os, json
import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..")


def char_stats(r: pd.Series, R: pd.Series | None = None) -> dict:
    w, l = r[r > 0], r[r <= 0]
    srt = r.sort_values(ascending=False)
    top = srt.head(max(1, len(r) // 10)).sum()
    return dict(n=int(len(r)), win_rate=float((r > 0).mean()), avg_win=float(w.mean()), avg_loss=float(l.mean()),
                payoff=float(w.mean() / -l.mean()), profit_factor=float(w.sum() / -l.sum()),
                avg_net=float(r.mean()), median_net=float(r.median()),
                top10pct_share_of_total=float(top / r.sum()) if r.sum() > 0 else None,
                top10pct_sum=float(top), total_sum=float(r.sum()),
                avg_R=float(R.mean()) if R is not None else None)


def portfolio(tr: pd.DataFrame, px: pd.DataFrame, risk=0.01, cap=0.10, order="tv_rank_pct"):
    close = px.pivot(index="date", columns="code", values="close").sort_index()
    dates = close.index
    pos = {dt: i for i, dt in enumerate(dates)}
    tr = tr.sort_values(["entry_date", order], ascending=[True, False])  # 같은 날 신호는 유동성 큰 순
    tr = tr.assign(w=np.minimum(risk / (2 * tr.N / tr.entry_px), cap))
    daily = np.zeros(len(dates))
    expo = np.zeros(len(dates))
    taken = []
    c = close.values
    col = {k: i for i, k in enumerate(close.columns)}
    for t in tr.itertuples():
        i0, i1 = pos[t.entry_date], pos[t.exit_date]
        if expo[i0:i1 + 1].max() + t.w > 1.0 + 1e-9:
            continue
        expo[i0:i1 + 1] += t.w
        j = col[t.code]
        path = c[i0:i1 + 1, j].astype(float).copy()
        # 진입일: 시가→종가, 이후: 종가→종가, 종료일: 전일 종가→종료가
        prev = np.r_[t.entry_px, path[:-1]]
        path[-1] = t.exit_px
        rets = path / prev - 1
        rets[0] -= 0.00015 + 0.001
        rets[-1] -= 0.00015 + 0.001 + 0.002
        daily[i0:i1 + 1] += t.w * np.nan_to_num(rets)
        taken.append(t.Index)
    eq = pd.Series(np.cumprod(1 + daily), index=dates)
    eq = eq[eq.index >= tr.entry_date.min()]
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    dd = eq / eq.cummax() - 1
    yearly = eq.resample("YE").last().pct_change()
    yearly.iloc[0] = eq.resample("YE").last().iloc[0] / eq.iloc[0] - 1
    return dict(cagr=float(eq.iloc[-1] ** (1 / yrs) - 1), mdd=float(dd.min()),
                avg_exposure=float(expo[pos[eq.index[0]]:].mean()), trades_taken=len(taken),
                vol=float(np.std(daily[pos[eq.index[0]]:]) * np.sqrt(252))), eq, yearly


def main():
    tr = pd.read_parquet(os.path.join(ROOT, "data/processed/dennis_trades.parquet"))
    px = pd.read_parquet(os.path.join(ROOT, "data/raw/prices.parquet"))
    idx = pd.read_parquet(os.path.join(ROOT, "data/raw/index.parquet"))
    # 분석 대상: 거래대금·가격 조건 통과 + 결과가 확정된 거래(현재 열려 있는 거래 제외)
    e = tr[tr.eligible & ~((tr.exit_reason == "data_end") & (tr.delisted == False))].copy()
    rep = {}
    rep["period"] = [str(e.signal_date.min().date()), str(e.signal_date.max().date())]
    rep["universe"] = dict(stocks_with_trades=int(e.code.nunique()), delisted_stock_trades=int(e.delisted.sum()))
    rep["all"] = char_stats(e.net_ret, e.R)
    rep["filter_skip_after_win"] = char_stats(e[~e.prev_win].net_ret, e[~e.prev_win].R)
    rep["cost_2x"] = char_stats(e.net_ret_2x)
    rep["gross_no_cost"] = char_stats(e.gross_ret)
    rep["exit_reason"] = e.exit_reason.value_counts(normalize=True).round(3).to_dict()
    rep["hold_days"] = e.hold_days.describe(percentiles=[.25, .5, .75, .9]).round(1).to_dict()
    rep["delisted_only"] = char_stats(e[e.delisted == True].net_ret) if e.delisted.any() else None
    # 연도별 + 지수 추세 강도 (효율비 = |연간 변화| / 일간 변화 절대값 합)
    rows = []
    for y, g in e.groupby("year"):
        s = char_stats(g.net_ret)
        rec = dict(year=int(y), n=s["n"], win_rate=s["win_rate"], payoff=s["payoff"], avg_net=s["avg_net"], sum_net=s["total_sum"])
        for sym in ("KOSPI", "KOSDAQ"):
            c = idx[(idx["index"] == sym) & (idx.date.dt.year == y)].sort_values("date").close
            rec[f"{sym.lower()}_ret"] = float(c.iloc[-1] / c.iloc[0] - 1)
            rec[f"{sym.lower()}_eff"] = float(abs(c.iloc[-1] - c.iloc[0]) / c.diff().abs().sum())
        rows.append(rec)
    yr = pd.DataFrame(rows)
    rep["corr_year_avgnet_vs_kosdaq_ret"] = float(yr.avg_net.corr(yr.kosdaq_ret))
    rep["corr_year_avgnet_vs_kospi_ret"] = float(yr.avg_net.corr(yr.kospi_ret))
    rep["corr_year_avgnet_vs_kosdaq_trend_eff"] = float(yr.avg_net.corr(yr.kosdaq_eff))
    # 시장 국면: 조건 충족일 코스닥 200일선 위/아래
    rep["by_kosdaq_above_ma200"] = {str(k): char_stats(g.net_ret) for k, g in e.groupby("kosdaq_above_ma200")}
    # 포트폴리오는 유동성 상위 10% 종목 신호만 (터틀은 유동성 큰 선물 시장만 거래했음)
    liq = e[e.tv_rank_pct >= 0.9]
    rep["liquid_top10pct"] = char_stats(liq.net_ret, liq.R)
    rep["liquid_top10pct_filter"] = char_stats(liq[~liq.prev_win].net_ret, liq[~liq.prev_win].R)
    pf, eq, pyear = portfolio(liq, px)
    pfF, eqF, _ = portfolio(liq[~liq.prev_win], px)
    rep["portfolio"] = pf
    rep["portfolio_filter"] = pfF
    yr["portfolio_ret"] = yr.year.map({k.year: v for k, v in pyear.items()})
    k = idx[idx["index"] == "KOSPI"].set_index("date").close
    k = k[k.index >= eq.index[0]]
    rep["kospi_cagr_same_period"] = float((k.iloc[-1] / k.iloc[0]) ** (365.25 / (k.index[-1] - k.index[0]).days) - 1)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    yr.to_csv(os.path.join(ROOT, "reports/dennis_yearly.csv"), index=False)
    pd.DataFrame({"rule": eq, "rule_filter": eqF.reindex(eq.index)}).to_csv(os.path.join(ROOT, "reports/dennis_equity.csv"))
    json.dump(rep, open(os.path.join(ROOT, "reports/dennis_backtest.json"), "w"), ensure_ascii=False, indent=2, default=float)
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=float)[:6000])
    print(yr.round(3).to_string())


if __name__ == "__main__":
    main()
