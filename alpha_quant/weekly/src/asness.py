"""애스니스 가치·모멘텀 (VME 2013 공개 정의를 한국 주식에 적용, 설계 1장).

- 모멘텀 MOM2-12: 직전 1개월을 뺀 12개월 누적 수익률 (월말 수정종가)
- 가치: 1/PBR (= BE/ME). data/raw/pbr.parquet (code,date,PBR) 이 있을 때만 계산 — KRX(pykrx) 수집 필요
- 유니버스(월말): 그 달에 실제 거래된 종목(상장폐지 포함), 종가 1,000원 이상, 60일 평균 거래대금 상위 30%
  (VME의 '시가총액 누적 90%' 대형주 기준을 거래대금으로 대체 — 시가총액 수집 후 교체)
- 팩터: 순위 가중 롱·숏 w = c·(rank − 평균), 롱 1·숏 1 (VME 식 1) + 3분위 P3−P1 동일가중
- 비용: 회전율 × 편도 비용(0.215%) 차감
- 상장폐지로 다음 달 가격이 없으면 마지막 거래 종가까지의 수익률로 처리
출력: data/processed/asness_factor_monthly.csv, asness_scores_latest.csv
"""
import os, sys, json
import numpy as np
import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..")
ONE_WAY = 0.0043 / 2
START = pd.Timestamp("2015-01-01")
MIN_N = 30


def month_panel(px: pd.DataFrame) -> pd.DataFrame:
    px = px.sort_values(["code", "date"]).copy()
    px["tv"] = px.close * px.volume
    px["tv60"] = px.groupby("code").tv.transform(lambda s: s.rolling(60, min_periods=40).mean())
    px["ym"] = px.date.dt.to_period("M")
    px["lr"] = np.log(px.close).groupby(px.code).diff()
    px["vol60"] = px.groupby("code").lr.transform(lambda s: s.rolling(60, min_periods=40).std()) * np.sqrt(252)
    px["hi252"] = px.groupby("code").high.transform(lambda s: s.rolling(252, min_periods=200).max())
    px["pos_52w"] = px.close / px.hi252
    last = px.groupby(["code", "ym"]).tail(1).set_index(["code", "ym"])
    m = last[["date", "close", "tv60", "vol60", "pos_52w"]].copy()
    traded = px[px.volume > 0].groupby(["code", "ym"]).size().rename("ndays")
    m = m.join(traded).fillna({"ndays": 0}).reset_index()
    m = m.sort_values(["code", "ym"])
    g = m.groupby("code").close
    # MOM2-12: t-12 → t-1 월말 수익률. 월 누락(상장 전) 방지 위해 period 차이 확인
    m["c_lag1"] = g.shift(1)
    m["c_lag12"] = g.shift(12)
    m["ym_lag12"] = m.groupby("code").ym.shift(12)
    ok = (m.ym - m.ym_lag12).map(lambda x: getattr(x, "n", np.nan)) == 12
    m["mom"] = np.where(ok, m.c_lag1 / m.c_lag12 - 1, np.nan)
    # 다음 달 수익률 (상장폐지면 마지막 종가까지)
    m["c_next"] = g.shift(-1)
    m["ym_next"] = m.groupby("code").ym.shift(-1)
    m["fwd_ret"] = m.c_next / m.close - 1
    m["ret1m"] = m.close / m.c_lag1 - 1            # 단기 반전
    m["c_lag3"] = g.shift(3); m["c_lag6"] = g.shift(6)
    m["ret3m"] = m.close / m.c_lag3 - 1
    m["ret6m"] = m.close / m.c_lag6 - 1
    m["exit_date"] = m.groupby("code").date.shift(-1)
    # 그 달 말일 이후 거래 없음(상장폐지) = 마지막 종가에서 종료. 데이터 마지막 달은 다음 달 수익률이 없으므로 제외
    m.loc[m.ym_next.isna() & (m.ym < m.ym.max()), "fwd_ret"] = 0.0
    return m


def rank_weights(s: pd.Series) -> pd.Series:
    r = s.rank()
    w = r - r.mean()
    return w / w.abs().sum() * 2  # 롱 1, 숏 1


def factor_returns(m: pd.DataFrame, col: str) -> pd.DataFrame:
    rows, prev_w = [], pd.Series(dtype=float)
    for ym, d in m.groupby("ym"):
        d = d.dropna(subset=[col, "fwd_ret"]).set_index("code")
        if len(d) < MIN_N:
            continue
        w = rank_weights(d[col])
        turn = w.subtract(prev_w, fill_value=0).abs().sum()
        prev_w = w
        gross = float((w * d.fwd_ret).sum())
        q = pd.qcut(d[col].rank(method="first"), 3, labels=[1, 2, 3])
        p3, p1 = d.fwd_ret[q == 3].mean(), d.fwd_ret[q == 1].mean()
        rows.append(dict(ym=str(ym + 1), factor_gross=gross, factor_net=gross - turn * ONE_WAY, turnover=turn,
                         p3=p3, p1=p1, p3_p1=p3 - p1, p3_minus_mkt=p3 - d.fwd_ret.mean(), n=len(d)))
    return pd.DataFrame(rows)


def stats(r: pd.Series) -> dict:
    r = r.dropna()
    ann = r.mean() * 12
    vol = r.std() * np.sqrt(12)
    eq = (1 + r).cumprod()
    return dict(ann_mean=ann, ann_vol=vol, sharpe=ann / vol if vol else np.nan,
                mdd=(eq / eq.cummax() - 1).min(), months=len(r), hit=(r > 0).mean())


def main():
    px = pd.read_parquet(os.path.join(ROOT, "data/raw/prices.parquet"))
    m = month_panel(px)
    pbr_path = os.path.join(ROOT, "data/raw/pbr.parquet")
    has_value = os.path.exists(pbr_path)
    if has_value:
        pbr = pd.read_parquet(pbr_path)
        pbr["ym"] = pd.to_datetime(pbr.date).dt.to_period("M")
        pbr = pbr.sort_values("date").groupby(["code", "ym"]).tail(1)
        m = m.merge(pbr[["code", "ym", "PBR"]], on=["code", "ym"], how="left")
        m["value"] = np.where(m.PBR > 0, 1 / m.PBR, np.nan)  # PBR<=0(자본잠식) 제외
    # 유니버스 필터
    m = m[(m.ndays >= 10) & (m.close >= 1000)]
    cap_path = os.path.join(ROOT, "data/raw/marcap.parquet")
    m["tv_pct"] = m.groupby("ym").tv60.rank(pct=True)
    m["in_uni"] = m.tv_pct >= 0.70          # 기본: 거래대금 상위 30%
    m["uni_src"] = "tv"
    if os.path.exists(cap_path):
        # 시가총액이 있는 달: VME 기준(월말 시가총액 큰 순 누적 90%)으로 교체
        cap = pd.read_parquet(cap_path)
        cap["ym"] = pd.to_datetime(cap.date).dt.to_period("M")
        cap = cap.sort_values("date").groupby(["code", "ym"]).tail(1)[["code", "ym", "marcap"]]
        m = m.merge(cap, on=["code", "ym"], how="left")
        cap_months = set(cap.ym)
        has = m.ym.isin(cap_months)
        c = m[has & m.marcap.notna()].sort_values(["ym", "marcap"], ascending=[True, False])
        cum = c.groupby("ym").marcap.cumsum() / c.groupby("ym").marcap.transform("sum")
        m.loc[has, "in_uni"] = False
        m.loc[c.index[cum.values <= 0.90], "in_uni"] = True
        m.loc[has, "uni_src"] = "marcap90"
        m["log_mcap"] = np.log(m.marcap)
        print("시가총액 유니버스 적용 월:", len(cap_months))
    m = m[m.in_uni].copy()
    m = m[m.date >= START - pd.offsets.MonthEnd(1)]
    out = {"mom": factor_returns(m, "mom")}
    if has_value:
        out["value"] = factor_returns(m, "value")
    res = out["mom"][["ym"]].copy()
    for k, f in out.items():
        res = res.merge(f.rename(columns={c: f"{k}_{c}" for c in f.columns if c != "ym"}), on="ym", how="outer")
    if has_value:
        res["combo_factor_net"] = 0.5 * res.value_factor_net + 0.5 * res.mom_factor_net
        res["combo_p3_p1"] = 0.5 * res.value_p3_p1 + 0.5 * res.mom_p3_p1
    res = res[res.ym <= str(pd.Timestamp.today().to_period("M"))]
    res.to_csv(os.path.join(ROOT, "data/processed/asness_factor_monthly.csv"), index=False)
    # 최신 월 점수 (사용자 화면용: 백분위·결합 점수, 예측 아님)
    lastm = m.ym.max()
    d = m[m.ym == lastm].copy()
    d["mom_pct"] = d.mom.rank(pct=True) * 100
    if has_value:
        d["value_pct"] = d.value.rank(pct=True) * 100
        d["combo_score"] = (d.mom_pct + d.value_pct) / 2
    cols = ["code", "date", "mom", "mom_pct"] + (["PBR", "value_pct", "combo_score"] if has_value else [])
    d[cols].sort_values("mom_pct", ascending=False).to_csv(
        os.path.join(ROOT, "data/processed/asness_scores_latest.csv"), index=False)
    # 메타 라벨링 데이터셋: 월말 특징 → 다음 달 수익률이 그 달 유니버스 중앙값보다 높은가
    # (거래비용은 같은 달 모든 종목에 같으므로 중앙값 비교 라벨에는 영향 없음. 전략 성과 계산에서만 차감)
    idx = pd.read_parquet(os.path.join(ROOT, "data/raw/index.parquet"))
    ixm = []
    for sym, d in idx.groupby("index"):
        d = d.sort_values("date").set_index("date").close
        f = pd.DataFrame({f"{sym.lower()}_ret1m": d / d.shift(21) - 1, f"{sym.lower()}_ret12m": d / d.shift(252) - 1,
                          f"{sym.lower()}_above_ma200": (d > d.rolling(200).mean()).astype(int),
                          f"{sym.lower()}_vol60": np.log(d).diff().rolling(60).std() * np.sqrt(252)})
        ixm.append(f)
    ixm = pd.concat(ixm, axis=1)
    # 최신 월(현재 진행 중인 달) 특징: 주간 배치 추론용. 라벨 없음
    lt = m[(m.ym == m.ym.max()) & m.mom.notna()].copy()
    for frame in (lt,):
        frame["mom_pct"] = frame.mom.rank(pct=True)
        frame["log_tv60"] = np.log1p(frame.tv60)
        if has_value:
            frame["value_pct"] = frame.value.rank(pct=True)
            frame["combo_pct"] = (frame.mom_pct + frame.value_pct) / 2
    lt = lt.merge(ixm, left_on="date", right_index=True, how="left").rename(columns={"date": "signal_date"})
    lt["ym"] = lt.ym.astype(str)
    lt.to_parquet(os.path.join(ROOT, "data/processed/asness_latest_features.parquet"), index=False)
    md = m.dropna(subset=["mom", "fwd_ret", "exit_date"]).copy()
    md = md[md.ym < md.ym.max()]
    md["mom_pct"] = md.groupby("ym").mom.rank(pct=True)
    md["log_tv60"] = np.log1p(md.tv60)
    if has_value:
        md["value_pct"] = md.groupby("ym").value.rank(pct=True)
        md["combo_pct"] = (md.mom_pct + md.value_pct) / 2
    md["y"] = (md.fwd_ret > md.groupby("ym").fwd_ret.transform("median")).astype(int)
    md = md.merge(ixm, left_on="date", right_index=True, how="left")
    md = md.rename(columns={"date": "signal_date"})
    md["net_ret"] = md.fwd_ret - 0.0043  # 한 달 보유 후 교체 가정(보수적) 순수익률
    md["ym"] = md.ym.astype(str)
    md.to_parquet(os.path.join(ROOT, "data/processed/asness_meta.parquet"), index=False)
    print("애스니스 학습행", len(md), "월", md.ym.nunique(), "가치 포함" if has_value else "가치 없음(PBR 미수집)")
    rep = {k: stats(res[k]) for k in res.columns if k.endswith("factor_net") or k.endswith("factor_gross") or k.endswith("p3_p1")}
    rep["months"] = [res.ym.min(), res.ym.max()]
    rep["universe"] = "시가총액 누적 90%" if os.path.exists(os.path.join(ROOT, "data/raw/marcap.parquet")) else "거래대금 상위 30%"
    if has_value:
        rep["corr_value_mom_factor"] = float(res.value_factor_net.corr(res.mom_factor_net))
        rep["corr_value_mom_p3_p1"] = float(res.value_p3_p1.corr(res.mom_p3_p1))
        ry = res.assign(y=res.ym.str[:4]).groupby("y")[["value_factor_net", "mom_factor_net", "combo_factor_net"]].apply(lambda g: (1 + g).prod() - 1)
        ry.to_csv(os.path.join(ROOT, "reports/asness_yearly.csv"))
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "reports/asness_backtest.json"), "w"), ensure_ascii=False, indent=2, default=float)
    for k, v in rep.items():
        print(k, {a: round(b, 3) for a, b in v.items()} if isinstance(v, dict) else v)
    return res


if __name__ == "__main__":
    main()
