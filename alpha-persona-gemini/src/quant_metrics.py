"""퀀트 페르소나(애스니스·데니스) 계산식. criteria_tool.METRICS에 이름으로 등록되어 criteria_v2/{asness,dennis}.json이 쓴다.

- 애스니스(AQR 공개 정의를 한국 주식에 옮긴 것): 종목 하나의 절대 수치가 아니라 기준일의 전체 유니버스 안 순위(백분위)다.
  유니버스 = 기준일 직전 월말 KOSPI+KOSDAQ 시가총액 큰 순 누적 90%(AMP 2013은 시장별 90%, 합산은 우리 변형).
  가치 = 1/PBR 백분위(금융업 제외), 모멘텀 = MOM2-12(최근 1개월을 뺀 과거 12개월 수익률) 백분위,
  결합 = (가치 백분위 + 모멘텀 백분위)/2의 백분위. 보조: MOM7-12, 52주 고점 근접도, 가치 복합(B/P·E/P·S/P), 간이 품질(QMJ식),
  BAB식 베타, 최근 1개월 수익률(단기 반전 경고), 20일 평균 거래대금.
- 데니스(터틀 시스템 1, 한국 주식·매수 전용·종가 기준 변형): 종목 하나의 가격 경로로 기준일의 '규칙 상태'를 만든다.
  N = 20일 지수평활 진폭(N_t = (19·N_{t-1} + TR_t)/20), 시작 조건 = 종가 > 직전 20거래일 최고가, 다음 거래일 시가에 가상 시작,
  위험 관리 기준선 = 시작가 − 2N, 종료 = 종가 < 직전 10거래일 최저가(다음 거래일 시가). 1단위·피라미딩 없음(팀 v1).
- 가격 연속성: 한국 가격제한폭은 ±30%(2015-06-15~)라 하루 변화가 30%를 넘으면 병합·거래 재개 등 가격이 이어지지 않은 것으로 보고
  그 구간을 쓰는 값은 계산하지 않는다(팀 일봉은 액면분할은 수정돼 있으나 병합·장기 거래정지 뒤 재개는 수정되지 않은 사례가 있음).
- 시점 규칙: 일봉 date ≤ 기준일, 월말 지표는 기준일 이전 월말, 재무는 rcept_date ≤ 기준일(criteria_tool과 같음).
계산은 코드가 하고 LLM은 설명만 한다. 순위·백분위는 '기울기'를 보여 주는 값이지 수익 예측이 아니다.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pandas as pd

FIN_INDUSTRIES = {"금융", "금융·보험 서비스", "보험·연금"}  # stocks.csv(KRX 업종) 이름
FIN_LEVERAGE = 8.0  # 자산/자본 ≥ 8이면 은행·보험·증권형 금융업으로 본다(지주회사는 '금융' 업종이어도 보통 이보다 낮음)
LIMIT = 0.30        # 가격제한폭
UNIVERSE_SHARE = 0.90


def _C():
    import criteria_tool as C  # 순환 import 방지
    return C


# ---------------------------------------------------------------- 데이터
@lru_cache(maxsize=None)
def ohlcv_all() -> pd.DataFrame:
    C = _C()
    parts = []
    for y in range(2015, 2031):
        try:
            p = pd.read_csv(C.team_file(f"ai/data/market/daily_price_{y}.csv.gz"), dtype={"code": str},
                            usecols=["code", "date", "open", "high", "low", "close", "volume"])
        except FileNotFoundError:
            continue
        parts.append(p)
    if not parts:
        raise FileNotFoundError("팀 일봉(ai/data/market/daily_price_*.csv.gz) 없음")
    p = pd.concat(parts, ignore_index=True)
    return p.sort_values(["code", "date"]).reset_index(drop=True)


@lru_cache(maxsize=None)
def _close_wide() -> pd.DataFrame:
    p = ohlcv_all()
    return p.pivot(index="date", columns="code", values="close").sort_index()


def _stocks() -> pd.DataFrame:
    return _C()._stocks()


@lru_cache(maxsize=None)
def _index_close(code: str) -> pd.Series:
    return _C()._index(code)


# ---------------------------------------------------------------- 애스니스: 기준일 횡단면 표
def _pct(s: pd.Series, higher_better: bool = True) -> pd.Series:
    """0~100 백분위(가장 낮은 값 0, 가장 높은 값 100). 값이 없으면 NaN."""
    s = s.astype(float)
    r = s.rank(method="average", ascending=higher_better)
    n = s.notna().sum()
    return (r - 1) / (n - 1) * 100 if n > 1 else r * np.nan


def _continuous(close: pd.DataFrame) -> pd.Series:
    """창 안에서 하루 종가 변화가 ±30%를 넘지 않았으면 True(가격이 이어짐)."""
    r = close.pct_change(fill_method=None).abs()
    return ~(r > LIMIT + 0.005).any()


@lru_cache(maxsize=None)
def asness_table(as_of: str) -> pd.DataFrame:
    C = _C()
    m = C._metric_all(as_of)
    if m.empty:
        raise FileNotFoundError("월말 지표 없음")
    mdate = m["date"].max()
    snap = m[m["date"] == mdate].set_index("code")
    st = _stocks().set_index("code")
    snap = snap.join(st[["name", "market", "sector"]], how="left")
    snap = snap[snap["market"].isin(["KOSPI", "KOSDAQ"]) & (snap["marcap"] > 0)].copy()
    snap = snap.sort_values("marcap", ascending=False)
    share = snap["marcap"] / snap["marcap"].sum()
    snap["cum_before"] = share.cumsum() - share
    snap["cum_pct"] = share.cumsum() * 100
    snap["in_universe"] = snap["cum_before"] < UNIVERSE_SHARE
    # 재무(최근 사업연도) — 금융업 판정·간이 품질
    f = C._fin_all(as_of).reset_index().sort_values(["code", "year"])
    last = f.groupby("code").tail(1).set_index("code")
    snap = snap.join(last[["year", "revenue", "operating_income", "net_income", "assets", "liabilities", "equity"]], how="left")
    lev = snap["assets"] / snap["equity"].where(snap["equity"] > 0)
    snap["is_fin"] = snap["sector"].isin(FIN_INDUSTRIES) & (lev >= FIN_LEVERAGE)
    # 가격: 월말 종가(기준일까지 끝난 달만)
    cw = _close_wide()
    cw = cw[cw.index <= as_of]
    months = pd.Index(cw.index.str[:7])
    month_last = cw.groupby(months).tail(1)
    me = month_last.copy()
    me.index = me.index.str[:7]
    # 기준일이 속한 달이 아직 끝나지 않았으면 그 달은 뺀다(기준일이 그 달 마지막 거래일이면 포함)
    cur = as_of[:7]
    if len(me) and me.index[-1] == cur and not _is_month_complete(as_of, cw.index):
        me = me.iloc[:-1]
    snap["mom_months"] = np.nan
    if len(me) >= 2:
        e0 = me.index[-1]
        need = {k: (me.index[-1 - k] if len(me) > k else None) for k in (1, 6, 12)}
        p0 = me.iloc[-1]
        p1 = me.loc[need[1]] if need[1] else None
        p6 = me.loc[need[6]] if need[6] else None
        p12 = me.loc[need[12]] if need[12] else None
        # 가격 연속성(창 E12 → 기준일)
        start = cw.index[cw.index.str[:7] > need[12]][0] if need[12] else None
        win = cw[cw.index >= start] if start else cw
        cont = _continuous(win)
        n_months = me.notna().sum()
        snap["mom_months"] = (n_months - 1).reindex(snap.index)  # 수익률을 계산할 수 있는 개월 수
        snap["price_continuous"] = cont.reindex(snap.index).fillna(False)
        if p12 is not None:
            snap["mom_2_12"] = ((p1 / p12 - 1) * 100).reindex(snap.index)
            snap["mom_7_12"] = ((p6 / p12 - 1) * 100).reindex(snap.index) if p6 is not None else np.nan
        snap["ret_1m"] = ((p0 / p1 - 1) * 100).reindex(snap.index) if p1 is not None else np.nan
        snap["mom_window"] = f"{need[12]}말→{need[1]}말" if need[12] else None
        snap["mom_formation"] = e0
    for k in ("mom_2_12", "mom_7_12", "ret_1m", "price_continuous", "mom_window", "mom_formation"):
        if k not in snap:
            snap[k] = np.nan
    bad = snap["price_continuous"] != True  # noqa: E712
    snap.loc[bad, ["mom_2_12", "mom_7_12", "ret_1m"]] = np.nan
    # 52주 고점 근접도(기준일 종가 ÷ 최근 252거래일 최고 종가)
    tail = cw.tail(252)
    hi = tail.max()
    lastp = tail.ffill().iloc[-1] if len(tail) else pd.Series(dtype=float)
    snap["high52_prox"] = (lastp / hi * 100).reindex(snap.index)
    snap.loc[~_continuous(tail).reindex(snap.index).fillna(False), "high52_prox"] = np.nan
    # 20일 평균 거래대금(억 원)
    p = ohlcv_all()
    p = p[p["date"] <= as_of]
    tv = p.assign(tv=p["close"] * p["volume"]).groupby("code").tail(20).groupby("code")["tv"].mean() / 1e8
    snap["tv20_eok"] = tv.reindex(snap.index)
    # BAB식 베타(KOSPI 대비): 변동성 1년 일별 로그수익률, 상관 3일 겹침 로그수익률 최장(최소 750거래일), 0.6·β + 0.4
    snap["bab_beta"] = _bab_beta(cw, as_of).reindex(snap.index)
    # ---- 유니버스 안 백분위
    U = snap[snap["in_universe"]].copy()
    val_base = U[~U["is_fin"] & (U["pbr"] > 0)]
    U["value_pct"] = _pct(1 / val_base["pbr"]).reindex(U.index)
    U["mom_pct"] = _pct(U["mom_2_12"])
    both = U["value_pct"].notna() & U["mom_pct"].notna()
    U["combo_raw"] = (U["value_pct"] + U["mom_pct"]) / 2
    U["combo_pct"] = _pct(U.loc[both, "combo_raw"]).reindex(U.index)
    U["mom7_pct"] = _pct(U["mom_7_12"])
    U["ret1m_pct"] = _pct(U["ret_1m"])
    U["high52_pct"] = _pct(U["high52_prox"])
    U["beta_pct"] = _pct(U["bab_beta"])
    # 가치 복합: B/P·E/P·S/P 백분위 평균(금융업 제외)
    nf = U[~U["is_fin"]]
    bp = _pct(1 / nf["pbr"].where(nf["pbr"] > 0))
    ep = _pct((1 / nf["per"]).where(nf["per"] > 0))
    sp = _pct((nf["revenue"] / nf["marcap"]).where(nf["revenue"] > 0))
    comp = pd.concat([bp, ep, sp], axis=1)
    U["value_comp_pct"] = _pct(comp.mean(axis=1).where(comp.notna().sum(axis=1) >= 2)).reindex(U.index)
    # 간이 품질(QMJ식): 수익성(ROE·ROA·영업이익/자산) + 성장(ROE·ROA 5년 변화) + 안전성(−부채/자산, −ROE 변동성, −베타)
    q = _quality(nf, as_of)
    U["quality_pct"] = q.reindex(U.index)
    for c in ("value_pct", "mom_pct", "combo_pct", "mom7_pct", "ret1m_pct", "high52_pct", "beta_pct", "value_comp_pct", "quality_pct"):
        snap[c] = U[c].reindex(snap.index)
    snap["universe_size"] = int(len(U))
    snap["universe_date"] = mdate
    return snap


def _is_month_complete(d: str, dates: pd.Index) -> bool:
    later = dates[dates > d]
    return bool(len(later)) and later[0][:7] != d[:7] or _month_end_day(d, dates) == d[8:]


def _month_end_day(d: str, dates: pd.Index) -> str:
    import calendar
    y, mo = int(d[:4]), int(d[5:7])
    return f"{calendar.monthrange(y, mo)[1]:02d}"


def _bab_beta(cw: pd.DataFrame, as_of: str) -> pd.Series:
    idx = _index_close("KOSPI")
    idx = idx[idx.index <= as_of]
    lr = np.log(cw).diff()
    li = np.log(idx).diff().reindex(lr.index)
    vol_s = lr.tail(252).std()
    vol_s[lr.tail(252).notna().sum() < 120] = np.nan
    vol_m = li.tail(252).std()
    l3 = np.log(cw).diff(3)
    i3 = np.log(idx).diff(3).reindex(l3.index)
    l3 = l3.tail(1260)
    i3 = i3.tail(1260)
    corr = l3.corrwith(i3)
    corr[l3.notna().sum() < 750] = np.nan
    beta = corr * vol_s / vol_m
    return 0.6 * beta + 0.4


def _quality(nf: pd.DataFrame, as_of: str) -> pd.Series:
    C = _C()
    f = C._fin_all(as_of).reset_index()
    f = f[f["code"].isin(nf.index)].sort_values(["code", "year"])
    f["roe"] = f["net_income"] / f["equity"].where(f["equity"] > 0)
    f["roa"] = f["net_income"] / f["assets"].where(f["assets"] > 0)
    g = f.groupby("code")
    last = g.tail(1).set_index("code")
    first = f.merge(last[["year"]].rename(columns={"year": "ly"}), left_on="code", right_index=True)
    five = first[first["year"] == first["ly"] - 5].set_index("code")
    roe_sd = f[f["year"] > f["code"].map(last["year"]) - 5].groupby("code")["roe"].agg(lambda s: s.std() if s.notna().sum() >= 4 else np.nan)
    prof = pd.concat([_pct(last["roe"]), _pct(last["roa"]), _pct(last["operating_income"] / last["assets"].where(last["assets"] > 0))], axis=1).mean(axis=1)
    grow = pd.concat([_pct(last["roe"] - five["roe"].reindex(last.index)), _pct(last["roa"] - five["roa"].reindex(last.index))], axis=1).mean(axis=1)
    safe = pd.concat([_pct(last["liabilities"] / last["assets"], higher_better=False), _pct(roe_sd.reindex(last.index), higher_better=False),
                      _pct(nf["bab_beta"].reindex(last.index), higher_better=False)], axis=1).mean(axis=1)
    pillars = pd.concat([prof, grow, safe], axis=1)
    return _pct(pillars.mean(axis=1).where(pillars.notna().sum(axis=1) >= 2))


def _arow(ctx) -> dict | None:
    t = asness_table(ctx["as_of"])
    code = ctx["code"]
    if code not in t.index:
        return None
    r = t.loc[code]
    return {k: (None if (isinstance(v, float) and math.isnan(v)) else v) for k, v in r.items()}


def _af(field):
    def f(x, ctx):
        r = _arow(ctx)
        return None if r is None else r.get(field)
    return f


def _m_universe_cum(x, ctx):
    r = _arow(ctx)
    return None if r is None else r["cum_pct"]


def _m_fin_label(x, ctx):
    r = _arow(ctx)
    if r is None:
        return None
    return "금융업(은행·보험·증권형): 가치 순위에서 제외" if r["is_fin"] else "금융업 아님"


def _m_is_fin(x, ctx):
    r = _arow(ctx)
    return None if r is None else (1 if r["is_fin"] else 0)


def _m_in_universe(x, ctx):
    r = _arow(ctx)
    return None if r is None else (1 if r["in_universe"] else 0)


def _m_value_trap(x, ctx):
    r = _arow(ctx)
    if r is None or r.get("value_pct") is None or r.get("quality_pct") is None:
        return None
    return r["quality_pct"] if r["value_pct"] >= 66.7 else None  # 가치 상위 1/3일 때만 품질 백분위로 판정(아니면 on_missing → 경고 아님)


def _m_universe_info(x, ctx):
    r = _arow(ctx)
    if r is None:
        return None
    return f"{r['universe_date']} 월말, KOSPI+KOSDAQ 시총 누적 90% 안 {int(r['universe_size'])}개 종목"


# ---------------------------------------------------------------- 데니스: 종목 하나의 규칙 상태
@lru_cache(maxsize=4096)
def dennis_state(code: str, as_of: str) -> dict:
    p = ohlcv_all()
    s = p[(p["code"] == code) & (p["date"] <= as_of)].reset_index(drop=True)
    out: dict = {"n_days": len(s)}
    if len(s) < 60:
        out["error"] = f"일봉이 {len(s)}일뿐(최소 60거래일 필요)"
        return out
    o, h, lo, c, v = (s[k].astype(float).to_numpy() for k in ("open", "high", "low", "close", "volume"))
    d = s["date"].to_numpy()
    # 거래정지일(거래량 0)은 시가·고가·저가가 0이거나 종가와 같게 찍혀 있어 진폭 계산에서 종가로 대신한다
    stale = (v <= 0) | (o <= 0) | (h <= 0) | (lo <= 0)
    o = np.where(stale, c, o)
    h = np.where(stale, c, h)
    lo = np.where(stale, c, lo)
    prev = np.r_[np.nan, c[:-1]]
    ret = c / prev - 1
    tr = np.nanmax(np.vstack([h - lo, np.abs(h - prev), np.abs(lo - prev)]), axis=0)
    tr[0] = h[0] - lo[0]
    N = np.full(len(s), np.nan)
    N[19] = np.mean(tr[:20])
    for i in range(20, len(s)):
        N[i] = (19 * N[i - 1] + tr[i]) / 20
    hh20 = pd.Series(h).shift(1).rolling(20).max().to_numpy()
    hh55 = pd.Series(h).shift(1).rolling(55).max().to_numpy()
    ll10 = pd.Series(lo).shift(1).rolling(10).min().to_numpy()
    ll20 = pd.Series(lo).shift(1).rolling(20).min().to_numpy()
    jump = np.abs(ret) > LIMIT + 0.005
    last_jump = int(np.nonzero(jump)[0].max()) if jump.any() else -1
    t = len(s) - 1
    out.update(date=str(d[t]), close=c[t], N=N[t], N_pct=N[t] / c[t] * 100,
               gap20=(c[t] / hh20[t] - 1) * 100, gap55=(c[t] / hh55[t] - 1) * 100,
               gap_exit10=(c[t] / ll10[t] - 1) * 100, gap_exit20=(c[t] / ll20[t] - 1) * 100,
               tv20_eok=float(np.mean(c[-20:] * v[-20:]) / 1e8), volume=v[t],
               high52=c[t] / np.max(c[-252:]) * 100,
               limit_lock=bool(h[t] == lo[t] and abs(ret[t]) >= LIMIT - 0.01),
               continuous=bool(last_jump < t - 120), last_jump_date=str(d[last_jump]) if last_jump >= 0 else None)
    # 시스템 1 상태 기계(가격 연속성이 끊긴 날 뒤부터만 돌린다)
    start = max(56, last_jump + 56)
    pos = None
    trades = []
    pending_exit = False
    state = "조건 없음(대기)"
    for i in range(start, len(s)):
        if pos is not None:
            if pending_exit:  # 전날 종료 조건 → 오늘 시가 종료
                trades.append({**pos, "exit_date": str(d[i]), "exit": o[i], "how": "10일 저가 이탈"})
                pos, pending_exit = None, False
            elif lo[i] <= pos["stop"]:
                px = o[i] if o[i] < pos["stop"] else pos["stop"]
                trades.append({**pos, "exit_date": str(d[i]), "exit": px, "how": "위험 관리 기준선 도달"})
                pos = None
                if i == t:
                    state = "오늘 위험 관리 기준선 도달(가상 종료)"
                continue
            if pos is not None and c[i] < ll10[i]:
                pending_exit = True
                if i == t:
                    state = "오늘 종료 조건(10일 저가 이탈) 충족 → 다음 거래일 시가에 가상 종료"
                continue
            continue
        if c[i] > hh20[i] and not np.isnan(N[i]):
            if i == t:
                state = "오늘 시작 조건(20일 고가 돌파) 충족 → 다음 거래일 시가에 가상 시작"
                break
            e = o[i + 1]
            pos = {"signal_date": str(d[i]), "entry_date": str(d[i + 1]), "entry": e, "N": N[i], "stop": e - 2 * N[i]}
            # 시작일 당일에도 기준선 점검
            if lo[i + 1] <= pos["stop"]:
                trades.append({**pos, "exit_date": str(d[i + 1]), "exit": min(o[i + 1], pos["stop"]), "how": "위험 관리 기준선 도달"})
                pos = None
    if pos is not None and state == "조건 없음(대기)":
        state = "규칙상 보유 중(가상)"
        out.update(entry_date=pos["entry_date"], entry=pos["entry"], stop=pos["stop"], stop_gap=(c[t] / pos["stop"] - 1) * 100,
                   since_pct=(c[t] / pos["entry"] - 1) * 100)
    elif pos is not None:  # 오늘 종료 조건
        out.update(entry_date=pos["entry_date"], entry=pos["entry"], stop=pos["stop"])
    out["state"] = state
    if trades:
        lt = trades[-1]
        out["last_trade"] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in lt.items()}
        out["last_trade_win"] = bool(lt["exit"] > lt["entry"])
    out["n_trades_window"] = len(trades)
    return out


def _df(field, nd=None):
    def f(x, ctx):
        st = dennis_state(ctx["code"], ctx["as_of"])
        if st.get("error"):
            return None
        val = st.get(field)
        if isinstance(val, (float, np.floating)):
            val = float(val)
            if math.isnan(val) or math.isinf(val):
                return None
        return val
    return f


def _m_den_state(x, ctx):
    st = dennis_state(ctx["code"], ctx["as_of"])
    if st.get("error"):
        return None
    if not st["continuous"]:
        return f"판정 보류: {st['last_jump_date']}에 하루 ±30% 넘는 가격 단절(병합·거래 재개 등)이 있어 최근 120거래일 규칙을 계산하지 않음"
    s = st["state"]
    if st.get("entry_date") and s.startswith("규칙상 보유"):
        s += f" — {st['entry_date']} 시작가 {st['entry']:,.0f}원, 위험 관리 기준선 {st['stop']:,.0f}원(현재가 대비 {st['stop_gap']:.1f}% 위)"
    return s


def _m_den_filter(x, ctx):
    """대상 제외 조건에 걸리면 1, 아니면 0(종가 1,000원 미만·20일 평균 거래대금 1억 원 미만·당일 거래량 0·상·하한가 잠김)."""
    st = dennis_state(ctx["code"], ctx["as_of"])
    if st.get("error"):
        return None
    return 1 if (st["close"] < 1000 or st["tv20_eok"] < 1 or st["volume"] <= 0 or st["limit_lock"]) else 0


def _m_den_filter_text(x, ctx):
    st = dennis_state(ctx["code"], ctx["as_of"])
    if st.get("error"):
        return None
    why = []
    if st["close"] < 1000:
        why.append(f"종가 {st['close']:,.0f}원(1,000원 미만)")
    if st["tv20_eok"] < 1:
        why.append(f"20일 평균 거래대금 {st['tv20_eok']:.2f}억 원(1억 원 미만)")
    if st["volume"] <= 0:
        why.append("기준일 거래량 0(거래정지)")
    if st["limit_lock"]:
        why.append("상·하한가 잠김(고가=저가)이라 규칙대로 체결되기 어려움")
    return "; ".join(why) if why else f"해당 없음(종가 {st['close']:,.0f}원, 20일 평균 거래대금 {st['tv20_eok']:.1f}억 원)"


def _m_last_trade(x, ctx):
    st = dennis_state(ctx["code"], ctx["as_of"])
    lt = st.get("last_trade")
    if not lt:
        return None
    r = (lt["exit"] / lt["entry"] - 1) * 100
    txt = (f"{lt['entry_date']} 시작({lt['entry']:,.0f}원) → {lt['exit_date']} {lt['how']}로 종료({lt['exit']:,.0f}원, 비용 전 {r:+.1f}%)")
    if st.get("last_trade_win"):
        txt += ". 원래 시스템 1이라면 직전 돌파가 이익이었으므로 다음 20일 돌파는 건너뛰고 55일 돌파를 기다림"
    return txt


def _m_market_trend(x, ctx):
    st = _stocks().set_index("code")
    mk = st["market"].get(ctx["code"])
    mk = mk if mk in ("KOSPI", "KOSDAQ") else "KOSPI"
    idx = _index_close(mk)
    idx = idx[idx.index <= ctx["as_of"]]
    if len(idx) < 25:
        return None
    hi = idx.iloc[-21:-1].max()
    lo = idx.iloc[-11:-1].min()
    last = idx.iloc[-1]
    s = "20일 고점 돌파 상태" if last > hi else ("10일 저점 이탈 상태" if last < lo else "20일 범위 안")
    return f"{mk} 지수 {s}(지수 {last:,.2f}, {idx.index[-1]})"


METRICS = {
    # 애스니스
    "asness_universe_cum_pct": _m_universe_cum,
    "asness_in_universe": _m_in_universe,
    "asness_universe_info": _m_universe_info,
    "asness_is_fin": _m_is_fin,
    "asness_fin_label": _m_fin_label,
    "asness_pbr": _af("pbr"),
    "asness_mom_months": _af("mom_months"),
    "asness_mom_2_12": _af("mom_2_12"),
    "asness_value_pct": _af("value_pct"),
    "asness_mom_pct": _af("mom_pct"),
    "asness_combo_pct": _af("combo_pct"),
    "asness_mom7_pct": _af("mom7_pct"),
    "asness_high52_prox": _af("high52_prox"),
    "asness_value_comp_pct": _af("value_comp_pct"),
    "asness_quality_pct": _af("quality_pct"),
    "asness_bab_beta": _af("bab_beta"),
    "asness_beta_pct": _af("beta_pct"),
    "asness_ret1m_pct": _af("ret1m_pct"),
    "asness_value_trap": _m_value_trap,
    "asness_tv20_eok": _af("tv20_eok"),
    # 데니스
    "dennis_state": _m_den_state,
    "dennis_n": _df("N"),
    "dennis_n_pct": _df("N_pct"),
    "dennis_gap20": _df("gap20"),
    "dennis_gap55": _df("gap55"),
    "dennis_gap_exit10": _df("gap_exit10"),
    "dennis_gap_exit20": _df("gap_exit20"),
    "dennis_stop_gap": _df("stop_gap"),
    "dennis_high52": _df("high52"),
    "dennis_excluded": _m_den_filter,
    "dennis_excluded_text": _m_den_filter_text,
    "dennis_last_trade": _m_last_trade,
    "dennis_market_trend": _m_market_trend,
}
