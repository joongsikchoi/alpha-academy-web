"""방법론·원칙·국장 규칙·달리오 근거 도구 (모두 읽기 전용, 결정적).

- get_principles      : data/methods/specs/{investor}.json의 판단 순서·원칙 근거(doc_id)·원칙-행동 차이
                        + data/summaries/*.yaml(팀 요약)에서 doc_id로 찾은 요약문.
                        임베딩 검색이 아니라 명세가 가리키는 doc_id를 그대로 읽는다.
- kr_market_rules     : data/methods/kr_adjustments.json의 trigger를 종목 업종·이름·PBR·질문으로 판정해 해당 규칙 문장을 돌려줌
- macro_regime        : macro_regime.py 결과를 LLM용으로 줄인 것(핵심 값·관측 기간·공개일만)
- dalio_13f_allocation: dalio_allocation.py 결과(문구 정리만)
- dalio_holding_facts : data/13f/dalio_model_results/describe_held_vs_not.csv (Bridgewater 보유 기업 재무 특성 서술 통계)
- rag_search(선택)    : rag_slot.py 접합부로 옮김(팀원 구현을 끼우면 켜짐)
"""
from __future__ import annotations

import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import METHODS_DIR as METHOD, F13_DIR, SUMMARIES_DIR as SUMMARIES, CONFIG_DIR  # noqa: E402  (경로 설정 한곳)
PROMPTS = CONFIG_DIR / "persona_prompts.json"

INVESTOR_KO = {"buffett": "워런 버핏", "dalio": "레이 달리오", "wood": "캐시 우드", "burry": "마이클 버리",
               "asness": "클리프 애스니스", "dennis": "리처드 데니스"}
SHORT_KO = {"buffett": "버핏", "dalio": "달리오", "wood": "우드", "burry": "버리", "asness": "애스니스", "dennis": "데니스"}


# ---------------------------------------------------------------- 파일 읽기
@lru_cache(maxsize=None)
def spec(investor: str) -> dict:
    return json.loads((METHOD / "specs" / f"{investor}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def template() -> dict:
    return json.loads((METHOD / "answer_template.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def kr_adjustments() -> dict:
    return json.loads((METHOD / "kr_adjustments.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def persona_prompts() -> dict:
    return json.loads(PROMPTS.read_text(encoding="utf-8"))


def _parse_summary_yaml(text: str) -> list[dict]:
    """summaries/*.yaml 전용 최소 파서(리스트 항목, key: value, text: > 접힌 블록). PyYAML 없이 읽기 위함."""
    items, cur, fold_key = [], None, None
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            if fold_key and cur is not None and not line.strip():
                continue
            continue
        if line.startswith("- "):
            cur = {}
            items.append(cur)
            fold_key = None
            line = "  " + line[2:]
        if cur is None:
            continue
        m = re.match(r"^  ([A-Za-z_]+):\s*(.*)$", line)
        if m:
            k, v = m.group(1), m.group(2).strip()
            if v in (">", "|", ">-", "|-"):
                fold_key, cur[k] = k, ""
            else:
                fold_key = None
                cur[k] = v.strip('"').strip("'")
        elif fold_key:
            cur[fold_key] = (cur[fold_key] + " " + line.strip()).strip()
    return items


@lru_cache(maxsize=None)
def summaries() -> dict[str, dict]:
    out = {}
    for f in sorted(SUMMARIES.glob("*.yaml")):
        for it in _parse_summary_yaml(f.read_text(encoding="utf-8")):
            if it.get("doc_id"):
                it["_file"] = f"data/summaries/{f.name}"
                out[it["doc_id"]] = it
    return out


def steps_line(investor: str) -> str:
    return " → ".join(f"{s['order']}) {s['name']}" for s in spec(investor)["steps"])


# ---------------------------------------------------------------- 문구 정리(도구 결과 안의 금지어가 답변으로 옮겨지지 않게)
# "적정 가격"(fair price)은 원칙 문장에도 나오지만 금지 표현 F-03(적정가)에 걸리므로 같은 뜻의 "합리적인 가격"으로 바꾼다.
_SANITIZE = [("전량 매도", "전량 처분"), ("매도", "처분"), ("매수", "편입"), ("적정 가격", "합리적인 가격"), ("적정가격", "합리적인 가격"), ("방향 점수", "방향 지표")]


def sanitize(obj):
    if isinstance(obj, str):
        obj = obj.replace("공매도", "\x00")  # 제도 이름 '공매도'는 그대로 둔다('공처분'이 되지 않게)
        for a, b in _SANITIZE:
            obj = obj.replace(a, b)
        obj = obj.replace("\x00", "공매도")
        return re.sub(r"\s*\(점수 [-0-9.]+\)", "", obj)  # 거시 방향 점수는 내부 값(서비스 규칙: 점수 노출 금지)
    if isinstance(obj, dict):
        obj = {k: v for k, v in obj.items() if not k.endswith("_score")}
    if isinstance(obj, list):
        return [sanitize(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items() if k != "usage_rule"}
    return obj


# ---------------------------------------------------------------- 원칙
def get_principles(investor: str, step: str | None = None) -> dict:
    """투자자의 판단 순서, 단계별 원칙 근거(doc_id), 원칙과 실제 공시 행동의 차이."""
    if investor not in INVESTOR_KO:
        return {"error": f"알 수 없는 투자자: {investor}"}
    s = spec(investor)
    summ = summaries()
    steps, cited = [], []
    for st in s["steps"]:
        if step and step not in (st["id"], st["name"]):
            continue
        ev = []
        for c in st["criteria"]:
            for e in c.get("evidence", []):
                if e.get("knowledge_type") != "principle" or not e.get("rag_doc_id"):
                    continue  # '출처 필요' 주장은 인용하지 않음
                label = "요약" if "팀 요약" in str(e.get("source_status")) else "원문 확인"
                ev.append({"claim": e["claim"], "source": e["source"], "doc_id": e["rag_doc_id"], "source_kind": label})
                cited.append(e["rag_doc_id"])
        links = [{"finding": b["finding"], "effect": b.get("effect"), "kind": b.get("knowledge_type")}
                 for c in st["criteria"] for b in c.get("behavior_link", [])
                 if b.get("knowledge_type") in ("observed_action", "model_inference")][:2]
        steps.append({"order": st["order"], "id": st["id"], "name": st["name"], "question": st.get("question"),
                      "principles": ev, "behavior_links": links,
                      "missing_data_rule": next((c.get("missing_data") for c in st["criteria"] if c.get("missing_data")), None)})
    docs = []
    for d in dict.fromkeys(cited):
        if d in summ:
            it = summ[d]
            docs.append({"doc_id": d, "title": it.get("title"), "published_at": it.get("published_at"),
                         "kind": "팀 요약(reviewed: false)" if it.get("reviewed", "false") != "true" else "요약",
                         "text": it.get("text", "")[:700]})
    # 명세에 직접 인용되지 않은 같은 투자자 요약도 제목·핵심만 붙인다(원칙 설명 질문용)
    extra = [{"doc_id": k, "title": v.get("title"), "published_at": v.get("published_at"), "kind": "팀 요약(reviewed: false)",
              "text": v.get("text", "")[:500]}
             for k, v in summ.items() if v.get("investor") == investor and k not in cited]
    return {
        "investor": investor, "name_ko": INVESTOR_KO[investor],
        "scope": s.get("scope"), "narration": s.get("narration"),
        "steps_in_order": steps_line(investor),
        "steps": steps,
        "principle_vs_behavior": [{"id": p.get("id"), "how_to_say": p.get("how_to_say"),
                                   "behavior": p.get("behavior")}
                                  for p in s.get("principle_vs_behavior", [])],
        "summary_docs": docs + extra,
        "not_supported": s.get("not_supported"),
        "source": {"spec": f"data/methods/specs/{investor}.json (v{s.get('spec_version')})",
                   "summaries": "data/summaries/*.yaml"},
        "note": "원칙(principle)은 공개 서한·저서·팀 요약에서 온 것이고, behavior_links·principle_vs_behavior는 13F 서술 통계·모델 추론이다. 둘을 섞지 말 것.",
    }


# ---------------------------------------------------------------- 국장 규칙
_CYCLICAL_SECTORS = {"IT", "경기소비재", "소재", "산업재", "에너지"}
_RULE_WORDS = {
    "KR-02": r"자사주|주주환원|소각",
    "KR-03": r"배당|밸류업|주주환원|지배구조|상법",
    "KR-10": r"공매도|숏|하락 베팅|하락에 베팅|CDS|신용부도|풋옵션|PUT|빅쇼트",
    "KR-04": r"환율|수출|경기|업황",
}


GENERAL_SKIP = {"KR-08", "KR-09", "KR-11"}


def _general_say(say: str) -> str:
    """종목 없이 일반 고려점으로 쓸 때 '이 업종은'·'이 종목은'처럼 특정 대상을 가리키는 말을 일반 표현으로 바꾼다."""
    return say.replace("이 업종은", "경기·업황에 민감한 업종은").replace("이 종목은", "해당 종목은").replace("이 회사는", "해당 회사는")  # 특정 종목 수치·우선주·'이 한국 종목' 문장이라 방식 설명(general)에는 맞지 않음


def kr_market_rules(investor: str, stocks: list[str] | None = None, question: str = "", used_13f: bool = True,
                    general: bool = False) -> dict:
    """한국 시장 특유 고려점(kr_adjustments.json)을 종목 업종·이름·PBR·질문으로 판정한다.
    general=True: 종목 없는 '투자 방식' 질문용. 이 투자자 단계에 걸린 공통 규칙을 일반 설명으로 모두 돌려주고,
    작성 지시문인 투자자별 규칙(investor_rules)은 넣지 않는다(답에 지시문이 그대로 옮겨지는 문제 방지)."""
    from tools import kr_financials  # 순환 import 방지
    adj = kr_adjustments()
    common = {r["id"]: r for r in adj["common_rules"]}
    if general:
        rules = [{"id": r["id"], "name": r["name"], "why_applied": "투자 방식을 한국 시장에 옮길 때의 일반 고려점", "say": _general_say(r["say"]),
                  "step": (r.get("applies_to_steps") or {}).get(investor)}
                 for r in adj["common_rules"] if investor in (r.get("applies_to_steps") or {}) and r["id"] not in GENERAL_SKIP]
        return {"investor": investor, "stocks": [], "rules": rules, "investor_rules": [], "how_to_apply": adj["how_to_apply"],
                "source": {"file": "data/methods/kr_adjustments.json", "version": adj.get("spec_version")}}
    hits: dict[str, str] = {}
    facts = []
    for st in stocks or []:
        f = kr_financials(st)
        if not f.get("found"):
            continue
        name, sector, mm = f["name"], f["sector"], f["metrics"]
        m = {"PBR": mm.get("PBR(배)"), "financial_sector": mm.get("금융업 여부")}  # kr_financials는 한국어 라벨 키를 씀
        facts.append({"code": f["code"], "name": name, "sector": sector, "PBR": m.get("PBR")})
        hits["KR-08"] = "재무 수치 인용"
        if sector in _CYCLICAL_SECTORS:
            hits["KR-04"] = f"{name} 업종 {sector}"
        if m.get("PBR") is not None and m["PBR"] < 1:
            hits["KR-05"] = f"{name} PBR {m['PBR']}"
            hits["KR-03"] = "저PBR"
        if sector == "금융" or m.get("financial_sector"):
            hits["KR-06"] = f"{name} 금융업"
        if re.search(r"홀딩스|지주", name):
            hits["KR-07"] = f"{name} 회사명"
        if re.search(r"우[B]?\(?주?\)?$|우선주", re.sub(r"\(주\)", "", name)):
            hits["KR-09"] = f"{name} 우선주"
        hits.setdefault("KR-01", "기업집단 소속 여부 미수집 → 확인 필요 문장으로만")
    for rid, pat in _RULE_WORDS.items():
        if re.search(pat, question):
            hits.setdefault(rid, "질문에 해당 단어")
    if re.search(r"우선주|[가-힣A-Z]우B?(?=[은는이가을를과와의\s,(]|$)", question):
        hits.setdefault("KR-09", "질문에 우선주")
    if re.search(r"저PBR|PBR|가치주|싸", question):
        hits.setdefault("KR-05", "질문에 저PBR·가치")
    if used_13f and investor not in ("asness", "dennis"):  # 두 사람은 13F 자료를 쓰지 않는다
        hits["KR-11"] = "13F 근거 사용"
    if investor == "buffett" and re.search(r"포스코|POSCO|철강|한국 주식을 (가진|보유)|한국 (종목|주식).{0,6}(보유|가진)", question):
        hits.setdefault("KR-BUF-3", "포스코·한국 보유 이력 질문")
    rules = []
    for rid in sorted(hits):
        if rid not in common:
            continue
        if investor in ("asness", "dennis") and investor not in (common[rid].get("applies_to_steps") or {}):
            continue  # 두 퀀트 페르소나는 자기 단계에 걸린 공통 규칙만(예: 데니스에게 금융업 재무 지표 규칙은 무관)
        r = common[rid]
        say = r["say"]
        if rid == "KR-01":
            say = "기업집단(재벌) 계열 여부와 최대주주 구조는 아직 수집하지 않아 확인이 필요합니다. " + say
        rules.append({"id": rid, "name": r["name"], "why_applied": hits[rid], "say": say,
                      "step": (r.get("applies_to_steps") or {}).get(investor)})
    inv_rules = []
    for r in adj["investor_rules"].get(investor, []):
        trig = r.get("trigger", "")
        ref = re.findall(r"KR-\d\d", trig)
        if r["id"] in hits or (ref and any(x in hits for x in ref)) or "전부" in trig or (investor == "wood" and "kr_stock_pattern_match" in trig and stocks):
            inv_rules.append({"id": r["id"], "say": r.get("say") or r["rule"]})
        elif investor == "dalio" and "환율" in trig and re.search("환율", question):
            inv_rules.append({"id": r["id"], "say": r.get("say") or r["rule"]})
    return {"investor": investor, "stocks": facts, "rules": rules, "investor_rules": inv_rules,
            "how_to_apply": adj["how_to_apply"],
            "source": {"file": "data/methods/kr_adjustments.json", "version": adj.get("spec_version")}}


# ---------------------------------------------------------------- 달리오
@lru_cache(maxsize=None)
def _dalio():
    import dalio_allocation as a  # noqa: E402
    import macro_regime as m  # noqa: E402
    return a, m


def _slim(x: dict, keys=("name", "value", "unit", "measure", "obs_period", "available_from", "change_6m", "change_12m", "status")) -> dict:
    return {k: x[k] for k in keys if k in x and x[k] is not None}


def macro_regime(as_of: str | None = None, country: str = "both") -> dict:
    """성장·물가 국면과 부채 사이클 지표(미국 FRED/ALFRED, 한국 BIS 신용; 한국 ECOS 지표는 미수집)."""
    _, m = _dalio()
    r = m.macro_regime(as_of=as_of, country=country)
    out = {"as_of": r.get("as_of"), "pit_rule": r.get("pit_rule")}
    for c in ("us", "kr"):
        if c not in r:
            continue
        g = r[c]
        q = g.get("growth_inflation_quadrant", {})
        part = {"quadrant": q.get("quadrant"), "growth_direction": q.get("growth_direction"),
                "inflation_direction": q.get("inflation_direction"),
                "growth_inputs": [_slim(x) for x in q.get("growth_inputs", [])],
                "inflation_inputs": [_slim(x) for x in q.get("inflation_inputs", [])],
                "levels": {k: (_slim(v) if isinstance(v, dict) else v) for k, v in (q.get("levels") or {}).items()}}
        st = g.get("short_term_debt_cycle", {})
        part["short_term_debt_cycle"] = {k: (_slim(v) if isinstance(v, dict) else v) for k, v in st.items()}
        lt = g.get("long_term_debt_cycle", {})
        part["long_term_debt_cycle"] = {k: (_slim(v) if isinstance(v, dict) else v) for k, v in lt.items()}
        out[c] = part
    out["facts_ko"] = r.get("facts_ko")
    out["caveats"] = r.get("caveats")
    out["as_of_quarter"] = None
    out["source"] = {"tool": "src/macro_regime.py", "data": "data/macro/*.csv",
                     "origin": r.get("sources")}
    out["note"] = "거시 국면 서술이며 자산 가격·환율 예측이 아님. 한국 성장·물가·금리·환율(ECOS)은 아직 수집하지 않아 '판단 불가'."
    out.pop("as_of_quarter")
    return sanitize(out)


def dalio_13f_allocation(as_of: str | None = None, quarter: str | None = None) -> dict:
    """Bridgewater 13F 자산군·업종 배분, 집중도·회전율 서술 통계."""
    a, _ = _dalio()
    r = a.dalio_13f_allocation(as_of=as_of, quarter=quarter)
    if isinstance(r, dict) and r.get("quarter"):
        r["as_of_quarter"] = r["quarter"]
    r["note_ko"] = "과거 공시 사실. 2022년 이후 보유는 Bridgewater 회사의 판단이며 달리오 개인 판단과 같지 않을 수 있음."
    return sanitize(r)


def dalio_holding_facts() -> dict:
    """Bridgewater 보유 기업이 같은 분기·업종의 미보유 기업과 재무적으로 어떻게 달랐는지(서술 통계, 백분위 차이)."""
    d = pd.read_csv(F13_DIR / "dalio_model_results" / "describe_held_vs_not.csv", encoding="utf-8-sig")
    label = {"roe_5y_sp": "ROE 5년 평균", "roe_5y_sd_sp": "ROE 5년 변동성", "opm_5y_sp": "영업이익률 5년 평균",
             "rev_cagr_5y_sp": "매출 5년 성장률", "eq_assets_sp": "자기자본비율", "ey_flt_sp": "이익수익률",
             "fcf_yield_flt_sp": "FCF 수익률", "div_years5_sp": "최근 5년 배당 연수", "lflt_pit_sp": "유동 시가총액(규모)"}
    rows = [{"metric": label.get(r.feature, r.feature),
             "held_minus_not_pct_points": round(r.held_minus_not_pct_pts * 100, 1),
             "ci90_pct_points": [round(r.ci90_lo * 100, 1), round(r.ci90_hi * 100, 1)],
             "n_quarters": int(r.n_quarters), "n_held_companies": int(r.n_held_companies)} for r in d.itertuples()]
    return {"investor": "dalio", "rows": rows,
            "definition": "같은 분기·업종 안 백분위(0~100)에서 보유 기업 평균 − 미보유 기업 평균(%p). 90% 구간은 분기 블록 부트스트랩.",
            "source": {"file": "data/13f/dalio_model_results/describe_held_vs_not.csv"},
            "note": "서술 통계이며 인과가 아님. 이 특성으로 신규 편입을 예측하는 모델은 규모·업종 기준선을 넘지 못했음(docs/dalio_model_protocol.md)."}
