"""학과 서버 주간 배치: 최신 주가로 데니스 조건 충족 종목·애스니스 점수를 계산한다.

전제: 같은 주에 run_weekly.sh 가 과거 데이터 비교분석(build_dennis → dennis_report → asness)을 먼저 돌려
      data/processed/ 를 최신으로 만들어 둔다.
lightgbm 은 쓰지 않는다(학과 서버 미설치). 모델 파일은 lgbm_lite 로 읽는다.
데니스 필터는 딥러닝 앙상블(MLP+LSTM × 시드 3, deep_infer.py, 2026-11-27 교체). torch 를 못 읽으면 LightGBM 으로 대신한다.

출력 out/<기준일>/
- dennis_signals_user.csv  : 사용자 화면용. 규칙 조건 충족 여부 + 과거 사례 통계(기준일)만. 진입·손절·청산 수치와 예측 점수 없음
- dennis_signals_admin.csv : 관리자 화면용(내부). 규칙 계산값(돌파선·N·손절선·청산선) + 모델 점수·필터 통과 여부
- asness_scores_user.csv   : 사용자 화면용. 가치·모멘텀 백분위와 결합 점수(순위 정보이며 예측 아님)
- asness_scores_admin.csv  : 관리자 화면용. 위 + 모델 점수
- summary.json             : 기준일, 건수, 과거 사례 통계, 백테스트 요약
매수·매도 추천, 목표가, 수익 보장 표현은 만들지 않는다.
"""
import os, sys, json, shutil
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, HERE)
import dennis, build_dennis  # noqa: E402
from lgbm_lite import LiteBooster  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
MODELS = os.path.join(HERE, "models")


def past_case_stats(tr: pd.DataFrame) -> dict:
    """끝난 과거 거래의 규칙 성과 요약 (사용자 화면에 보여 주는 '과거 사례 통계')."""
    r = tr.net_ret
    win, loss = r[r > 0], r[r <= 0]
    return dict(
        n=int(len(r)),
        win_rate=round(float((r > 0).mean()), 4) if len(r) else None,
        avg_win=round(float(win.mean()), 4) if len(win) else None,
        avg_loss=round(float(loss.mean()), 4) if len(loss) else None,
        payoff=round(float(win.mean() / -loss.mean()), 3) if len(win) and len(loss) and loss.mean() < 0 else None,
        avg_net=round(float(r.mean()), 4) if len(r) else None,
        median_hold_days=float(tr.hold_days.median()) if len(tr) else None,
    )


def dennis_today(px, idx, uni):
    last = pd.Timestamp(px.date.max())
    trades = pd.read_parquet(os.path.join(PROC, "dennis_trades.parquet"))
    done = trades.exit_reason.isin(["stop_2N", "rule_10d_low"]) | ((trades.exit_reason == "data_end") & (trades.delisted == True))  # noqa: E712  상장폐지 손실 포함
    closed = trades[trades.eligible & done]
    open_codes = set(trades.loc[(trades.exit_reason == "data_end") & (trades.delisted == False), "code"])  # noqa: E712

    # 오늘 전 종목 20일 평균 거래대금 백분위
    recent = px[px.date >= last - pd.Timedelta(days=60)].sort_values(["code", "date"])
    tv20 = (recent.close * recent.volume).groupby(recent.code).apply(lambda s: s.tail(20).mean() if len(s) >= 20 else np.nan)
    today_codes = recent.loc[recent.date == last, "code"]
    tv_rank = tv20.reindex(today_codes).rank(pct=True)

    rows = []
    for code, g in px[px.code.isin(today_codes)].groupby("code"):
        g = g.sort_values("date").reset_index(drop=True)
        if len(g) < 300:
            continue
        ind = dennis.add_indicators(g[["date", "open", "high", "low", "close", "volume"]])
        if ind.date.iloc[-1] != last or not bool(ind.signal.iloc[-1]):
            continue
        f = build_dennis.stock_features(ind).iloc[-1]
        jump = (ind.close.pct_change().abs().tail(61) > 0.31).any()
        c, N = float(ind.close.iloc[-1]), float(ind.N.iloc[-1])
        rows.append(dict(
            code=code, date=last, close=c, N=round(N, 2),
            breakout_level=float(ind.hh20.iloc[-1]),        # 직전 20일 최고가 (넘으면 조건 충족)
            ref_stop=round(c - 2 * N, 2),                    # 참고: 종가 기준 2N 손절선 (실제 기준은 다음 날 시가)
            exit_level_10d=float(ind.ll10.iloc[-1]),         # 직전 10일 최저가 (종가가 내려가면 규칙상 청산)
            rule_in_position=code in open_codes,             # 규칙상 이미 보유 중인 거래가 있으면 새 진입 없음
            eligible=(c >= build_dennis.MIN_PRICE) and (f["_tv20"] >= build_dennis.MIN_TV) and not jump,
            tv_rank_pct=float(tv_rank.get(code, np.nan)),
            **{k: f[k] for k in build_dennis.FEATURES if k in f.index},
        ))
    sig = pd.DataFrame(rows)
    ix = build_dennis.index_features(idx)
    stats_all = past_case_stats(closed)
    regime = None
    if len(ix) and last in ix.index:
        regime = int(ix.loc[last, "kosdaq_above_ma200"])
        stats_regime = past_case_stats(closed[closed.kosdaq_above_ma200 == regime])
    else:
        stats_regime = None
    if sig.empty:
        return sig, sig, dict(date=str(last.date()), n_signals=0, past_all=stats_all, past_same_regime=stats_regime)

    sig = sig.merge(ix, left_on="date", right_index=True, how="left")
    sig = sig.merge(uni[["code", "name"]], on="code", how="left")
    model = LiteBooster(os.path.join(MODELS, "dennis_lgbm.txt"))
    info = json.load(open(os.path.join(MODELS, "model_info.json")))["dennis"]
    X = sig[model.feature_names].astype(float).replace([np.inf, -np.inf], np.nan).to_numpy()
    sig["score_lgbm"] = model.predict(X)
    sig["filter_pass_lgbm"] = sig.score_lgbm >= info["threshold"]
    filter_model = "lgbm"
    try:
        from deep_infer import DennisDeep
        deep = DennisDeep()
        sig["score_deep"] = deep.score(sig, px, idx, date_col="date")
        sig["filter_pass"] = np.where(sig.score_deep.notna(), sig.score_deep >= deep.threshold, sig.filter_pass_lgbm)
        filter_model = "deep_ensemble"
    except Exception as e:  # torch 를 못 읽는 등
        print("딥러닝 앙상블 사용 못 함, LightGBM 으로 대신:", repr(e)[:200])
        sig["score_deep"] = np.nan
        sig["filter_pass"] = sig.filter_pass_lgbm
    sig = sig.sort_values("tv_rank_pct", ascending=False)

    # 사용자 화면: 규칙 조건 충족 여부 + 과거 사례 통계(기준일)만. 진입가·손절선·청산선 같은 매매 지시성 수치는 넣지 않는다
    user = sig[["code", "name", "date"]].copy()
    user["rule_condition_met"] = True                     # 터틀 규칙: 종가가 직전 20일 최고가를 넘음
    user["data_check_ok"] = sig.eligible.values             # 동전주·거래대금 부족·데이터 이상 종목 여부
    user["past_n"] = stats_all["n"]
    user["past_win_rate"] = stats_all["win_rate"]
    user["past_payoff"] = stats_all["payoff"]
    user["past_avg_net"] = stats_all["avg_net"]
    user["stats_asof"] = str(last.date())
    # 관리자 화면(내부 확인용): 규칙 계산값과 모델 점수
    admin_cols = ["code", "name", "date", "close", "breakout_level", "N", "ref_stop", "exit_level_10d", "rule_in_position", "eligible"]
    admin = sig[admin_cols + ["tv_rank_pct", "score_deep", "score_lgbm", "filter_pass", "filter_pass_lgbm"] + model.feature_names].copy()
    summ = dict(date=str(last.date()), n_signals=int(len(sig)), n_eligible=int(sig.eligible.sum()),
                n_filter_pass=int((sig.eligible & sig.filter_pass).sum()), filter_model=filter_model,
                kosdaq_above_ma200=regime, past_all=stats_all, past_same_regime=stats_regime)
    return user, admin, summ


def asness_today(uni):
    lt = pd.read_parquet(os.path.join(PROC, "asness_latest_features.parquet"))
    if lt.empty:
        return lt, lt, dict(n=0)
    lt = lt.merge(uni[["code", "name"]], on="code", how="left")
    model = LiteBooster(os.path.join(MODELS, "asness_lgbm.txt"))
    info = json.load(open(os.path.join(MODELS, "model_info.json")))["asness"]
    for c in model.feature_names:
        if c not in lt.columns:
            lt[c] = np.nan  # 이번 달 PBR·시가총액이 아직 없으면 결측으로 두고 모델이 처리
    X = lt[model.feature_names].astype(float).replace([np.inf, -np.inf], np.nan).to_numpy()
    lt["score_lgbm"] = model.predict(X)
    lt["filter_pass"] = lt.score_lgbm >= info["threshold"]
    lt["mom_pct100"] = (lt.mom_pct * 100).round(1)
    has_value = "value_pct" in lt.columns and lt.value_pct.notna().any()
    if has_value:
        lt["value_pct100"] = (lt.value_pct * 100).round(1)
        lt["combo_score"] = (lt.combo_pct * 100).round(1)
    user_cols = ["code", "name", "signal_date", "mom", "mom_pct100"] + (["PBR", "value_pct100", "combo_score"] if has_value else [])
    order = "combo_score" if has_value else "mom_pct100"
    lt = lt.sort_values(order, ascending=False)
    user = lt[user_cols].copy()
    admin = lt[user_cols + ["score_lgbm", "filter_pass"]].copy()
    summ = dict(date=str(lt.signal_date.max().date()), ym=str(lt.ym.iloc[0]), n=int(len(lt)), has_value=bool(has_value),
                pbr_coverage=round(float(lt.PBR.notna().mean()), 3) if "PBR" in lt else 0.0)
    return user, admin, summ


def main():
    px = pd.read_parquet(os.path.join(RAW, "prices.parquet"))
    idx = pd.read_parquet(os.path.join(RAW, "index.parquet"))
    uni = pd.read_csv(os.path.join(RAW, "universe.csv"), dtype={"code": str})
    d_user, d_admin, d_sum = dennis_today(px, idx, uni)
    a_user, a_admin, a_sum = asness_today(uni)
    out = os.path.join(ROOT, "out", d_sum["date"])
    os.makedirs(out, exist_ok=True)
    d_user.to_csv(os.path.join(out, "dennis_signals_user.csv"), index=False, encoding="utf-8-sig")
    d_admin.to_csv(os.path.join(out, "dennis_signals_admin.csv"), index=False, encoding="utf-8-sig")
    a_user.to_csv(os.path.join(out, "asness_scores_user.csv"), index=False, encoding="utf-8-sig")
    a_admin.to_csv(os.path.join(out, "asness_scores_admin.csv"), index=False, encoding="utf-8-sig")
    for f in ("dennis_backtest.json", "asness_backtest.json", "dennis_yearly.csv", "asness_yearly.csv"):
        p = os.path.join(ROOT, "reports", f)
        if os.path.exists(p):
            shutil.copy(p, out)
    summary = dict(dennis=d_sum, asness=a_sum,
                   note="사용자 화면에는 *_user.csv 만 쓴다. 점수(score_lgbm)는 보정 전 값이라 '확률'로 표기하지 않는다. 매수·매도 추천이 아니다.")
    json.dump(summary, open(os.path.join(out, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str)[:1500])
    print("결과:", out)


if __name__ == "__main__":
    main()
