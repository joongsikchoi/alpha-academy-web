"""읽기 전용 도구: 저장소의 투자자 모델 결과와 13F 데이터를 조회한다.

모든 도구는 dict를 돌려주며 공통 키를 가진다.
  - source: 읽은 파일(저장소 기준 경로)과 시트/브랜치
  - as_of: 데이터 기준 분기(또는 기준일)
  - note: 해석상 주의(예측 아님 등)
점수(score)·순위(score_pct 등)는 LLM에 넘기지 않는다(서비스 규칙: 화면에는 근거 문장만).
"""
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import ROOT, F13_DIR  # noqa: E402  (경로 설정 한곳)

# "xlsx"는 13F 표를 뽑아 온 원본 엑셀 이름(출처 표기용). 실행 중에는 읽지 않고 data/13f/의 CSV를 읽는다
INVESTORS = {
    "buffett": {"ko": "버핏", "xlsx": "old_워런버핏_데이터.xlsx", "filer": "Berkshire Hathaway"},
    "dalio": {"ko": "달리오", "xlsx": "old_레이달리오_데이터.xlsx", "filer": "Bridgewater Associates"},
    "wood": {"ko": "우드", "xlsx": "old_캐시우드_데이터.xlsx", "filer": "ARK Investment Management"},
    "burry": {"ko": "버리", "xlsx": "old_마이클버리_데이터.xlsx", "filer": "Scion Asset Management"},
}

# 한국 종목 근거: kr_persona_evidence 출력(2026-Q3, 전체 상장사). 열은 sample_output과 호환.
KR_MODEL_FILES = {
    "wood": ["data/evidence/wood_kr_evidence.csv"],
    "burry": ["data/evidence/burry_kr_evidence.csv"],
    "buffett": ["data/evidence/buffett_kr_evidence.csv"],
}
KR_MODEL_QUARTER = "2026-Q3"  # CSV의 base_quarter와 같음(_kr_table에서 다시 확인)
KR_MODEL_INFO = {
    "wood": "미국 13F로 학습한 우드(ARK) '신규 편입' 로지스틱 모델(특징: 매출 규모·매출 성장률·우드 13F 업종 비중)을 한국 종목에 적용",
    "burry": "미국 13F로 학습한 버리(Scion) '신규 편입' 로지스틱 모델(특징: 시가총액·저PBR·저PER·적자 여부·1년 시총 하락)을 한국 종목에 적용",
    "buffett": "버크셔 13F 보유 기업 특성(ROE·ROIC·FCF 마진·자기자본비율의 업종 안 위치)과 비교한 재무 서술. 한국 순위는 '규모 참고 순위 수준'이라 순위·점수는 쓰지 않고 재무 서술만 씀",
}
KR_MEETS_RULE = {
    "wood": "근거 문장이 2개 이상이면 기준 충족",
    "burry": "저PBR·저PER·큰 하락 3조건 모두와 흑자를 만족하면 기준 충족",
    "buffett": "재무 서술 문장만 제공(기준 충족 여부는 판정에 쓰지 않음)",
}

# 13F 변화 구분 → 화면용 표현 ("매수/매도" 표현을 쓰지 않는다)
CHANGE_KO = {
    "NEW": "신규 편입",
    "ADD": "보유 수량 늘림",
    "TRIM": "보유 수량 줄임",
    "EXIT": "전량 처분(이번 13F에서 사라짐)",
    "HOLD": "수량 유지",
    "SPLIT": "주식분할로 수량만 바뀜",
}

COMMON_NOTE = "과거 공시(13F) 행동 사실이며 미래 행동 예측이나 투자 권유가 아님."
INVESTOR_NOTE = {
    "burry": "Scion의 13F는 2025-Q3 공시가 마지막(이후 등록 철회). 2016-Q4~2018-Q3는 수집본에 없음.",
}


def _rel(p: str | Path) -> str:
    return str(Path(p)).replace("\\", "/")


def _r(x, nd=2):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    return round(float(x), nd)


# ---------------------------------------------------------------- 13F (data/13f)
@lru_cache(maxsize=None)
def _sheet(investor: str, kind: str) -> pd.DataFrame:
    info = INVESTORS[investor]
    # 13F 원본 엑셀(old_*_데이터.xlsx)에서 챗봇이 쓰는 시트·열만 뽑은 CSV(data/13f/<투자자>_<종류>.csv.gz)
    # 'NA' 같은 티커가 결측으로 읽히지 않도록 빈 칸만 결측으로 본다
    return pd.read_csv(F13_DIR / f"{investor}_{kind}.csv.gz", keep_default_na=False, na_values=[""],
                       dtype={"분기": str, "티커": str, "종목명(공시)": str, "옵션(PUT/CALL)": str, "변화": str,
                              "SEC 접수번호": str, "기준일": str, "공시일": str})


def _quarter_meta(investor: str, quarter: str) -> dict:
    s = _sheet(investor, "summary")
    row = s[(s["투자자"] == INVESTORS[investor]["ko"]) & (s["분기"] == quarter)]
    if row.empty:
        return {}
    r = row.iloc[0]
    return {"report_date": str(r["기준일"])[:10], "filed_date": str(r["공시일"])[:10],
            "sec_accession": str(r["SEC 접수번호"]), "n_holdings": int(r["종목 수"])}


def _resolve_quarter(df: pd.DataFrame, quarter: str | None) -> tuple[str, list[str]]:
    quarters = sorted(df["분기"].dropna().unique())
    if not quarter or quarter in ("latest", "최근"):
        return quarters[-1], quarters
    q = quarter.upper().replace(" ", "").replace("Q", "-Q").replace("--", "-")
    m = re.match(r"(\d{4})-?Q([1-4])", q)
    q = f"{m.group(1)}-Q{m.group(2)}" if m else quarter
    return q, quarters


NO_13F = {"asness": "애스니스(AQR)의 13F 표는 이 챗봇 자료에 아직 없습니다.", "dennis": "데니스는 13F 공시 자료가 없습니다(개인 트레이더, 1988년 고객 자금 운용 중단)."}


def get_13f_changes(investor: str, quarter: str | None = None, change_types: list[str] | None = None,
                    limit: int = 8) -> dict:
    """특정 분기 13F에서 신규 편입·늘림·줄임·전량 처분한 종목."""
    if investor in NO_13F:
        return {"error": NO_13F[investor]}
    if investor not in INVESTORS:
        return {"error": f"알 수 없는 투자자: {investor}"}
    df = _sheet(investor, "change")
    q, quarters = _resolve_quarter(df, quarter)
    if q not in quarters:
        return {"error": f"{q} 분기 13F가 데이터에 없음", "available_range": f"{quarters[0]} ~ {quarters[-1]}"}
    types = [t.upper() for t in (change_types or ["NEW", "ADD", "TRIM", "EXIT"])]
    d = df[(df["분기"] == q) & (df["변화"].isin(types)) & (df["옵션(PUT/CALL)"].isna())].copy()
    # 영향 크기 순: 직전·이번 비중 중 큰 값
    d["_w"] = d[["직전 비중", "이번 비중"]].max(axis=1)
    out = {}
    for t in types:
        dt = d[d["변화"] == t].sort_values("_w", ascending=False)
        items = []
        for _, r in dt.head(limit).iterrows():
            it = {
                "ticker": None if pd.isna(r["티커"]) else r["티커"],
                "name": r["종목명(공시)"],
                "change": CHANGE_KO.get(t, t),
                "prev_weight_pct": _r(r["직전 비중"] * 100, 2),
                "curr_weight_pct": _r(r["이번 비중"] * 100, 2),
            }
            if t in ("ADD", "TRIM"):
                it["share_count_change_pct"] = _r(r["수량 변화율"] * 100, 1)
            items.append(it)
        out[CHANGE_KO.get(t, t)] = {"count": int(len(dt)), "shown": len(items), "items": items}
    opt = int(((df["분기"] == q) & df["옵션(PUT/CALL)"].notna() & df["변화"].isin(types)).sum())
    return {
        "investor": investor, "filer": INVESTORS[investor]["filer"],
        "as_of_quarter": q, **_quarter_meta(investor, q),
        "latest_quarter_in_data": quarters[-1],
        "changes": out,
        "excluded_option_rows": opt,
        "definition": "share_count_change_pct = 직전 13F 대비 보유 주식 수 변화율(분할 조정, 비중 변화가 아님). prev/curr_weight_pct = 옵션 제외 주식 평가액 합 대비 직전/이번 분기 비중(%). 신규 편입은 직전 비중 0, 전량 처분은 이번 비중 0. 항목은 비중이 큰 순이며 count가 shown보다 크면 일부만 보여준 것.",
        "source": {"file": INVESTORS[investor]["xlsx"], "sheet": f"{INVESTORS[investor]['ko']}_변화",
                   "origin": "SEC EDGAR Form 13F-HR"},
        "note": COMMON_NOTE + " 13F는 분기말 스냅샷이고 최대 45일 뒤 공시되며 미국 롱 포지션만 담김. " + INVESTOR_NOTE.get(investor, ""),
    }


def get_13f_top_holdings(investor: str, quarter: str | None = None, k: int = 10) -> dict:
    """특정 분기 13F 비중 상위 보유 종목."""
    if investor in NO_13F:
        return {"error": NO_13F[investor]}
    if investor not in INVESTORS:
        return {"error": f"알 수 없는 투자자: {investor}"}
    df = _sheet(investor, "hold")
    q, quarters = _resolve_quarter(df, quarter)
    if q not in quarters:
        return {"error": f"{q} 분기 13F가 데이터에 없음", "available_range": f"{quarters[0]} ~ {quarters[-1]}"}
    d = df[(df["분기"] == q) & (df["옵션(PUT/CALL)"].isna())].sort_values("비중", ascending=False).head(k)
    items = [{"rank": i + 1, "ticker": None if pd.isna(r["티커"]) else r["티커"], "name": r["종목명(공시)"],
              "weight_pct": _r(r["비중"] * 100, 2), "value_usd_bn": _r(r["평가액(USD)"] / 1e9, 2)}
             for i, (_, r) in enumerate(d.iterrows())]
    return {
        "investor": investor, "filer": INVESTORS[investor]["filer"],
        "as_of_quarter": q, **_quarter_meta(investor, q), "latest_quarter_in_data": quarters[-1],
        "holdings": items,
        "source": {"file": INVESTORS[investor]["xlsx"], "sheet": f"{INVESTORS[investor]['ko']}_보유",
                   "origin": "SEC EDGAR Form 13F-HR"},
        "note": COMMON_NOTE + " " + INVESTOR_NOTE.get(investor, ""),
    }


# ---------------------------------------------------------------- 한국 종목 (버핏·우드·버리 근거 + 재무 수치)
# 영문 약칭 ↔ 한글 표기(DART corp_name은 '에스케이하이닉스(주)'처럼 한글인 경우가 많다). 질문과 회사명을 같은 규칙으로 바꾼다.
_ALIAS = [("s-oil", "에쓰오일"), ("kt&g", "케이티앤지"), ("naver", "네이버"), ("posco", "포스코"), ("hmm", "에이치엠엠"),
          ("jyp", "제이와이피"), ("bnk", "비엔케이"), ("dgb", "디지비"), ("oci", "오씨아이"), ("bgf", "비지에프"),
          ("kcc", "케이씨씨"), ("sk", "에스케이"), ("kb", "케이비"), ("lg", "엘지"), ("kt", "케이티"), ("cj", "씨제이"),
          ("gs", "지에스"), ("hd", "에이치디"), ("ls", "엘에스"), ("db", "디비"), ("hl", "에이치엘"), ("sm", "에스엠"),
          ("jb", "제이비"), ("nh", "엔에이치"), ("ok", "오케이"), ("dl", "디엘")]


_NICK = {"현대차": "현대자동차", "기아차": "기아", "포스코": "POSCO홀딩스", "KB금융": "KB금융지주", "신한금융": "신한금융지주회사", "신한지주": "신한금융지주회사",
         "삼성화재": "삼성화재해상보험", "현대해상": "현대해상화재보험", "CJ CGV": "씨제이씨지브이", "CGV": "씨제이씨지브이",
         # 다회차 평가(multiturn_eval)에서 못 찾던 이름·흔한 줄임말. 회사명이 '한국전력공사'라 '한국전력'은 부분 일치로도 잡히지 않았다.
         "한국전력": "한국전력공사", "한전": "한국전력공사", "기업은행": "중소기업은행", "IBK기업은행": "중소기업은행",
         "하이닉스": "SK하이닉스", "삼전": "삼성전자", "LG엔솔": "LG에너지솔루션", "엔솔": "LG에너지솔루션",
         "삼성바이오": "삼성바이오로직스", "삼바": "삼성바이오로직스", "포스코홀딩스": "POSCO홀딩스", "하나금융": "하나금융지주",
         "우리금융": "우리금융지주",
         "엔씨소프트": "엔씨", "NC소프트": "엔씨",
         # 새 평가 대화(multiturn_eval_v2) 점검에서 발견: 회사명이 달라 못 찾거나('롯데칠성음료', 'HL만도'),
         # '한전KPS'가 별칭 '한전'(한국전력)에 먼저 걸리던 문제
         "롯데칠성": "롯데칠성음료", "만도": "HL만도", "한전KPS": "한전KPS"}  # 엔씨소프트는 사명 변경으로 DART 회사명이 '(주)엔씨'


def _norm_name(s: str) -> str:
    s = re.sub(r"\(주\)|㈜|주식회사|\s|[·.,'\"]", "", str(s)).lower()
    for a, b in _ALIAS:
        s = s.replace(a, b)
    return s


def _base_quarter(d: pd.DataFrame) -> str:
    if "base_quarter" in d and d["base_quarter"].notna().any():
        return str(d["base_quarter"].dropna().iloc[0])
    return KR_MODEL_QUARTER


@lru_cache(maxsize=None)
def _kr_table(investor: str) -> pd.DataFrame:
    frames = []
    for f in KR_MODEL_FILES[investor]:
        d = pd.read_csv(ROOT / f, dtype={"code": str}, encoding="utf-8-sig")
        d["_file"] = f
        frames.append(d)
    d = pd.concat(frames).drop_duplicates("code").reset_index(drop=True)
    d["code"] = d["code"].str.zfill(6)
    d["_key"] = d["corp_name"].map(_norm_name)
    return d


def _lookup(t: pd.DataFrame, stock: str) -> pd.DataFrame:
    s = str(stock).strip()
    m = re.search(r"(?<![0-9A-Z])([0-9][0-9A-Z]{5})(?![0-9A-Z])", s)
    if m and m.group(1)[:1].isdigit() and sum(c.isdigit() for c in m.group(1)) >= 5:
        return t[t["code"] == m.group(1)]
    s = re.sub(r"\(.*?\)", "", s).strip()
    s = _NICK.get(s.replace(" ", ""), s)
    key = _norm_name(s)
    if not key:
        return t.iloc[0:0]
    hit = t[t["_key"] == key]
    if hit.empty:
        hit = t[t["_key"].str.startswith(key, na=False)]
    if hit.empty and len(key) >= 3:  # 짧은 이름의 부분 일치는 오탐이 많다(예: 토스 → 비스토스)
        hit = t[t["_key"].str.contains(re.escape(key), na=False)]
    if len(hit) > 1:  # '삼성전자' → 보통주처럼 가장 짧은 이름이 하나뿐이면 그것
        hit = hit.assign(_l=hit["_key"].str.len()).sort_values("_l")
        if hit["_l"].iloc[0] < hit["_l"].iloc[1]:
            hit = hit.iloc[:1]
    return hit


def _reasons(r: pd.Series) -> list[str]:
    v = r.get("reasons")
    return [] if v is None or pd.isna(v) else [x.strip() for x in str(v).split(" / ") if x.strip()]


def _kr_row_public(r: pd.Series, investor: str) -> dict:
    out = {"code": r["code"], "name": r["corp_name"], "sector": r["sector"], "reasons": _reasons(r)}
    if investor != "buffett":
        out["meets_criteria"] = bool(r["meets_criteria"])
    if not out["reasons"]:
        out["reasons_note"] = "근거 조건을 하나도 충족하지 않아 근거 문장이 없음(패턴과 거리가 멀다는 단정은 아님)"
    if investor == "buffett" and isinstance(r.get("data_note"), str) and r.get("data_note"):
        out["data_note"] = r["data_note"]
    return out


def kr_stock_pattern_match(investor: str, stock: str) -> dict:
    """한국 종목 하나에 대한 투자자별 근거 문장(우드·버리: 과거 13F 신규 편입 패턴, 버핏: 보유 기업 재무 특성 서술)."""
    if investor not in KR_MODEL_FILES:
        return {"error": f"{investor}의 한국 종목 근거 모델은 없음(버핏·우드·버리만 있음)",
                "hint": "달리오는 macro_regime·dalio_13f_allocation과 kr_financials를 쓸 것"}
    t = _kr_table(investor)
    hit = _lookup(t, stock)
    bq = _base_quarter(t)
    base = {
        "investor": investor, "as_of_quarter": bq,
        "data_as_of": str(t["data_as_of"].iloc[0]) if "data_as_of" in t else None,
        "model": KR_MODEL_INFO[investor], "meets_criteria_rule": KR_MEETS_RULE[investor],
        "limitation_note": str(t["limitation_note"].iloc[0]) if "limitation_note" in t else None,
        "note": "과거 공시 행동 패턴·보유 기업 특성과의 유사성을 설명하는 근거 문장임. 예측·추천이 아니며 한국 종목에 대한 정답 검증은 없음.",
    }
    if hit.empty:
        return {**base, "found": False,
                "message": f"'{stock}'은(는) {bq} 근거 파일(재무·시세 자료가 있는 상장사)에 없음. 자료가 없을 뿐 패턴과 거리가 멀다는 뜻은 아님.",
                "source": {"files": KR_MODEL_FILES[investor]}}
    if len(hit) > 1:
        return {**base, "found": False, "ambiguous": True,
                "candidates": [{"code": r["code"], "name": r["corp_name"]} for _, r in hit.head(5).iterrows()],
                "source": {"files": KR_MODEL_FILES[investor]}}
    r = hit.iloc[0]
    out = {**base, "found": True, **_kr_row_public(r, investor), "source": {"file": r["_file"]}}
    if investor == "wood" and "wood_13f" in r and not pd.isna(r["wood_13f"]):
        out["wood_13f_quarter_used"] = r["wood_13f"]
    return out


def kr_similar_stocks(investor: str, sector: str | None = None, k: int = 5) -> dict:
    """과거 13F 패턴(우드·버리) 또는 재무 특성(버핏)과 닮은 한국 종목 목록(업종 안 비교, 근거 문장만)."""
    if investor not in KR_MODEL_FILES:
        return {"error": f"{investor}의 한국 종목 근거 모델은 없음(버핏·우드·버리만 있음)"}
    d = _kr_table(investor)
    sectors = sorted(d["sector"].dropna().unique())
    if sector:
        d = d[d["sector"] == sector]
        if d.empty:
            return {"error": f"업종 '{sector}' 없음", "available_sectors": sectors}
        d = d.sort_values("sector_score_pct", ascending=False).head(k)  # 내부 정렬에만 사용
    else:  # 업종마다 1개씩(한국 전체 순위는 IT로 쏠림)
        d = d.sort_values("sector_score_pct", ascending=False).drop_duplicates("sector").head(k)
    return {
        "investor": investor, "as_of_quarter": _base_quarter(_kr_table(investor)), "model": KR_MODEL_INFO[investor],
        "sector": sector or "업종별 1개씩", "available_sectors": sectors,
        "stocks": [_kr_row_public(r, investor) for _, r in d.iterrows()],
        "source": {"file": KR_MODEL_FILES[investor][0]},
        "note": "업종 안 비교이며 목록 순서는 순위가 아님. 예측·추천이 아님.",
    }


def _pct(x, nd=1):
    if x is None or pd.isna(x):
        return None
    v = round(float(x) * 100, nd)
    return int(v) if nd == 0 else v


def resolve_stock(stock: str) -> dict | None:
    """종목명·코드 → {code, name, sector}. 세 근거 파일 중 하나라도 있으면 찾는다."""
    for inv in ("buffett", "burry", "wood"):
        hit = _lookup(_kr_table(inv), stock)
        if len(hit) == 1:
            r = hit.iloc[0]
            return {"code": r["code"], "name": r["corp_name"], "sector": r["sector"]}
    return None


FIN_LABEL = {
    "roe_5y_avg_pct": "ROE 5년 평균(%)", "roic_5y_avg_pct": "ROIC 5년 평균(%)", "fcf_margin_5y_avg_pct": "FCF 마진 5년 평균(%)",
    "equity_to_assets_pct": "자기자본비율(%)", "financial_sector": "금융업 여부", "PBR": "PBR(배)", "PER": "PER(배)",
    "PER_note": "PER 비고", "marcap_change_1y_pct": "최근 1년 시가총액 변화율(%)", "latest_year_loss": "최근 연도 적자 여부",
    "revenue_growth_latest_year_pct": "최근 연간 매출 변화율(%)",
}


def kr_financials(stock: str) -> dict:
    """한국 종목의 재무·시세 수치(kr_persona_evidence 2026-Q3 CSV; KRX 2026-09-30, DART 사업연도 ≤ 2025)."""
    b, w, u = _kr_table("buffett"), _kr_table("wood"), _kr_table("burry")
    bq = _base_quarter(b)
    files = [KR_MODEL_FILES[k][0] for k in ("buffett", "burry", "wood")]
    hit = _lookup(b, stock)
    if hit.empty:
        hit = _lookup(u, stock)
    if hit.empty:
        hit = _lookup(w, stock)
    if hit.empty:
        return {"found": False, "stock": stock, "as_of_quarter": bq,
                "message": f"'{stock}'의 재무·시세 자료가 없음(비상장이거나 2026-09-30 KRX 스냅샷·DART 재무에 없는 회사). 수치를 추정하지 말 것.",
                "source": {"files": files}}
    if len(hit) > 1:
        return {"found": False, "ambiguous": True, "as_of_quarter": bq,
                "candidates": [{"code": r["code"], "name": r["corp_name"]} for _, r in hit.head(5).iterrows()]}
    code = hit.iloc[0]["code"]
    rb, ru, rw = b[b["code"] == code], u[u["code"] == code], w[w["code"] == code]
    first = (rb if len(rb) else ru if len(ru) else rw).iloc[0]
    m: dict = {}
    if len(rb):
        r = rb.iloc[0]
        fin = bool(r.get("fin_na") == 1)
        m["roe_5y_avg_pct"] = _pct(r["roe_5y"])
        if not fin:
            m["roic_5y_avg_pct"] = _pct(r["roic_5y"])
            m["fcf_margin_5y_avg_pct"] = _pct(r["fcf_margin_5y"])
        m["equity_to_assets_pct"] = _pct(r["eq_assets"])
        m["financial_sector"] = fin
    if len(ru):
        r = ru.iloc[0]
        m["PBR"] = None if pd.isna(r["PBR"]) or r["PBR"] <= 0 else round(float(r["PBR"]), 2)
        m["PER"] = None if pd.isna(r["PER"]) or r["PER"] <= 0 else round(float(r["PER"]), 1)
        if m["PER"] is None:
            m["PER_note"] = "PER 없음(적자이거나 산출 불가)"
        m["marcap_change_1y_pct"] = _pct(r["mc_1y"], 0)
        if not pd.isna(r["loss"]):
            m["latest_year_loss"] = bool(r["loss"] == 1)
    if len(rw):
        m["revenue_growth_latest_year_pct"] = _pct(rw.iloc[0]["rev_g"], 0)
    m = {k: v for k, v in m.items() if v is not None}
    missing = [FIN_LABEL[k] for k in ("roe_5y_avg_pct", "PBR", "revenue_growth_latest_year_pct") if k not in m]
    m = {FIN_LABEL.get(k, k): v for k, v in m.items()}
    return {
        "found": True, "code": code, "name": first["corp_name"], "sector": first["sector"],
        "as_of_quarter": bq, "data_as_of": "KRX 2026-09-30, DART 접수 2026-09-30까지(사업연도 2025까지)",
        "metrics": m, "missing": missing,
        "definition": "ROE·ROIC는 최근 5개 회계연도 연도별 값의 평균(%), FCF 마진은 5년 합계 잉여현금흐름 ÷ 5년 합계 매출(%). 금융업은 ROIC·FCF 마진을 쓰지 않음. 값은 이미 % 단위이므로 그대로 쓸 것.",
        "not_collected": "지배구조(최대주주·계열), 배당성향, 자사주 소각, 수출 비중, 밸류업 공시, 금리 민감도는 아직 수집하지 않음 → '확인 필요'로 말할 것",
        "source": {"files": files, "origin": "OpenDART 재무 + KRX 시세(kr_persona_evidence, 2026-12-01 생성)"},
        "note": "과거 공시 수치이며 가치 평가·예측이 아님. 연결 재무 우선, 공시 시점 기준(strict).",
    }


# ---------------------------------------------------------------- 버핏 행동 사실
@lru_cache(maxsize=None)
def _buffett_facts() -> dict:
    return json.loads((F13_DIR / "buffett_behavior_facts_v0.2.json").read_text(encoding="utf-8"))


def get_buffett_behavior_facts(topic: str = "position_behavior") -> dict:
    """버핏(버크셔) 13F 행동 패턴 서술 통계(요약 보고서 v0.2 6장)."""
    f = _buffett_facts()
    tables = f["tables"]
    if topic not in tables and topic != "all":
        return {"error": f"알 수 없는 topic: {topic}", "available": list(tables)}
    sel = tables if topic == "all" else {topic: tables[topic]}
    return {
        "investor": "buffett", "as_of_quarter": f["source"]["data_as_of_quarter"],
        "tables": sel, "cannot_say": f["cannot_say"], "limitations": f["limitations"],
        "source": {"file": "data/13f/buffett_behavior_facts_v0.2.json",
                   "original": f"{f['source']['git_ref']}:{f['source']['document']} ({f['source']['section']})",
                   "version": f["source"]["version"], "data_range": f["source"]["data_range"]},
        "note": f["source"]["nature"],
    }


# ---------------------------------------------------------------- 스키마 + 디스패치 (통합 도구 11개 + 정량 기준 충족표 + 선택 rag_search)
PERSONAS = ["buffett", "dalio", "wood", "burry", "asness", "dennis"]  # 13F 표가 있는 투자자는 INVESTORS(앞 네 명)
INV = {"type": "string", "enum": PERSONAS,
       "description": "buffett(워런 버핏), dalio(레이 달리오), wood(캐시 우드), burry(마이클 버리), asness(클리프 애스니스), dennis(리처드 데니스)"}
F13_INV = {"type": "string", "enum": list(INVESTORS), "description": "buffett·dalio·wood·burry(13F 표가 있는 투자자만)"}
KR_INV = {"type": "string", "enum": ["buffett", "wood", "burry"], "description": "buffett(재무 특성 서술), wood·burry(과거 13F 신규 편입 패턴 근거)"}
STOCK = {"type": "string", "description": "한국 종목명(예: SK하이닉스) 또는 6자리 종목코드"}
TOOLS = [
    {"type": "function", "function": {
        "name": "get_principles",
        "description": "투자자의 판단 순서와 단계별 원칙 근거(출처 doc_id), 원칙과 실제 공시 행동의 차이를 조회한다. 모든 질문에 먼저 쓴다.",
        "parameters": {"type": "object", "properties": {"investor": INV}, "required": ["investor"]}}},
    {"type": "function", "function": {
        "name": "kr_financials",
        "description": "한국 상장 종목의 재무·시세 수치(ROE·ROIC·FCF 마진 5년 평균, 자기자본비율, PBR, PER, 1년 시가총액 변화, 최근 매출 변화율)를 조회한다.",
        "parameters": {"type": "object", "properties": {"stock": STOCK}, "required": ["stock"]}}},
    {"type": "function", "function": {
        "name": "kr_stock_pattern_match",
        "description": "한국 종목 하나에 대한 투자자별 근거 문장을 조회한다. 우드·버리는 과거 13F 신규 편입 패턴과 닮은 점, 버핏은 보유 기업 재무 특성(ROE·ROIC·FCF)의 업종 안 위치.",
        "parameters": {"type": "object", "properties": {"investor": KR_INV, "stock": STOCK}, "required": ["investor", "stock"]}}},
    {"type": "function", "function": {
        "name": "kr_similar_stocks",
        "description": "버핏·우드·버리 기준과 닮은 한국 종목들을 업종 안에서 조회한다(순위 아님).",
        "parameters": {"type": "object", "properties": {
            "investor": KR_INV,
            "sector": {"type": "string", "description": "업종 대분류(IT, 헬스케어, 금융, 소재, 산업재, 경기소비재, 필수소비재, 에너지, 유틸리티, 커뮤니케이션, 부동산). 생략 가능"},
            "k": {"type": "integer", "description": "개수(기본 5)"}},
            "required": ["investor"]}}},
    {"type": "function", "function": {
        "name": "kr_market_rules",
        "description": "한국 시장 특유 고려점(재벌 지배구조, 자사주, 저PBR, 금융업, 지주사, 공매도, 13F 근거의 한계 등) 중 종목·질문에 해당하는 규칙을 조회한다.",
        "parameters": {"type": "object", "properties": {
            "investor": INV, "stocks": {"type": "array", "items": {"type": "string"}, "description": "종목명 또는 코드 목록"},
            "question": {"type": "string"}}, "required": ["investor"]}}},
    {"type": "function", "function": {
        "name": "macro_regime",
        "description": "달리오 방식의 거시 국면(미국·한국 성장·물가 방향, 단기·장기 부채 사이클 지표)을 as_of 시점에 공개된 값으로 조회한다.",
        "parameters": {"type": "object", "properties": {
            "as_of": {"type": "string", "description": "YYYY-MM-DD"},
            "country": {"type": "string", "enum": ["us", "kr", "both"]}}, "required": []}}},
    {"type": "function", "function": {
        "name": "dalio_13f_allocation",
        "description": "Bridgewater 13F의 자산군·업종 배분, 한국 ETF 비중, 집중도·회전율을 조회한다.",
        "parameters": {"type": "object", "properties": {
            "as_of": {"type": "string", "description": "YYYY-MM-DD(그 날까지 공시된 최신 분기)"},
            "quarter": {"type": "string", "description": "YYYY-QN"}}, "required": []}}},
    {"type": "function", "function": {
        "name": "dalio_holding_facts",
        "description": "Bridgewater 보유 기업이 같은 분기·업종 미보유 기업보다 재무적으로 어떻게 달랐는지(ROE·자기자본비율 등 서술 통계).",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "get_13f_changes",
        "description": "투자자의 특정 분기 13F 공시에서 신규 편입·보유 수량 늘림·줄임·전량 처분한 미국 종목을 조회한다.",
        "parameters": {"type": "object", "properties": {
            "investor": F13_INV,
            "quarter": {"type": "string", "description": "YYYY-QN 형식. 생략하면 데이터의 최근 분기"},
            "change_types": {"type": "array", "items": {"type": "string", "enum": ["NEW", "ADD", "TRIM", "EXIT"]},
                             "description": "NEW 신규 편입, ADD 늘림, TRIM 줄임, EXIT 전량 처분. 생략하면 전부"},
            "limit": {"type": "integer", "description": "구분별 최대 개수(기본 8)"}},
            "required": ["investor"]}}},
    {"type": "function", "function": {
        "name": "get_13f_top_holdings",
        "description": "투자자의 특정 분기 13F 비중 상위 보유 종목을 조회한다.",
        "parameters": {"type": "object", "properties": {
            "investor": F13_INV,
            "quarter": {"type": "string", "description": "YYYY-QN. 생략하면 최근 분기"},
            "k": {"type": "integer", "description": "개수(기본 10)"}},
            "required": ["investor"]}}},
    {"type": "function", "function": {
        "name": "get_buffett_behavior_facts",
        "description": "워런 버핏(버크셔) 13F 행동 패턴 서술 통계: 늘린/줄인 뒤 다음 분기 행동, 보유 기업 재무 특성(자기자본비율 등), 업종 선호.",
        "parameters": {"type": "object", "properties": {
            "topic": {"type": "string",
                      "enum": ["position_behavior", "holding_financials", "sector_preference", "new_position_financials", "all"],
                      "description": "position_behavior 직전 행동별 다음 분기 행동, holding_financials 보유 기업 재무 특성, sector_preference 업종 선호, new_position_financials 신규 편입 기업 재무, all 전부"}},
            "required": ["topic"]}}},
    {"type": "function", "function": {
        "name": "kr_criteria_check",
        "description": "한국 종목 하나를 투자자별 정량 기준선(팀 설정: ROE·부채·PER·낙폭·베타·매출 성장 등)에 대 보고 기준별 값·기준선·충족/부분/미충족/확인 필요를 돌려준다. 애스니스는 기준일 유니버스 안 가치·모멘텀 순위, 데니스는 기준일 터틀 규칙 상태. 계산은 코드가 한다.",
        "parameters": {"type": "object", "properties": {
            "investor": INV, "stock": STOCK,
            "as_of": {"type": "string", "description": "기준일 YYYY-MM-DD(생략하면 2026-12-01)"}},
            "required": ["investor", "stock"]}}},
]

import method_tools as M  # noqa: E402
from criteria_tool import kr_criteria_check  # noqa: E402

import rag_slot  # noqa: E402  RAG 접합부(팀원 구현을 끼우는 곳). 꺼져 있으면 도구 목록에 넣지 않는다

RAG_TOOL = {"type": "function", "function": {
    "name": "rag_search",
    "description": "투자자 원문·요약 문서를 검색해 관련 단락(doc_id·제목·공개일·본문)을 돌려준다.",
    "parameters": {"type": "object", "properties": {
        "query": {"type": "string", "description": "찾을 내용(한국어 가능)"}, "investor": INV,
        "as_of": {"type": "string", "description": "YYYY-MM-DD. 이 날짜 뒤에 공개된 문서는 제외"},
        "k": {"type": "integer", "description": "개수(기본 5)"}}, "required": ["query", "investor"]}}}
if rag_slot.enabled():
    TOOLS.append(RAG_TOOL)


def rag_search(query: str, investor: str, as_of: str = "2026-12-01", k: int = 5) -> dict:
    return rag_slot.search(query, investor, as_of, k)

REGISTRY = {
    "get_principles": M.get_principles,
    "kr_financials": kr_financials,
    "kr_stock_pattern_match": kr_stock_pattern_match,
    "kr_similar_stocks": kr_similar_stocks,
    "kr_market_rules": M.kr_market_rules,
    "macro_regime": M.macro_regime,
    "dalio_13f_allocation": M.dalio_13f_allocation,
    "dalio_holding_facts": M.dalio_holding_facts,
    "get_13f_changes": get_13f_changes,
    "get_13f_top_holdings": get_13f_top_holdings,
    "get_buffett_behavior_facts": get_buffett_behavior_facts,
    "rag_search": rag_search,
    "kr_criteria_check": kr_criteria_check,
}


def call_tool(name: str, args: dict) -> dict:
    fn = REGISTRY.get(name)
    if fn is None:
        return {"error": f"없는 도구: {name}"}
    try:
        return M.sanitize(fn(**args))
    except TypeError as e:
        return {"error": f"인자 오류: {e}"}
