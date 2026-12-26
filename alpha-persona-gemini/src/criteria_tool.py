"""정량 기준 충족표 도구 kr_criteria_check(투자자, 종목, 기준일).

멘토 제안: 별도 통계 모델 대신 투자자별 명시적 기준선(ROE·부채·PER·낙폭 등)을 고정해 쓴다.
- 기준(기본, v2): data/criteria/{investor}.json. 공통 스키마(persona-criteria/v2)라 투자자별 코드 없이
  evaluate_v2()가 metric·rule·on_missing·not_applicable·summary를 읽어 판정한다. 새 투자자는 JSON만 추가하면 된다.
  v2는 팀 원본 v1에서 build_v2.py로 변환·보강한 별도 파일이며, 기준선 숫자는 v1과 같다.
- 기준(예전, v1): CRITERIA_V2=0이면 팀 브랜치 origin/ai-data의 ai/train/criteria/{buffett,dalio,wood,burry}.json을
  투자자별 어댑터(_buffett 등)로 읽는다. 회귀 비교용으로 남겨 둠.
  (둘 다 팀이 정한 기준선이며 투자자 본인이 제시한 숫자가 아님)
- 계산: 이 코드가 한다. LLM은 결과를 설명만 한다.
- 데이터: 팀 데이터 ai/data/(market/daily_price_*.csv.gz, index_daily.csv.gz, fundamentals/stock_financial.csv.gz,
  stock_metric.csv.gz, market/stocks.csv)를 이 프로젝트의 data/market·data/fundamentals에, v1 기준을 data/criteria/v1에 두고 읽는다
  (위치는 paths.team_path). 파일이 없고 git 저장소 안이면 `git show origin/ai-data:<경로>`로 꺼내 그 자리에 쓴다.
- 시점 규칙(팀 README): 일봉·지수 date ≤ D / 재무 rcept_date ≤ D(같은 연도는 늦은 공시가 정정본, 연결 CFS 우선) / 지표 D 이전 월말(D 당일 포함).
상태 값: 충족 / 부분 / 미충족 / 자료 없음 / 확인 필요(미보유·정성 항목) / 해당 없음(금융업 예외) / 경고 해당·경고 아님(버리 경고 항목).
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO_ROOT as REPO, CRITERIA_DIR, DATA as CACHE, team_path  # noqa: E402  팀 자료는 data/market·fundamentals·criteria/v1
TEAM_BRANCH = os.environ.get("TEAM_DATA_REF", "origin/ai-data")
DEFAULT_AS_OF = "2026-12-01"
TEAM_NOTE = "기준선은 팀이 공개 원칙을 한국 지표로 옮기려고 정한 값이며, 투자자 본인이 직접 제시한 숫자가 아닙니다."
FIN_SECTORS = {"금융"}  # 근거 CSV(GICS식) 업종 이름


# ---------------------------------------------------------------- 팀 데이터 읽기(저장소 밖 캐시)
def team_file(rel: str) -> Path:
    p = team_path(rel)
    if not p.exists():
        # 공유 서버처럼 git 저장소가 없거나 폴더에 쓸 권한이 없으면 꺼내 쓰지 않고 '없음'으로 처리한다(호출하는 쪽이 FileNotFoundError를 다룸)
        if not (REPO / ".git").exists():
            raise FileNotFoundError(f"팀 데이터 {rel} 없음: {p}에 넣으세요")
        try:
            blob = subprocess.run(["git", "-C", str(REPO), "show", f"{TEAM_BRANCH}:{rel}"], capture_output=True, check=True,
                                  timeout=120).stdout
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(p.suffix + ".tmp")
            tmp.write_bytes(blob)
            tmp.replace(p)
        except (OSError, subprocess.SubprocessError) as e:
            raise FileNotFoundError(f"팀 데이터 {rel} 없음: {p}에 넣거나 {TEAM_BRANCH}를 fetch하세요 ({type(e).__name__})")
    return p


@lru_cache(maxsize=None)
def criteria(investor: str) -> dict:
    return json.loads(team_file(f"ai/train/criteria/{investor}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _stocks() -> pd.DataFrame:
    return pd.read_csv(team_file("ai/data/market/stocks.csv"), dtype={"code": str})


@lru_cache(maxsize=None)
def _fin_all(as_of: str) -> pd.DataFrame:
    """rcept_date ≤ D인 연간 재무. (code, year)마다 연결(CFS) 우선, 같은 구분이면 공시일이 늦은 정정본."""
    f = pd.read_csv(team_file("ai/data/fundamentals/stock_financial.csv.gz"), dtype={"code": str})
    f = f[f["rcept_date"] <= as_of].copy()
    f["_cfs"] = (f["fs_div"] == "CFS").astype(int)
    f = f.sort_values(["code", "year", "_cfs", "rcept_date"]).groupby(["code", "year"]).tail(1)
    return f.set_index(["code", "year"]).sort_index()


@lru_cache(maxsize=None)
def _metric_all(as_of: str) -> pd.DataFrame:
    m = pd.read_csv(team_file("ai/data/fundamentals/stock_metric.csv.gz"), dtype={"code": str})
    return m[m["date"] <= as_of]


@lru_cache(maxsize=None)
def _prices(year: int) -> pd.DataFrame:
    try:
        p = pd.read_csv(team_file(f"ai/data/market/daily_price_{year}.csv.gz"), dtype={"code": str},
                        usecols=["code", "date", "close"])
    except FileNotFoundError:
        return pd.DataFrame(columns=["code", "date", "close"])
    return p


def _price_series(code: str, start: str, end: str) -> pd.Series:
    parts = [_prices(y) for y in range(int(start[:4]), int(end[:4]) + 1)]
    p = pd.concat([x[x["code"] == code] for x in parts]) if parts else pd.DataFrame(columns=["date", "close"])
    p = p[(p["date"] > start) & (p["date"] <= end)].sort_values("date")
    return p.set_index("date")["close"].astype(float)


@lru_cache(maxsize=None)
def _index(code: str = "KOSPI") -> pd.Series:
    i = pd.read_csv(team_file("ai/data/market/index_daily.csv.gz"))
    i = i[i["index_code"] == code].sort_values("date")
    return i.set_index("date")["close"].astype(float)


def _one_year_before(d: str) -> str:
    return f"{int(d[:4]) - 1}{d[4:]}"


# ---------------------------------------------------------------- 지표 계산(종목 하나)
def _r(x, nd=2):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return int(round(float(x))) if nd == 0 else round(float(x), nd)


def compute(code: str, as_of: str) -> dict:
    """기준일 D의 지표 묶음. 값이 없으면 None."""
    out: dict = {"code": code}
    # 월말 지표(D 이전 월말, D 당일 포함)
    m = _metric_all(as_of)
    mc = m[m["code"] == code].sort_values("date")
    last = mc.iloc[-1] if len(mc) else None
    out["metric_date"] = None if last is None else last["date"]
    per = None if last is None or pd.isna(last["per"]) else float(last["per"])
    pbr = None if last is None or pd.isna(last["pbr"]) else float(last["pbr"])
    out["per"] = per
    out["pbr"] = pbr if pbr is not None and pbr > 0 else None
    out["roe_approx"] = pbr / per * 100 if (per and per > 0 and pbr and pbr > 0) else None
    out["book_equity"] = float(last["bps"]) * float(last["shares"]) if last is not None and not pd.isna(last["bps"]) and not pd.isna(last["shares"]) else None
    out["marcap"] = None if last is None or pd.isna(last["marcap"]) else float(last["marcap"])
    # 시총 백분위(같은 월말 전 종목)
    if last is not None and out["marcap"]:
        same = m[m["date"] == last["date"]]["marcap"].dropna()
        out["marcap_pct"] = float((same < out["marcap"]).mean() * 100)
    # 연말 값(최근 5개 연말; 해당 연도의 마지막 월말 행)
    ye = mc.assign(year=mc["date"].str[:4].astype(int))
    ye = ye[ye["date"].str[5:7] == "12"].groupby("year").tail(1)
    ye = ye.tail(5)
    out["year_end"] = [{"year": int(r.year), "per": None if pd.isna(r.per) else float(r.per),
                        "pbr": None if pd.isna(r.pbr) else float(r.pbr)} for r in ye.itertuples()]
    # 연간 재무(rcept_date ≤ D)
    f = _fin_all(as_of)
    fin = f.loc[code] if code in f.index.get_level_values(0) else None
    if fin is not None and len(fin):
        y = int(fin.index.max())
        out["fin_year"], out["fin_rcept"], out["fin_div"] = y, fin.loc[y, "rcept_date"], fin.loc[y, "fs_div"]
        rev = lambda yy: float(fin.loc[yy, "revenue"]) if yy in fin.index and not pd.isna(fin.loc[yy, "revenue"]) else None  # noqa: E731
        out["assets"] = None if pd.isna(fin.loc[y, "assets"]) else float(fin.loc[y, "assets"])
        out["revenue"] = rev(y)
        r1, r2, r3 = rev(y - 1), rev(y - 2), rev(y - 3)
        out["rev_growth_1y"] = (out["revenue"] / r1 - 1) * 100 if out["revenue"] and r1 and r1 > 0 else None
        out["rev_change_2y"] = (out["revenue"] / r2 - 1) * 100 if out["revenue"] and r2 and r2 > 0 else None
        out["rev_cagr_3y"] = ((out["revenue"] / r3) ** (1 / 3) - 1) * 100 if out["revenue"] and out["revenue"] > 0 and r3 and r3 > 0 else None
        capex = fin.loc[y, "capex"]
        out["capex_to_revenue"] = abs(float(capex)) / out["revenue"] * 100 if not pd.isna(capex) and out["revenue"] and out["revenue"] > 0 else None
    # 시세(1년 창)
    start = _one_year_before(as_of)
    px = _price_series(code, start, as_of)
    out["price_date"] = px.index[-1] if len(px) else None
    if len(px) >= 120:
        out["drawdown_52w"] = (px.iloc[-1] / px.max() - 1) * 100
        lo, hi = px.min(), px.max()
        out["pos_52w"] = (px.iloc[-1] - lo) / (hi - lo) * 100 if hi > lo else None
        out["mdd_1y"] = float((px / px.cummax() - 1).min() * 100)
        idx = _index("KOSPI")
        idx = idx[(idx.index > start) & (idx.index <= as_of)]
        j = pd.concat([np.log(px).diff(), np.log(idx).diff()], axis=1, join="inner").dropna()
        j.columns = ["s", "k"]
        if len(j) >= 120:
            out["corr_kospi"] = float(j["s"].corr(j["k"]))
            out["beta_kospi"] = float(j["s"].cov(j["k"]) / j["k"].var())
            out["vol_ratio"] = float(j["s"].std() / j["k"].std())
        out["n_days"] = len(px)
    return out


@lru_cache(maxsize=None)
def _sector_rev_growth(as_of: str) -> pd.DataFrame:
    """업종(stocks.csv 업종)별 최근 1년 매출 성장률 분포(W-C1의 '같은 업종 상위 20%'용)."""
    f = _fin_all(as_of).reset_index()
    f = f.sort_values(["code", "year"])
    f["prev"] = f.groupby("code")["revenue"].shift(1)
    f["prev_year"] = f.groupby("code")["year"].shift(1)
    last = f.groupby("code").tail(1)
    last = last[(last["prev_year"] == last["year"] - 1) & (last["prev"] > 0)]
    last = last.assign(g=(last["revenue"] / last["prev"] - 1) * 100)
    return last.merge(_stocks()[["code", "sector"]], on="code", how="left")[["code", "sector", "g"]]


# ---------------------------------------------------------------- 판정 도우미
_OPS = {">=": lambda v, t: v >= t, "<=": lambda v, t: v <= t, ">": lambda v, t: v > t, "<": lambda v, t: v < t}
_OP_KO = {">=": "이상", "<=": "이하", ">": "초과", "<": "미만"}


def _row(cid, label, metric, value, unit, threshold, status, why, source, **extra) -> dict:
    d = {"id": cid, "label": label, "metric": metric, "value": value, "unit": unit, "threshold": threshold, "status": status,
         "why": why, "source": source}
    d.update({k: v for k, v in extra.items() if v is not None})
    return d


def _binary(c: dict, value, unit: str, nd=2, na_reason: str | None = None, cid=None) -> dict:
    """버핏·버리 스키마(key/rule/threshold) 한 항목."""
    th = c["threshold"]
    thr = f"{th}{unit} {_OP_KO[c['rule']]}"
    v = _r(value, nd)
    if v is None:
        st = "자료 없음"
    else:
        st = "충족" if _OPS[c["rule"]](v, th) else "미충족"
    return _row(cid or c.get("id") or c["key"], c["label"], c["metric"], v, unit, thr, st, c.get("why"), c.get("source"),
                na_reason=na_reason if v is None else None)


def _check_needed(c: dict, reason: str, ref: dict | None = None, unit: str = "%") -> dict:
    thr = f"{c['threshold']}{unit} {_OP_KO.get(c.get('rule'), '')}".strip() if c.get("threshold") is not None else None
    return _row(c.get("id") or c["key"], c.get("label") or c.get("name"), c["metric"], None, None, thr, "확인 필요", c.get("why"),
                c.get("source"), na_reason=reason, reference=ref)


def _range_rule(txt: str):
    """'≤ 0.5', '> 0.8', '≥ -30%', '0.5 ~ 0.8', '≤ 2.0배' → (op, a[, b])."""
    t = txt.replace("%", "").replace("배", "").strip()
    m = re.match(r"^(≤|≥|<|>)\s*(-?[\d.]+)$", t)
    if m:
        return m.group(1), float(m.group(2))
    m = re.match(r"^(-?[\d.]+)\s*~\s*(-?[\d.]+)$", t)
    if m:
        return "~", float(m.group(1)), float(m.group(2))
    return None


def _match(rule, v) -> bool:
    if rule is None:
        return False
    op = rule[0]
    if op == "~":
        lo, hi = sorted(rule[1:])
        return lo <= v <= hi
    return {"≤": v <= rule[1], "≥": v >= rule[1], "<": v < rule[1], ">": v > rule[1]}[op]


def _three_way(c: dict, value, unit: str, nd=2) -> dict:
    """달리오 스키마(pass/neutral/fail 텍스트) 한 항목. 순서: pass → fail → neutral."""
    v = _r(value, nd)
    thr = f"충족 {c['pass']} / 부분 {c['neutral']} / 미충족 {c['fail']}"
    if v is None:
        st = "자료 없음"
    elif _match(_range_rule(c["pass"]), v):
        st = "충족"
    elif _match(_range_rule(c["fail"]), v):
        st = "미충족"
    else:
        st = "부분"
    return _row(c["id"], c["name"], c["metric"], v, unit, thr, st, c.get("why"), c.get("source"),
                principle=c.get("principle"))


# ---------------------------------------------------------------- 투자자별 어댑터
def _ref_kr_financials(code: str) -> dict:
    import tools as T
    r = T.kr_financials(code)
    return r.get("metrics", {}) if r.get("found") else {}


def _buffett(x: dict, sector: str | None, code: str) -> list[dict]:
    cr = {c["key"]: c for c in criteria("buffett")["criteria"]}
    fin = sector in FIN_SECTORS
    rows = []
    rows.append(_binary(cr["roe_latest"], x.get("roe_approx"), "%", 1,
                        na_reason="PER이 0 이하이거나 없음(적자·산출 불가)" if x.get("per") is None or (x.get("per") or 0) <= 0 else None))
    ye = x.get("year_end") or []
    roes = [(e["pbr"] / e["per"] * 100) if (e["per"] and e["per"] > 0 and e["pbr"] and e["pbr"] > 0) else None for e in ye]
    years = f"{ye[0]['year']}~{ye[-1]['year']} 연말" if ye else None
    n_hi = sum(1 for r in roes if r is not None and r >= 10) if len(ye) >= 5 else None
    rows.append(_binary(cr["roe_consistency"], n_hi, "회", 0, na_reason=f"연말 지표가 {len(ye)}개뿐(5개 필요)" if len(ye) < 5 else None)
                | ({"period": years} if years else {}))
    n_loss = sum(1 for e in ye if (e["per"] is None or e["per"] <= 0) and e["pbr"]) if len(ye) >= 5 else None
    rows.append(_binary(cr["no_loss_years"], n_loss, "회", 0, na_reason=f"연말 지표가 {len(ye)}개뿐(5개 필요)" if len(ye) < 5 else None)
                | ({"period": years} if years else {}))
    if fin:
        c = cr["leverage"]
        rows.append(_row(c["key"], c["label"], c["metric"], None, "배", f"{c['threshold']}배 이하", "해당 없음", c["why"], c["source"],
                         na_reason=c.get("na_when")))
    else:
        lev = x["assets"] / x["book_equity"] if x.get("assets") and x.get("book_equity") and x["book_equity"] > 0 else None
        rows.append(_binary(cr["leverage"], lev, "배", 2))
    rows.append(_binary(cr["earnings_yield"], x.get("per") if (x.get("per") or 0) > 0 else None, "배", 2,
                        na_reason="PER이 0 이하이거나 없음(적자·산출 불가)"))
    ref = _ref_kr_financials(code)
    roic = ref.get("ROIC 5년 평균(%)")
    fcf = ref.get("FCF 마진 5년 평균(%)")
    rows.append(_check_needed(cr["roic"], "팀 데이터에 순차입금·세율이 없어 이 정의로는 계산하지 않음(" + cr["roic"]["data_status"] + ")",
                              {"kr_financials ROIC 5년 평균(%)": roic, "note": "정의·기간이 달라 판정에 쓰지 않는 참고값"} if roic is not None else None))
    rows.append(_check_needed(cr["fcf_margin"], "영업현금흐름 미수집(" + cr["fcf_margin"]["data_status"] + ")",
                              {"kr_financials FCF 마진 5년 평균(%)": fcf, "note": "기간이 달라 판정에 쓰지 않는 참고값"} if fcf is not None else None))
    rows.append(_check_needed(cr["understandable"], "정성 질문(사용자·사업보고서로 확인)"))
    return rows


def _dalio(x: dict, sector: str | None, code: str) -> list[dict]:
    cr = {c["id"]: c for c in criteria("dalio")["criteria"]}
    rows = [_three_way(cr["D1"], x.get("corr_kospi"), "", 2), _three_way(cr["D2"], x.get("beta_kospi"), "", 2),
            _three_way(cr["D3"], x.get("vol_ratio"), "배", 2), _three_way(cr["D4"], x.get("mdd_1y"), "%", 1)]
    lev = x["assets"] / (x["marcap"] / x["pbr"]) if x.get("assets") and x.get("marcap") and x.get("pbr") else None
    r5 = _three_way(cr["D5"], lev, "배", 2)
    if sector in FIN_SECTORS and lev is not None and lev >= 8:
        r5.update(status="해당 없음", na_reason=cr["D5"].get("exception"))
    rows.append(r5)
    c6 = cr["D6"]
    per, roe = x.get("per"), x.get("roe_approx")
    if per is None or per <= 0:
        st6, v6 = ("미충족" if x.get("pbr") else "자료 없음"), None
    else:
        v6 = _r(roe, 1)
        st6 = "충족" if roe is not None and roe >= 8 else "부분"
    rows.append(_row("D6", c6["name"], c6["metric"], v6, "%", f"충족 {c6['pass']} / 부분 {c6['neutral']} / 미충족 {c6['fail']}", st6,
                     c6.get("why"), c6.get("source"), principle=c6.get("principle"),
                     na_reason="PER 미산출(적자이거나 자료 없음)" if v6 is None else None))
    c7 = cr["D7"]
    rows.append(_row("D7", c7["name"], c7["metric"], sector, None, c7["pass"], "확인 필요", c7.get("why"), c7.get("source"),
                     na_reason="업종 → 국면 분류표가 팀 기준에 없어 판정하지 않음(설명용 항목)"))
    return rows


def _wood(x: dict, sector: str | None, code: str, as_of: str) -> list[dict]:
    doc = criteria("wood")
    cr = {c["id"]: c for c in doc["criteria"]}
    rows = []
    c1 = cr["W-C1"]
    g = x.get("rev_growth_1y")
    ind = _stocks().set_index("code")["sector"].get(code)
    pct = None
    if g is not None and ind is not None:
        peers = _sector_rev_growth(as_of)
        peers = peers[peers["sector"] == ind]["g"]
        if len(peers) >= 5:
            pct = float((peers < g).mean() * 100)
    st1 = "자료 없음" if g is None else ("충족" if g >= 25 or (pct is not None and pct >= 80) else "미충족")
    rows.append(_row("W-C1", c1["name"], c1["metric"], _r(g, 1), "%", c1["rule"], st1, c1.get("why"), c1.get("source"),
                     industry=ind, industry_percentile=_r(pct, 0), principle=c1.get("principle"),
                     period=f"{x.get('fin_year', 0) - 1}→{x.get('fin_year')} 사업연도" if x.get("fin_year") else None))
    c2 = cr["W-C2"]
    v2 = _r(x.get("rev_cagr_3y"), 1)
    rows.append(_row("W-C2", c2["name"], c2["metric"], v2, "%", c2["rule"], "자료 없음" if v2 is None else ("충족" if v2 >= 15 else "미충족"),
                     c2.get("why"), c2.get("source"), principle=c2.get("principle"),
                     period=f"{x.get('fin_year', 0) - 3}→{x.get('fin_year')} 사업연도" if x.get("fin_year") else None))
    c3 = cr["W-C3"]
    rows.append(_row("W-C3", c3["name"], c3["metric"], None, None, c3["rule"], "확인 필요", c3.get("why"), c3.get("source"),
                     principle=c3.get("principle"), na_reason="팀 판단(사업보고서 기반) 표가 팀 데이터에 없어 판정하지 않음"))
    c4 = cr["W-C4"]
    v4 = _r(x.get("capex_to_revenue"), 1)
    rows.append(_row("W-C4", c4["name"], c4["metric"], v4, "%", c4["rule"], "자료 없음" if v4 is None else ("충족" if v4 >= 5 else "미충족"),
                     c4.get("why"), c4.get("source"), principle=c4.get("principle")))
    c5 = cr["W-C5"]
    sw = doc.get("sector_weights_2026Q2") or {}
    w = sw.get(sector) if sector else None
    v5 = None if w is None else round(w * 100, 1)
    st5 = ("미충족" if sector and sw else "자료 없음") if v5 is None else ("충족" if v5 >= 10 else "미충족")
    rows.append(_row("W-C5", c5["name"], c5["metric"], v5 if v5 is not None else (0.0 if st5 == "미충족" else None), "%", c5["rule"], st5,
                     c5.get("why"), c5.get("source"), principle=c5.get("principle"), sector=sector,
                     na_reason=None if v5 is not None else ("2026-Q2 13F에 이 업종 비중이 없음" if st5 == "미충족" else "업종 정보 없음")))
    return rows


def _burry(x: dict, sector: str | None, code: str) -> list[dict]:
    rows = []
    for c in criteria("burry")["criteria"]:
        k, role = c["key"], c.get("role")
        if c.get("data_status") in ("미보유", "질문", "정성") or c.get("rule") == "question":
            rows.append(_check_needed(c, ("영업현금흐름 미수집" if c.get("data_status") == "미보유" else "정성 질문(사용자 확인)")) | {"role": role})
            continue
        val = {"drawdown_52w": x.get("drawdown_52w"), "pbr": x.get("pbr"), "profitable": x.get("per"),
               "marcap_pct": x.get("marcap_pct"), "roe": x.get("roe_approx"), "revenue_growth": x.get("rev_change_2y"),
               "debt_ratio": ((x["assets"] - x["book_equity"]) / x["book_equity"] * 100
                              if x.get("assets") and x.get("book_equity") and x["book_equity"] > 0 else None),
               "pbr_high": x.get("pbr"), "pos_52w": x.get("pos_52w")}.get(k)
        unit = {"drawdown_52w": "%", "pbr": "배", "profitable": "배", "marcap_pct": "%", "roe": "%", "revenue_growth": "%",
                "debt_ratio": "%", "pbr_high": "배", "pos_52w": "%"}.get(k, "")
        if k == "profitable" and val is None and x.get("pbr"):
            r = _row(c["id"], c["label"], c["metric"], None, "배", "0배 초과", "미충족", c.get("why"), c.get("source"),
                     na_reason="PER 없음(적자 또는 미산출)")
        else:
            r = _binary(c, val, unit, 1 if unit == "%" else 2, cid=c["id"])
        if k == "revenue_growth" and x.get("fin_year"):
            r["period"] = f"{x['fin_year'] - 2}→{x['fin_year']} 사업연도"
        if role == "warning" and r["status"] in ("충족", "미충족"):
            r["status"] = "경고 해당" if r["status"] == "충족" else "경고 아님"
        r["role"] = role
        rows.append(r)
    return rows


SUMMARY_RULE = {
    "buffett": lambda rows: f"버핏 기준 {len(rows)}개 중 {sum(r['status'] == '충족' for r in rows)}개 충족",
    "dalio": lambda rows: f"달리오 기준 {len(rows)}개 중 충족 {sum(r['status'] == '충족' for r in rows)}개, 부분 {sum(r['status'] == '부분' for r in rows)}개",
    "wood": lambda rows: f"우드 기준 {len(rows)}개 중 {sum(r['status'] == '충족' for r in rows)}개 충족",
    "burry": lambda rows: f"버리 핵심 기준 3개 중 {sum(r['status'] == '충족' for r in rows if r.get('role') == 'core')}개 충족",
}


def _wood_phrase(n: int) -> str:
    return "우드 기준과 많이 겹침" if n >= 4 else "일부 겹침" if n >= 2 else "겹치는 점이 적음"


# ---------------------------------------------------------------- v2 범용 엔진(criteria_v2/{investor}.json을 읽어 판정)
V2_DIR = CRITERIA_DIR
V2_SCHEMA = "persona-criteria/v2"
UNKNOWN = ("확인 필요", "자료 없음")
INFO_STATUS = "참고"  # rule.type "info": 판정하지 않고 값만 보여 주는 줄(퀀트 페르소나의 보조 지표·상태 설명)


def use_v2() -> bool:
    """기본은 v2. CRITERIA_V2=0이면 예전 v1 경로(팀 원본 JSON + 투자자별 어댑터)를 쓴다(회귀 비교용)."""
    return os.environ.get("CRITERIA_V2", "1") != "0"


@lru_cache(maxsize=None)
def criteria_v2(investor: str) -> dict:
    p = V2_DIR / f"{investor}.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("schema") != V2_SCHEMA or doc.get("persona") != investor:
        raise ValueError(f"{p.name}: schema/persona 불일치")
    return doc


def v2_investors() -> list[str]:
    return sorted(p.stem for p in V2_DIR.glob("*.json"))


def _year_end_roes(x: dict) -> list:
    return [(e["pbr"] / e["per"] * 100) if (e["per"] and e["per"] > 0 and e["pbr"] and e["pbr"] > 0) else None
            for e in (x.get("year_end") or [])]


def _m_year_end_count_roe_ge(x, ctx, min_roe=10, years=5):
    if len(x.get("year_end") or []) < years:
        return None
    return sum(1 for r in _year_end_roes(x) if r is not None and r >= min_roe)


def _m_year_end_loss_count(x, ctx, years=5):
    ye = x.get("year_end") or []
    if len(ye) < years:
        return None
    return sum(1 for e in ye if (e["per"] is None or e["per"] <= 0) and e["pbr"])


def _m_industry_pct(x, ctx):
    g = x.get("rev_growth_1y")
    ind = ctx["industry"]
    if g is None or ind is None:
        return None
    peers = _sector_rev_growth(ctx["as_of"])
    peers = peers[peers["sector"] == ind]["g"]
    return float((peers < g).mean() * 100) if len(peers) >= 5 else None


def _m_sector_weight(x, ctx, table, scale=1):
    sw = (ctx["doc"].get("reference") or {}).get(table) or {}
    w = sw.get(ctx["sector"]) if ctx["sector"] else None
    return None if w is None else w * scale


# 계산식 이름 → 함수(x: compute() 결과, ctx: 종목·기준일·기준 문서). JSON에는 이름만 쓴다.
METRICS = {
    "year_end_count_roe_ge": _m_year_end_count_roe_ge,
    "year_end_loss_count": _m_year_end_loss_count,
    "assets_to_book_equity": lambda x, ctx: (x["assets"] / x["book_equity"]
                                             if x.get("assets") and x.get("book_equity") and x["book_equity"] > 0 else None),
    "assets_to_equity_mcap": lambda x, ctx: (x["assets"] / (x["marcap"] / x["pbr"]) if x.get("assets") and x.get("marcap") and x.get("pbr") else None),
    "debt_ratio_book": lambda x, ctx: ((x["assets"] - x["book_equity"]) / x["book_equity"] * 100
                                       if x.get("assets") and x.get("book_equity") and x["book_equity"] > 0 else None),
    "per_positive": lambda x, ctx: x.get("per") if (x.get("per") or 0) > 0 else None,
    "rev_growth_industry_pct": _m_industry_pct,
    "sector_weight": _m_sector_weight,
    "industry": lambda x, ctx: ctx["industry"],
    "sector": lambda x, ctx: ctx["sector"],
}


import quant_metrics as QM  # noqa: E402  애스니스·데니스(퀀트 페르소나) 계산식
METRICS.update(QM.METRICS)

# compute()가 바로 내는 값(종목에 자료가 없으면 키 자체가 빠질 수 있어 None으로 본다)
BASE_METRICS = {"per", "pbr", "roe_approx", "book_equity", "marcap", "marcap_pct", "assets", "revenue", "rev_growth_1y", "rev_change_2y",
                "rev_cagr_3y", "capex_to_revenue", "drawdown_52w", "pos_52w", "mdd_1y", "corr_kospi", "beta_kospi", "vol_ratio"}


def metric_value(key: str, x: dict, ctx: dict, params: dict | None = None):
    if key in METRICS:
        return METRICS[key](x, ctx, **(params or {}))
    if key in BASE_METRICS:
        return x.get(key)
    raise KeyError(f"알 수 없는 metric: {key}")


def _cmp(v, cond: dict) -> bool:
    if v is None:
        return False
    if "between" in cond:
        lo, hi = cond["between"]
        return lo <= v <= hi
    return _OPS[cond["op"]](v, cond["value"])


def _cond(c: dict, x: dict, ctx: dict, self_value=None) -> bool:
    """조건식: all/any/not, sector_in, present(metric 또는 table:이름), metric+op+value."""
    if "all" in c:
        return all(_cond(s, x, ctx, self_value) for s in c["all"])
    if "any" in c:
        return any(_cond(s, x, ctx, self_value) for s in c["any"])
    if "not" in c:
        return not _cond(c["not"], x, ctx, self_value)
    if "sector_in" in c:
        return ctx["sector"] in c["sector_in"]
    if "present" in c:
        k = c["present"]
        if k.startswith("table:"):
            return bool((ctx["doc"].get("reference") or {}).get(k[6:]))
        return metric_value(k, x, ctx) is not None
    if "metric" in c:
        v = self_value if c["metric"] == "self" else metric_value(c["metric"], x, ctx)
        return _cmp(v, c)
    raise ValueError(f"알 수 없는 조건: {c}")


def _period(spec: str | None, x: dict) -> str | None:
    if not spec:
        return None
    if spec == "year_end":
        ye = x.get("year_end") or []
        return f"{ye[0]['year']}~{ye[-1]['year']} 연말" if ye else None
    if spec.startswith("fin_span:") and x.get("fin_year"):
        n = int(spec.split(":")[1])
        return f"{x['fin_year'] - n}→{x['fin_year']} 사업연도"
    return None


def _judge(rule: dict, v, raw, x, ctx) -> str:
    use = raw if rule.get("_compare") == "raw" else v
    t = rule["type"]
    if t == "threshold":
        return "충족" if _cmp(use, rule) else "미충족"
    if t == "bands":
        if rule.get("pass") and _cmp(use, rule["pass"]):
            return "충족"
        if rule.get("fail") and _cmp(use, rule["fail"]):
            return "미충족"
        return rule.get("else", "부분")
    if t == "any_of":
        for r in rule["rules"]:
            val = metric_value(r["metric"], x, ctx) if "metric" in r else use
            if _cmp(val, r):
                return "충족"
        return "미충족"
    raise ValueError(f"알 수 없는 rule.type: {t}")


def _ref_value(ref: dict | None, code: str):
    if not ref:
        return None
    if ref.get("tool") == "kr_financials":
        val = _ref_kr_financials(code).get(ref["field"])
        return None if val is None else {f"kr_financials {ref['field']}": val, "note": ref.get("note")}
    return None


def evaluate_criterion(c: dict, x: dict, ctx: dict, doc: dict) -> dict:
    """v2 기준 한 항목 → 충족표 한 줄."""
    base = dict(cid=c["id"], label=c["label"], metric=c.get("metric_desc"), threshold=c.get("threshold_text"), why=c.get("why"),
                source="; ".join(c.get("source") or []) or None)
    # role은 역할이 여러 가지인 투자자(버리)만 내보낸다. 모두 core면 생략해 v1 출력·프롬프트 길이를 그대로 둔다.
    multi_role = any(k.get("role") != "core" for k in doc["criteria"])
    extra = {"role": c.get("role") if multi_role else None, "principle": c.get("principles") or None}
    rule = c["rule"]
    if rule["type"] in ("manual", "question"):
        val = metric_value(rule["value_from"], x, ctx) if rule.get("value_from") else None
        row = _row(value=val, unit=None, status="확인 필요", na_reason=rule.get("reason"), reference=_ref_value(rule.get("reference"), ctx["code"]),
                   question=rule.get("question"), **base, **extra)
        return row
    m = c["metric"]
    raw = metric_value(m["key"], x, ctx, m.get("params"))
    v = raw if isinstance(raw, str) else _r(raw, m.get("decimals", 2))
    unit = m.get("unit")
    outputs = {k: (_r(metric_value("rev_growth_industry_pct", x, ctx), 0) if k == "industry_percentile" else metric_value(k, x, ctx))
               for k in m.get("outputs", [])}
    na_reason = None
    na = c.get("not_applicable")
    if na and _cond(na["if"], x, ctx, v):
        status = "해당 없음"
        na_reason = na.get("reason")
        if not na.get("keep_value"):
            v = None
    elif v is None:
        status = "자료 없음"
        for om in c.get("on_missing") or []:
            if "if" not in om or _cond(om["if"], x, ctx):
                status = om.get("status", "자료 없음")
                v = om.get("value", v)
                na_reason = (om.get("reason") or "").format(n_year_end=len(x.get("year_end") or [])) or None
                break
    elif rule["type"] == "info":
        status = INFO_STATUS
    else:
        status = _judge({**rule, "_compare": m.get("compare")}, v, raw, x, ctx)
    role_map = (doc.get("role_status") or {}).get(c.get("role")) or {}
    status = role_map.get(status, status)
    row = _row(value=v, unit=unit, status=status, na_reason=na_reason, period=_period(m.get("period"), x), **outputs, **base, **extra)
    return row


def evaluate_v2(investor: str, x: dict, ctx: dict) -> tuple[list[dict], str, dict]:
    doc = criteria_v2(investor)
    ctx = {**ctx, "doc": doc}
    rows = [evaluate_criterion(c, x, ctx, doc) for c in doc["criteria"]]
    sm = doc["summary"]
    roles = sm.get("count_roles", ["core"])
    counted = [r for r, c in zip(rows, doc["criteria"]) if c.get("role") in roles]
    n_pass = sum(r["status"] == "충족" for r in counted)
    vals = {c["id"]: (r.get("value") if r.get("value") is not None else r["status"]) for r, c in zip(rows, doc["criteria"])}
    summary = sm["template"].format(n=len(counted), v=vals, **{"pass": n_pass, "partial": sum(r["status"] == "부분" for r in counted)})
    n_un = sum(r["status"] in UNKNOWN for r in counted)
    if n_un and sm.get("unknown_suffix"):
        summary += sm["unknown_suffix"].format(unknown=n_un)
    for b in sm.get("bands") or []:
        if n_pass >= b["min_pass"]:
            summary += f" ({b['text']})"
            break
    if sm.get("all_pass_suffix") and counted and n_pass == len(counted):
        summary += sm["all_pass_suffix"]
    return rows, summary, doc


def kr_criteria_check(investor: str, stock: str, as_of: str | None = None) -> dict:
    """투자자별 정량 기준 충족표. 계산은 코드, 판정 규칙·문구는 기준 JSON(v2, 없으면 v1)."""
    import tools as T
    as_of = as_of or DEFAULT_AS_OF
    v2 = use_v2()
    known = v2_investors() if v2 else list(SUMMARY_RULE)
    if investor not in known:
        return {"error": f"알 수 없는 투자자: {investor}"}
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(as_of)):
        return {"error": f"기준일 형식 오류: {as_of} (YYYY-MM-DD)"}
    rs = T.resolve_stock(str(stock))
    if rs is None:  # 근거 CSV 밖 종목은 팀 종목표로
        st = _stocks()
        hit = st[(st["code"] == str(stock)) | (st["name"] == str(stock))]
        if len(hit) != 1:
            return {"found": False, "stock": stock, "message": f"'{stock}'을(를) 종목표에서 찾지 못함. 수치를 추정하지 말 것."}
        rs = {"code": hit.iloc[0]["code"], "name": hit.iloc[0]["name"], "sector": None}
    code, sector = rs["code"], rs.get("sector")
    try:
        x = compute(code, as_of)
        if v2:
            ctx = {"code": code, "sector": sector, "as_of": as_of, "industry": _stocks().set_index("code")["sector"].get(code)}
            rows, summary, doc = evaluate_v2(investor, x, ctx)
        else:
            rows = {"buffett": lambda: _buffett(x, sector, code), "dalio": lambda: _dalio(x, sector, code),
                    "wood": lambda: _wood(x, sector, code, as_of), "burry": lambda: _burry(x, sector, code)}[investor]()
            doc = criteria(investor)
            summary = _summary_v1(investor, rows)
    except FileNotFoundError as e:
        return {"found": False, "stock": stock, "message": str(e)}
    unchecked = [r["label"] for r in rows if r["status"] in UNKNOWN]
    fin_txt = (f"{x['fin_year']} 사업연도({'연결' if x.get('fin_div') == 'CFS' else '별도'}, 공시 {x['fin_rcept']})"
               if x.get("fin_year") else "재무 자료 없음")
    if v2:
        src_criteria = (f"data/criteria/{investor}.json ({doc.get('version')}; 원본 {doc['derived_from']['file']} "
                        f"{doc['derived_from'].get('version')}, {doc['derived_from'].get('ref')})")
    else:
        src_criteria = f"ai/train/criteria/{investor}.json ({doc.get('version')}, 팀 브랜치 ai-data)"
    return {
        "found": True, "investor": investor, "code": code, "name": rs["name"], "sector": sector, "as_of": as_of,
        "data_as_of": {"price": x.get("price_date"), "krx_month_end": x.get("metric_date"), "financial": fin_txt},
        "criteria": rows, "summary": summary, "unchecked": unchecked,
        "note": TEAM_NOTE + " " + (doc.get("note") or "") + " 충족 개수는 기준과 겹치는 정도의 요약일 뿐 투자 판단·순위가 아닙니다.",
        "source": {"criteria": src_criteria,
                   "data": "ai/data/market/daily_price·index_daily, ai/data/fundamentals/stock_financial·stock_metric (팀 브랜치 ai-data)",
                   "rule": "시점 규칙: 일봉·지수 date ≤ 기준일, 재무 rcept_date ≤ 기준일, 지표는 기준일 이전 월말"},
    }


def _summary_v1(investor: str, rows: list[dict]) -> str:
    summary = SUMMARY_RULE[investor](rows)
    n_un = sum(r["status"] in UNKNOWN for r in rows if r.get("role") in (None, "core"))
    if n_un:
        summary += f", 확인 필요·자료 없음 {n_un}개"
    if investor == "wood":
        summary += f" ({_wood_phrase(sum(r['status'] == '충족' for r in rows))})"
    if investor == "burry" and sum(r["status"] == "충족" for r in rows if r.get("role") == "core") == 3:
        summary += " (버리의 과거 공시 행동 패턴과 닮은 편)"
    return summary


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    inv, stk = (sys.argv[1:3] + ["buffett", "005930"])[:2] if len(sys.argv) > 1 else ("buffett", "005930")
    print(json.dumps(kr_criteria_check(inv, stk, sys.argv[3] if len(sys.argv) > 3 else None), ensure_ascii=False, indent=1, default=str))
