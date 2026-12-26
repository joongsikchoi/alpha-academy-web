"""프롬프트에 바로 넣기 좋은 근거 형식 (2026-12-07, 결정 032).

RagService.get_context(..., options={"include_cards": True}) 결과를 '근거 하나 = 짧은 묶음' 목록으로 바꾼다.
LLM 연동 쪽(예: Gemini 챗봇)이 근거 성격·검수 표시를 잃지 않고 프롬프트에 넣을 수 있게 하는 것이 목적이다.

입력 → 처리 → 출력
  입력  get_context 반환 dict(cards·context_package.evidence·linked_cards·as_of). 검색은 다시 하지 않는다.
  처리  카드(K1, K2 …) = 팀 요약 + 노출 주장(주장별 근거 성격) + 원문 핵심 인용 1~2개(문장 경계, 상한 글자 수)
        원문(E1, E2 …) = 문장 경계에서 자른 짧은 발췌 + 근거 성격(info_type) + 화자
        인용·발췌는 문서별 외부 LLM 전송 조건(usage_terms → use_scope.external_llm)과 quote_policy로 거른다.
  출력  {"investor", "as_of", "quote_policy", "items": [...], "omitted": [...], "counts": {...}}
        to_text(...)는 그 목록을 글자 예산 안에서 줄글로 직렬화한 예시(지시문 없음 — 프롬프트 문구는 연동 담당).

원칙
- 기본 경로에 이미 나온 것만 쓴다: 카드는 get_context가 돌려준 노출 카드·노출 주장만(보류·제외 카드, 비노출 주장 없음).
  get_context의 검색·기본 반환은 바꾸지 않는다.
- '팀이 쓴 글'(카드 요약·주장)과 '원문 그대로'(인용·발췌)를 다른 필드로 둔다. 원문은 그대로 옮기고 다듬지 않는다.
- 투자자별 분기 없음. 표시 이름은 config/personas.json, 근거 성격 라벨은 knowledge.index.BASIS_LABELS + 아래 표.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from knowledge.index import BASIS_LABELS

from .evidence_types import usage_entry, usage_terms

ROOT = Path(__file__).resolve().parents[1]

QUOTE_POLICIES = ("omit_restricted", "all", "allowed_only")
CARD_DETAILS = ("full", "summary")
# card_detail="summary"(2026-12-07 RAG 담당 결정, 결정 036): 카드 = 제목 + 검수된 요약 + 근거 성격 한 줄만(주장·인용·출처 없음).
# 요약이 없는 카드(3장)·as_of로 요약이 숨겨진 카드는 노출 주장 문장을 이어 붙여 요약 대신 쓴다(RAG 담당 12-07 14:23Z).
DEFAULT_QUOTE_POLICY = "all"
# 기본값(결정 034, RAG 담당 2026-12-07): 이번 학내 비상업 프로젝트에서는 외부 LLM(Gemini) 전송을 전부 허용, 공개 서비스 전에 다시 검토.
# 문서별 external_llm 기록(usage_terms.json)은 그대로 두고 기본값만 바꿨다 — 공개 전에는 omit_restricted·allowed_only로 되돌릴 수 있다.
# 'excluded'는 어느 정책에서도 보내지 않는다.
BLOCKED_ALWAYS = ("excluded",)

# 원문 근거 info_type → 학습자용 근거 성격 라벨. 카드 claim_basis와 같은 코드는 BASIS_LABELS를 그대로 쓴다.
INFO_TYPE_LABELS = {
    "investor_statement": BASIS_LABELS["investor_statement"],
    "institutional_view": BASIS_LABELS["institutional_view"],
    "coauthored_research": BASIS_LABELS["coauthored_research"],
    "regulatory_filing": "법정 공시 기재 사항(본인 명의여도 서식 기재 내용)",
    "other_person_statement": "다른 인물의 발언·기록(투자자 발언 아님)",
    "third_party_material": "제3자 자료(투자자 발언 아님)",
    "interviewer_question": "진행자 질문(투자자 발언 아님)",
    "unknown": "성격 미확인",
}
REVIEW_LABELS = {"human": "사람 검수", "ai_claude": "Claude AI 검수"}
SOURCE_REVIEW_LABEL = "원문 발췌(카드 검수 대상 아님)"
SENT_END = re.compile(r"(?<=[.!?。])[\"'”’)\]]*\s+")


@lru_cache(maxsize=1)
def _persona_names() -> dict:
    p = json.loads((ROOT / "config" / "personas.json").read_text(encoding="utf-8"))
    return {k: v.get("display_name_ko") or k for k, v in (p.get("personas") or {}).items()}


@lru_cache(maxsize=1)
def _doc_meta() -> dict:
    from .sources import document_meta
    try:
        return document_meta()
    except FileNotFoundError:
        return {}


# ---------------------------------------------------------------- 작은 도우미
def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def clip_sentences(text: str, max_chars: int) -> str:
    """문장 경계에서 max_chars 안으로 자른다. 첫 문장부터 넘치면 단어 경계에서 자르고 '…'를 붙인다(원문 단어는 바꾸지 않음)."""
    t = _ws(text)
    if len(t) <= max_chars:
        return t
    out = ""
    for s in SENT_END.split(t):
        cand = f"{out} {s}".strip()
        if len(cand) > max_chars:
            break
        out = cand
    if out:
        return out
    cut = t[:max_chars - 1]
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > max_chars // 2 else cut).rstrip(" ,;:") + "…"


EXCERPT_MODES = ("head", "focus")


def focus_excerpt(text: str, max_chars: int, scorer) -> str:
    """질문과 가까운 문장 중심 발췌(문장 경계 유지, 원래 순서). scorer(문장 목록) → 문장별 유사도(질문 기준).
    가장 가까운 문장에서 시작해 이웃 문장 중 더 가까운 쪽을 붙여 max_chars 안. 앞·뒤를 건너뛰었으면 '… '·' …'로 표시.
    한 문장이 max_chars보다 길면 그 문장을 clip_sentences로 자른다."""
    t = _ws(text)
    sents = [x for x in SENT_END.split(t) if x.strip()]
    if len(t) <= max_chars or len(sents) <= 1:
        return clip_sentences(t, max_chars)
    sims = [float(x) for x in scorer(sents)]
    i = max(range(len(sents)), key=lambda j: sims[j])
    if len(sents[i]) > max_chars:
        body = clip_sentences(sents[i], max_chars)
        return ("… " if i > 0 else "") + body
    lo = hi = i
    total = len(sents[i])
    while True:
        cand = [j for j in (lo - 1, hi + 1) if 0 <= j < len(sents)]
        cand.sort(key=lambda j: -sims[j])
        for j in cand:
            if total + 1 + len(sents[j]) <= max_chars:
                total += 1 + len(sents[j]); lo, hi = min(lo, j), max(hi, j)
                break
        else:
            break
    return ("… " if lo > 0 else "") + " ".join(sents[lo:hi + 1]) + (" …" if hi < len(sents) - 1 else "")


def external_llm_status(persona_id: str, doc_id: str, terms: dict | None = None) -> str:
    us = (usage_entry(persona_id, doc_id, terms).get("use_scope") or {}).get("external_llm") or {}
    return us.get("status", "not_recorded")


def quote_allowed(status: str, policy: str) -> bool:
    if status in BLOCKED_ALWAYS:
        return False
    if policy == "all":
        return True
    if policy == "allowed_only":
        return status == "allowed"
    return status != "restricted"                       # omit_restricted


def _doc_source(doc_id: str) -> dict:
    """원문 문서의 짧은 출처 정보(제목·날짜·URL·저자). 날짜는 확인된 공개일, 없으면 회계연도(성격 표시)."""
    dm = _doc_meta().get(doc_id, {})
    date, status = dm.get("published_at"), "published_at"
    if not date and dm.get("fiscal_year"):
        date, status = str(dm["fiscal_year"]), "fiscal_year"
    return {"doc_id": doc_id, "title": dm.get("title"), "date": date, "date_kind": status if date else None,
            "url": dm.get("source_url"), "author": dm.get("author")}


def _speaker_text(persona_id: str, speaker: str | None, author: str | None) -> str | None:
    if not speaker or speaker == persona_id:
        return None
    if speaker in ("third_party", "interviewer"):
        return author
    return author or speaker.replace("_", " ").title()


def attribution_text(persona_id: str, basis: str, label: str, speaker: str | None = None,
                     author: str | None = None) -> str:
    """'누구의 무엇'을 한 줄로(데이터 문장, 지시문 아님). 본인 발언이 아니면 화자·작성자를 밝힌다."""
    name = _persona_names().get(persona_id, persona_id)
    if basis == "investor_statement":
        return f"{name} 본인 발언"
    who = _speaker_text(persona_id, speaker, author)
    return f"{label}" + (f" — 화자·작성: {who}" if who else "") + f" · {name} 본인 발언으로 소개하지 않음"


# ---------------------------------------------------------------- 카드 → 항목
def _card_item(card: dict, persona_id: str, policy: str, max_quotes: int, quote_max_chars: int,
               terms: dict, omitted: list) -> dict:
    claims = card.get("claims") or []
    basis_of = {c["claim_id"]: c.get("claim_basis") for c in claims}
    rt = card.get("review_type")
    cl_out = [{"claim_id": c["claim_id"], "text": c.get("text_ko"), "basis": c.get("claim_basis"),
               "basis_label": c.get("basis_label") or BASIS_LABELS.get(c.get("claim_basis"), c.get("claim_basis")),
               "known_from": c.get("known_from"), **({"as_of_status": c["as_of_status"]} if "as_of_status" in c else {})}
              for c in claims]
    # 인용 후보: 투자자 직접 발언 주장 → 나머지 순(같으면 카드에 적힌 순서)

    def prio(lp):
        ids = lp.get("claim_ids") or []
        return 0 if any(basis_of.get(i) == "investor_statement" for i in ids) else 1
    quotes = []
    for lp in sorted(card.get("linked_primary") or [], key=prio):
        st = external_llm_status(persona_id, lp["doc_id"], terms)
        if not quote_allowed(st, policy):
            omitted.append({"ref": card["card_id"], "kind": "card_quote", "doc_id": lp["doc_id"], "external_llm": st,
                            "reason": f"quote_policy={policy}"})
            continue
        if len(quotes) >= max_quotes:
            continue
        src = _doc_source(lp["doc_id"])
        bases = sorted({basis_of[i] for i in lp.get("claim_ids") or [] if basis_of.get(i)})
        b0 = "investor_statement" if bases == ["investor_statement"] else (bases[0] if len(bases) == 1 else "mixed")
        lab = BASIS_LABELS.get(b0, "주장별 근거 성격 참조")
        quotes.append({"text": clip_sentences(lp.get("quote") or "", quote_max_chars), "doc_id": lp["doc_id"],
                       "title": src["title"], "date": src["date"], "date_kind": src["date_kind"],
                       "claim_ids": list(lp.get("claim_ids") or []), "basis": b0, "basis_label": lab,
                       # 섞여 있어도 투자자 직접 발언이 없으면 '본인 발언으로 소개하지 않음'을 붙인다(2026-12-08, 데니스 참가자 기록 + 팀 해석)
                       "attribution": (attribution_text(persona_id, b0, lab, author=src["author"])
                                       if b0 != "mixed" or "investor_statement" not in bases else lab),
                       "external_llm": st})
    sources, seen = [], set()
    for c in claims:
        for s in c.get("sources") or []:
            key = (s.get("kind"), s.get("doc_id") or s.get("source_id"))
            if key in seen:
                continue
            seen.add(key)
            if s.get("kind") == "primary":
                d = _doc_source(s["doc_id"])
                sources.append({"kind": "primary", **d, "external_llm": external_llm_status(persona_id, s["doc_id"], terms)})
            else:
                f = s.get("filing") or {}
                sources.append({"kind": "secondary", "source_id": s.get("source_id"), "title": s.get("title"),
                                "date": f.get("filed") or s.get("available_from"), "url": s.get("url"),
                                "content_kind": s.get("content_kind")})
    bases = sorted({c["basis"] for c in cl_out if c["basis"]})
    return {
        "evidence_id": f"K{card.get('rank') or 0}", "kind": "card", "investor": persona_id, "card_id": card["card_id"],
        "title": card.get("title_ko"),
        "review": {"type": rt, "label": REVIEW_LABELS.get(rt, rt)},
        "summary": card.get("summary_ko"), "summary_note": "팀이 정리한 한국어 요약(투자자 원문 아님)" if card.get("summary_ko") else None,
        "claims": cl_out, "basis": bases, "basis_labels": [BASIS_LABELS.get(b, b) for b in bases],
        "investor_statement_only": bases == ["investor_statement"],
        "key_quotes": quotes, "sources": sources, "rerank_score": card.get("rerank_score"),
    }


# ---------------------------------------------------------------- 원문 근거 → 항목
def _source_item(e: dict, persona_id: str, policy: str, excerpt_max_chars: int, linked: list, omitted: list,
                 scorer=None) -> dict | None:
    st = ((e.get("verification") or {}).get("usage_scope") or {}).get("external_llm", "not_recorded")
    if not quote_allowed(st, policy):
        omitted.append({"ref": e.get("evidence_id"), "kind": "source", "doc_id": e.get("doc_id"), "external_llm": st,
                        "reason": f"quote_policy={policy}"})
        return None
    it = e.get("info_type") or "unknown"
    lab = INFO_TYPE_LABELS.get(it, it)
    ai = e.get("attribution_info") or {}
    src = e.get("source") or {}
    di = e.get("date_info") or {}
    date, kind = di.get("published_at"), "published_at"
    if not date and e.get("fiscal_year"):
        date, kind = str(e["fiscal_year"]), "fiscal_year"
    return {
        "evidence_id": e.get("evidence_id"), "kind": "source", "investor": persona_id, "doc_id": e.get("doc_id"),
        "title": src.get("title") or e.get("title"),
        "review": {"type": "source", "label": SOURCE_REVIEW_LABEL},
        "basis": it, "basis_label": lab,
        "attribution": attribution_text(persona_id, it, lab, speaker=ai.get("speaker"),
                                        author=src.get("author") if it != "investor_statement" else None),
        "excerpt": (focus_excerpt(e.get("text") or "", excerpt_max_chars, scorer) if scorer
                    else clip_sentences(e.get("text") or "", excerpt_max_chars)),
        "excerpt_note": "원문 발췌(질문과 가까운 문장 중심, 문장 경계 유지)" if scorer else "원문 발췌(문장 경계에서 자름)",
        "source": {"title": src.get("title") or e.get("title"), "date": date, "date_kind": kind if date else None,
                   "url": src.get("url") or e.get("url"), "author": src.get("author"), "publisher": src.get("publisher"),
                   "doc_type": e.get("doc_type")},
        "as_of_status": e.get("as_of_status"), "known_from": e.get("known_from"), "known_from_kind": e.get("known_from_kind"),
        "external_llm": st,
        "linked_card_ids": [c["card_id"] for c in linked],
        "rerank_score": e.get("rerank_score"),
    }


def basis_counts(claims: list[dict]) -> list[dict]:
    """노출 주장의 근거 성격별 개수. 많은 순, 같으면 BASIS_LABELS 순서(투자자 직접 발언이 앞)."""
    order = {b: i for i, b in enumerate(BASIS_LABELS)}
    n: dict = {}
    for c in claims:
        if c.get("basis"):
            n[c["basis"]] = n.get(c["basis"], 0) + 1
    return [{"basis": b, "label": BASIS_LABELS.get(b, b), "n": k}
            for b, k in sorted(n.items(), key=lambda x: (-x[1], order.get(x[0], len(order)), x[0]))]


def basis_summary(counts: list[dict]) -> str:
    """'주로 투자자 직접 발언 4/5 · 팀·AI 종합 해석 1/5'. 한 가지면 '모두', 1위가 동률이면 '같은 비중'(결정 036 보완).
    항목 데이터(basis_summary)로만 남기고 item_text에는 쓰지 않는다 — 토큰 대비 효과가 작아 되돌림(결정 040)."""
    if not counts:
        return ""
    total = sum(c["n"] for c in counts)
    parts = [f"{c['label']} {c['n']}/{total}" for c in counts]
    if len(counts) == 1:
        return "모두 " + parts[0]
    if counts[0]["n"] == counts[1]["n"]:
        return "같은 비중: " + " · ".join(parts)
    return "주로 " + " · ".join(parts)


def _summary_only(it: dict) -> dict:
    """카드 항목 → 요약 전용(제목·요약·근거 성격 라벨·검수 표시). 요약이 없으면 노출 주장 문장으로 대신한다."""
    if it.get("summary"):
        body, src = it["summary"], "team_summary"
    else:
        body, src = " ".join(c["text"] for c in it["claims"] if c.get("text")), "claims"
    return {"evidence_id": it["evidence_id"], "kind": "card", "detail": "summary", "investor": it["investor"],
            "card_id": it["card_id"], "title": it["title"], "review": it["review"], "summary": body,
            "summary_source": src, "summary_note": "팀이 정리한 한국어 요약(투자자 원문 아님)" if src == "team_summary"
            else "요약이 없어 팀이 쓴 주장 문장을 이어 붙임(투자자 원문 아님)",
            "basis": it["basis"], "basis_labels": it["basis_labels"],
            "basis_counts": (bc := basis_counts(it["claims"])), "basis_summary": basis_summary(bc),
            "investor_name": _persona_names().get(it["investor"], it["investor"]),
            "investor_statement_only": it["investor_statement_only"], "key_quotes": [], "claims": [], "sources": []}


def to_prompt_evidence(context: dict, *, quote_policy: str = DEFAULT_QUOTE_POLICY, max_quotes: int = 2,
                       quote_max_chars: int = 200, excerpt_max_chars: int = 300, include_sources: bool = True,
                       terms: dict | None = None, card_detail: str = "full", excerpt_mode: str = "head",
                       sentence_scorer=None) -> dict:
    """get_context(include_cards=True) 결과 → 프롬프트용 근거 목록. 검색·카드 선정은 바꾸지 않고 형식만 바꾼다.
    card_detail: "full"(요약·주장·인용·출처) | "summary"(제목·요약·근거 성격만, 결정 036).
    excerpt_mode: "head"(원문 근거 앞부분부터) | "focus"(질문과 가까운 문장 중심 — sentence_scorer(문장 목록)→유사도 필요, 결정 040)."""
    if excerpt_mode not in EXCERPT_MODES:
        raise ValueError(f"excerpt_mode는 {EXCERPT_MODES} 중 하나: {excerpt_mode}")
    if excerpt_mode == "focus" and sentence_scorer is None:
        raise ValueError("excerpt_mode='focus'에는 sentence_scorer가 필요")
    if quote_policy not in QUOTE_POLICIES:
        raise ValueError(f"quote_policy는 {QUOTE_POLICIES} 중 하나: {quote_policy}")
    if card_detail not in CARD_DETAILS:
        raise ValueError(f"card_detail는 {CARD_DETAILS} 중 하나: {card_detail}")
    pid = context.get("persona_id")
    terms = usage_terms() if terms is None else terms
    omitted: list = []
    items = [_card_item(c, pid, quote_policy, max_quotes, quote_max_chars, terms, omitted)
             for c in context.get("cards") or []]
    if card_detail == "summary":
        omitted = [o for o in omitted if o["kind"] != "card_quote"]          # 인용을 쓰지 않으므로 뺀 인용 기록도 없음
        items = [_summary_only(i) for i in items]
    if include_sources:
        linked = context.get("linked_cards") or {}
        for e in (context.get("context_package") or {}).get("evidence") or []:
            x = _source_item(e, pid, quote_policy, excerpt_max_chars, linked.get(e.get("evidence_id")) or [], omitted,
                             scorer=sentence_scorer if excerpt_mode == "focus" else None)
            if x:
                items.append(x)
    n_quotes = sum(len(i.get("key_quotes") or []) for i in items)
    return {
        "investor": pid, "investor_name": _persona_names().get(pid, pid), "query": context.get("query"),
        "as_of": (context.get("as_of") or {}).get("as_of"), "quote_policy": quote_policy, "card_detail": card_detail,
        "excerpt_mode": excerpt_mode,
        "retrieval_confidence": ((context.get("context_package") or {}).get("retrieval_confidence") or {}).get("level"),
        "items": items, "omitted": omitted,
        "counts": {"cards": sum(i["kind"] == "card" for i in items), "sources": sum(i["kind"] == "source" for i in items),
                   "card_quotes": n_quotes, "omitted": len(omitted)},
    }


# ---------------------------------------------------------------- 직렬화 예시(지시문 없음)
def est_tokens(s: str) -> int:
    """대략적 토큰 수(한국어·영어 섞인 글 기준 글자 수 ÷ 2, 올림). 예산 맞추기용 근사값."""
    return (len(s) + 1) // 2


def _fmt_src(s: dict) -> str:
    bits = [s.get("title") or s.get("doc_id") or s.get("source_id") or ""]
    if s.get("date"):
        bits.append(("회계연도 " if s.get("date_kind") == "fiscal_year" else "") + str(s["date"]))
    return ", ".join(b for b in bits if b)


def item_text(it: dict) -> str:
    if it["kind"] == "card" and it.get("detail") == "summary":
        label = "요약(팀 정리)" if it["summary_source"] == "team_summary" else "주장(팀 정리)"
        return "\n".join([f"[{it['evidence_id']}] 지식 카드 · {it['investor_name']} · {it['review']['label']} · {it['title']}",
                          f"{label}: {it['summary']}", f"근거 성격: {' · '.join(it['basis_labels'])}"])
    if it["kind"] == "card":
        L = [f"[{it['evidence_id']}] 지식 카드 · {it['review']['label']} · {it['title']}"]
        if it.get("summary"):
            L.append(f"요약(팀 정리): {it['summary']}")
        L += [f"- 주장 {c['claim_id']} ({c['basis_label']}): {c['text']}" for c in it["claims"]]
        L += [f"- 인용 ({q['attribution']}): \"{q['text']}\" — {_fmt_src(q)}" for q in it["key_quotes"]]
        srcs = "; ".join(_fmt_src(s) for s in it["sources"][:3])
        if srcs:
            L.append(f"출처: {srcs}")
        return "\n".join(L)
    L = [f"[{it['evidence_id']}] 원문 발췌 · {it['attribution']}",
         f"\"{it['excerpt']}\"", f"출처: {_fmt_src(it['source'])}"]
    return "\n".join(L)


def to_text(pe: dict, max_tokens: int | None = None, max_chars: int | None = None) -> dict:
    """근거 목록을 줄글로. 예산(토큰 근사 또는 글자)에 안 들어가는 항목은 통째로 빼고 skipped에 적는다(중간에서 자르지 않음).
    항목 순서: 카드(K) → 원문(E). 반환 {"text", "included", "skipped", "est_tokens"}."""
    parts, inc, skip, used = [], [], [], 0
    for it in pe["items"]:
        t = item_text(it)
        need = len(t) + 2
        over = (max_chars is not None and used + need > max_chars) or \
               (max_tokens is not None and est_tokens("\n\n".join(parts + [t])) > max_tokens)
        if over:
            skip.append(it["evidence_id"])
            continue
        parts.append(t)
        inc.append(it["evidence_id"])
        used += need
    text = "\n\n".join(parts)
    return {"text": text, "included": inc, "skipped": skip, "est_tokens": est_tokens(text)}


# ---------------------------------------------------------------- 챗봇용 한 번에 호출(검색 + 형식 변환 + 글자/토큰 예산)
# 결정 040(2026-12-08 RAG 담당): 원문 3개 × 300자(질문과 가까운 문장 중심) + 카드 임베딩 상위 5장 요약. 원문 재정렬은 서비스 기본(N30).
PROMPT_CONTEXT_DEFAULTS = {"n_sources": 3, "excerpt_chars": 300, "card_k": 5, "excerpt_mode": "focus"}


def get_prompt_context(svc, query: str, persona_id: str, *, as_of: str | None = None, n_sources: int | None = None,
                       excerpt_chars: int | None = None, card_k: int | None = None, max_tokens: int | None = None,
                       excerpt_mode: str | None = None, quote_policy: str = DEFAULT_QUOTE_POLICY,
                       terms: dict | None = None) -> dict:
    """챗봇 rag_server가 한 줄로 쓰는 헬퍼: get_context(원문 + 카드 임베딩 상위 card_k장, 재정렬 없음) →
    to_prompt_evidence(카드 요약 전용) → to_text. 원문 검색 방식·기본값은 바꾸지 않는다(원문 개수는 결과에서 앞에서부터 자름).
    n_sources=0이면 원문 없이 카드만, card_k=0이면 카드 없이 원문만.
    반환 {"text", "est_tokens", "included", "skipped", "prompt_evidence", "as_of", "retrieval_confidence", "timings",
    "context_package"(get_context 원 결과 — 기존 응답의 evidence·coverage를 그대로 돌려주려는 서버용, 같은 검색 1회)}."""
    d = PROMPT_CONTEXT_DEFAULTS
    n_sources = d["n_sources"] if n_sources is None else max(0, int(n_sources))
    excerpt_chars = d["excerpt_chars"] if excerpt_chars is None else int(excerpt_chars)
    card_k = d["card_k"] if card_k is None else max(0, int(card_k))
    excerpt_mode = excerpt_mode or d["excerpt_mode"]
    opts: dict = {"include_cards": card_k > 0}
    if card_k > 0:
        opts.update(card_k=card_k, card_rerank=False)
    if n_sources > 0:
        opts["k"] = n_sources
    if as_of:
        opts["as_of"] = as_of
    out = svc.get_context(query, persona_id, options=opts)
    scorer = None
    if excerpt_mode == "focus" and n_sources > 0:
        emb = svc.embedder
        qv = emb.encode_queries([query])[0]               # 검색에 쓴 것과 같은 질문 문장·같은 모델

        def scorer(sents):
            return emb.encode_passages(sents, show_progress=False) @ qv
    pe = to_prompt_evidence(out, quote_policy=quote_policy, excerpt_max_chars=excerpt_chars, include_sources=n_sources > 0,
                            terms=terms, card_detail="summary", excerpt_mode=excerpt_mode if scorer else "head",
                            sentence_scorer=scorer)
    if n_sources > 0:
        src = [i for i in pe["items"] if i["kind"] == "source"][:n_sources]
        pe["items"] = [i for i in pe["items"] if i["kind"] == "card"] + src
        pe["counts"]["sources"] = len(src)
    t = to_text(pe, max_tokens=max_tokens)
    return {**t, "prompt_evidence": pe, "as_of": out.get("as_of"), "timings": out.get("timings"),
            "retrieval_confidence": pe.get("retrieval_confidence"),
            "context_package": out.get("context_package")}   # 기존 응답(evidence 등)을 그대로 유지하려는 챗봇 서버용
