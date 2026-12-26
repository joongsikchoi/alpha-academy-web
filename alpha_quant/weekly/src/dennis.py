"""데니스(터틀 시스템 1) 규칙 엔진 — 한국 주식·매수 전용 각색판 (설계 3-1).

규칙 (파라미터 고정, 최적화하지 않음)
- N: 20일 ATR. 터틀 원문 방식 N_t = (19*N_{t-1} + TR_t) / 20, 초기값은 첫 20일 TR 단순평균.
- 조건 충족: 종가 > 직전 20거래일(당일 제외) 최고가 → 다음 거래일 시가에 가상 시작.
- 위험 관리 종료: 시작가 − 2N(N은 조건 충족일 값). 장중 저가가 닿으면 그 가격(갭 하락이면 시가)에 종료.
- 규칙 종료: 종가 < 직전 10거래일(당일 제외) 최저가 → 다음 거래일 시가에 종료.
- 1건 = 1단위, 피라미딩 없음. 보유 중 새 조건 충족은 무시.
- 거래량 0(거래정지) 날은 조건 판단·시작·종료에서 제외(종료는 다음 거래일로 미룸).
- 데이터가 끝나면(상장폐지 등) 마지막 종가로 종료, exit_reason='data_end'.
- skip_after_win=True: 직전 조건 충족 건(실제 거래 여부와 무관한 가상 건)이 이익이었으면 이번 건을 건너뜀 (비교 실험용).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from costs import net_return

BREAKOUT = 20
EXIT_LOOKBACK = 10
ATR_LEN = 20
STOP_N = 2.0


def turtle_n(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    n = len(close)
    prev_close = np.r_[np.nan, close[:-1]]
    tr = np.nanmax(np.vstack([high - low, np.abs(high - prev_close), np.abs(low - prev_close)]), axis=0)
    tr[0] = high[0] - low[0]
    out = np.full(n, np.nan)
    if n < ATR_LEN:
        return out
    out[ATR_LEN - 1] = tr[:ATR_LEN].mean()
    for i in range(ATR_LEN, n):
        out[i] = (out[i - 1] * (ATR_LEN - 1) + tr[i]) / ATR_LEN
    return out


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """시가·고가·저가가 0인 날(거래정지 표기)은 종가로 채우고 거래량 0으로 둔다."""
    df = df.sort_values("date").reset_index(drop=True).copy()
    bad = (df.open <= 0) | (df.high <= 0) | (df.low <= 0)
    for c in ("open", "high", "low"):
        df.loc[bad, c] = df.loc[bad, "close"]
    df.loc[bad, "volume"] = 0
    return df[df.close > 0].reset_index(drop=True)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = clean(df)
    df["N"] = turtle_n(df.high.values, df.low.values, df.close.values)
    df["hh20"] = df.high.shift(1).rolling(BREAKOUT).max()
    df["ll10"] = df.low.shift(1).rolling(EXIT_LOOKBACK).min()
    df["signal"] = (df.close > df.hh20) & (df.volume > 0) & df.N.notna() & (df.N > 0)
    return df


def _simulate_one(df: pd.DataFrame, i_sig: int):
    """조건 충족일 인덱스 i_sig 에서 시작하는 가상 거래 1건. 반환: dict 또는 None(시작 불가)."""
    n = len(df)
    i_ent = i_sig + 1
    if i_ent >= n or df.volume.iat[i_ent] <= 0 or df.open.iat[i_ent] <= 0:
        return None
    entry = float(df.open.iat[i_ent])
    N = float(df.N.iat[i_sig])
    stop = entry - STOP_N * N
    lo, hi, op, cl, ll10, vol = (df[c].values for c in ["low", "high", "open", "close", "ll10", "volume"])
    mae, mfe = 0.0, 0.0
    exit_px, exit_i, reason = None, None, None
    pending_rule_exit = False
    for j in range(i_ent, n):
        if vol[j] <= 0:  # 거래정지일: 체결 불가, 판단 보류
            continue
        if pending_rule_exit:
            exit_px, exit_i, reason = op[j], j, "rule_10d_low"
            break
        # 위험 관리 기준선: 장중 (시작일 포함)
        if lo[j] <= stop:
            exit_px = op[j] if (j > i_ent and op[j] <= stop) else stop
            exit_i, reason = j, "stop_2N"
            break
        mae = min(mae, lo[j] / entry - 1)
        mfe = max(mfe, hi[j] / entry - 1)
        if not np.isnan(ll10[j]) and cl[j] < ll10[j]:
            pending_rule_exit = True
    if exit_px is None:
        exit_px, exit_i, reason = cl[n - 1], n - 1, "data_end"
    gross = exit_px / entry - 1
    return dict(
        signal_idx=i_sig, entry_idx=i_ent, exit_idx=exit_i,
        signal_date=df.date.iat[i_sig], entry_date=df.date.iat[i_ent], exit_date=df.date.iat[exit_i],
        entry_px=entry, exit_px=float(exit_px), N=N, stop_px=stop,
        exit_reason=reason, hold_days=exit_i - i_ent + 1,
        gross_ret=gross, net_ret=net_return(entry, float(exit_px)), net_ret_2x=net_return(entry, float(exit_px), 2.0),
        R=(float(exit_px) - entry) / (STOP_N * N), mae=mae, mfe=mfe,
    )


def run(df: pd.DataFrame, code: str = "", skip_after_win: bool = False) -> pd.DataFrame:
    """종목 1개 일봉(date, open, high, low, close, volume; 수정주가)에 규칙 적용 → 거래 기록.

    skip_after_win: 필터 미적용 거래열을 '가상 거래열'로 보고, 직전 가상 거래가 비용 차감 후 이익이면
    이번 건을 건너뛴다(건너뛴 건도 가상 거래로는 계속 진행된 것으로 본다). 55일 안전장치는 구현하지 않음.
    """
    df = add_indicators(df)
    sig_idx = np.flatnonzero(df.signal.values)
    trades = []
    busy_until = -1
    for i in sig_idx:
        if i <= busy_until:
            continue
        t = _simulate_one(df, i)
        if t is None:
            continue
        t["code"] = code
        trades.append(t)
        busy_until = t["exit_idx"]
    out = pd.DataFrame(trades)
    if out.empty:
        return out
    out["prev_win"] = (out.net_ret.shift(1) > 0)
    out.loc[out.index[0], "prev_win"] = False
    if skip_after_win:
        out = out[~out.prev_win].reset_index(drop=True)
    return out
