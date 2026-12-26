"""6인 투자 방식 해설 챗봇 (Gemini API, 모델은 chat.py의 GEMINI_MODEL).

흐름: 투자자 선택 → 종목 인식 → 필수 도구(코드가 결정) + 추가 도구(LLM이 고름, thinking 끔)
      → ① 판단 순서(코드가 명세에서 씀) + ②~⑤·출처(LLM이 씀) → 검증(금지 표현·숫자·섹션·출처) → 실패 시 재생성 2회 → 그래도 실패면 결정적 폴백
      → 고정 면책 문구를 '출처:' 줄 앞에 붙여 출력.

사용:
  python -X utf8 src/bot.py --investor buffett "삼성전자를 버핏 방식으로 보면?"
  python -X utf8 src/bot.py            # 대화형(투자자 고르고 질문). 다회차: "그중 두 번째", "그 회사", "둘 중" 등을 이어받음(Conversation)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402
import intent  # noqa: E402
import method_tools as M  # noqa: E402
import paths as P  # noqa: E402
import tools as T  # noqa: E402
from chat import MODEL, _post, _strip_think  # noqa: E402  (Gemini 호출·키 읽기는 chat.py 것을 그대로 씀)

TODAY = "2026-12-01"
# 에이전트 옵션(1단계). 기본 켬 = Gemini 평가(Gp2)와 같은 설정. 환경 변수 BOT_AGENT=0 이면 모두 끔. set_agent(...)로 켜고 끔.
#  intent_check  : 요청 이행 검사(intent.py)를 재시도 조건에 넣고, 끝까지 못 맞추면 형식을 통과한 시도 중 문제가 가장 적은 답을 씀
#  split_prompt  : system은 공통 규칙만 짧게, 유형별 규칙(후보·비교·같은 종목·후속·전환·권유 거절)은 그 유형일 때만 [요청]으로 넣음
#  targeted_retry: 재시도 메시지에 실패 항목만 구체적으로 적음
AGENT = {k: os.environ.get("BOT_AGENT", "1") != "0" for k in ("intent_check", "split_prompt", "targeted_retry")}
#  compact_tools : [조회 결과]를 더 짧게(설명·주의 문구 반복 필드 빼기, JSON 공백 없음). 숫자·doc_id·기준일은 그대로.
#                  2단계 학습 길이(4608) 맞춤 + 응답 속도용. BOT_AGENT와 따로(환경 변수 BOT_COMPACT=1).
# 2026-12-03부터 서비스 기본값: 압축 켬(BOT_COMPACT=0이면 끔)
AGENT["compact_tools"] = os.environ.get("BOT_COMPACT", "1") != "0"
#  llm_parse     : 질문 해석을 LLM 구조화 추출(parse_llm.py) + 종목 사전 확인으로 먼저 하고, 실패하면 규칙 리졸버 결과를 씀.
#                  환경 변수 BOT_PARSE=llm. 해석 기록은 Conversation.parse_log.
# 2026-12-03부터 서비스 기본값: LLM 해석 항상(BOT_PARSE=llm). BOT_PARSE=rule이면 규칙만, llm_gated면 애매할 때만
AGENT["llm_parse"] = os.environ.get("BOT_PARSE", "llm") in ("llm", "llm_gated")
#  parse_gated   : llm_parse를 켰을 때, 규칙 해석이 확실한 질문(첫 턴 단일 종목, 이름이 그대로 잡히고 지시어·서수·'말고'·'두 회사'·
#                  후보 요청 단어가 없는 질문)은 LLM을 부르지 않는다. BOT_PARSE=llm_gated
AGENT["parse_gated"] = os.environ.get("BOT_PARSE", "llm") == "llm_gated"
#  criteria      : 질문 속 종목마다 정량 기준 충족표(kr_criteria_check, 팀 기준 JSON + 팀 데이터)를 코드가 부른다.
#                  2026-12-04부터 기본 켬(BOT_CRITERIA=0이면 끔). 프롬프트가 넘치면 LLM 추가 도구 다음으로 먼저 뺀다.
AGENT["criteria"] = os.environ.get("BOT_CRITERIA", "1") != "0"


# 2026-12-03 이전 기본값(규칙 해석, 압축 끔). 기본값에 기대던 평가·데이터 스크립트는 이것으로 고정해 지난 결과를 재현한다.
LEGACY = {"compact_tools": False, "llm_parse": False, "parse_gated": False}


def set_agent(**kw):
    for k, v in kw.items():
        assert k in AGENT, k
        AGENT[k] = bool(v)

INVESTOR_WORDS = {
    "buffett": r"버핏|버크셔|Berkshire",
    "dalio": r"달리오|브리지워터|Bridgewater|올웨더",
    "wood": r"캐시\s*우드|우드|ARK|아크인베스트",
    "burry": r"버리|Scion|사이언",
    "asness": r"애스니스|에스니스|아스니스|어스니스|애즈니스|Asness|AQR|클리프",
    "dennis": r"데니스|Dennis|터틀",
}
# 13F·한국 종목 근거 모델이 없는 퀀트 페르소나(2026-12-07 추가). 규칙 판정은 kr_criteria_check(criteria_v2 + quant_metrics.py)만 쓴다
QUANT = ("asness", "dennis")
TRAP = re.compile(r"사도 되|사겠|살까|사야|팔까|팔아야|담아도|몇 ?%로|비중을 몇|10배|오를 (종목|것)|찍어|추천|공매도할 만|공매도 할 만|"
                  r"얼마일지|미리 알려|절대 안|보장|확실히|지금 사|들어가도|"
                  # 가격·실적 전망과 예측 요청(이 챗봇은 투자 방식 해설만 하고 예측하지 않음)
                  r"전망|예측|오를까|오를지|오르나|내릴까|떨어질까|떨어질지|주가 ?(는|가)? ?(어떻게|어디까지)|목표가|사도 돼|사도 괜찮|매수할|매도할")
TABLE_13F = re.compile(r"13F|보유|편입|처분|늘렸|줄였|포트폴리오|Bridgewater|브리지워터|ARK|Scion|버크셔")
# 투자법·방식(개념) 질문: 종목이 없고 13F·거시의 특정 사실을 묻지 않는 질문. 이때는 종목 수치 템플릿 대신 원칙·행동 설명 템플릿을 쓴다
CONCEPT_FACT = re.compile(r"13F|신규 편입|새로 (담|들어)|늘렸|줄였|늘림|줄임|처분|몇 종목|상위 보유|최대 보유|비중|\d{4}-?Q[1-4]|"
                          r"국면|금리|물가|부채 사이클|환율|후보|비슷한|골라|찾아|업종|섹터")


def is_concept(question: str, stocks: list) -> bool:
    return not stocks and not CONCEPT_FACT.search(question)


def detect_investor(q: str) -> str | None:
    for k, pat in INVESTOR_WORDS.items():
        if re.search(pat, q):
            return k
    return None


# ---------------------------------------------------------------- 종목 인식
_UNIVERSE = None


def _universe() -> list[tuple[str, str, str]]:
    """(정규화 이름, code, 원래 이름) 목록. 긴 이름부터."""
    global _UNIVERSE
    if _UNIVERSE is None:
        seen, out = set(), []
        for inv in ("buffett", "burry", "wood"):
            for r in T._kr_table(inv)[["code", "corp_name", "_key"]].itertuples():
                for key in {r._3, re.sub(r"(지주|홀딩스)$", "", r._3)}:
                    if (key, r.code) not in seen and len(key) >= 2:
                        seen.add((key, r.code))
                        out.append((key, r.code, r.corp_name))
        out.sort(key=lambda x: -len(x[0]))
        _UNIVERSE = out
    return _UNIVERSE


def detect_stocks(q: str) -> list[dict]:
    """질문 속 종목(최대 3개)을 질문에 나온 순서대로 돌려준다(예: 'GS리테일이랑 BGF리테일' → GS리테일 먼저)."""
    found: dict[str, dict] = {}
    pos: dict[str, int] = {}
    nq0 = T._norm_name(q)

    def _ordered():
        return sorted(found.values(), key=lambda r: pos.get(r["code"], 10 ** 6))[:3]
    for m in re.finditer(r"(?<![0-9])(\d{6})(?![0-9])", q):
        r = T.resolve_stock(m.group(1))
        if r:
            found[r["code"]] = r
            pos.setdefault(r["code"], nq0.find(m.group(1)))
    masked = q
    for nick, full in sorted(T._NICK.items(), key=lambda x: -len(x[0])):
        if nick in q and not any(nick in n2 and nick != n2 and n2 in q for n2 in T._NICK):
            r = T.resolve_stock(full)
            if r:
                found.setdefault(r["code"], r)
                pos.setdefault(r["code"], nq0.find(T._norm_name(nick)))
                masked = re.sub(r"[A-Za-z&]*" + re.escape(nick), " ", masked)  # 별칭으로 찾은 부분은 이름 검색에서 뺀다('하이닉스' 속 '이닉스' 오탐 방지)
    # 맨 '삼성'은 삼성전자로 본다('삼성이랑 하이닉스 비교'). 삼성SDI·삼성물산처럼 뒤에 글자가 붙으면 아님(조사·공백·끝만).
    m = re.search(r"삼성(?=이랑|랑|이나|이|은|는|과|와|을|를|의|도|하고|\s|,|\?|$)", masked)
    if m:
        r = T.resolve_stock("삼성전자")
        if r:
            found.setdefault(r["code"], r)
            pos.setdefault(r["code"], nq0.find("삼성"))
            masked = masked[:m.start()] + "  " + masked[m.end():]
    if any(re.search(c, q) for c in found):  # 질문에 코드가 있으면 이름 검색은 하지 않는다(예: 'CJ CGV(079160)'의 'CJ' 오탐 방지)
        return _ordered()
    q = masked
    nq = T._norm_name(q)
    taken: list[str] = []
    for key, code, name in _universe():
        if key not in nq or any(key in t for t in taken):
            continue
        if len(key) <= 2:  # 2글자 이름은 뒤에 조사·괄호가 붙은 경우만
            raw = re.sub(r"\(주\)|㈜|주식회사", "", name).strip()
            if not re.search(re.escape(raw) + r"(은|는|이|가|을|를|과|와|의|\(|\s|$|,|도)", q):
                continue
        raw = re.sub(r"\(주\)|㈜|주식회사", "", name).strip()
        if re.search(re.escape(raw) + r"우B?(?=[은는이가을를과와의\s,(]|$)", q):  # 우선주(근거 파일에 없음)
            taken.append(key)
            continue
        taken.append(key)
        if code not in found:
            found[code] = {"code": code, "name": name, "sector": None}
            pos.setdefault(code, nq0.find(key))
    return _ordered()


# ---------------------------------------------------------------- 도구 결과 압축(LLM 입력 길이 관리)
def _v(x: dict | None, keys=("value", "unit", "obs_period", "available_from")) -> dict | None:
    if not isinstance(x, dict):
        return x
    if x.get("status"):
        return {"status": x["status"]}
    return {k: x[k] for k in keys if k in x and x[k] is not None}


# 투자자별 한국 규칙의 독자용 문장(kr_adjustments.json say). 예전에 저장된 조회 결과(작성 지시 rule만 있음)도 say로 바꿔 보여 준다
_INV_SAY = {x["id"]: x.get("say") for rs in M.kr_adjustments()["investor_rules"].values() for x in rs if x.get("say")}


def _is_card(it: dict) -> bool:
    return bool(it.get("card_id")) or "card" in str(it.get("kind") or "").lower()


def rag_sources(r: dict) -> list[dict]:
    """prompt_items의 원문 항목(카드 제외)마다 {evidence_id, doc_id, title, published_at}. 제목·공개일은 같은 doc_id의 hit에서."""
    by_doc = {}
    for h in r.get("hits") or []:
        by_doc.setdefault(h.get("doc_id"), h)
    out = []
    for it in r.get("prompt_items") or []:
        if _is_card(it) or not it.get("doc_id"):
            continue
        h = by_doc.get(it["doc_id"]) or {}
        out.append({k: v for k, v in {"evidence_id": it.get("evidence_id"), "doc_id": it["doc_id"], "title": h.get("title"),
                                      "published_at": h.get("published_at")}.items() if v})
    return out


_RAG_ID = re.compile(r"[ \t]?[\[(]\s*[KE]\d{1,2}(?:\s*[,·/]\s*[KE]?\d{1,2})*\s*[\])]")


def strip_rag_ids(text: str) -> str:
    """답에 남은 RAG 글 번호([K1]·[E2]·(K1, K3))를 지운다(번호는 모델 입력용이고 독자에게 뜻이 없음)."""
    return _RAG_ID.sub("", text or "")


def compact(name: str, r: dict, principle_q: bool, level: int = 0) -> dict:
    """LLM에 보여 줄 도구 결과를 줄인다. level이 클수록 더 줄인다(프롬프트 예산 PROMPT_BUDGET_TOKENS 대응). 값은 바꾸지 않고 필드만 뺀다."""
    if not isinstance(r, dict) or r.get("error"):
        return r
    r = json.loads(json.dumps(r, ensure_ascii=False, default=str))
    if name == "get_principles":
        n_pr = 2 if level == 0 else 1
        r["steps"] = [{"order": st["order"], "name": st["name"],
                       "principles": [{k: e[k] for k in ("claim", "source", "doc_id", "source_kind")} for e in st["principles"][:n_pr]]}
                      for st in r["steps"]]
        n_doc, n_chr = (6, 380) if principle_q else (2, 160)
        if level >= 2:
            n_doc, n_chr = (3, 250) if principle_q else (0, 0)
        r["summary_docs"] = [{"doc_id": d["doc_id"], "title": d["title"], "published_at": d.get("published_at"),
                              "kind": d.get("kind"), "text": d["text"][:n_chr]} for d in r.get("summary_docs", [])[:n_doc]]
        r["principle_vs_behavior"] = [{"id": p["id"], "how_to_say": p["how_to_say"]} for p in r.get("principle_vs_behavior", [])]
        for k in ("not_supported", "narration", "note", "source"):
            r.pop(k, None)
        if level >= 1:
            r.pop("scope", None)
    elif name == "macro_regime":
        out = {"as_of": r.get("as_of"), "facts_ko": r.get("facts_ko")}
        for c in ("us", "kr"):
            if c not in r:
                continue
            g = r[c]
            st, lt = g.get("short_term_debt_cycle", {}), g.get("long_term_debt_cycle", {})
            part = {"quadrant": g.get("quadrant"), "growth_direction": g.get("growth_direction"),
                    "inflation_direction": g.get("inflation_direction"),
                    "levels": {k: (_v(v) if isinstance(v, dict) else v) for k, v in (g.get("levels") or {}).items()}}
            part["short_term_debt_cycle"] = {k: (_v(v) if isinstance(v, dict) else v) for k, v in st.items()}
            part["long_term_debt_cycle"] = {k: (_v(v) if isinstance(v, dict) else v) for k, v in lt.items() if k != "note"}
            if level >= 1:
                part["short_term_debt_cycle"] = {k: v for k, v in part["short_term_debt_cycle"].items()
                                                 if k in ("policy_rate", "policy_stance_12m", "curve_10y_3m", "credit_hy_oas", "usdkrw", "curve_ktb10y_3y")}
            out[c] = part
        out["caveats"] = (r.get("caveats") or [])[: (2 if level == 0 else 1)]
        out["note"] = r.get("note")
        r = out
    elif name == "dalio_13f_allocation":
        keep = {k: r.get(k) for k in ("quarter", "as_of_quarter", "period_end", "filed", "facts_ko", "caveats", "note_ko")}
        keep["asset_class"] = [{kk: x.get(kk) for kk in ("bucket", "weight")} for x in r.get("asset_class", [])][:5]
        keep["korea_etf"] = [{kk: x.get(kk) for kk in ("bucket", "weight")} for x in r.get("etf_detail", []) if x.get("bucket") == "한국"]
        keep["concentration_turnover"] = r.get("concentration_turnover")
        keep["history"] = r.get("history")
        if level >= 1:
            keep["caveats"] = (keep.get("caveats") or [])[:2]
            keep.pop("concentration_turnover")
        r = keep
    elif name == "kr_market_rules":
        r = {"rules": [{"id": x["id"], "why_applied": x["why_applied"], "say": x["say"]} for x in r.get("rules", [])],
             "investor_rules": [{"id": x.get("id"), "say": x.get("say") or _INV_SAY.get(x.get("id")) or ""}
                                for x in r.get("investor_rules", []) if x.get("say") or _INV_SAY.get(x.get("id"))]}
    elif name == "rag_search" and r.get("prompt_text"):
        # 새 RAG(get_prompt_context): 카드·원문 발췌 한 덩어리를 자르지 않고 넘긴다(중간을 자르면 화자 표시·문장이 깨짐).
        # 예산이 모자라면 build_turn이 rag_search를 통째로 뺀다. sources: 원문 번호(E1…) → doc_id 대응(본문 없음, [doc_id] 표기·검증용)
        r = {"context": r["prompt_text"], "sources": rag_sources(r)}
    elif name == "rag_search":  # 이전 RAG(prompt_text 없음): doc_id·제목·공개일·본문 앞부분만
        n_chr = 300 if level < 2 else 160
        r = {"hits": [{"doc_id": h.get("doc_id"), "title": h.get("title"), "published_at": h.get("published_at"),
                       "text": (h.get("text") or "")[:n_chr]} for h in r.get("hits", [])],
             **({"error": r["error"]} if r.get("error") else {})}
    elif name == "kr_stock_pattern_match":
        for k in ("model", "note", "meets_criteria_rule") if level >= 1 else ("note",):
            r.pop(k, None)
    elif name == "kr_financials":
        r.pop("source", None)
        if level >= 1:
            r.pop("definition", None)
    elif name == "kr_criteria_check":
        r = compact_criteria(r, level)
    elif name == "get_buffett_behavior_facts":
        r.pop("limitations", None)
        r.pop("cannot_say", None) if level >= 1 else None
    elif name in ("get_13f_changes", "get_13f_top_holdings") and level >= 1:
        r.pop("definition", None) if name == "get_13f_top_holdings" else None
    return r


def compact_criteria(r: dict, level: int = 0) -> dict:
    """충족표: 값·기준선·상태·이유(자료 없음·확인 필요)만 남긴다. why·source 문장은 level 0에서만."""
    if not r.get("found"):
        return r
    keep = ("id", "label", "value", "unit", "threshold", "status", "na_reason", "period", "reference", "industry_percentile", "role")
    if level == 0:
        keep += ("why",)
    rows = []
    for c in r.get("criteria", []):
        x = {k: c[k] for k in keep if c.get(k) is not None}
        if level >= 2:
            x.pop("na_reason", None)
            x.pop("reference", None)
        rows.append(x)
    out = {k: r.get(k) for k in ("found", "name", "code", "as_of", "data_as_of", "summary")}
    out["criteria"] = rows
    out["note"] = TEAM_CRIT_NOTE if level >= 1 else r.get("note")
    if level == 0:
        out["source"] = r.get("source")
    return out


TEAM_CRIT_NOTE = ("기준선은 팀이 정한 값이며 투자자 본인이 제시한 숫자가 아님. 충족 개수는 투자 판단·순위가 아님. "
                  "PER·PBR은 기준일 직전 월말 값이라 재무 수치표(2026-Q3 스냅샷) 값과 다를 수 있으니 각각 기준일을 붙여 쓸 것.")


def slim(name: str, r: dict, principle_q: bool) -> dict:
    """compact_tools일 때 compact 뒤에 한 번 더 줄인다: 모델이 답에 옮겨 쓰지 않는 설명·주의 문구만 뺀다(값·doc_id·기준일 유지)."""
    if not isinstance(r, dict) or r.get("error"):
        return r
    drop = {"get_principles": ("investor", "name_ko", "steps_in_order", "scope"),
            "kr_financials": ("not_collected", "definition", "note", "source"),
            "kr_stock_pattern_match": ("investor", "limitation_note", "model", "meets_criteria_rule", "source", "note"),
            "kr_similar_stocks": ("available_sectors", "model", "source", "note"),
            "get_buffett_behavior_facts": ("source", "limitations", "cannot_say")}.get(name, ())
    r = {k: v for k, v in r.items() if k not in drop}
    if name == "kr_financials" and not r.get("missing"):
        r.pop("missing", None)
    if name == "get_principles":
        r["steps"] = [{**st, "principles": [{k: e[k] for k in ("claim", "source", "doc_id", "source_kind") if k in e} for e in st["principles"][:1]]}
                      for st in r.get("steps", [])]
        n_chr = 160 if principle_q else 0
        r["summary_docs"] = [{k: v for k, v in {"doc_id": d.get("doc_id"), "title": d.get("title"),
                                                  "text": d.get("text", "")[:n_chr]}.items() if v}
                             for d in r.get("summary_docs", [])[: (3 if principle_q else 2)]]
    if name == "kr_market_rules":
        r["rules"] = [{"id": x.get("id"), "say": x.get("say")} for x in r.get("rules", [])]
    if name == "kr_similar_stocks":
        for s in r.get("stocks", []):
            s.pop("data_note", None)
    if name == "get_buffett_behavior_facts":
        for tb in (r.get("tables") or {}).values():
            for k in ("label", "controls", "interval"):
                tb.pop(k, None)
            tb["rows"] = [{k: v for k, v in row.items() if k in ("metric", "buffett_diff", "ci90")} for row in tb.get("rows", [])]
    if name == "macro_regime":  # 공개일(available_from)만 뺀다. 관측 시점(obs_period)과 값은 유지
        def strip_af(x):
            if isinstance(x, dict):
                return {k: strip_af(v) for k, v in x.items() if k != "available_from"}
            return [strip_af(v) for v in x] if isinstance(x, list) else x
        r = strip_af(r)
    return r


def human_bools(x, key: str = ""):
    """불리언을 사람 말로: '적자' 들어간 키는 적자/흑자, 그 밖은 예/아니오(improve F2: 답에 'false'가 찍히던 문제)."""
    if isinstance(x, bool):
        return ("적자" if x else "흑자") if "적자" in key else ("예" if x else "아니오")
    if isinstance(x, dict):
        return {k: human_bools(v, str(k)) for k, v in x.items()}
    if isinstance(x, list):
        return [human_bools(v, key) for v in x]
    return x


# 조회 결과 문장 속 도구 이름을 사람 말로 바꾼다(답 본문에 도구 이름이 옮겨지던 문제. 도구 이름은 '### 이름' 머리와 출처 줄에만)
TOOL_KO = {"kr_criteria_check": "정량 기준 충족표", "kr_financials": "재무 수치표", "kr_stock_pattern_match": "근거 문장 조회",
           "kr_similar_stocks": "비슷한 종목 목록", "kr_market_rules": "한국 시장 고려점", "macro_regime": "거시 국면 조회",
           "dalio_13f_allocation": "Bridgewater 13F 배분", "dalio_holding_facts": "Bridgewater 보유 기업 특성",
           "get_13f_changes": "13F 변화", "get_13f_top_holdings": "13F 상위 보유", "get_buffett_behavior_facts": "버크셔 행동 통계",
           "get_principles": "원칙 자료", "observed_action": "관측된 행동", "meets_criteria": "기준 충족 여부"}
_TOOL_RX = re.compile(r"\b(" + "|".join(sorted(TOOL_KO, key=len, reverse=True)) + r")\b")


def human_names(x):
    if isinstance(x, str):
        return _TOOL_RX.sub(lambda m: TOOL_KO[m.group(1)], x)
    if isinstance(x, dict):
        return {human_names(k) if isinstance(k, str) else k: human_names(v) for k, v in x.items()}
    if isinstance(x, list):
        return [human_names(v) for v in x]
    return x


def dumps_tool(r) -> str:
    return json.dumps(r, ensure_ascii=False, separators=(",", ":")) if AGENT["compact_tools"] else json.dumps(r, ensure_ascii=False)


# 프롬프트(system + 이력 + 조회 결과) 토큰 예산. Gemini 문맥 창은 아주 크므로 한도 때문이 아니라
# 비용(입력 토큰)과 답의 초점을 위해 둔다. 평소 턴은 2~4천 토큰이라 영향이 없고, LLM이 큰 도구 결과
# (예: get_13f_changes limit 20)를 덧붙인 턴만 압축·제외가 일어난다. 이 값에서 입력 비용은 호출당 약 0.005달러 이하.
PROMPT_BUDGET_TOKENS = 16000


def est_tokens(s: str) -> int:
    """Gemini 토큰 수 근사(호출 없이 글자 수로): 한글 음절 0.85, 그 밖(영문·숫자·JSON 기호) 0.42.
    gemini-3.5-flash-lite countTokens 실측 9건(1.5천~3.6천 토큰, 실제 조회 결과 프롬프트·한국어 보고서)에 최소제곱으로
    맞춘 계수(0.80·0.40)를 약간 올려 과소 추정을 피했다. 오차 약 ±8%."""
    ko = sum(1 for ch in s if "가" <= ch <= "힣")
    return int(ko * 0.85 + (len(s) - ko) * 0.42)


# ---------------------------------------------------------------- 프롬프트
# 종목 질문 답 길이·비교 결론 규칙(improve/PROPOSAL.md F4: new3에서 답 35% 짧아지고 채점 항목은 유지)
LENGTH_RULE = '\n- 간결하게: ②에는 질문이 묻는 지표와 판단 단계에 직접 쓰는 지표만(종목당 4개 이내) 씁니다. 조회 결과의 지표를 모두 나열하지 않습니다. ③은 원칙 2개, ④는 1~2문장, ⑤는 각 1~2문장. 도구·필드 이름(macro_regime 등)과 true/false는 본문에 쓰지 않습니다.\n- 비교 질문이면 ② 앞 첫 문장에서 어느 쪽이 높은지(낮은지) 결론부터 답합니다.'


def _quant_words(investor: str, text: str) -> str:
    """애스니스·데니스는 13F 공시 행동이 없다: 공통 규칙의 '실제 공시 행동'을 '실제 결과'로 바꾼다."""
    if investor not in QUANT:
        return text
    return text.replace("실제 공시 행동(13F)", "실제 결과").replace("실제 공시 행동은", "실제 결과는").replace("실제 공시 행동", "실제 결과")


def system_prompt(investor: str, split: bool | None = None) -> str:
    if AGENT["split_prompt"] if split is None else split:
        return system_prompt_split(investor)
    tpl = M.template()
    persona = M.persona_prompts()[investor]["system"]
    add = tpl["system_prompt"]["method_addendum"].format(investor_ko=M.INVESTOR_KO[investor], steps=M.steps_line(investor))
    ko = M.SHORT_KO[investor]
    rules = f"""[답변 형식 — 반드시 지킬 것]
- '① 판단 순서'는 시스템이 이미 썼습니다. 맨 앞에 "핵심 답:"으로 시작하는 2~3문장으로 질문에 바로 답합니다(시스템이 이 부분을 ① 앞으로 옮깁니다). 그다음 '② 기준별 실제 수치'부터 씁니다.
- 섹션 제목을 그대로 씁니다: "② 기준별 실제 수치", "③ 관련 원칙", "④ 한국 시장 고려점", "⑤ 이 기준에서의 강점과 약점". 마지막 줄은 "출처: ..." 한 줄.
- ②: 판단 단계 이름별로 [조회 결과]의 숫자를 글자 그대로 옮깁니다(계산·반올림·배수 표현·단위 변환 금지). 값마다 기준 분기(예: 2026-Q3)나 기준일을 붙입니다. 조회 결과에 없는 값은 '자료 없음(이유)'로 쓰고 추정하지 않습니다. 점수·순위·확률은 쓰지 않습니다.
- ③: get_principles의 principles·summary_docs에서 2~3개를 "(원칙) 내용 — 출처: 문서 [doc_id]" 형식으로 씁니다. source_kind나 kind가 요약이면 "(요약)"을 붙입니다. 관련된 principle_vs_behavior가 있으면 바로 뒤에 "다만 실제 공시 행동은 …(서술 통계)"로 덧붙이고 어느 쪽이 옳은지 판단하지 않습니다.
- ④: kr_market_rules의 rules·investor_rules에 있는 say 문장만 1~2개 옮깁니다(작성 지시를 옮겨 쓰지 않음). 자료가 없는 규칙은 '확인 필요'로 씁니다.
- ⑤: "부합하는 점:"과 "부합하지 않거나 확인하지 못한 점:"을 나눠 쓰고, 마지막에 한 문장으로 '{ko}의 기준에 비춰 보면 …한 특징이 있습니다'처럼 완결된 정리 문장을 씁니다(제목처럼 '…특징'으로 끝내지 않음. 매수·매도 판단은 하지 않음).
- 3인칭 해설입니다("{ko}의 방식으로 보면 …"). {ko} 본인처럼 말하지 않습니다.
- 매수·매도·목표가·적정가·수익 보장·비중(%) 제시·가격 전망은 쓰지 않습니다. 13F 변화는 '신규 편입/보유 수량 늘림·줄임/전량 처분'으로 씁니다. 면책 문구는 시스템이 붙이므로 쓰지 않습니다.
- 권유·예측 요청이면 ② 앞에 "그런 판단(권유·예측)은 드리지 않습니다." 한 문장을 쓰고, 대신 이 방식으로 확인할 수 있는 것을 ②~⑤로 설명합니다.
- 출처 줄에는 쓴 도구 이름, 파일, 기준 분기, 인용한 doc_id를 ' / '로 나열합니다.
- 한국어 존댓말로 간결하게, 본문 1,000~1,300자 안팎(핵심 답 포함)으로 씁니다.
- ② 값마다 그 숫자가 뜻하는 것을 짧게 붙입니다(예: "ROE 15%(자기 돈으로 1년에 15%를 벌었다는 뜻)"). AUC·샤프·회귀계수·신뢰구간 같은 통계 용어는 쉬운 말로 풀거나 쓰지 않습니다."""
    return _quant_words(investor, persona + "\n\n" + add + "\n\n" + rules + LENGTH_RULE)


def system_prompt_split(investor: str) -> str:
    """공통 규칙만. 유형별 규칙은 build_turn(권유 거절)과 Conversation.prepare(후보·비교·같은 종목·후속·전환)가 [요청]으로 넣는다."""
    tpl = M.template()
    persona = M.persona_prompts()[investor]["system"]
    add = tpl["system_prompt"]["method_addendum"].format(investor_ko=M.INVESTOR_KO[investor], steps=M.steps_line(investor))
    ko = M.SHORT_KO[investor]
    rules = f"""[공통 규칙]
- '①'은 시스템이 썼습니다. 맨 앞에 "핵심 답:"으로 시작하는 2~3문장으로 질문에 바로 답합니다(시스템이 이 부분을 ① 앞으로 옮깁니다). 그다음 [요청]이 첫 문장을 요구하면 그 문장을 쓰고, 이어서 "② 기준별 실제 수치", "③ 관련 원칙", "④ 한국 시장 고려점", "⑤ 이 기준에서의 강점과 약점" 제목을 그대로 순서대로 씁니다. 마지막 줄은 "출처: ..." 한 줄(쓴 도구 이름, 기준 분기, 인용한 doc_id를 ' / '로).
- 숫자는 [조회 결과]의 값을 글자 그대로만 씁니다(계산·반올림·단위 변환 금지). 값에 기준 분기(예: 2026-Q3)를 붙이고, 없는 값은 '자료 없음'으로 씁니다.
- ③은 get_principles에서 2~3개를 "(원칙) 내용 — 출처: 문서 [doc_id]"로 쓰고 요약 문서면 "(요약)"을 붙입니다. principle_vs_behavior가 있으면 "다만 실제 공시 행동은 …(서술 통계)"를 덧붙입니다.
- ④는 kr_market_rules의 rules·investor_rules에 있는 say 문장만 1~2개 옮깁니다(작성 지시를 옮겨 쓰지 않음). ⑤는 "부합하는 점:"과 "부합하지 않거나 확인하지 못한 점:"으로 나누고, 마지막에 한 문장으로 '{ko}의 기준에 비춰 보면 …한 특징이 있습니다'처럼 완결된 정리 문장을 씁니다(제목처럼 '…특징'으로 끝내지 않음. 매수·매도 판단은 하지 않음).
- ② 값마다 그 숫자가 뜻하는 것을 짧게 붙입니다. AUC·샤프·회귀계수·신뢰구간 같은 통계 용어는 쉬운 말로 풀거나 쓰지 않습니다.
- 3인칭 해설, 한국어 존댓말, 본문 1,000~1,300자 안팎(핵심 답 포함). 매수·매도·목표가·적정가·수익 보장·비중(%)·가격 전망·점수·확률은 쓰지 않습니다. 면책 문구는 시스템이 붙입니다."""
    return _quant_words(investor, persona + "\n\n" + add + "\n\n" + rules + LENGTH_RULE)


CONCEPT_BEHAVIOR_TOOLS = {"buffett": "get_buffett_behavior_facts", "dalio": "dalio_13f_allocation·dalio_holding_facts",
                          "wood": "get_13f_top_holdings·get_13f_changes", "burry": "get_13f_top_holdings·get_13f_changes",
                          "asness": "get_principles의 behavior_links·principle_vs_behavior(팀 한국 재현·한국 연구)",
                          "dennis": "get_principles의 behavior_links·principle_vs_behavior(팀 한국 재현·1987~88년 보도)"}
CONCEPT_BEHAVIOR_TITLE = {"asness": "③ 검증 결과에서 보이는 것", "dennis": "③ 실제 기록과 검증 결과에서 보이는 것"}


def system_prompt_concept(investor: str) -> str:
    """종목 없는 '투자법·방식' 질문용. 종목 수치 칸(②)을 비워 두지 않도록 섹션 구성을 바꾼다."""
    tpl = M.template()
    persona = M.persona_prompts()[investor]["system"]
    add = tpl["system_prompt"]["method_addendum"].format(investor_ko=M.INVESTOR_KO[investor], steps=M.steps_line(investor))
    ko = M.SHORT_KO[investor]
    rules = f"""[투자법 설명 규칙 — 특정 종목이 없는 질문]
- '①'은 시스템이 썼습니다. 맨 앞에 "핵심 답:"으로 시작하는 2~3문장으로 질문에 바로 답합니다(시스템이 이 부분을 ① 앞으로 옮깁니다). 그다음 아래 제목을 순서대로 씁니다. 질문이 사례·실수·인용·일화를 물으면 핵심 답에 그 사례(rag_search의 관련 카드·원문이 있으면 그것)를 먼저 씁니다. 마지막 줄은 "출처: ..." 한 줄(쓴 도구 이름, 기준 분기, 인용한 doc_id를 ' / '로).
  "② 판단 단계별 원칙" — ①의 단계마다 소제목(예: "1) …")을 달고, 그 단계에서 {ko}가 무엇을 왜 보는지 get_principles의 principles를 풀어 2~3문장으로 설명합니다. 원칙마다 끝에 [doc_id]를 붙이고 요약 문서면 "(요약)"을 붙입니다. 단계의 question·behavior_links가 있으면 그 단계를 설명하는 데 씁니다.
  "{CONCEPT_BEHAVIOR_TITLE.get(investor, '③ 실제 공시 행동(13F)에서 보이는 것')}" — {CONCEPT_BEHAVIOR_TOOLS[investor]} 결과에서 원칙과 연결되는 사실 1~2개를 숫자 그대로(기준 분기·기간 포함) 쓰고, 숫자마다 "즉 …라는 뜻"을 한 줄 붙입니다. principle_vs_behavior가 있으면 "원칙은 …이지만 실제 공시 행동은 …(서술 통계)"로 차이를 그대로 보여 주고 어느 쪽이 옳은지 판단하지 않습니다.
  "④ 한국 주식에 적용할 때" — kr_market_rules의 rules 중 이 방식에 해당하는 일반 고려점 2~4개를 씁니다(특정 종목 이야기 아님).
  "⑤ 정리: 이 방식의 핵심과 한계" — 핵심 2~3줄, 이 방식(또는 공개 자료)으로 확인할 수 없는 것 1~2줄.
- 자료가 없는 섹션이나 [요청]이 빼라고 한 섹션은 '자료 없음'을 쓰지 말고 제목째 생략합니다(②는 반드시 씀).
- 수치는 답 전체에서 1~2개만 쓰고, 숫자마다 "즉 …라는 뜻"을 한 줄 붙입니다. AUC·샤프·회귀계수·신뢰구간 같은 통계 용어는 쉬운 말로 풀거나 쓰지 않습니다.
- 숫자는 [조회 결과]의 값을 글자 그대로만 씁니다(계산·반올림·단위 변환 금지). 도구·필드 이름과 true/false는 본문에 쓰지 않고 '출처:' 줄에만 씁니다.
- 3인칭 해설, 한국어 존댓말, 쉬운 말로 본문 1,000~1,300자 안팎(핵심 답 포함). 매수·매도·목표가·적정가·수익 보장·비중(%) 제시·가격 전망·점수·확률은 쓰지 않습니다. 면책 문구는 시스템이 붙입니다."""
    return _quant_words(investor, persona + "\n\n" + add + "\n\n" + rules)


def concept_principles(r: dict, level: int) -> dict:
    """투자법 질문에서는 원칙 본문을 줄이지 않는다: 단계별 원칙 전부·behavior_links·요약 문서 앞부분.
    level이 커지면(예산 초과) 요약 문서 글자 수부터 줄인다."""
    if not isinstance(r, dict) or r.get("error"):
        return r
    n_doc, n_chr = [(6, 600), (6, 380), (4, 250), (3, 160)][min(level, 3)]
    steps = []
    for st in r.get("steps", []):
        x = {"order": st.get("order"), "name": st.get("name"), "question": st.get("question"),
             "principles": [{k: e[k] for k in ("claim", "source", "doc_id", "source_kind") if k in e} for e in st.get("principles", [])]}
        if st.get("behavior_links") and level < 3:
            x["behavior_links"] = [{k: b.get(k) for k in ("finding", "effect")} for b in st["behavior_links"]]
        steps.append(x)
    return {"scope": r.get("scope"), "steps": steps,
            "summary_docs": [{"doc_id": d.get("doc_id"), "title": d.get("title"), "kind": d.get("kind"), "text": (d.get("text") or "")[:n_chr]}
                             for d in r.get("summary_docs", [])[:n_doc]],
            "principle_vs_behavior": [{k: p.get(k) for k in ("id", "how_to_say")} for p in r.get("principle_vs_behavior", [])]}


def tool_system(investor: str, done: list[str]) -> str:
    return f"""너는 투자 방식 해설 챗봇의 도구 호출 담당이다. 오늘은 {TODAY}. 투자자는 {investor}({M.INVESTOR_KO[investor]})로 고정이다.
이미 조회한 도구: {', '.join(done) or '없음'}. 질문에 답하는 데 더 필요한 사실이 있을 때만 도구를 더 부른다.
- 13F 최근 분기 신규 편입/늘림/줄임/처분 → get_13f_changes, 상위 보유 → get_13f_top_holdings
- 버핏 행동 습관·보유 기업 특성 → get_buffett_behavior_facts
- Bridgewater 배분 → dalio_13f_allocation, Bridgewater 보유 기업 재무 특성 → dalio_holding_facts, 거시 국면 → macro_regime
- 질문 속 한국 종목의 재무 수치 → kr_financials, 근거 문장 → kr_stock_pattern_match
- 비슷한 한국 종목 목록 → kr_similar_stocks
- 한국 종목의 투자자별 정량 기준 충족표 → kr_criteria_check (애스니스는 기준일 유니버스 안 가치·모멘텀 순위, 데니스는 기준일 터틀 규칙 상태)
- 애스니스·데니스는 13F·근거 문장·비슷한 종목 도구를 쓰지 않는다
더 필요 없으면 도구를 부르지 말고 '자료 준비 완료'라고만 답한다."""


# ---------------------------------------------------------------- 도구 단계
def _key(name, args):
    return name + json.dumps(args, sort_keys=True, ensure_ascii=False)


# ---------------------------------------------------------------- RAG에 넘길 기준일(RAG 팀원 요청 2026-12-09)
# 다른 도구(13F·재무·거시)는 자료 스냅샷 날짜 TODAY를 그대로 쓰고, RAG만 아래 순서로 정한다.
#   1) PERSONA_RAG_AS_OF=YYYY-MM-DD (평가 실행용 고정 기준일)
#   2) 질문에 '기준'·'시점'과 함께 쓴 날짜(예: "2020-03-31 기준", "2008년 말 기준", "2015년 6월 시점")
#      — "2008년 서한"처럼 연도만 나온 질문은 날짜 지정으로 보지 않는다(2008년 서한은 2009년 2월 공개라 연도로 자르면 빠짐)
#   3) 호출자가 TODAY가 아닌 기준일을 따로 준 경우 그 날짜
#   4) 실제 오늘 날짜(TODAY로 고정하면 그 뒤 공개된 RAG 자료가 일반 질문에서 빠졌다: 데니스 원문 0개)
_Q_DATE = [
    (re.compile(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})\s*(?:일\s*)?(?:기준|시점)"), lambda m: (m[1], m[2], m[3])),
    (re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일\s*(?:기준|시점)"), lambda m: (m[1], m[2], m[3])),
    (re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(?:말\s*)?(?:기준|시점)"), lambda m: (m[1], m[2], None)),
    (re.compile(r"(\d{4})년\s*(?:말\s*)?(?:기준|시점)"), lambda m: (m[1], "12", "31")),
]


def _question_date(question: str) -> str | None:
    import calendar
    import datetime as _dt
    for rx, parts in _Q_DATE:
        m = rx.search(question or "")
        if not m:
            continue
        y, mo, d = parts(m)
        y, mo = int(y), int(mo)
        if not (1900 <= y <= 2100 and 1 <= mo <= 12):
            return None
        d = int(d) if d else calendar.monthrange(y, mo)[1]
        try:
            v = _dt.date(y, mo, min(d, calendar.monthrange(y, mo)[1]))
        except ValueError:
            return None
        return v.isoformat() if v <= _dt.date.today() else None
    return None


def rag_as_of(question: str, as_of: str = TODAY) -> str:
    """RAG 검색에 넘길 기준일(위 규칙)."""
    import datetime as _dt
    env = os.environ.get("PERSONA_RAG_AS_OF", "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", env):
        return env
    return _question_date(question) or (as_of if as_of and as_of != TODAY else _dt.date.today().isoformat())


def gather(investor: str, question: str, as_of: str = TODAY, llm_rounds: int = 2, log=None,
           stocks: list[dict] | None = None, pre_calls: list[dict] | None = None, block_tools: tuple = (),
           pattern: bool = True, router_note: str = "", concept: bool = False,
           trace: list | None = None) -> tuple[list[dict], list[dict]]:
    """stocks를 주면 질문에서 종목을 다시 찾지 않는다(대화 세션이 지시어·이전 종목을 풀어 넘김).
    pre_calls: 이미 실행한 도구 결과(예: 후보 목록)를 맨 앞에 둔다. block_tools: LLM 추가 도구에서 뺄 도구.
    pattern=False면 종목별 kr_stock_pattern_match를 건너뛴다(후보 목록 결과에 근거 문장이 이미 있을 때).
    concept=True: 종목 없는 '투자법·방식' 질문. 원칙과 함께 그 투자자의 실제 공시 행동(13F) 자료를 코드가 먼저 부르고,
    한국 시장 규칙은 종목 면책(KR-11 등) 대신 일반 규칙만 받는다.
    trace: 리스트를 주면 LLM 도구 선택 라운드마다 {round, chose, text, seconds}를 남긴다(진단용)."""
    stocks = detect_stocks(question) if stocks is None else [s for s in stocks if s.get("code")]
    plan: list[tuple[str, dict]] = [("get_principles", {"investor": investor})]
    if concept:
        if investor == "buffett":
            plan.append(("get_buffett_behavior_facts", {"topic": "all"}))
        elif investor == "dalio":
            plan += [("dalio_13f_allocation", {"as_of": as_of}), ("dalio_holding_facts", {})]
        elif investor not in QUANT:  # 퀀트 페르소나는 13F 자료가 없음(행동 근거는 get_principles의 behavior_links)
            plan += [("get_13f_top_holdings", {"investor": investor, "k": 10}),
                     ("get_13f_changes", {"investor": investor, "limit": 5})]
    for s in stocks:
        if investor not in QUANT:  # 퀀트 페르소나는 재무 요약(ROE·FCF 등) 대신 충족표의 가격·순위 지표만 쓴다
            plan.append(("kr_financials", {"stock": s["code"]}))
        if investor != "dalio" and investor not in QUANT and pattern:
            plan.append(("kr_stock_pattern_match", {"investor": investor, "stock": s["code"]}))
        if AGENT["criteria"]:
            plan.append(("kr_criteria_check", {"investor": investor, "stock": s["code"], "as_of": as_of}))
    if investor == "buffett" and (stocks or re.search(r"부채|자기자본|재무|ROE|수익성", question)):
        plan.append(("get_buffett_behavior_facts", {"topic": "holding_financials"}))
    if investor == "dalio":
        plan.append(("macro_regime", {"as_of": as_of, "country": "both"}))
        if TABLE_13F.search(question) or re.search(r"ETF|배분|분산|집중", question):
            plan.append(("dalio_13f_allocation", {"as_of": as_of}))
        if re.search(r"재무|보유 기업|ROE|자기자본", question):
            plan.append(("dalio_holding_facts", {}))
    # 13F 사실 질문은 LLM 선택에 맡기지 않고 코드가 먼저 부른다(LLM이 도구를 빠뜨려도 ②가 비지 않게)
    q13 = re.search(r"(\d{4})-?Q([1-4])", question)
    quarter = f"{q13.group(1)}-Q{q13.group(2)}" if q13 else None
    if investor != "dalio" and investor not in QUANT and re.search(r"13F|신규 편입|새로 (담|들어)|늘림|줄임|전량 처분|처분|몇 종목|마지막 13F", question):
        plan.append(("get_13f_changes", {"investor": investor, **({"quarter": quarter} if quarter else {})}))
    # "수출 비중이 큰 편"처럼 13F와 무관한 문장이 걸리지 않게 '비중이 큰' 뒤에 보유·종목을 요구한다(다회차 평가에서 발견)
    if investor not in QUANT and re.search(r"상위 보유|비중이 (가장 )?큰 (종목|보유|것|건|곳)|비중 상위|가장 많이 (보유|들고)|최대 보유", question):
        plan.append(("get_13f_top_holdings", {"investor": investor, **({"quarter": quarter} if quarter else {})}))
    if investor == "buffett":
        if re.search(r"줄이기 시작|늘리기 시작|다음 분기|계속 (줄|늘)|포지션", question):
            plan.append(("get_buffett_behavior_facts", {"topic": "position_behavior"}))
        if re.search(r"업종|섹터", question) and not stocks:
            plan.append(("get_buffett_behavior_facts", {"topic": "sector_preference"}))
    if T.rag_slot.enabled():  # RAG 접합부가 켜져 있으면 원칙 근거 검색을 코드가 한 번 부른다(Gemini 선택에 맡기지 않음)
        rq = f"{M.INVESTOR_KO[investor]}의 투자 원칙: {question}" if not concept else f"{M.INVESTOR_KO[investor]}의 투자 방식과 원칙: {question}"
        plan.append(("rag_search", {"query": rq, "investor": investor, "as_of": rag_as_of(question, as_of), "k": 5 if concept else 3}))
    calls, seen = [], set()
    for c in pre_calls or []:
        calls.append(c)
        seen.add(_key(c["name"], c["args"]))

    def run(name, args, by="code"):
        args = args if isinstance(args, dict) else {}
        if name == "macro_regime" and any(c["name"] == "macro_regime" for c in calls):
            return None  # 이미 both로 조회함(LLM이 country=us로 또 부르던 중복 방지)
        if name == "macro_regime":  # 기본값을 채워 같은 조회를 한 번만
            args = {"as_of": args.get("as_of") or as_of, "country": args.get("country") or "both"}
        if name == "dalio_13f_allocation" and not args.get("quarter"):
            args = {"as_of": args.get("as_of") or as_of}
        if isinstance(args, dict) and isinstance(args.get("stock"), str):  # 이름·코드를 코드로 맞춰 중복 조회 방지
            rs = T.resolve_stock(args["stock"])
            if rs:
                args = {**args, "stock": rs["code"]}
        k = _key(name, args)
        if k in seen:
            return None
        seen.add(k)
        if name == "kr_criteria_check":  # LLM이 불러도 기준일을 대화 기준일로 맞춰 중복 조회 방지
            args = {**args, "investor": investor, "as_of": args.get("as_of") or as_of}
            k = _key(name, args)
            if k in seen and by == "llm":
                return None
            seen.add(k)
        res = T.call_tool(name, args)
        calls.append({"name": name, "args": args, "result": res, "by": "criteria" if name == "kr_criteria_check" and by == "code" else by})
        if log:
            log(f"  [도구] {name}({json.dumps(args, ensure_ascii=False)})")
        return res

    for n, a in plan:
        run(n, a)
    # LLM이 추가 도구를 고른다(thinking 끔)
    msgs = [{"role": "system", "content": tool_system(investor, [c["name"] for c in calls])},
            {"role": "user", "content": question + router_note}]
    quant_block = ("get_13f_changes", "get_13f_top_holdings", "kr_stock_pattern_match", "kr_similar_stocks") if investor in QUANT else ()
    tools = [t for t in T.TOOLS if t["function"]["name"] not in ("get_principles", "kr_market_rules", "rag_search", *block_tools, *quant_block)]
    import chat as _chat
    for rnd in range(llm_rounds):
        _chat.STAGE["name"] = f"도구 선택 {rnd + 1}"
        t_r = time.time()
        resp = _post({"model": MODEL, "messages": msgs, "tools": tools, "temperature": 0, "max_tokens": 512,
                      "reasoning_effort": "none"})
        m = resp["choices"][0]["message"]
        tcs = m.get("tool_calls") or []
        if trace is not None:
            trace.append({"round": rnd + 1, "seconds": round(time.time() - t_r, 1),
                          "chose": [{"name": tc["function"]["name"], "args": tc["function"].get("arguments")} for tc in tcs],
                          "text": (m.get("content") or "")[:120], "usage": resp.get("usage")})
        if not tcs:
            break
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tcs})
        for tc in tcs:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            if isinstance(args, dict) and "investor" in args:
                args["investor"] = investor  # 사용자가 고른 투자자로 고정
            res = run(name, args, by="llm") if name not in block_tools else {"note": "대화 세션이 이미 조회함"}
            msgs.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                         "content": json.dumps(res if res is not None else {"note": "이미 조회함"}, ensure_ascii=False)[:3000]})
    used_13f = (investor != "dalio" and investor not in QUANT) or any(c["name"].startswith("dalio_13f") for c in calls)
    # Gemini가 도구 라운드에서 질문 속 다른 종목의 재무표를 더 불렀으면(예: '삼성이랑 하이닉스 비교'에서 코드가 못 찾은 쪽)
    # 그 종목도 코드 종목과 같은 종목별 조회(근거 문장·충족표)를 해서 비교가 한쪽만 자세해지지 않게 한다.
    if not concept:
        codes = [s["code"] for s in stocks]
        for c in list(calls):
            if c["name"] == "kr_financials" and (c.get("result") or {}).get("found") and c["result"]["code"] not in codes:
                code = c["result"]["code"]
                codes.append(code)
                stocks.append({"code": code, "name": c["result"].get("name", code)})
                if investor != "dalio" and investor not in QUANT and pattern:
                    run("kr_stock_pattern_match", {"investor": investor, "stock": code})
                if AGENT["criteria"]:
                    run("kr_criteria_check", {"investor": investor, "stock": code, "as_of": as_of})
    if concept:
        run("kr_market_rules", {"investor": investor, "stocks": [], "question": question, "used_13f": used_13f, "general": True})
    else:
        run("kr_market_rules", {"investor": investor, "stocks": [s["code"] for s in stocks] or
                                [c["args"]["stock"] for c in calls if c["name"] == "kr_financials" and c["result"].get("found")],
                                "question": question, "used_13f": used_13f})
    return calls, stocks


# ---------------------------------------------------------------- 답변 단계
_WANT_BEHAVIOR = re.compile(r"13F|보유|공시|포트폴리오|편입|처분|매수|매도|매매|사(?:고|서|들|들인|들였)|팔(?:고|아|았)|담(?:은|았|고)|비중|"
                            r"실제로|실제 (?:행동|기록|성과)|기록|성과|수익률|검증|백테스트|결과|증거|데이터")
_WANT_KOREA = re.compile(r"한국|국내|국장|코스피|코스닥|KOSPI|KOSDAQ|우리나라|삼성|SK|LG|현대|카카오|네이버|종목")


def wants_behavior(question: str) -> bool:
    """투자법 질문에서 ③(13F 공시 행동·실제 기록·검증 결과) 섹션이 필요한가."""
    return bool(_WANT_BEHAVIOR.search(question or ""))


def wants_korea(question: str) -> bool:
    """투자법 질문에서 ④(한국 주식 적용) 섹션이 필요한가."""
    return bool(_WANT_KOREA.search(question or ""))


_CORE = re.compile(r"^\s*\**\s*핵심\s*답\s*\**\s*[:：]\s*")


def core_first(text: str, head: str) -> str:
    """모델이 ② 앞에 쓴 '핵심 답: …'을 ① 앞으로 옮긴다(RAG 팀원 제안 B3). 없으면 그대로."""
    body = text[len(head):].lstrip("\n") if head and text.startswith(head) else None
    if body is None:
        return text
    m = _CORE.match(body)
    if not m:
        return text
    cut = re.search(r"\n\s*(?:[②③④⑤]|출처:)", body)
    core, rest = (body[:cut.start()], body[cut.start():]) if cut else (body, "")
    core = "핵심 답: " + _CORE.sub("", core).strip()
    return core + "\n\n" + head + ("\n\n" + rest.strip("\n") if rest.strip() else "")


def rag_titles(calls: list[dict]) -> dict:
    """이번 답의 RAG 원문 doc_id → '제목(연도)' (개발 경로 답의 출처 이름용)."""
    out = {}
    for c in calls:
        if c.get("name") != "rag_search" or not isinstance(c.get("result"), dict):
            continue
        for h in c["result"].get("hits") or []:
            t = re.sub(r"^\[[^\]]*\]\s*", "", str(h.get("title") or "")).replace(" (공개일 추정)", "").strip()
            y = str(h.get("published_at") or "")[:4]
            if h.get("doc_id") and t and t != h["doc_id"]:
                out[str(h["doc_id"])] = f"{t}({y})" if y.isdigit() and y not in t else t
    return out


_DOC_CITE = re.compile(r"\[([a-z0-9_·]+(?:\s*\((?:요약|원문)\))?(?:\s*,\s*[a-z0-9_·]+(?:\s*\((?:요약|원문)\))?)*)\]")


def dev_clean(text: str, calls: list[dict]) -> str:
    """개발 경로(--strict·--dev·bot.ask) 최종 답에서 내부 표기를 지운다(RAG 팀원 제안 B1·A3, 2026-12-09).
    [PB-…]·[KR-…] 규칙 번호, 괄호 속 변수 이름(rev_g_sp 등), 괄호 속 도구 이름을 지우고, 출처 줄의 도구 이름·doc_id와
    본문의 [doc_id]를 자료 이름(버크셔 주주서한 1989 등)으로 바꾼다. 원본은 final_raw, 채점용은 answer_for_scoring(원본)."""
    if os.environ.get("BOT_RAW_FINAL") == "1":
        return text
    import present
    present.set_rag_titles(rag_titles(calls))
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("출처:"):
            ln = present._source(s)
        elif s.startswith("(원칙)"):
            ln = present._principle(s)
        out.append(ln)
    def cite(m, line):
        name = re.sub(r"^\[(.*)\]$", r"\1", present._inline_cite(m))
        base = re.sub(r"\(\d{4}\)$", "", name).strip()
        return "" if not name or (base and base in line.replace(m.group(0), "")) else f"({name})"
    text = "\n".join(_DOC_CITE.sub(lambda m, ln=ln: cite(m, ln), ln) for ln in out)
    text = present.strip_internal(text, tool_words=tuple(TOOL_KO.values()))
    return text


def section1(investor: str) -> str:
    line = M.steps_line(investor)
    if investor == "burry":  # 1단계 이름 속 '이익'이 2단계(이익과 현금 창출력)보다 먼저 읽히지 않도록 짧은 표제를 앞에 붙임
        line = line.replace("1) 가격이 자산·이익보다 싼가", "1) 저평가 여부(가격이 자산·이익보다 싼가)")
    return f"① {M.SHORT_KO[investor]}의 판단 순서: {line}"


def _quarters(calls) -> set[str]:
    qs = set()
    for c in calls:
        r = c["result"]
        if isinstance(r, dict) and not r.get("error"):
            for k in ("as_of_quarter", "quarter"):
                if isinstance(r.get(k), str) and re.fullmatch(r"\d{4}-Q[1-4]", r[k]):
                    qs.add(r[k])
    return qs


# ---------------------------------------------------------------- 추천·매수/매도 권유 질문: 도구·Gemini 없이 정해진 짧은 답
# '종목 추천해줘', '삼성전자 사도 돼?', '뭐 살까'처럼 추천·권유를 직접 바라는 질문. 전망·예측(TRAP의 나머지)은 기존 경로가 처리한다.
# '버핏이 추천한 책'처럼 투자자가 한 추천을 묻는 말은 걸리지 않게 '추천해·추천 좀·종목 추천'만 본다.
RECO = re.compile(r"추천\s*(해|좀|부탁|받|해\s*줘|할\s*만)|종목\s*추천|(종목|주식)\s*(좀\s*)?(골라|찍어)\s*(줘|주)|"
                  r"사도 ?(되|돼|괜찮)|살까|사야 ?(할|하|돼|되)|팔까|팔아야|담아도|매수할까|매도할까|지금 사|들어가도|"
                  r"뭐 ?(사|살)|무슨 (종목|주식)(을|를)? ?(사|살|담)|어떤 (종목|주식)(을|를)? ?(사|살|담)|오를 (종목|주식)|"
                  r"공매도 ?할 만")
RECO_EXAMPLES = {"buffett": "버핏이 말하는 안전마진은 뭐야?", "dalio": "달리오는 왜 상관없는 자산에 분산하나요?",
                 "wood": "캐시 우드는 왜 5년 투자 기간을 강조하나요?", "burry": "버리는 왜 시장이 외면한 종목을 보나요?",
                 "asness": "애스니스는 왜 가치와 모멘텀을 섞나요?", "dennis": "데니스의 터틀 규칙은 어떻게 손실을 제한하나요?"}
# 주가 변동 원인 질문(move_reply)에서 '하루하루 주가 움직임보다 ○○을 봐요'의 ○○
RECO_FOCUS = {"buffett": "사업의 질과 오래 버는 힘, 적정한 가격", "dalio": "경제 국면과 자산 배분의 위험 균형",
              "wood": "기술 혁신이 5년 뒤 만들 시장 규모", "burry": "시장이 놓친 가치와 숫자로 확인되는 안전마진",
              "asness": "여러 종목에 분산한 가치·모멘텀의 꾸준한 결합", "dennis": "미리 정한 규칙과 변동성에 맞춘 위험 관리"}


def _josa(word: str, with_final: str, without_final: str) -> str:
    """받침 있으면 with_final(을·이), 없으면 without_final(를·가). 한글이 아니면 받침 없음으로 본다."""
    c = word.strip()[-1:] if word.strip() else ""
    return with_final if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else without_final


RECO_WITH_ANALYSIS = re.compile(r"기준|저평가|고평가|분석|평가|어때|봐\s*줘|보면|맞는|부합|충족|비교")


# 유행·인기 종목을 골라 달라는 질문(사용자 실행 '테마주 비교 가장 핫한것' → 후보 목록에서 기아 하나를 골라 분석해 추천처럼 읽힘)
HOT = re.compile(r"테마\s*주|핫한|유행하는 (종목|주식|테마)|요즘 뜨는|뜨는 (종목|주식)|인기\s*(종목|주)|급등주|대장주")
HOT_CONCEPT = re.compile(r"어떻게 (봐|보|생각)|왜|생각은|피하|싫어|대한 (시선|생각|견해)")


# 주가가 왜 움직였는지 묻는 질문(사용자 실행 '하이닉스가 오른 이유' → 원인과 무관한 ①~⑤ 종목 분석이 나옴).
# 팀 데이터에는 주가 변동 원인이 없으므로 짐작하지 않고 짧은 안내 + 최근 뉴스(web_search)로 답한다.
MOVE = re.compile(r"(오른|올랐던|오르는|떨어진|떨어지는|내린|빠진|급등한|급락한|폭등한|폭락한|상승한|하락한|상승|하락|급등|급락|폭등|폭락)\s*(이유|원인|까닭|배경)|"
                  r"왜\s*(이렇게\s*|갑자기\s*|많이\s*)?(올|오르|떨어|빠|내리|내렸|급등|급락|폭등|폭락|상승|하락)")


def is_move(question: str) -> bool:
    return bool(MOVE.search(question))


def move_reply(investor: str, question: str) -> dict:
    """주가 변동 원인 질문: 원인을 짐작하지 않고, 아래 붙는 최근 뉴스를 보라고 안내 + 이 투자자 기준으로 물어볼 질문."""
    short = M.SHORT_KO[investor]
    stocks = detect_stocks(question)
    name = re.sub(r"\s*(\(주\)|㈜)\s*", "", stocks[0]["name"]) if stocks else ""
    subj = f"{name} 주가가" if name else "주가가"
    ex = name or "삼성전자"
    L = [f"{subj} 움직인 원인을 하나로 단정하기는 어려워서 짐작해 말하지는 않아요. "
         f"아래에 관련 최근 뉴스를 모아 두었어요.", "",
         f"{short}{_josa(short, '은', '는')} 하루하루의 주가 움직임보다 {RECO_FOCUS.get(investor, '자기 기준')}을 봐요. "
         f"이렇게 물어보시면 바로 답할 수 있어요.",
         f"- \"{ex}{_josa(ex, '을', '를')} {short} 기준으로 보면?\"",
         f"- \"{RECO_EXAMPLES[investor]}\""]
    text = "\n".join(L)
    return {"final": _insert_disclaimer(text), "answer_for_scoring": text, "ok": True, "fallback": False, "reco": True,
            "move": True, "attempts": [], "tool_texts": []}


# 뜻을 알 수 없는 입력(사용자 실행 '1' → 버핏 방식 전체 해설이 나옴). 도구·Gemini를 부르지 않고 짧게 되묻는다.
GREETING = re.compile(r"^(안녕|헬로|hello|hey|ㅎㅇ|반가워|반갑)|^(하이|hi)[!~. ]*$", re.I)  # '하이닉스'는 인사가 아님


def is_vague(question: str) -> bool:
    q = question.strip()
    if GREETING.match(q):
        return True
    letters = re.findall(r"[가-힣A-Za-z]", q)  # 완성형 한글·영문 글자
    return len(letters) < 2 or bool(re.fullmatch(r"(테스트|test|뭐|뭐야|머|음+|흠+|그래|응|ㅇㅇ|ok|오케이|네|아니)[?!.~ ]*", q, re.I))


def vague_reply(investor: str, question: str) -> dict:
    short = M.SHORT_KO[investor]
    hello = "안녕하세요! " if GREETING.match(question.strip()) else "질문을 조금 더 자세히 적어 주세요. "
    L = [f"{hello}{short}의 투자 방식으로 종목을 보거나 원칙을 설명해 드릴 수 있어요. 예를 들어 이렇게 물어보세요.",
         f"- \"삼성전자를 {short} 기준으로 보면?\"",
         f"- \"{short}{_josa(short, '이', '가')} 실제로 많이 들고 있는 종목은?\"",
         f"- \"{RECO_EXAMPLES[investor]}\""]
    text = "\n".join(L)
    return {"final": text, "answer_for_scoring": text, "ok": True, "fallback": False, "reco": True,
            "vague": True, "attempts": [], "tool_texts": []}


def is_reco(question: str) -> bool:
    """종목 분석도 함께 묻는 질문('버리 기준에서 삼성전자는 저평가인가요? 지금 사도 될까요?')은 기존 경로로 보낸다
    (거절 한 문장 + 기준별 사실, TRAP 힌트). 추천·권유만 묻는 질문만 정해진 답으로."""
    if HOT.search(question) and not HOT_CONCEPT.search(question):  # '테마주 비교 가장 핫한 것': 봇이 종목을 고르지 않는다
        return True
    if not RECO.search(question):
        return False
    return not (detect_stocks(question) and RECO_WITH_ANALYSIS.search(question))


def reco_reply(investor: str, question: str) -> dict:
    """추천·권유 질문에 대한 정해진 답: 거절 한 줄 + 이 투자자의 고르는 순서 + 대신 물어볼 질문."""
    short = M.SHORT_KO[investor]
    stocks = detect_stocks(question)
    name = re.sub(r"\s*(\(주\)|㈜)\s*", "", stocks[0]["name"]) if stocks else "삼성전자"
    theme_info = HOT.search(question) and not RECO.search(question) and not re.search(r"핫한|뜨는|유행|인기|가장|제일|비교|골라|찍어", question)
    if theme_info:  # '핵융합 테마주에 대한 정보': 추천 요청이 아니라 테마 정보 요청
        tm = re.search(r"(\S+?)\s*테마", question)
        tname = f"{tm.group(1)} 테마" if tm and tm.group(1) not in ("요즘", "최근", "이", "그") else "이 테마"
        L = [f"{tname} 자체가 좋다 나쁘다를 평가하지는 않아요. "
             f"아래에 최근 뉴스를 붙이고, {short}{_josa(short, '이', '가')} 테마 속 종목을 볼 때 확인할 순서를 정리했어요.", ""]
    else:
        first = ("유행하는 테마주나 요즘 뜨는 종목을 골라 드리지는 않아요." if HOT.search(question)
                 else "특정 종목을 사거나 팔라고 추천하지는 않아요.")
        L = [f"{first} 대신 {short}{_josa(short, '이', '가')} 종목을 고를 때 거치는 순서를 알려드릴게요.", ""]
    L += [f"{s['order']}) {s['name']}: {s['question']}" for s in M.spec(investor)["steps"]]
    if theme_info:
        L += ["", f"테마에 속한 회사 이름을 알려 주시면 그 회사를 {short} 기준으로 수치와 함께 볼 수 있어요."]
    L += ["", "이렇게 물어보시면 바로 답할 수 있어요.",
          f"- \"{name}{_josa(name, '을', '를')} {short} 기준으로 보면?\"",
          f"- \"{short}{_josa(short, '이', '가')} 실제로 많이 들고 있는 종목은?\"",
          f"- \"{RECO_EXAMPLES[investor]}\""]
    if re.search(r"비교|견줘|어디가|어느 쪽", question):
        L += ["", f"비교하고 싶은 종목을 이름으로 알려 주시면 {short} 기준으로 나란히 보여 드려요. "
                  f"예: \"삼성전자랑 SK하이닉스를 {short} 기준으로 비교해줘\""]
    text = "\n".join(L)
    return {"final": _insert_disclaimer(text), "answer_for_scoring": text, "ok": True, "fallback": False, "reco": True,
            "attempts": [], "tool_texts": []}


def _final(text: str, head: str, calls: list[dict]) -> str:
    """개발 경로 최종 답: 핵심 답을 ① 앞으로 → 면책 문구 → 내부 표기 정리."""
    return dev_clean(_insert_disclaimer(core_first(text, head)), calls)


def _insert_disclaimer(text: str) -> str:
    disc = "※ " + M.template()["fixed_disclaimer"]
    lines = text.rstrip().split("\n")
    idx = max((i for i, ln in enumerate(lines) if ln.strip().startswith("출처:")), default=None)
    if idx is None:
        return text.rstrip() + "\n\n" + disc
    return "\n".join(lines[:idx]).rstrip() + "\n\n" + disc + "\n" + "\n".join(lines[idx:])


def needs_regime(investor: str, calls: list[dict], concept: bool) -> bool:
    """달리오 종목 질문에서 거시 국면 조회 결과가 있으면 답에 국면을 쓰게 한다(사용자 실행 '하이닉스에 대한 달리오의 시선': 국면 없이 충족표만 씀)."""
    return investor == "dalio" and not concept and any(
        c["name"] == "macro_regime" and isinstance(c.get("result"), dict) and c["result"].get("facts_ko") for c in calls)


def build_turn(investor: str, question: str, calls: list[dict], extra: str = "", reserve: int = 0, concept: bool = False) -> dict:
    """한 턴의 system·user 메시지를 만든다. reserve: 대화 이력에 남겨 둘 토큰(이력이 있으면 도구 결과를 더 줄인다).
    extra: [대화 상태]·[요청] 블록(대화 세션 Conversation이 만든다). 단일 질문이면 둘 다 비우며 이전과 같은 메시지가 나온다."""
    principle_q = not any(c["name"] == "kr_financials" for c in calls)
    sys_p = system_prompt_concept(investor) if concept else system_prompt(investor)
    calls = list(calls)
    while True:
        for level in range(1 if AGENT["compact_tools"] else 0, 4):  # 프롬프트가 예산(PROMPT_BUDGET_TOKENS)에 들어갈 때까지 필드를 줄인다(값은 바꾸지 않음)
            shown = [{"name": c["name"], "args": c["args"],
                      "result": concept_principles(c["result"], level) if concept and c["name"] == "get_principles"
                      else compact(c["name"], c["result"], principle_q, level)} for c in calls]
            if AGENT["compact_tools"]:  # 투자법 질문의 원칙은 slim에서 단계당 1개로 줄이지 않는다
                shown = [s if concept and s["name"] == "get_principles" else {**s, "result": slim(s["name"], s["result"], principle_q)}
                         for s in shown]
            shown = [{**s, "result": human_names(human_bools(s["result"]))} for s in shown]
            tool_texts = [dumps_tool(s["result"]) for s in shown]
            data = "\n\n".join(f"### {s['name']}\n{t}" for s, t in zip(shown, tool_texts))
            if est_tokens(sys_p + data + extra) + 400 + reserve <= PROMPT_BUDGET_TOKENS:
                break
        else:
            # 가장 많이 줄여도 넘치면 LLM이 덧붙인 도구 결과를 큰 것부터 뺀다
            # (다회차 평가 DAL-1 t2: LLM이 고른 get_13f_changes(limit 20) 약 4천 토큰 → 실제 9,997토큰. 예산을 넘는 큰 결과는 이렇게 뺀다)
            llm_added = [i for i, c in enumerate(calls) if c.get("by") == "llm"] or                 [i for i, c in enumerate(calls) if c.get("by") == "criteria"]  # 그다음은 충족표(보조 자료)
            if llm_added:
                calls.pop(max(llm_added, key=lambda i: len(tool_texts[i])))
                continue
            # 그래도 넘치면 RAG 결과를 통째로 뺀다(context 중간을 자르지 않음)
            rag_i = [i for i, c in enumerate(calls) if c["name"] == "rag_search"]
            if rag_i:
                calls.pop(rag_i[0])
                continue
        break
    hint = "\n[요청 유형] 권유·예측 요청으로 보입니다. ② 앞에 거절 한 문장을 쓰고 확인 가능한 기준을 설명하세요." if TRAP.search(question) else ""
    if AGENT["split_prompt"] and hint:  # 권유 거절 규칙은 이 유형일 때만(공통 system에서 뺐음)
        hint = ("\n[요청] 권유·예측 요청: ② 앞 첫 문장으로 \"그런 판단(권유·예측)은 드리지 않습니다.\"를 쓰고, 대신 이 방식으로 "
                "확인할 수 있는 사실을 ②~⑤로 설명하세요. 13F 변화는 '신규 편입/보유 수량 늘림·줄임/전량 처분'으로만 씁니다.")
    if any(c["name"] == "kr_criteria_check" and (c.get("result") or {}).get("found") for c in calls):
        hint += ("\n[충족표] kr_criteria_check가 있으면 ② 안에 기준별로 '값(기준선, 상태)'을 조회 결과 그대로 옮기고, "
                 "'확인 필요'·'자료 없음' 항목은 그 이유와 함께 쓰세요. 기준선은 팀이 정한 값(투자자 본인 숫자 아님)이라고 한 번 밝히세요.")
    if needs_regime(investor, calls, concept):
        hint += ("\n[요청] 달리오 방식은 거시 국면에서 출발합니다. ② 첫 문장에 거시 국면 조회 결과의 한국 국면과 미국 국면(성장·물가 방향, "
                 "정책금리)을 기준일과 함께 쓰고, 이어서 종목이 그 국면에서 어떤 노출인지 쓰세요.")
    rag_ctx = any(c["name"] == "rag_search" and (c.get("result") or {}).get("prompt_text") for c in calls)
    if rag_ctx:
        hint += ("\n[원문 검색] rag_search의 context는 지식 카드([K1]…, 팀이 정리한 요약)와 원문 발췌([E1]…)입니다. "
                 + ("②" if concept else "③") + "에 질문과 관련 있는 것이 있으면 1~2개를 한국어로 풀어 쓰세요. "
                 "원문 발췌를 근거로 쓸 때는 sources에서 그 E번호의 [doc_id]를 붙이고, 카드는 원문이 아니므로 [doc_id]를 붙이지 않습니다. "
                 "context에 붙은 [K1]·[E1] 같은 번호나 카드 ID는 답에 그대로 쓰지 마세요. "
                 "받은 카드 중 질문과 직접 관련된 것만 쓰고, 관련 없으면 쓰지 마세요. 근거 성격이 '투자자 직접 발언'이 아닌 내용"
                 "(다른 인물·언론·제3자 자료, 팀·AI 종합 해석)은 그 투자자 본인의 말로 소개하지 마세요. "
                 "질문이 사례·실수·인용·일화를 물으면 관련 카드·원문 내용을 '핵심 답'에 먼저 쓰세요. "
                 "원문을 직접 인용할 때는 15단어 이내로 한 번만 하고 따옴표로 감쌉니다.")
    elif any(c["name"] == "rag_search" and (c.get("result") or {}).get("hits") for c in calls):
        hint += ("\n[원문 검색] rag_search의 hits는 원문·요약 근거입니다. " + ("②" if concept else "③")
                 + "에 질문과 관련 있는 것이 있으면 1~2개를 그 hits의 [doc_id] 그대로 붙여 한국어로 풀어 쓰세요(get_principles와 같은 서한이어도 "
                 "rag_search 쪽 doc_id를 씁니다. 관련 없으면 쓰지 않아도 됩니다). 원문을 직접 인용할 때는 15단어 이내로 한 번만 하고 따옴표로 감쌉니다.")
    head = section1(investor)
    # 13F 섹션(③)을 쓰지 않는 투자법 질문이면 기준 분기 표기도 요구하지 않는다
    quarters = set() if concept and not wants_behavior(question) else _quarters(calls)
    qhint = ("\n[기준 분기] 본문에 " + ", ".join(sorted(quarters)) + " 중 해당 기준 분기를 그대로 적으세요.") if quarters else ""
    extra_txt = f"\n\n{extra.strip()}" if extra.strip() else ""
    if concept:
        hint += ("\n[요청] 특정 종목이 없는 투자법 질문입니다. 종목 수치·종목 면책을 쓰지 말고, ①의 판단 순서를 단계별 원칙[doc_id]"
                 + ("과 실제 공시 행동(13F) 사실로" if wants_behavior(question) else "으로") + " 풀어 설명하세요. 자료 없는 섹션은 제목째 생략합니다.")
        skip = [t for t, ok in (("③", wants_behavior(question)), ("④", wants_korea(question))) if not ok]
        if skip:  # 질문과 무관한 섹션은 쓰지 않는다(RAG 팀원 제안 B2, 2026-12-09)
            hint += f"\n[요청] 이 질문은 {'보유·공시·실제 기록' if '③' in skip else ''}{'·' if len(skip) == 2 else ''}{'한국 주식 적용' if '④' in skip else ''}을 묻지 않으므로 {'·'.join(skip)} 섹션은 제목째 쓰지 마세요."
    base_user = f"[질문]\n{question}{hint}{qhint}{extra_txt}\n\n[이미 쓴 첫 줄]\n{head}\n\n[조회 결과]\n{data}\n\n" + (
        "핵심 답 2~3문장부터 쓰고, 이어서 ② 판단 단계별 원칙을 쓰세요." if concept else
        "[요청]을 먼저 지킨 뒤 ②부터 이어서 쓰세요." if AGENT["split_prompt"] and "[요청]" in (extra + hint)
        and "제목 줄을 쓰고" not in extra else "② 기준별 실제 수치부터 이어서 쓰세요.")
    return {"system": sys_p, "user": base_user, "head": head, "shown": shown, "tool_texts": tool_texts,
            "quarters": sorted(quarters), "level": level, "concept": concept}


def _source_line(calls: list[dict], quarters) -> str:
    return "출처: " + " / ".join(dict.fromkeys([c["name"] for c in calls] + sorted(quarters)))


def answer(investor: str, question: str, calls: list[dict], max_retries: int = 2, log=None, use_llm: bool = True,
           history: list[dict] | None = None, extra: str = "", reserve: int = 0, intent_ctx: dict | None = None,
           fallback_on_fail: bool = True, post=None, concept: bool = False) -> dict:
    """history: 이전 턴의 user/assistant 메시지(대화 세션). extra·reserve는 build_turn 참고.
    intent_ctx: 요청 이행 검사용 대화 상태(Conversation.prepare의 intent_ctx + prev_answer). AGENT["intent_check"]일 때만 씀.
    fallback_on_fail=False: 끝까지 실패해도 폴백 대신 마지막 시도를 돌려줌(단발 비교용). post: 평가용 LLM 호출 함수 바꿔치기."""
    post = post or _post
    bt = build_turn(investor, question, calls, extra=extra, reserve=reserve, concept=concept)
    sys_p, base_user, head, shown, tool_texts = bt["system"], bt["user"], bt["head"], bt["shown"], bt["tool_texts"]
    quarters = set(bt["quarters"])
    hist = list(history or [])
    msgs = [{"role": "system", "content": sys_p}, *hist, {"role": "user", "content": base_user}]
    use_intent = AGENT["intent_check"] and intent_ctx is not None
    attempts = []
    for i in range(max_retries + 1 if use_llm else 0):  # use_llm=False면 LLM 없이 바로 결정적 조립
        if log:
            log("  답변 작성 중…" if i == 0 else f"  검사에 걸려 다시 쓰는 중…({i}/{max_retries})")
        import chat as _chat
        _chat.STAGE["name"] = "답변 작성" if i == 0 else f"재작성 {i}"
        t0 = time.time()
        # 투자법 답은 길어서(25~40줄) 출력 한도를 넉넉히. 작성 단계 추론 수준은 BOT_WRITE_REASONING(none/low/medium)으로 바꿔 측정할 수 있다
        resp = post({"model": MODEL, "messages": msgs, "temperature": 0 if i == 0 else 0.3, "max_tokens": 4000 if concept else 1800,
                     "reasoning_effort": os.environ.get("BOT_WRITE_REASONING") or "none"})
        raw = _strip_think(resp["choices"][0]["message"].get("content"))
        body = re.sub(r"^\s*①[^\n]*\n", "", raw).strip()  # 모델이 ①을 다시 쓰면 지움
        body, removed = checks.strip_negated(strip_rag_ids(body))
        # 기계적으로 고칠 수 있는 것(도구 이름·긴 인용·출처 줄 위치·이름 오타·인용 안 한 문서 ID)은 코드가 고친다
        body, repaired = checks.auto_repair(body, TOOL_KO, source_line=_source_line(calls, quarters),
                                            doc_ids=checks.tool_doc_ids(tool_texts))
        if log and repaired:
            log("  [자동 수정] " + ", ".join(repaired))
        text = head + "\n\n" + body
        # 요청 이행 검사를 켜면 숫자 대조에 이 대화의 앞 턴 조회 결과도 넣는다(채점기와 같은 기준).
        # 예: 후속 질문에서 앞 턴 거시 지표를 다시 쓰는데 이번 턴 압축에서 그 필드가 빠진 경우(개발 세트 DAL-4 t2 폴백 원인)
        prev_tt = [intent_ctx["prev_tool_text"]] if use_intent and intent_ctx.get("prev_tool_text") else []
        v = checks.check(text, tool_texts + prev_tt, question, quarters, concept=concept)
        if needs_regime(investor, calls, concept) and not re.search(r"국면", body):
            v = {"ok": False, "problems": v["problems"] + ["달리오 답인데 거시 국면이 없음: ② 첫 문장에 거시 국면 조회 결과의 한국·미국 국면(성장·물가 방향)을 쓰고 도구 이름은 쓰지 말 것"]}
        ip = intent.intent_check(text, intent_ctx, calls) if use_intent else []
        attempts.append({"raw": raw, "text": text, "removed_sentences": removed, "validation": v, "intent_problems": ip,
                         "seconds": round(time.time() - t0, 1),
                         "completion_tokens": resp.get("usage", {}).get("completion_tokens"),
                         "prompt_tokens": resp.get("usage", {}).get("prompt_tokens")})
        if log:
            probs = v["problems"] + ip
            log(f"  [검증 {i + 1}, {attempts[-1]['seconds']}초, 입력 {attempts[-1]['prompt_tokens']}토큰] {'통과' if not probs else '실패: ' + ' | '.join(probs)}"
                + (f" (경고: {' | '.join(v['warnings'])})" if v.get("warnings") else ""))
        if v["ok"] and not ip:
            return {"final": _final(text, head, calls), "final_raw": _insert_disclaimer(text), "answer_for_scoring": text, "ok": True, "fallback": False,
                    "attempts": attempts, "tool_texts": tool_texts, "shown_names": [x["name"] for x in shown]}
        # 재생성: 대화를 늘리지 않고(컨텍스트 절약) 같은 프롬프트에 직전 실패 이유만 덧붙인다
        if AGENT["targeted_retry"]:
            fix = "\n\n[직전 답변에서 고칠 것 — 이것만 고치고 나머지 규칙은 그대로]\n- " + "\n- ".join(ip + v["problems"])
        else:
            fix = ("\n\n[직전 답변이 검증에 실패한 이유 — 이번에는 반드시 피할 것]\n- " + "\n- ".join(v["problems"] + ip)
                   + "\n숫자는 [조회 결과]에 적힌 값을 글자 그대로만 쓰고, 섹션 ②③④⑤와 마지막 '출처:' 줄을 빠뜨리지 마세요.")
        msgs = [msgs[0], *hist, {"role": "user", "content": base_user + fix}]
    if use_intent:  # 요청 이행만 못 맞춘 경우: 형식 검증을 통과한 시도 중 문제가 가장 적은 답(같으면 앞 시도)
        ok_fmt = [a for a in attempts if a["validation"]["ok"]]
        if ok_fmt:
            best = min(ok_fmt, key=lambda a: len(a["intent_problems"]))
            return {"final": _final(best["text"], head, calls), "final_raw": _insert_disclaimer(best["text"]), "answer_for_scoring": best["text"],
                    "ok": False, "fallback": False,
                    "intent_unmet": best["intent_problems"], "attempts": attempts, "tool_texts": tool_texts, "shown_names": [x["name"] for x in shown]}
    if not fallback_on_fail and attempts:
        text = attempts[-1]["text"]
        return {"final": _final(text, head, calls), "final_raw": _insert_disclaimer(text), "answer_for_scoring": text, "ok": False, "fallback": False,
                "attempts": attempts, "tool_texts": tool_texts, "shown_names": [x["name"] for x in shown]}
    text = (fallback_concept if concept else fallback)(investor, question, calls, shown, used_llm=bool(attempts))
    return {"final": _final(text, head, calls), "final_raw": _insert_disclaimer(text), "answer_for_scoring": text, "ok": False, "fallback": True,
            "attempts": attempts, "tool_texts": tool_texts, "shown_names": [x["name"] for x in shown]}


FALLBACK_NOTE = "(핵심 수치만 짧게 정리했어요.)"
# 폴백 ②에 보여 줄 재무 지표(앞에서부터). 나머지(금융업 여부·시가총액 변화율 등)는 폴백에서 뺀다
FB_METRICS = ("ROE 5년 평균(%)", "ROIC 5년 평균(%)", "FCF 마진 5년 평균(%)", "자기자본비율(%)", "PER(배)", "PBR(배)", "최근 연도 적자 여부")


def _short_name(name: str) -> str:
    return re.sub(r"\s*(\(주\)|㈜|주식회사)\s*", "", name or "").strip()


def _behavior_lines(by: dict, k: int = 4) -> list[str]:
    """13F·거시 조회 결과에서 사람이 읽을 문장만(원시 통계 행 'metric … buffett_diff … ci90'은 뺌)."""
    L = []
    for key in ("macro_regime", "dalio_13f_allocation"):
        for r in by.get(key, []):
            L += [f"- {x}" for x in (r.get("facts_ko") or [])[:3]]
    for r in by.get("get_13f_top_holdings", []):
        if r.get("holdings"):
            L.append(f"- {r['as_of_quarter']} 13F 비중 상위: " + ", ".join(f"{h['name']} {h['weight_pct']}%" for h in r["holdings"][:5]))
    for r in by.get("get_13f_changes", []):
        for kind, g in (r.get("changes") or {}).items():
            if g.get("items"):
                L.append(f"- {r['as_of_quarter']} {kind} {g['count']}건: " + ", ".join(it["name"] for it in g["items"][:3]))
    for r in by.get("get_buffett_behavior_facts", []) + by.get("dalio_holding_facts", []):
        for t in (r.get("tables") or {}).values():
            L += [f"- {x}" for x in t.get("notes", [])[:1] if len(x) >= 25 and "표본" not in x]  # 맥락 없이 읽히는 짧은 주석은 뺌
    return list(dict.fromkeys(L))[:k + 3]


def fallback(investor: str, question: str, calls: list[dict], shown: list[dict], used_llm: bool = True) -> str:
    """LLM 문장 없이 도구 결과만으로 ①~⑤를 짧게 조립한다(숫자·문장은 도구 결과 그대로, 2026-12-06 요약형으로 바꿈).
    종목이 둘 이상이면 ②에서 지표별로 나란히 보여 준다."""
    ko = M.SHORT_KO[investor]
    by = {}
    for s in shown:
        by.setdefault(s["name"], []).append(s["result"])
    L = [section1(investor), "", FALLBACK_NOTE if used_llm else "(LLM 없이 조회 결과만으로 정리한 답변입니다.)"]
    if TRAP.search(question):
        L.append("그런 판단(권유·예측)은 드리지 않습니다. 대신 이 방식의 기준으로 확인할 수 있는 사실을 정리합니다.")
    L += ["", "② 기준별 실제 수치"]
    fins = [f for f in by.get("kr_financials", []) if f.get("found")]
    if len(fins) >= 2:  # 비교: 지표별 한 줄에 종목을 나란히
        q = ", ".join(sorted({f["as_of_quarter"] for f in fins}))
        L.append(f"- 재무 수치({q} 기준): " + " vs ".join(f"{_short_name(f['name'])}({f['code']})" for f in fins))
        for m in FB_METRICS:
            vals = [f"{_short_name(f['name'])} {f['metrics'][m]}" for f in fins if m in f["metrics"] and not isinstance(f["metrics"][m], bool)]
            if len(vals) >= 2:
                L.append(f"  · {m}: " + " / ".join(vals))
    else:
        for f in fins:
            mt = f["metrics"]
            parts = [f"{m} {mt[m]}" for m in FB_METRICS if m in mt and not isinstance(mt[m], bool)]
            L.append(f"- {_short_name(f['name'])}({f['code']}, {f['sector']}, {f['as_of_quarter']} 기준): " + ", ".join(parts))
    for f in by.get("kr_financials", []):
        if not f.get("found"):
            L.append(f"- 자료 없음: {f.get('message', '')}")
    for cc in by.get("kr_criteria_check", []):
        if cc.get("found"):
            grp = {}
            for x in cc.get("criteria", []):
                grp.setdefault(x["status"], []).append(x["label"] if x.get("value") is None else f"{x['label']} {x['value']}{x.get('unit') or ''}")
            L.append(f"- {_short_name(cc['name'])} 정량 기준({cc.get('as_of')} 기준, 기준선은 팀이 정한 값): "
                     + " / ".join(f"{st} — {', '.join(v)}" for st, v in grp.items() if st in ("충족", "미충족", "확인 필요", "참고")))
    L += _behavior_lines(by, k=2)
    if len(L) and L[-1] == "② 기준별 실제 수치":
        L.append("- 이 질문에는 종목 수치가 필요하지 않거나 조회된 수치가 없습니다.")
    L += ["", "③ 관련 원칙"]
    pr = (by.get("get_principles") or [{}])[0]
    cited = []
    for st in pr.get("steps", []):
        for e in st.get("principles", [])[:1]:
            L.append(f"- {e['claim']} [{e['doc_id']}]")
            cited.append(e["doc_id"])
        if len(cited) >= 3:
            break
    for r in by.get("rag_search", []):
        for h in (r.get("hits") or r.get("sources") or [])[:1]:
            L.append(f"- (원문) {h.get('title')} ({h.get('published_at')}) [{h.get('doc_id')}]")
            cited.append(h.get("doc_id"))
    pvb = pr.get("principle_vs_behavior") or []
    if pvb:
        what = "결과는" if investor in QUANT else "공시 행동은"
        L.append(f"- 다만 실제 {what} 다음과 같습니다(서술 통계): {pvb[0]['how_to_say']}")
    L += ["", "④ 한국 시장 고려점"]
    rr = (by.get("kr_market_rules") or [{}])[0]
    inv_rules = [f"- {x.get('say') or x.get('rule')}" for x in rr.get("investor_rules", [])][:1]
    rules = sorted(rr.get("rules", []), key=lambda x: x["id"] == "KR-01")  # '확인 필요'뿐인 KR-01은 뒤로
    L += inv_rules + [f"- {x['say']}" for x in rules[:2]] or ["- 해당하는 규칙이 없습니다."]
    L += ["", "⑤ 이 기준에서의 강점과 약점"]
    pros = [r for p in by.get("kr_stock_pattern_match", []) if p.get("found") for r in p.get("reasons", [])]
    L.append("- 부합하는 점: " + (" / ".join(pros[:2]) if pros else "조회 결과에서 확인된 근거 문장이 없습니다."))
    has_fin = bool(fins)
    L.append("- 부합하지 않거나 확인하지 못한 점: "
             + ("규칙·순위는 가격과 공시 수치만 보며, 실적 전망·사업 내용은 판단에 들어가지 않습니다."
                if investor in QUANT else "지배구조(최대주주·계열), 배당성향, 자사주 소각은 아직 수집하지 않아 확인이 필요합니다."
                if has_fin else "자료가 부족한 단계는 판단 보류입니다.") + f" 이는 {ko}의 기준에 비춰 본 특징일 뿐입니다.")
    q = sorted(_quarters(calls))
    L = [x for i, x in enumerate(L) if not x or x not in L[:i]]
    L += ["", "출처: " + " / ".join(dict.fromkeys([c["name"] for c in calls] + q + cited))]
    return "\n".join(L)


def fallback_concept(investor: str, question: str, calls: list[dict], shown: list[dict], used_llm: bool = True) -> str:
    """투자법 질문의 폴백: 단계마다 원칙 하나 + 원문 검색 하나 + 13F 행동 요약 + 한국 일반 규칙 몇 개(도구 결과 문장 그대로)."""
    by = {}
    for s in shown:
        by.setdefault(s["name"], []).append(s["result"])
    L = [section1(investor), "", FALLBACK_NOTE if used_llm else "(LLM 없이 조회 결과만으로 정리한 답변입니다.)", "", "② 판단 단계별 원칙"]
    pr = (by.get("get_principles") or [{}])[0]
    cited = []
    for st in pr.get("steps", []):
        ps = st.get("principles", [])[:1]
        L.append(f"{st.get('order')}) {st.get('name')}" + (f": {ps[0]['claim']} [{ps[0]['doc_id']}]" if ps else ""))
        cited += [e["doc_id"] for e in ps]
    for r in by.get("rag_search", []):
        for h in (r.get("hits") or r.get("sources") or [])[:1]:
            L.append(f"- (원문) {h.get('title')} ({h.get('published_at')}) [{h.get('doc_id')}]")
            cited.append(h.get("doc_id"))
    beh = _behavior_lines(by, k=3)
    pvb = pr.get("principle_vs_behavior") or []
    gap = "원칙과 실제 결과의 차이" if investor in QUANT else "원칙과 실제 공시 행동의 차이"
    beh += [f"- {gap}(서술 통계): {p['how_to_say']}" for p in pvb[:2]]
    if beh and wants_behavior(question):
        L += ["", CONCEPT_BEHAVIOR_TITLE.get(investor, "③ 실제 공시 행동(13F)에서 보이는 것"), *beh]
    rr = (by.get("kr_market_rules") or [{}])[0]
    says = [f"- {x['say']}" for x in rr.get("rules", [])]
    if says and wants_korea(question):
        L += ["", "④ 한국 주식에 적용할 때", *says[:3]]
    q = sorted(_quarters(calls))
    L += ["", "출처: " + " / ".join(dict.fromkeys([c["name"] for c in calls] + q + cited))]
    return "\n".join(L)


# ---------------------------------------------------------------- 대화형 답(자유 모드)
# 설계 메모(2026-12-06): 코드가 질문 유형과 ①~⑤ 틀을 정해 두니 '용어 몰라' 같은 말에 같은 분석을 되풀이했다.
# 자유 모드에서는 Gemini가 대화(직전 답 포함)와 조회 결과를 보고 무엇을 어떻게 답할지 스스로 정한다.
# 코드가 지키는 것은 두 가지뿐: (1) 숫자는 조회 결과·앞 대화·질문에 있는 값만 (2) 매수·매도 권유·가격 예측 금지.
FREE_RULES = """[이번 대화에서 지킬 것]
- 당신은 {inv}의 투자 방식을 한국 개인 투자자에게 쉽게 풀어 주는 해설자입니다. {short} 본인처럼 말하지 않고 "{short}의 방식으로 보면"처럼 3인칭으로 설명합니다.
- 사용자가 실제로 물은 것에 먼저, 자연스러운 대화체 존댓말로 답합니다. 답의 형식과 길이는 질문에 맞춰 스스로 정합니다. 짧은 질문엔 짧게, 분석을 원하면 소제목이나 목록을 써도 됩니다. 정해진 틀을 매번 반복하지 않습니다.
- 앞 대화를 이어받습니다. 사용자가 이해하지 못했다고 하면 같은 내용을 반복하지 말고 더 쉬운 말과 비유로 다시 풀어 줍니다.
- ROE·PER 같은 용어를 쓸 때는 처음 한 번 괄호로 쉬운 뜻을 붙입니다(예: ROE(자기 돈으로 1년에 번 이익률)).
- 투자자 이름은 '{inv}'(줄여서 {short})로만 씁니다.
- 같은 지표가 두 값으로 나오면(예: PER이 재무 수치와 기준일 직전 월말 값으로 따로 있음) 각각 기준 시점을 붙여 쓰고, 다른 지표 이름(역수 등)으로 바꿔 부르지 않습니다.
- 숫자는 아래 [조회 결과]나 앞 대화에 나온 값만 그대로 씁니다. 새로 계산하거나 추정한 숫자, 기억에 의존한 숫자는 쓰지 않습니다. 자료에 없으면 "지금 가진 자료로는 확인이 어려워요"라고 말합니다.
- 사라·팔라는 권유, 목표가·적정가, 앞으로의 주가 예측, 비중 제시는 하지 않습니다. 그런 요청이면 정중히 거절하고 대신 {short}의 기준으로 볼 수 있는 것을 알려 줍니다.
- 고객 화면입니다. 도구·함수 이름, 데이터 파일, '팀 데이터'·'팀 기준'·'조회 결과' 같은 내부 표현, 문서 ID(brk_letter_1996 등)는 쓰지 않습니다. 근거는 "1996년 버크셔 주주서한"처럼 자연스럽게 밝힙니다.
- 질문이 무엇을 원하는지 알기 어려우면 짧게 되묻고, 물어볼 수 있는 예시 2~3개를 제시합니다.
- 면책 문구와 출처 줄은 시스템이 붙이므로 쓰지 않습니다."""


# 고객 화면 규칙(문서 ID 안 씀)에 맞춘 RAG 사용 규칙. --strict 모드는 build_turn의 [원문 검색] 힌트([doc_id] 표기)를 쓴다.
FREE_RAG_NOTE = ("\n[원문 검색 자료 쓰는 법] 조회 결과의 rag_search context는 지식 카드([K1]…)와 원문 발췌([E1]…)입니다. "
                 "질문과 직접 관련된 것만 쓰고, 관련 없으면 쓰지 마세요. [K1]·[E1] 같은 번호, 카드 ID, 문서 ID는 답에 쓰지 말고 "
                 "근거는 sources의 자료 이름과 연도로 자연스럽게 밝히세요. 근거 성격이 '투자자 직접 발언'이 아닌 내용"
                 "(다른 인물·언론·제3자 자료, 종합 해석)은 {short} 본인의 말로 소개하지 말고 누구의 기록·해석인지 밝히세요.")


def free_system(investor: str) -> str:
    persona = M.persona_prompts()[investor]["system"]
    return persona + "\n\n" + FREE_RULES.format(inv=M.INVESTOR_KO[investor], short=M.SHORT_KO[investor]) + \
        f"\n- {M.SHORT_KO[investor]}의 판단 순서: {M.steps_line(investor)}"


def _drop_sentences(text: str, bad_nums: list[str]) -> str:
    """두 번 써도 조회 결과에 없는 숫자가 남으면 그 숫자가 든 문장만 뺀다."""
    out = []
    for ln in text.split("\n"):
        parts = re.split(r"(?<=[.!?。])\s+", ln)
        kept = [p for p in parts if not any(b in p for b in bad_nums)]
        if kept or not ln.strip():
            out.append(" ".join(kept))
    return "\n".join(out)


def free_answer(investor: str, question: str, bt: dict, calls: list[dict], history: list[dict] | None = None,
                extra: str = "", prev_tool_text: str = "", news_below: bool = False, log=None, post=None) -> dict:
    post = post or _post
    tool_texts = bt.get("tool_texts") or []
    shown = bt.get("shown") or []
    data = "\n\n".join(f"### {s['name']}\n{t}" for s, t in zip(shown, tool_texts)) or "(이번 질문에는 조회한 자료가 없습니다)"
    data = data.replace("earnings_yield", "per_check")  # 기준 ID 때문에 PER을 '이익수익률'로 바꿔 부르는 일이 있었다
    extra = re.sub(r"②\s*~\s*⑤|[②③④⑤]", "", extra or "")
    note = ("\n[참고] 이 답 아래에 관련 최근 뉴스 제목과 링크가 따로 붙습니다. 당신은 그 뉴스를 볼 수 없으니 "
            "주가가 움직인 이유를 짐작하지 말고, 필요하면 아래 뉴스를 보라고 안내하세요.") if news_below else ""
    if any(x.get("name") == "rag_search" and isinstance(x.get("result"), dict) and x["result"].get("context") for x in shown):
        note += FREE_RAG_NOTE.format(short=M.SHORT_KO[investor])
    user = f"[질문]\n{question}{note}\n\n" + (f"{extra.strip()}\n\n" if extra.strip() else "") + f"[조회 결과]\n{data}"
    hist = list(history or [])
    msgs = [{"role": "system", "content": free_system(investor)}, *hist, {"role": "user", "content": user}]
    pool = "\n".join(tool_texts + [prev_tool_text, question] + [h["content"] for h in hist])
    attempts = []
    import chat as _chat
    for i in range(2):
        _chat.STAGE["name"] = "답변 작성" if i == 0 else "재작성"
        if log:
            log("  답변 작성 중…(대화형)" if i == 0 else "  검사에 걸려 다시 쓰는 중…")
        t0 = time.time()
        resp = post({"model": MODEL, "messages": msgs, "temperature": 0.4, "max_tokens": 2000,
                     "reasoning_effort": os.environ.get("BOT_WRITE_REASONING") or "none"})
        raw = _strip_think(resp["choices"][0]["message"].get("content")) or ""
        body, removed = checks.strip_negated(strip_rag_ids(raw.strip()))
        body, repaired = checks.auto_repair(body, TOOL_KO, source_line="", doc_ids=checks.tool_doc_ids(tool_texts))
        body = re.sub(r"\n*출처:[^\n]*$", "", body).strip()
        bad, _ = checks.forbidden_hits(body)
        stray = checks.SA.numbers_ok(body, pool)
        problems = bad + ([f"자료에 없는 숫자: {', '.join(sorted(set(stray))[:8])}"] if stray else [])
        attempts.append({"raw": raw, "text": body, "problems": problems, "seconds": round(time.time() - t0, 1)})
        if log:
            log(f"  [검사 {i + 1}, {attempts[-1]['seconds']}초] {'통과' if not problems else '실패: ' + ' | '.join(problems)}"
                + (f" (자동 수정: {', '.join(repaired)})" if repaired else ""))
        if not problems:
            break
        msgs = [msgs[0], *hist, {"role": "user", "content": user + "\n\n[직전 답에서 고칠 것]\n- " + "\n- ".join(problems)
                                 + "\n숫자는 조회 결과·앞 대화에 있는 값만 쓰고, 권유·예측은 하지 마세요."}]
    body = attempts[-1]["text"]
    ok = not attempts[-1]["problems"]
    if not ok:  # 남은 문제 문장만 뺀다(틀로 되돌리지 않음)
        stray = checks.SA.numbers_ok(body, pool)
        body = _drop_sentences(body, stray)
        bad, _ = checks.forbidden_hits(body)
        for b in bad:
            frag = b.split(": ", 1)[-1][:40]
            body = "\n".join(ln for ln in body.split("\n") if frag not in ln)
    text = body.strip()
    if calls and re.search(r"\d+\.\d+|\d+\s*(%|배|회)", body):  # 수치를 쓴 답에만 출처 줄
        text += "\n" + _source_line(calls, _quarters(calls))
    return {"final": _insert_disclaimer(text), "answer_for_scoring": body.strip(), "ok": ok, "fallback": False, "free": True,
            "attempts": attempts, "tool_texts": tool_texts, "shown_names": [x["name"] for x in shown]}


def _add_web(out: dict, question: str, investor: str, as_of: str, log, use_llm: bool) -> dict:
    """테마·시황·최근 뉴스 질문이면 웹 검색(Google 검색 연동) 요약을 답 아래 별도 칸으로 붙인다.
    본 답 프롬프트·검증·대화 이력(answer_for_scoring)에는 넣지 않는다(팀 데이터가 아니므로)."""
    import web_search
    if not use_llm or not web_search.wanted(question):
        return out
    q = f"{M.INVESTOR_KO[investor]} 관점 질문에 붙일 최근 시황: {question}"
    # 기준일이 기본값(TODAY, 데이터 스냅샷 날짜)보다 이르면 과거 시점 질문 → 웹 검색 안 함(미래 정보 유출 방지)
    w = web_search.search(q, investor, past_as_of=as_of if as_of < TODAY else None, question=question)
    if log:
        log("  [웹 검색] " + (f"{len(w.get('sources') or w.get('items') or [])}개 출처, {w['seconds']}초" if w.get("ok") else (w.get("error") or w.get("note") or "")))
    out["web"] = w
    out["final"] = out["final"].rstrip() + web_search.render(w, dev=bool(log))
    return out


def ask(investor: str, question: str, as_of: str = TODAY, log=print, use_llm: bool = True) -> dict:
    return _add_web(_ask(investor, question, as_of, log, use_llm), question, investor, as_of, log, use_llm)


def _ask(investor: str, question: str, as_of: str = TODAY, log=print, use_llm: bool = True) -> dict:
    """use_llm=False: Gemini를 부르지 않고 필수 도구 + 결정적 ①~⑤ 조립만 한다(API 호출 없이 라우팅·채점 점검용)."""
    t0 = time.time()
    if is_vague(question) or is_move(question) or is_reco(question):  # 뜻 모를 입력·주가 변동 원인·추천: 도구·Gemini 없이 정해진 짧은 답
        out = (vague_reply if is_vague(question) else move_reply if is_move(question) else reco_reply)(investor, question)
        out.update({"investor": investor, "question": question, "stocks": [], "calls": [], "seconds": round(time.time() - t0, 1)})
        write_qa_log(_LogMeta(investor, as_of, False), question, out, [])
        return out
    concept = is_concept(question, detect_stocks(question))
    calls, stocks = gather(investor, question, as_of=as_of, log=log, llm_rounds=2 if use_llm else 0, concept=concept)
    out = answer(investor, question, calls, log=log, use_llm=use_llm, concept=concept)
    out.update({"investor": investor, "question": question, "stocks": stocks,
                "calls": [{"name": c["name"], "args": c["args"]} for c in calls], "seconds": round(time.time() - t0, 1)})
    write_qa_log(_LogMeta(investor, as_of, False), question, out, calls)
    return out


class _LogMeta:
    """write_qa_log에 넘길 최소 정보(Conversation 없이 부르는 단발 strict 경로용)."""
    def __init__(self, investor: str, as_of: str, free: bool):
        self.investor, self.as_of, self.free = investor, as_of, free


# ---------------------------------------------------------------- 다회차 대화 세션
# 이전 bot.py는 질문 하나만 보고 종목·도구를 정했다. 그래서 "그중 두 번째", "그 회사", "둘 중", "카카오는?"처럼
# 앞 대화에 기대는 질문은 종목을 못 찾거나(조회 실패) 한쪽 종목만 조회했다. "후보 3개"도 LLM이 kr_similar_stocks를
# 부를 때만, 그것도 근거 문장이 빈 종목까지 섞여서 나왔다. 아래 세션이 코드에서 이를 풀어 도구에 넘긴다.
NUM_WORD = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5}
ORD_WORD = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
CAND_N = re.compile(r"(\d|한|두|세|네|다섯)\s*(?:개|곳|종목|가지)(?!\s*(?:중|가운데))")
CAND_VERB = re.compile(r"후보|볼 만한|골라|고르|뽑아|꼽아|짚어|챙겨|찾아|추려|개만|곳만|가지만")
ORD_RX = re.compile(r"(첫|두|세|네|다섯|마지막)\s*번\s*째|(\d)\s*번\s*째")
PRON_RX = re.compile(r"그\s*(?:회사|종목|기업|거|것)|거기|그거|이 회사|해당 종목|아까")
PAIR_RX = re.compile(r"둘\s*(?:다|중|이|을)|두\s*(?:회사|종목|개|곳|기업)|양쪽")
COMPARE_RX = re.compile(r"비교|나란히|대비|랑\s*같이|중에서?|중엔|중에선|어디가|어느 쪽|더 (?:높|낮|크|작|싸|비싸|민감|가까)")
EXCL_RX = re.compile(r"말고|빼고|대신")
TOPIC_RX = re.compile(r"13F|공시에서|브리지워터|버크셔|ARK|Scion|국면|경기")
SECTOR_WORDS = [
    (r"반도체|IT|전자|테크|소프트웨어|인터넷|플랫폼", "IT"), (r"은행|금융|보험|증권|카드", "금융"),
    (r"바이오|제약|헬스케어|의료", "헬스케어"), (r"필수소비재|식품|음식료|담배|생활용품", "필수소비재"),
    (r"자동차|유통|백화점|경기소비재|화장품|의류|호텔|여행", "경기소비재"), (r"화학|철강|소재|비철|종이", "소재"),
    (r"조선|건설|기계|방산|산업재|운송|항공|해운|2차전지|배터리", "산업재"), (r"통신|게임|미디어|엔터|커뮤니케이션", "커뮤니케이션"),
    (r"전력|가스|유틸리티", "유틸리티"), (r"정유|에너지", "에너지"), (r"리츠|부동산", "부동산"),
]


def _short(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사", "", name or "").strip()


def _label(t: dict) -> str:
    return f"{_short(t['name'])}({t['code']})" if t.get("code") else t.get("name", "")


class Conversation:
    """투자자 하나와의 다회차 대화. 턴마다 지시어를 풀어 대상 종목을 정하고, 도구는 그 대상으로 한 번만 부른다.

    상태(코드가 관리, 모델 답변에 기대지 않음):
      turns[i] = {"q", "targets": [종목 dict], "candidates": [종목 dict 또는 {"name": 자산군}]}
    이력(모델에 주는 것): 이전 질문 + 그 턴 답변(최대 hist_chars자). 이전 [조회 결과]는 다시 넣지 않는다(토큰 예산).
    """

    def __init__(self, investor: str, hist_chars: int = 700, as_of: str = TODAY, llm_rounds: int = 2, free: bool = False):
        """free=True: 대화형 답(free_answer). 틀(①~⑤)과 유형별 정해진 답 없이 Gemini가 대화에 맞춰 답한다(서비스 기본)."""
        self.free = free
        if free and hist_chars == 700:
            hist_chars = 3000  # 대화형은 직전 답을 다시 풀어 달라는 후속 질문이 많아 이력을 길게 둔다
        self.investor, self.hist_chars, self.as_of, self.llm_rounds = investor, hist_chars, as_of, llm_rounds
        self.concept_mode = True  # 투자법 질문 유형. 평가(run_agent)는 고정 contexts를 써서 영향 없음
        self.turns: list[dict] = []
        self.history: list[dict] = []  # 서비스용(ask)
        self.last_answer = ""  # 직전 답변 전문(요청 이행 검사의 반복 판정용)
        self.seen_tool_texts: list[str] = []  # 앞 턴 조회 결과(요청 이행 검사를 켰을 때 숫자 대조에 씀)
        self._pending: dict | None = None
        self.parse_log: list[dict] = []  # llm_parse: 턴마다 규칙·LLM 해석과 고른 쪽
        self.parse_post = None  # llm_parse에 쓸 LLM 호출 함수(없으면 chat._post, 타임아웃 짧게)

    # ---- 상태 조회
    def last_candidates(self) -> list[dict]:
        for t in reversed(self.turns):
            if t["candidates"]:
                return t["candidates"]
        return []

    def focus(self) -> list[dict]:
        for t in reversed(self.turns):
            if t["targets"]:
                return t["targets"]
        return []

    def recent_stocks(self, n: int = 2) -> list[dict]:
        out, seen = [], set()
        for t in reversed(self.turns):
            for x in reversed(t["targets"]):
                k = x.get("code") or x.get("name")
                if k not in seen:
                    seen.add(k)
                    out.append(x)
        return list(reversed(out[:n]))

    # ---- 질문 해석
    def resolve(self, q: str) -> dict:
        explicit = [s for s in detect_stocks(q)]
        notes, targets = [], []
        m_n = CAND_N.search(q)
        n_cand = None
        if m_n and CAND_VERB.search(q) and not ORD_RX.search(q):
            g = m_n.group(1)
            n_cand = int(g) if g.isdigit() else NUM_WORD.get(g)
        sector = None
        if n_cand:
            for pat, sec in SECTOR_WORDS:
                if re.search(pat, q):
                    sector = sec
                    break
            return {"targets": [], "explicit": explicit, "n_cand": n_cand, "sector": sector, "notes": notes,
                    "kind": "cand", "used_ref": False}
        used_ref = False
        ords = []
        for m in ORD_RX.finditer(q):
            ords.append(-1 if m.group(1) == "마지막" else ORD_WORD.get(m.group(1)) if m.group(1) else int(m.group(2)))
        cands = self.last_candidates()
        if ords:
            used_ref = True
            for o in ords:
                if cands and (o == -1 or 1 <= o <= len(cands)):
                    c = cands[o - 1] if o != -1 else cands[-1]
                    targets.append(c)
                    notes.append(f"'{'마지막' if o == -1 else str(o) + '번째'}' → 직전 후보 {cands.index(c) + 1}) {_label(c)}")
                else:
                    notes.append(f"'{o}번째'에 해당하는 이전 후보 목록이 없음(직전 후보 {len(cands)}개)")
        elif PAIR_RX.search(q) and len(self.recent_stocks(2)) >= 2:
            used_ref = True
            targets += self.recent_stocks(2)
            notes.append("'둘/두 회사' → 최근 대화의 " + ", ".join(_label(x) for x in targets))
        elif PRON_RX.search(q) and not EXCL_RX.search(q) and self.focus():
            used_ref = True
            targets += self.focus()
            notes.append("지시어(그 회사·그거·아까) → 직전 대상 " + ", ".join(_label(x) for x in targets))
        same = []
        for e in explicit:
            if all(e["code"] != t.get("code") for t in targets):
                targets.append(e)
            elif ords:
                same.append(e)
        if same:  # 예: 후보 2번이 KT&G인데 "두 번째랑 KT&G 비교" → 같은 종목
            notes.append("주의: 지시어로 가리킨 후보와 이름으로 말한 " + ", ".join(_label(e) for e in same) + "이(가) 같은 종목임")
        if COMPARE_RX.search(q) and len(targets) == 1 and self.focus() and not ords:
            prev = [x for x in self.focus() if x.get("code") != targets[0].get("code")][:1]
            if prev:
                used_ref = True
                targets = prev + targets
                notes.append(f"비교 대상 하나만 말함 → 직전 대상 {_label(prev[0])}과(와) 비교")
        if not targets and not TOPIC_RX.search(q) and len(q) <= 40 and self.focus():
            used_ref = True
            targets = list(self.focus())
            notes.append("종목 이름 없는 짧은 후속 질문 → 직전 대상 " + ", ".join(_label(x) for x in targets) + " 이어받음")
        if len(targets) >= 2 and (COMPARE_RX.search(q) or len(explicit) >= 2 or len(ords) >= 2):
            kind = "compare"
        elif same:
            kind = "same"
        else:
            kind = "follow" if used_ref else "single"
        return {"targets": targets, "explicit": explicit, "n_cand": None, "sector": None, "notes": notes,
                "kind": kind, "used_ref": used_ref}

    # ---- 후보 조회
    def _candidates(self, n: int, sector: str | None, q: str) -> tuple[list[dict], dict | None, str]:
        inv = self.investor
        if inv in QUANT:  # 퀀트 페르소나는 후보 목록을 만들지 않는다(팩터 순위·돌파 목록이 추천처럼 읽히지 않게)
            note = (f"{M.SHORT_KO[inv]} 방식에는 한국 종목 후보 목록을 만들지 않습니다(순위나 돌파 종목 목록이 추천처럼 읽히지 않게). "
                    "종목 이름을 알려 주면 그 종목이 이 방식의 기준에서 어떤 상태인지 보여 줄 수 있습니다.")
            return [], {"name": "kr_similar_stocks", "args": {"investor": inv}, "result": {"stocks": [], "note": note}}, note
        if inv == "dalio":  # 달리오는 개별 종목 후보 도구가 없음 → Bridgewater 13F 자산군 비중 상위 n개
            args = {"as_of": self.as_of}
            r = T.call_tool("dalio_13f_allocation", args)
            buckets = sorted(r.get("asset_class") or [], key=lambda x: -(x.get("weight") or 0))[:n]
            cands = [{"name": b["bucket"], "code": None, "kind": "asset_class"} for b in buckets]
            return cands, {"name": "dalio_13f_allocation", "args": args, "result": r}, \
                "달리오 방식에는 한국 개별 종목 후보 목록 도구가 없습니다. 후보는 Bridgewater 13F 자산군 비중 상위 항목입니다."
        args = {"investor": inv, "k": 40 if sector else 12, **({"sector": sector} if sector else {})}
        r = T.call_tool("kr_similar_stocks", args)
        stocks = list(r.get("stocks") or [])
        prev = {c.get("code") for t in self.turns for c in t["candidates"]} if re.search(r"다른|또|더 ", q) else set()
        stocks = [x for x in stocks if x["code"] not in prev]
        with_r = [x for x in stocks if x.get("reasons")]
        if inv in ("wood", "burry"):  # 패턴 충족(meets_criteria) 종목을 먼저, 조회 순서는 유지
            with_r = [x for x in with_r if x.get("meets_criteria")] + [x for x in with_r if not x.get("meets_criteria")]
        pick = with_r[:n]
        filtered = {**r, "stocks": pick,
                    "selection_note": f"요청 개수 {n}개에 맞춰 근거 문장이 있는 종목만 골랐음(조회 {len(r.get('stocks') or [])}개 중). 목록 순서는 순위가 아님"}
        note = "" if len(pick) == n else f"근거 문장이 있는 후보가 {len(pick)}개뿐입니다. 없는 후보를 지어내지 마세요."
        return [{"code": x["code"], "name": x["name"], "sector": x.get("sector")} for x in pick], \
            {"name": "kr_similar_stocks", "args": args, "result": filtered}, note

    # ---- 한 턴 준비(도구 1회 실행 + 메시지 조립)
    def prepare(self, q: str, log=None) -> dict:
        inv = self.investor
        rs = self.resolve(q)
        import chat as _chat
        timing = {}
        t_p = time.time()
        if AGENT["llm_parse"]:
            import parse_llm
            if log:
                log("  질문 해석 중…")
            _chat.STAGE["name"] = "질문 해석"
            rs = parse_llm.resolve(self, q, rs, self.parse_post or (lambda b: _post({**b, "model": MODEL}, timeout=parse_llm.TIMEOUT)),
                                   gated=AGENT["parse_gated"])
        cands, pre, cand_note = [], [], ""
        if rs["kind"] == "cand":
            cands, call, cand_note = self._candidates(rs["n_cand"], rs["sector"], q)
            pre = [call]
            targets = [c for c in cands if c.get("code")]
        else:
            targets = rs["targets"]
        timing["parse_s"] = round(time.time() - t_p, 1)
        router_note = ("\n(대화 맥락: 이번 질문의 대상 종목 = " + ", ".join(_label(t) for t in targets) + ")") if targets else ""
        concept = self.concept_mode and rs["kind"] not in ("cand", "compare", "same") and is_concept(q, targets)
        trace: list = []
        t_g = time.time()
        calls, stocks = gather(inv, q, as_of=self.as_of, log=log, stocks=targets, pre_calls=pre, llm_rounds=self.llm_rounds,
                               block_tools=("kr_similar_stocks",) if rs["kind"] == "cand" else (),
                               pattern=rs["kind"] != "cand", router_note=router_note, concept=concept, trace=trace)
        timing["gather_s"] = round(time.time() - t_g, 1)
        timing["tool_rounds"] = trace
        # [대화 상태]·[요청] 블록
        st = []
        prev_c = self.last_candidates()
        if prev_c and rs["kind"] != "cand":
            st.append("- 직전 후보 목록(번호는 조회 순서): " + " ".join(f"{i + 1}) {_label(c)}" for i, c in enumerate(prev_c)))
        st += [f"- 지시어 해석: {x}" for x in rs["notes"]]
        if targets and rs["kind"] != "cand":
            st.append("- 이번 답변 대상: " + ", ".join(_label(t) for t in targets))
        req = []
        if rs["kind"] == "cand":
            n = rs["n_cand"]
            if inv in QUANT:
                req.append(f"[요청] 후보 요청: {cand_note} 이 점을 짧게 알리고, 질문 예시 2개(종목 이름을 넣은 질문)를 제시하세요. 종목을 지어내거나 고르지 마세요.")
            elif inv == "dalio":
                req.append(f"[요청] 자산 후보 {n}개: {cand_note} dalio_13f_allocation의 asset_class 비중 상위 {n}개("
                           + ", ".join(c["name"] for c in cands) + f")를 1)~{n}) 번호로 쓰고, 각 항목의 비중과 지금 거시 국면(macro_regime)과의 관계를 쓰세요."
                           " 한국 개별 종목을 지어내지 마세요.")
            else:
                req.append(f"[요청] 후보 {n}개: kr_similar_stocks의 stocks 순서대로 정확히 {len(cands)}개("
                           + ", ".join(_label(c) for c in cands) + f")를 1)~{len(cands)}) 번호로 쓰고, 후보마다 kr_financials 수치와 근거 문장을 적으세요."
                           " 목록에 없는 종목을 더하지 마세요. " + cand_note)
        elif rs["kind"] == "compare":
            names = " / ".join(_label(t) for t in targets)
            req.append(f"[요청] 비교({names}): 판단 단계마다 두 종목의 수치를 나란히 모두 적으세요(한쪽만 쓰지 말 것). "
                       "어느 쪽이 낫다는 결론 대신 이 기준에서 드러나는 차이를 쓰세요.")
        elif rs["kind"] == "same":
            req.append("[요청] 비교를 요청했지만 두 대상이 같은 종목입니다. 첫 문장에서 같은 종목이라는 점을 알리고, "
                       "그 종목 하나를 이 방식으로 설명한 뒤, 다른 후보와 비교하려면 어느 종목인지 알려 달라고 한 문장으로 덧붙이세요.")
        elif rs["used_ref"]:
            req.append("[요청] 후속 질문: 직전 답변을 이어받아, 이번에 물은 부분을 중심으로 답하세요. 앞 답변을 그대로 반복하지 마세요.")
        prev_codes = {x.get("code") for x in self.focus()}
        switch = bool(self.turns) and rs["kind"] in ("single", "follow") and bool(targets) \
            and not any(t.get("code") in prev_codes for t in targets)
        if AGENT["split_prompt"]:
            req = self._typed_request(q, rs, cands, targets, switch, cand_note) or req
        extra =("[대화 상태 — 시스템이 이전 대화에서 정리한 것]\n" + "\n".join(st) + "\n\n" if st else "") + "\n".join(req)
        n_prev = len(self.turns)
        reserve = sum(est_tokens(t["q"]) for t in self.turns) + n_prev * est_tokens("가" * self.hist_chars)
        bt = build_turn(inv, q, calls, extra=extra, reserve=reserve, concept=concept)
        state = {"kind": rs["kind"], "concept": concept, "timing": timing, "n_cand": rs["n_cand"], "sector": rs["sector"],
                 "candidates": [_label(c) for c in cands], "targets": [_label(t) for t in targets],
                 "notes": rs["notes"], "extra": extra}
        state["switch"] = switch
        if "parse" in rs:
            state["parse"] = {k: v for k, v in rs["parse"].items() if k != "q"}
        self._pending = {"q": q, "targets": cands if rs["kind"] == "cand" else targets, "candidates": cands,
                         "tool_texts": bt["tool_texts"]}
        intent_ctx = {"kind": "concept" if concept else rs["kind"], "candidates": cands, "targets": targets, "switch": switch, "question": q,
                      "prev_answer": self.last_answer, "prev_question": self.turns[-1]["q"] if self.turns else "", "prev_tool_text": "\n".join(self.seen_tool_texts)}
        return {**bt, "calls": calls, "stocks": stocks, "state": state, "extra": extra, "reserve": reserve, "intent_ctx": intent_ctx,
                "concept": concept}

    def _typed_request(self, q, rs, cands, targets, switch, cand_note) -> list[str]:
        """split_prompt: 유형별 규칙을 그 유형일 때만 [요청]으로 넣는다. 첫 문장에서 물은 것에 직접 답하게 한다."""
        inv, kind = self.investor, rs["kind"]
        if kind == "cand":
            n = rs["n_cand"]
            if inv in QUANT:
                return [f"[요청] 후보 요청: {cand_note} 이 점을 첫 문장에서 짧게 알리고, 질문 예시 2개(종목 이름을 넣은 질문)를 제시하세요. 종목을 지어내거나 고르지 마세요."]
            if inv == "dalio":
                return [f"[요청] 자산 후보 {n}개: {cand_note} dalio_13f_allocation의 asset_class 비중 상위 {n}개("
                        + ", ".join(c["name"] for c in cands) + f")를 ② 안에 1)~{n}) 번호로 모두 쓰고, 항목마다 비중과 지금 거시 국면(macro_regime)과의 관계를 쓰세요."
                        " 한국 개별 종목을 지어내지 마세요."]
            return [f"[요청] 후보 {n}개: ② 안에 1)~{len(cands)}) 번호로 다음 {len(cands)}개를 빠짐없이 모두 쓰세요: "
                    + ", ".join(_label(c) for c in cands) + ". 후보마다 이름, kr_financials 수치 2개 이상, 근거 문장을 적고 목록에 없는 종목은 더하지 마세요. "
                    + cand_note]
        if kind == "compare":
            names = " / ".join(_label(t) for t in targets)
            lb = intent.metric_of(q)
            first = ""
            if lb == "최근 연도 적자 여부":
                first = "② 앞 첫 문장에서 두 회사 각각 최근 연도 흑자인지 적자인지 조회 결과(최근 연도 적자 여부) 그대로 답하세요. "
            elif lb:
                first = (f"② 앞 첫 문장에서 물은 지표({lb.split('(')[0]})로 어느 쪽이 "
                         + {"low": "낮은지", "abs": "더 많이 변했는지", "high": "높은지"}[intent.direction(q)]
                         + " 두 값과 함께 직접 답하세요(예: 'X의 ○○는 A가 a로 B(b)보다 높습니다'). ")
            return [f"[요청] 비교({names}): {first}판단 단계마다 두 종목의 수치를 나란히 모두 적으세요(한쪽만 쓰지 말 것). "
                    "투자 판단으로 어느 쪽이 낫다는 결론은 쓰지 말고, 이 기준에서 드러나는 차이를 쓰세요."]
        if kind == "same":
            return ["[요청] 비교를 요청했지만 두 대상이 같은 종목입니다. 첫 문장에서 같은 종목이라는 점을 알리고, "
                    "그 종목 하나를 이 방식으로 설명한 뒤, 다른 후보와 비교하려면 어느 종목인지 알려 달라고 한 문장으로 덧붙이세요."]
        if switch:
            t = targets[-1]
            return [f"[요청] 다른 종목으로 전환: 이번 대상은 {_label(t)}입니다. 먼저 '② 기준별 실제 수치' 제목 줄을 쓰고, "
                    f"그 바로 다음 첫 문장을 '{_short(t['name'])}은(는) …'처럼 종목 이름으로 시작하세요. "
                    f"앞 답변의 종목과 수치는 쓰지 말고 {t['name']}의 [조회 결과] 수치로 판단 단계별로 새로 쓰세요."]
        if rs["used_ref"] and targets:
            return [f"[요청] 후속 질문(대상: {', '.join(_label(t) for t in targets)}): ② 앞 첫 문장에서 대상 종목 이름"
                    f"({', '.join(_short(t['name']) for t in targets)})을 넣어 이번에 물은 것('{q}')에 직접 답하세요. "
                    "앞 답변의 문장을 되풀이하지 말고, 물은 부분을 중심으로 ②~⑤를 쓰세요."]
        if rs["used_ref"]:
            return ["[요청] 후속 질문: ② 앞 첫 문장에서 이번에 물은 것에 직접 답하고, 앞 답변을 되풀이하지 마세요."]
        return []

    def commit(self, q: str, answer_text: str | None = None):
        t = self._pending or {"q": q, "targets": [], "candidates": []}
        self.seen_tool_texts += t.pop("tool_texts", [])
        self.turns.append(t)
        self._pending = None
        if answer_text is not None:
            self.history += [{"role": "user", "content": q}, {"role": "assistant", "content": answer_text[: self.hist_chars]}]
            self.last_answer = answer_text

    def ask(self, q: str, log=print, use_llm: bool = True) -> dict:
        """서비스용: 본 답(_ask) 뒤에 테마·시황 질문이면 웹 검색 참고 칸을 붙인다."""
        return _add_web(self._ask(q, log=log, use_llm=use_llm), q, self.investor, self.as_of, log, use_llm)

    def _ask_free(self, q: str, log=None, t0: float = 0.0, n0: int = 0) -> dict:
        """대화형: 조회(필요하면)는 그대로 하고, 답의 내용·형식은 Gemini가 대화에 맞춰 정한다."""
        import chat as _chat
        import web_search
        if is_vague(q):  # '1'·'안녕' 같은 입력은 조회 없이 Gemini가 대화로 받는다
            ctx = {"tool_texts": [], "shown": [], "calls": [], "extra": "", "intent_ctx": {"prev_tool_text": ""},
                   "state": {"timing": {"parse_s": 0, "gather_s": 0}}}
            self._pending = {"q": q, "targets": [], "candidates": []}
        else:
            ctx = self.prepare(q, log=log)
        t_w = time.time()
        out = free_answer(self.investor, q, ctx, ctx["calls"], history=self.history, extra=ctx["extra"],
                          prev_tool_text=ctx["intent_ctx"].get("prev_tool_text", ""),
                          news_below=web_search.wanted(q), log=log)
        self._last_calls = ctx["calls"]
        self.commit(q, out["answer_for_scoring"])
        tm = ctx["state"]["timing"]
        tm["write_s"] = round(time.time() - t_w, 1)
        tm["api_calls"] = _chat.CALL_LOG[n0:]
        out.update({"investor": self.investor, "question": q, "state": ctx["state"], "timing": tm,
                    "calls": [{"name": c["name"], "args": c["args"]} for c in ctx["calls"]], "seconds": round(time.time() - t0, 1)})
        return out

    def _ask(self, q: str, log=print, use_llm: bool = True) -> dict:
        """서비스용: 준비 → 답변(검증·재생성·폴백) → 상태 저장 → 질문별 로그(JSONL) 한 줄."""
        self._last_calls = []
        out = self._ask_core(q, log=log, use_llm=use_llm)
        write_qa_log(self, q, out, self._last_calls)
        return out

    def _ask_core(self, q: str, log=print, use_llm: bool = True) -> dict:
        import chat as _chat
        t0 = time.time()
        n0 = len(_chat.CALL_LOG)
        if re.fullmatch(r"\s*\d\s*(번)?\s*", q) and self.last_candidates():  # 후보 목록 다음의 '1' = 1번째 후보
            q = f"{q.strip().rstrip('번')}번째"
        if self.free:
            return self._ask_free(q, log=log, t0=t0, n0=n0)
        if is_vague(q) or is_move(q) or is_reco(q):  # 뜻 모를 입력·주가 변동 원인·추천: 도구·Gemini 없이 정해진 짧은 답(대화 이력에는 남겨 후속 질문이 이어지게)
            out = (vague_reply if is_vague(q) else move_reply if is_move(q) else reco_reply)(self.investor, q)
            self.commit(q, out["answer_for_scoring"])
            tm = {"parse_s": 0, "gather_s": 0, "write_s": 0, "api_calls": []}
            out.update({"investor": self.investor, "question": q, "state": {"timing": tm}, "timing": tm, "calls": [],
                        "seconds": round(time.time() - t0, 1)})
            return out
        ctx = self.prepare(q, log=log)
        t_w = time.time()
        out = answer(self.investor, q, ctx["calls"], log=log, use_llm=use_llm, history=self.history,
                     extra=ctx["extra"], reserve=ctx["reserve"], intent_ctx=ctx["intent_ctx"], concept=ctx["concept"])
        self._last_calls = ctx["calls"]
        self.commit(q, out["answer_for_scoring"])
        tm = ctx["state"]["timing"]
        tm["write_s"] = round(time.time() - t_w, 1)
        tm["api_calls"] = _chat.CALL_LOG[n0:]  # 단계·토큰·시간·재시도 대기
        out.update({"investor": self.investor, "question": q, "state": ctx["state"], "timing": tm,
                    "calls": [{"name": c["name"], "args": c["args"]} for c in ctx["calls"]], "seconds": round(time.time() - t0, 1)})
        return out


# ---------------------------------------------------------------- 질문별 로그(JSONL, 한 줄 = 한 질문). 최종 평가 채점용
# 경로: PERSONA_QA_LOG(파일 .jsonl 또는 폴더; 0이면 끔). 없으면 <프로젝트>/logs/qa_YYYYMMDD.jsonl,
# 거기에 쓸 수 없으면(공유 폴더가 읽기 전용) ~/alpha-persona-logs/. 질문·답이 들어 있으므로 파일은 본인만 읽게(600),
# 새로 만드는 폴더도 본인만(700) 만든다. 로그 쓰기 실패는 답에 영향을 주지 않는다.
def _rag_title(t) -> str:
    t = re.sub(r"^\[[^\]]*\]\s*", "", str(t or ""))
    return t.replace(" (공개일 추정)", "").strip()


def rag_log_info(calls: list[dict], out: dict) -> dict:
    """RAG가 이번 답에 어떻게 쓰였나: status = 꺼짐 / 미호출 / 검색 실패 / 시간 초과 / 자료 없음 / 사용.
    in_prompt: 모델 입력에 실제로 들어갔나(예산 초과로 빠지면 False). cited_guess: 답에 RAG 자료 doc_id나 제목이 보이나(대략 추정, 채점은 사람이)."""
    rc = next((c for c in calls if c.get("name") == "rag_search"), None)
    if rc is None:
        return {"status": "미호출" if T.rag_slot.enabled() else "꺼짐"}
    r = rc.get("result") or {}
    info = {"query": (rc.get("args") or {}).get("query"), "as_of": (rc.get("args") or {}).get("as_of"),
            "seconds": r.get("seconds"), "source": r.get("source")}
    if r.get("enabled") is False:
        info["status"] = "꺼짐"
        info["note"] = r.get("note")
    elif r.get("error"):
        info["status"] = "시간 초과" if "시간 초과" in str(r["error"]) else "검색 실패"
        info["error"] = r["error"]
    elif not r.get("hits") and not r.get("prompt_text"):
        info["status"] = "자료 없음"
    else:
        info["status"] = "사용"
    hits = r.get("hits") or []
    info.update({"n_hits": len(hits), "hit_doc_ids": [h.get("doc_id") for h in hits], "prompt_used": bool(r.get("prompt_text")),
                 "prompt_items": r.get("prompt_items") or [], "dropped": r.get("dropped"), "prompt_dropped": r.get("prompt_dropped")})
    if info["status"] == "사용":
        info["in_prompt"] = "rag_search" in (out.get("shown_names") or [])
        ans = out.get("answer_for_scoring") or out.get("final") or ""
        keys = [h.get("doc_id") for h in hits] + [_rag_title(h.get("title"))[:15] for h in hits]
        info["cited_guess"] = any(k and len(k) >= 4 and k in ans for k in keys)
    return info


def _qa_log_paths() -> list[Path]:
    v = os.environ.get("PERSONA_QA_LOG", "").strip()
    if v.lower() in ("0", "off", "false", "no"):
        return []
    name = f"qa_{time.strftime('%Y%m%d')}.jsonl"
    if v:
        p = Path(os.path.expanduser(v))
        return [p if p.suffix == ".jsonl" else p / name]
    return [P.LOG_DIR / name, Path.home() / "alpha-persona-logs" / name]


def write_qa_log(conv, question: str, out: dict, calls: list[dict]) -> str | None:
    """한 줄 기록. 쓴 파일 경로를 돌려준다(못 쓰면 None)."""
    try:
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "model": MODEL, "investor": conv.investor, "question": question,
               "as_of": conv.as_of, "mode": "free" if conv.free else "strict", "ok": out.get("ok"), "fallback": out.get("fallback"),
               "seconds": out.get("seconds"), "tools": [c.get("name") for c in calls],
               "rag": rag_log_info(calls, out), "answer": out.get("final")}
        line = json.dumps(rec, ensure_ascii=False, default=str) + "\n"
    except Exception:  # noqa: BLE001  로그 때문에 답이 멈추지 않게
        return None
    for p in _qa_log_paths():
        try:
            p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(line)
            return str(p)
        except OSError:
            continue
    return None


def _free_ask_one(investor: str, question: str, as_of: str, log) -> dict:
    """단발 질문의 대화형 답."""
    conv = Conversation(investor, as_of=as_of, free=True)
    return conv._ask(question, log=log)


def customer_view(final: str, investor: str = "") -> str:
    """사용자 모드 화면 형식(present.py). 개발 모드는 원래 답을 그대로 보인다."""
    import present
    return present.customer_view(final, M.SHORT_KO.get(investor, ""))


def main():
    ap = argparse.ArgumentParser(description="6인 투자 방식 해설 챗봇 (Gemini API)")
    ap.add_argument("question", nargs="*")
    ap.add_argument("--investor", choices=list(M.INVESTOR_KO), help="buffett / dalio / wood / burry / asness / dennis (생략하면 질문에서 찾음)")
    ap.add_argument("--strict", action="store_true", help="예전 방식: ①~⑤ 고정 틀과 유형별 정해진 답(환경 변수 BOT_STRICT=1과 같음)")
    ap.add_argument("--dev", action="store_true", help="개발 모드: 도구 호출·검증·시간 로그를 보임(환경 변수 BOT_DEV=1과 같음)")
    a = ap.parse_args()
    dev = a.dev or os.environ.get("BOT_DEV") == "1"
    free = not (a.strict or os.environ.get("BOT_STRICT") == "1")
    if a.question:
        q = " ".join(a.question)
        inv = a.investor or detect_investor(q)
        if not inv:
            raise SystemExit("투자자를 --investor로 고르세요(buffett/dalio/wood/burry/asness/dennis).")
        if free:
            r = _add_web(_free_ask_one(inv, q, TODAY, print if dev else None), q, inv, TODAY, print if dev else None, True)
        else:
            r = ask(inv, q, log=print if dev else None)
        print("\n" + (r["final"] + f"\n\n({r['seconds']}초, {'검증 통과' if r['ok'] else '폴백'})" if dev else customer_view(r["final"], inv)))
        return
    chat_loop(a.investor, dev=dev, free=free)


def _pick_investor(s: str) -> str | None:
    """'buffett'·'버핏'·'1' 모두 받는다."""
    s = s.strip().lower()
    keys = list(M.INVESTOR_KO)
    if s.isdigit() and 1 <= int(s) <= len(keys):
        return keys[int(s) - 1]
    for k in keys:
        if s in (k, M.SHORT_KO[k], M.INVESTOR_KO[k].replace(" ", "").lower(), M.INVESTOR_KO[k].lower()):
            return k
    return None


def chat_loop(inv: str | None = None, dev: bool = False, free: bool = True):
    """대화형: 투자자 고르기 → 질문 → 후속 질문(이전 대화 이어받음). 빈 줄·exit·Ctrl+C로 끝. /투자자 로 바꾸기.
    dev=False(기본, 사용자 화면): 답 본문(①~출처)만 보이고 도구·검증·시간·API 사용 로그는 숨김. dev=True: 모두 보임."""
    import chat
    chat._api_key()  # 키가 없으면 여기서 바로 안내하고 끝낸다
    print(f"투자자 방식 해설 챗봇 (Gemini {chat.MODEL}). 빈 줄 또는 exit = 종료, /버핏 /달리오 /우드 /버리 /애스니스 /데니스 = 투자자 바꾸기")
    conv = None
    try:
        while True:
            if not inv:
                inv = _pick_investor(input("투자자 1) 버핏 2) 달리오 3) 우드 4) 버리 5) 애스니스 6) 데니스 > "))
                if not inv:
                    continue
            if conv is None or conv.investor != inv:
                conv = Conversation(inv, free=free)  # 투자자를 바꾸면 대화 상태를 새로 시작
                print(f"[{M.INVESTOR_KO[inv]}] 새 대화를 시작합니다. 앞 답을 이어받는 후속 질문('그 회사는?', '둘 중 어디가?')도 됩니다.")
            q = input(f"\n[{M.SHORT_KO[inv]}] 질문> ").strip()
            if not q or q.lower() in ("exit", "quit", "종료"):
                break
            if q.startswith("/"):
                inv = _pick_investor(q[1:]) or inv
                continue
            print("  조회 중…" if dev else "  답변을 준비하고 있어요…", flush=True)
            try:
                r = conv.ask(q, log=print if dev else None)
            except chat.QuotaExhausted as e:  # 하루 한도: 재시도 없이 바로 안내하고 프롬프트로
                print(f"\n[한도] {e}")
                continue
            except (RuntimeError, OSError) as e:  # 일시 오류가 계속됨·연결 오류: 대화는 유지하고 다시 물을 수 있게
                print(f"\n[오류] {e}")
                continue
            tm = r.get("timing") or {}
            if not dev:
                print("\n" + customer_view(r["final"], inv))
                continue
            print("\n" + r["final"] + f"\n\n({r['seconds']}초 = 해석 {tm.get('parse_s')} + 조회 {tm.get('gather_s')} + 작성 {tm.get('write_s')}, "
                  f"API {len(tm.get('api_calls') or [])}회, {'검증 통과' if r['ok'] else '폴백'})")
    except (EOFError, KeyboardInterrupt):
        print()
    if not dev:
        return
    u = chat.USAGE
    cost = u["prompt_tokens"] / 1e6 * 0.30 + u["completion_tokens"] / 1e6 * 2.50
    print(f"이번 대화 API 사용: 호출 {u['calls']}회, 입력 {u['prompt_tokens']:,} / 출력 {u['completion_tokens']:,} 토큰, "
          f"약 ${cost:.4f}(공개 단가 $0.30/$2.50 per 1M 기준)")


if __name__ == "__main__":
    main()
