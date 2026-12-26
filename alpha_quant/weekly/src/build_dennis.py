"""3단계: 전 종목 데니스 규칙 백테스트 + 메타 라벨링 데이터셋 생성.

출력
- data/processed/dennis_trades.parquet : 거래 기록 전체 (필터 미적용판)
- data/processed/dennis_meta.parquet   : 학습용 (특징 X + 라벨 y + 구간 정보)
특징은 모두 조건 충족일 장 마감 시점까지의 정보만 쓴다 (설계 4-2). 절대 가격 수준은 쓰지 않는다.
"""
import os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import dennis

ROOT = os.path.join(os.path.dirname(__file__), "..")
SIGNAL_START = pd.Timestamp("2015-01-01")
MIN_PRICE = 1000          # 동전주(1,000원 미만) 신호 제외
MIN_TV = 100_000_000      # 20일 평균 거래대금 1억원 미만 제외 (체결 가정 비현실적)


def stock_features(df: pd.DataFrame) -> pd.DataFrame:
    c, v = df.close, df.volume
    f = pd.DataFrame(index=df.index)
    f["brk_strength"] = (c - df.hh20) / df.N
    f["n_ratio"] = df.N / c
    for k in (5, 20, 60, 120):
        f[f"ret{k}"] = c / c.shift(k) - 1
    f["vol_ratio20"] = v / v.rolling(20).mean()
    f["pos_52w"] = c / df.high.rolling(252, min_periods=200).max()
    f["dist_52w_low"] = c / df.low.rolling(252, min_periods=200).min() - 1
    tv = (c * v).rolling(20).mean()
    f["log_tv20"] = np.log1p(tv)            # 시가총액 대체(거래대금 규모) — 시가총액은 KRX 수집 후 교체
    f["ma_gap50"] = c / c.rolling(50).mean() - 1
    f["ma_gap200"] = c / c.rolling(200, min_periods=150).mean() - 1
    f["up_days20"] = (c.diff() > 0).rolling(20).mean()
    f["hist_vol60"] = np.log(c).diff().rolling(60).std() * np.sqrt(252)
    f["n_breakouts_60"] = df.signal.astype(int).rolling(60).sum()
    f["_tv20"] = tv
    return f.replace([np.inf, -np.inf], np.nan)


def index_features(idx: pd.DataFrame) -> pd.DataFrame:
    out = []
    for sym, d in idx.groupby("index"):
        d = d.sort_values("date").set_index("date")
        c = d.close
        g = pd.DataFrame(index=d.index)
        p = sym.lower()
        g[f"{p}_ret20"] = c / c.shift(20) - 1
        g[f"{p}_ret60"] = c / c.shift(60) - 1
        g[f"{p}_above_ma200"] = (c > c.rolling(200).mean()).astype(int)
        g[f"{p}_vol20"] = np.log(c).diff().rolling(20).std() * np.sqrt(252)
        out.append(g)
    return pd.concat(out, axis=1)


def process(args):
    code, df = args
    df = df.sort_values("date").reset_index(drop=True)
    if len(df) < 300:
        return None, None
    ind = dennis.add_indicators(df)
    tr = dennis.run(df, code)
    if tr.empty:
        return None, None
    # 데이터 이상 점검: 하루 ±31% 초과 변동(가격제한폭 30% 초과 = 수정주가 오류 가능)이
    # [조건 충족일-60, 종료일] 안에 있으면 그 거래를 제외하고 개수를 기록
    r = ind.close.pct_change().abs().values
    jump = np.flatnonzero(r > 0.31)
    tr["data_flag"] = [bool(((jump >= s - 60) & (jump <= e)).any()) for s, e in zip(tr.signal_idx, tr.exit_idx)]
    feats = stock_features(ind)
    X = feats.iloc[tr.signal_idx.values].reset_index(drop=True)
    tr = pd.concat([tr.reset_index(drop=True), X], axis=1)
    tr["sig_close"] = ind.close.iloc[tr.signal_idx.values].values
    return tr, None


def main():
    px = pd.read_parquet(os.path.join(ROOT, "data/raw/prices.parquet"))
    idx = pd.read_parquet(os.path.join(ROOT, "data/raw/index.parquet"))
    uni = pd.read_csv(os.path.join(ROOT, "data/raw/universe.csv"), dtype={"code": str})
    groups = [(c, g[["date", "open", "high", "low", "close", "volume"]]) for c, g in px.groupby("code")]
    res = []
    workers = int(os.environ.get("QUANT_WORKERS", "0")) or None  # 학과 서버에서는 4로 제한
    with ProcessPoolExecutor(workers) as ex:
        for tr, _ in ex.map(process, groups, chunksize=20):
            if tr is not None:
                res.append(tr)
    trades = pd.concat(res, ignore_index=True)
    trades = trades[trades.signal_date >= SIGNAL_START]
    trades = trades.merge(uni[["code", "name", "delisted"]], on="code", how="left")
    ix = index_features(idx)
    trades = trades.merge(ix, left_on="signal_date", right_index=True, how="left")
    # 그날 전체 종목 중 20일 평균 거래대금 백분위 (유동성 상위 종목 포트폴리오용)
    px = px.sort_values(["code", "date"])
    px["tv20"] = (px.close * px.volume).groupby(px.code).transform(lambda s: s.rolling(20).mean())
    px["tv_rank_pct"] = px.groupby("date").tv20.rank(pct=True)
    trades = trades.merge(px[["code", "date", "tv_rank_pct"]], left_on=["code", "signal_date"], right_on=["code", "date"], how="left").drop(columns="date")
    trades["eligible"] = (trades.sig_close >= MIN_PRICE) & (trades._tv20 >= MIN_TV) & ~trades.data_flag
    print("데이터 이상으로 제외", int(trades.data_flag.sum()))
    trades["y"] = (trades.net_ret > 0).astype(int)
    trades["y_2x"] = (trades.net_ret_2x > 0).astype(int)
    trades["year"] = trades.signal_date.dt.year
    os.makedirs(os.path.join(ROOT, "data/processed"), exist_ok=True)
    trades.to_parquet(os.path.join(ROOT, "data/processed/dennis_trades.parquet"), index=False)
    meta = trades[trades.eligible & (trades.exit_reason != "data_end_open")].copy()
    # 아직 끝나지 않은 거래(데이터 끝에서 열린 채로 종료된 현재 상장 종목)는 라벨이 확정되지 않으므로 학습 제외
    meta = meta[~((meta.exit_reason == "data_end") & (meta.delisted == False))]
    feat_cols = FEATURES
    keep = ["code", "name", "signal_date", "entry_date", "exit_date", "year", "net_ret", "R", "y", "y_2x", "delisted", "exit_reason"] + feat_cols
    meta[keep].to_parquet(os.path.join(ROOT, "data/processed/dennis_meta.parquet"), index=False)
    print("거래", len(trades), "학습행", len(meta), "양성비율", round(meta.y.mean(), 3))


FEATURES = [
    "brk_strength", "n_ratio", "ret5", "ret20", "ret60", "ret120", "vol_ratio20", "pos_52w", "dist_52w_low",
    "log_tv20", "tv_rank_pct", "ma_gap50", "ma_gap200", "up_days20", "hist_vol60", "n_breakouts_60",
    "kospi_ret20", "kospi_ret60", "kospi_above_ma200", "kospi_vol20",
    "kosdaq_ret20", "kosdaq_ret60", "kosdaq_above_ma200", "kosdaq_vol20",
]

if __name__ == "__main__":
    main()
