"""근거 도구 (b): 현재 거시 국면 요약 — 달리오식 성장·물가 사분면 + 단기·장기 부채 사이클 지표 (읽기 전용).

도구 이름: macro_regime
- 입력: as_of(YYYY-MM-DD, 선택; 기본 오늘), country(us|kr|both)
- 모든 값은 as_of 시점에 '알 수 있었던' 값만 씀(PIT):
    FRED 수정 지표 → ALFRED 빈티지(realtime_start ≤ as_of 인 최신 판)
    시장 지표·ECOS → 기간 종료일 + 보수적 발표 지연일 ≤ as_of (ECOS는 수정 전 속보치가 아님을 caveat로 표시)
- 출력: JSON(dict). 지표 값·관측 기간·이용 가능일·출처·표본 수 포함. 예측·추천 없음.

사용: python src/macro_regime.py --as-of 2026-12-01 --country both
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd

from dalio_common import MACRO_DIR
from macro_indicators import BY_KEY

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "macro_regime",
        "description": "기준일에 알 수 있었던 미국·한국 거시 지표로 레이 달리오식 '성장·물가 사분면'과 단기(금리·수익률곡선·신용) / "
                       "장기(부채/GDP) 부채 사이클 지표를 요약한다. 각 값에 관측 기간, 공개일, 출처, 표본 수가 붙는다. 예측이 아니다.",
        "parameters": {
            "type": "object",
            "properties": {
                "as_of": {"type": "string", "description": "기준일 YYYY-MM-DD. 생략하면 오늘."},
                "country": {"type": "string", "enum": ["us", "kr", "both"], "description": "기본 both"},
            },
        },
    },
}

HIST_START = pd.Timestamp("2000-01-01")  # 백분위·z 계산 기간 시작
SRC_NAME = {"fred": "FRED/ALFRED (St. Louis Fed)", "ecos": "한국은행 ECOS"}
QUADRANT = {
    ("상승", "상승"): "성장↑·물가↑ (리플레이션/과열 쪽)",
    ("상승", "하락"): "성장↑·물가↓ (디스인플레이션 성장 쪽)",
    ("하락", "상승"): "성장↓·물가↑ (스태그플레이션 쪽)",
    ("하락", "하락"): "성장↓·물가↓ (디플레이션성 둔화 쪽)",
}
CAVEATS = [
    "사분면은 '수준'이 아니라 최근 6개월 '방향'(전년비 증가율의 변화)으로 정한다. 달리오가 말하는 '기대 대비 서프라이즈'는 컨센서스 자료가 없어 재현하지 않았다.",
    "방향 점수는 지표별 6개월 변화를 2000년 이후 같은 변화의 표준편차로 나눈 값의 평균이다. |점수|<0.25면 '보합(약한 신호)'.",
    "ECOS 지표와 FRED 시장 지표는 빈티지가 없어 '기간 종료일 + 발표 지연일' 규칙으로 공개일을 근사했다. ECOS GDP 등 수정되는 값은 현재 수정치라 당시 속보치와 다를 수 있다.",
    "ALFRED 보관 이전 관측치는 첫 보관 판 값을 규칙상 공개일부터 알았다고 근사했다(method=alfred_vintage_approx_first).",
    "거시 국면 요약은 과거 통계 서술이며 자산 가격 예측이나 매수·매도 권유가 아니다.",
]


# ─────────────────────────── PIT 로더 ───────────────────────────
@lru_cache(maxsize=None)
def _raw(key: str) -> pd.DataFrame | None:
    f = MACRO_DIR / f"{key}.csv"
    if not f.exists():
        return None
    df = pd.read_csv(f, encoding="utf-8-sig", parse_dates=["date", "available_from"])
    df["available_to"] = pd.to_datetime(df["available_to"].replace("9999-12-31", "2262-04-11"))
    return df


def pit(key: str, as_of: pd.Timestamp) -> tuple[pd.Series, pd.DataFrame] | tuple[None, None]:
    """as_of에 알 수 있었던 값들(관측일 → 값)과 해당 행 메타."""
    df = _raw(key)
    if df is None:
        return None, None
    d = df[(df.available_from <= as_of) & (df.available_to >= as_of)]
    d = d.sort_values("available_from").groupby("date").tail(1).sort_values("date")
    return d.set_index("date")["value"], d.set_index("date")


def _yoy(s: pd.Series, freq: str) -> pd.Series:
    k = {"M": 12, "Q": 4}[freq]
    s = s.asfreq({"M": "MS", "Q": "QS"}[freq])
    return (s / s.shift(k) - 1) * 100


def _at(s: pd.Series, t: pd.Timestamp):
    s = s.dropna()
    s = s[s.index <= t]
    return (s.index[-1], s.iloc[-1]) if len(s) else (None, np.nan)


def _r(x, n=3):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), n)


def _pct_rank(s: pd.Series, v: float) -> tuple[float | None, int]:
    h = s[s.index >= HIST_START].dropna()
    return (_r((h <= v).mean(), 3), int(len(h))) if len(h) and np.isfinite(v) else (None, int(len(h)))


def _meta(key: str, s: pd.Series, m: pd.DataFrame, obs: pd.Timestamp | None) -> dict:
    ind = BY_KEY[key]
    out = {"key": key, "name": ind.name, "unit": ind.unit, "source": SRC_NAME[ind.src], "series_id": ind.id,
           "obs_period": str(obs.date()) if obs is not None else None}
    if obs is not None:
        out["available_from"] = str(m.at[obs, "available_from"].date())
        out["method"] = m.at[obs, "method"]
    return out


def _momentum(spec: list[tuple[str, str, int]], as_of: pd.Timestamp) -> tuple[list[dict], float | None]:
    """spec: (key, transform[yoy|level|ma3], sign). 6개월 변화를 이력 표준편차로 나눈 z의 평균."""
    items, zs = [], []
    for key, tf, sign in spec:
        s, m = pit(key, as_of)
        if s is None or s.empty:
            items.append({"key": key, "name": BY_KEY[key].name, "status": "데이터 없음(수집 필요)"})
            continue
        freq = BY_KEY[key].freq
        x = _yoy(s, freq) if tf == "yoy" else (s.asfreq("MS").rolling(3).mean() if tf == "ma3" else s.asfreq("MS" if freq == "M" else "QS"))
        x = x.dropna()
        lag = 6 if freq == "M" else 2
        ch = (x - x.shift(lag)).dropna()
        if x.empty or ch.empty:
            continue
        obs, v = x.index[-1], x.iloc[-1]
        c6 = ch.iloc[-1] if ch.index[-1] == obs else np.nan
        sd = ch[ch.index >= HIST_START].std()
        z = sign * c6 / sd if sd and np.isfinite(c6) else np.nan
        if np.isfinite(z):
            zs.append(float(np.clip(z, -3, 3)))
        it = _meta(key, s, m, obs)
        it.update({"measure": {"yoy": "전년비 %", "ma3": "3개월 평균", "level": "수준"}[tf], "value": _r(v),
                   "change_6m": _r(c6), "z_6m_change": _r(z, 2), "sign_used": sign,
                   "n_hist_changes": int((ch.index >= HIST_START).sum())})
        if s.index[-1] > obs:  # 최신 원값은 있으나 1년 전 값이 비어(예: 2025-10 미국 CPI 미발표) 전년비를 못 구한 경우
            it["latest_level_obs"] = str(s.index[-1].date())
            it["note"] = f"{s.index[-1].date()} 값은 공개됐지만 비교 기간 값이 없어 {obs.date()} 기준으로 계산"
        items.append(it)
    return items, (float(np.mean(zs)) if zs else None)


def _direction(score: float | None) -> str:
    if score is None:
        return "판단 불가"
    return "상승" if score > 0.25 else "하락" if score < -0.25 else "보합(약한 신호)"


def _quadrant(g: str, i: str) -> str:
    gk, ik = g[:2], i[:2]
    if (gk, ik) in QUADRANT:
        return QUADRANT[(gk, ik)]
    return f"경계 국면(성장 {g}, 물가 {i})"


def _level(key: str, as_of, months_back=(6, 12, 60)) -> dict | None:
    s, m = pit(key, as_of)
    if s is None or s.empty:
        return {"key": key, "name": BY_KEY[key].name, "status": "데이터 없음(수집 필요)"}
    obs, v = _at(s, as_of)
    out = _meta(key, s, m, obs)
    out["value"] = _r(v)
    for mb in months_back:
        _, pv = _at(s, obs - pd.DateOffset(months=mb))
        out[f"change_{mb}m"] = _r(v - pv)
    out["pct_rank_since_2000"], out["n_hist"] = _pct_rank(s, v)
    return out


def _spread(a: str, b: str, as_of, name: str) -> dict:
    sa, _ = pit(a, as_of)
    sb, _ = pit(b, as_of)
    if sa is None or sb is None:
        return {"name": name, "status": "데이터 없음(수집 필요)"}
    sp = (sa - sb).dropna()
    obs, v = _at(sp, as_of)
    _, p6 = _at(sp, obs - pd.DateOffset(months=6))
    pr, n = _pct_rank(sp, v)
    return {"name": name, "value": _r(v), "obs_period": str(obs.date()), "change_6m": _r(v - p6),
            "pct_rank_since_2000": pr, "n_hist": n, "inputs": [a, b]}


def _yoy_latest(key: str, as_of) -> tuple[float, pd.Timestamp | None]:
    s, _ = pit(key, as_of)
    if s is None or s.empty:
        return np.nan, None
    y = _yoy(s, BY_KEY[key].freq).dropna()
    return (y.iloc[-1], y.index[-1]) if len(y) else (np.nan, None)


def _inverted_months(key: str, as_of, window=24) -> int | None:
    s, _ = pit(key, as_of)
    if s is None or s.empty:
        return None
    mm = s[s.index > as_of - pd.DateOffset(months=window)].resample("MS").mean()
    return int((mm < 0).sum())


def _us(as_of) -> dict:
    g_items, g = _momentum([("us_indpro", "yoy", 1), ("us_payems", "yoy", 1), ("us_unrate", "ma3", -1)], as_of)
    i_items, i = _momentum([("us_core_cpi", "yoy", 1), ("us_cpi", "yoy", 1), ("us_core_pce", "yoy", 1)], as_of)
    gd, idr = _direction(g), _direction(i)
    ffr = _level("us_ffr", as_of)
    core_pce, cp_obs = _yoy_latest("us_core_pce", as_of)
    real_rate = _r(ffr.get("value") - core_pce) if ffr.get("value") is not None and np.isfinite(core_pce) else None
    ng, ng_obs = _yoy_latest("us_ngdp", as_of)
    t10 = _level("us_10y", as_of, (12,))
    rg = _r(t10.get("value") - ng) if t10.get("value") is not None and np.isfinite(ng) else None
    ch12 = ffr.get("change_12m")
    policy = None if ch12 is None else ("인상 국면(12개월 +0.5%p 초과)" if ch12 > 0.5 else "인하 국면(12개월 −0.5%p 미만)" if ch12 < -0.5 else "대체로 유지")
    rgdp, rgdp_obs = _yoy_latest("us_gdp", as_of)
    return {
        "growth_inflation_quadrant": {
            "growth_direction": gd, "growth_score": _r(g, 2), "inflation_direction": idr, "inflation_score": _r(i, 2),
            "quadrant": _quadrant(gd, idr), "growth_inputs": g_items, "inflation_inputs": i_items,
            "levels": {"real_gdp_yoy_pct": _r(rgdp), "real_gdp_obs": str(rgdp_obs.date()) if rgdp_obs is not None else None,
                       "core_pce_yoy_pct": _r(core_pce), "core_pce_obs": str(cp_obs.date()) if cp_obs is not None else None,
                       "fed_target_pct": 2.0},
        },
        "short_term_debt_cycle": {
            "policy_rate": ffr, "policy_stance_12m": policy, "real_policy_rate_vs_core_pce": real_rate,
            "curve_10y_3m": _level("us_10y3m", as_of, (6, 12)), "curve_10y_2y": _level("us_10y2y", as_of, (6, 12)),
            "months_10y3m_inverted_last24": _inverted_months("us_10y3m", as_of),
            "credit_baa_spread": _level("us_baa_spread", as_of, (6, 12)), "credit_hy_oas": _level("us_hy_oas", as_of, (6, 12)),
            "breakeven_10y": _level("us_be10", as_of, (6, 12)), "dollar_broad": _level("us_dollar", as_of, (12,)),
            "m2_yoy_pct": _r(_yoy_latest("us_m2", as_of)[0]),
        },
        "long_term_debt_cycle": {
            "private_credit_to_gdp": _level("us_priv_credit_gdp", as_of, (12, 60)),
            "federal_debt_to_gdp": _level("us_fed_debt_gdp", as_of, (12, 60)),
            "nominal_gdp_yoy_pct": _r(ng), "nominal_gdp_obs": str(ng_obs.date()) if ng_obs is not None else None,
            "ten_year_minus_nominal_growth": rg,
            "note": "10년 금리 − 명목 성장률이 음수면 명목 성장이 금리보다 높아 부채 부담이 줄기 쉬운 환경(달리오의 'r vs g' 관점).",
        },
    }


def _kr(as_of) -> dict:
    g_items, g = _momentum([("kr_ip", "yoy", 1), ("kr_cli_cycle", "level", 1), ("kr_unrate", "ma3", -1)], as_of)
    i_items, i = _momentum([("kr_cpi", "yoy", 1)], as_of)
    gd, idr = _direction(g), _direction(i)
    br = _level("kr_base_rate", as_of)
    cpi, cpi_obs = _yoy_latest("kr_cpi", as_of)
    ch12 = br.get("change_12m")
    policy = None if ch12 is None else ("인상 국면" if ch12 > 0.5 else "인하 국면" if ch12 < -0.5 else "대체로 유지")
    fx = _level("kr_usdkrw", as_of, (12,))
    if fx.get("value") is not None and fx.get("change_12m") is not None:
        fx["change_12m_pct"] = _r(fx["change_12m"] / (fx["value"] - fx["change_12m"]) * 100, 2)
    return {
        "growth_inflation_quadrant": {
            "growth_direction": gd, "growth_score": _r(g, 2), "inflation_direction": idr, "inflation_score": _r(i, 2),
            "quadrant": _quadrant(gd, idr), "growth_inputs": g_items, "inflation_inputs": i_items,
            "levels": {"cpi_yoy_pct": _r(cpi), "cpi_obs": str(cpi_obs.date()) if cpi_obs is not None else None,
                       "bok_target_pct": 2.0, "gdp_qoq_sa_pct": _level("kr_gdp_qoq", as_of, (12,))},
        },
        "short_term_debt_cycle": {
            "policy_rate": br, "policy_stance_12m": policy,
            "real_policy_rate_vs_cpi": _r(br.get("value") - cpi) if br.get("value") is not None and np.isfinite(cpi) else None,
            "curve_ktb10y_3y": _spread("kr_ktb10y", "kr_ktb3y", as_of, "국고채 10년−3년"),
            "credit_aa_minus_ktb3y": _spread("kr_corp_aa3y", "kr_ktb3y", as_of, "회사채 AA- 3년 − 국고채 3년"),
            "usdkrw": fx,
        },
        "long_term_debt_cycle": {
            "private_credit_to_gdp": _level("kr_priv_credit_gdp", as_of, (12, 60)),
            "household_credit_to_gdp": _level("kr_hh_credit_gdp", as_of, (12, 60)),
        },
    }


def _facts(res: dict) -> list[str]:
    f = []
    for c, label in (("us", "미국"), ("kr", "한국")):
        if c not in res:
            continue
        q = res[c]["growth_inflation_quadrant"]
        if q["growth_score"] is None and q["inflation_score"] is None:
            f.append(f"{label}: 성장·물가 지표 데이터가 없어 국면을 판단하지 않음(수집 필요).")
            continue
        f.append(f"{label}: 최근 6개월 성장 방향 {q['growth_direction']}(점수 {q['growth_score']}), 물가 방향 {q['inflation_direction']}"
                 f"(점수 {q['inflation_score']}) → {q['quadrant']}.")
        pr = res[c]["short_term_debt_cycle"]["policy_rate"]
        if pr.get("value") is not None:
            f.append(f"{label} 정책금리 {pr['value']}%({pr['obs_period']} 기준), 12개월 변화 {pr.get('change_12m')}%p "
                     f"→ {res[c]['short_term_debt_cycle']['policy_stance_12m']}.")
    return f


def macro_regime(as_of: str | None = None, country: str = "both") -> dict:
    t = pd.Timestamp(as_of or date.today())
    res: dict = {}
    if country in ("us", "both"):
        res["us"] = _us(t)
    if country in ("kr", "both"):
        res["kr"] = _kr(t)
    have = sorted(p.stem for p in MACRO_DIR.glob("*.csv")) if MACRO_DIR.exists() else []
    return {
        "tool": "macro_regime",
        "as_of": str(t.date()),
        "pit_rule": "각 값은 as_of에 공개돼 있던 판(빈티지)만 사용. available_from = 그 값을 처음 알 수 있었던 날",
        "sources": ["FRED/ALFRED (Federal Reserve Bank of St. Louis), BIS 신용 통계 포함", "한국은행 경제통계시스템(ECOS)"],
        "n_series_collected": len(have),
        **res,
        "facts_ko": _facts(res),
        "caveats": CAVEATS,
        "usage_rule": "거시 국면 서술로만 인용. 자산 가격 예측·매수·매도·목표가 표현 금지.",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of")
    ap.add_argument("--country", default="both", choices=["us", "kr", "both"])
    a = ap.parse_args()
    print(json.dumps(macro_regime(a.as_of, a.country), ensure_ascii=False, indent=1, default=str))
