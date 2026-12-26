"""근거 구조화 필드의 기준값과 규칙 (결정 026, 2026-12-04). 상수는 이 파일 한 곳에만 둔다.

- 투자자별 분기 없음: 모든 투자자(버핏·달리오·버리·우드, 이후 데니스·애스니스)에 같은 규칙.
- info_type 값은 향후 지식 카드의 claim_basis와 맞출 기준이다(카드 스키마는 미확정 — 여기서는 원문 근거용 값만).
- 규칙 표와 설명: docs/integration.md 5절.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USAGE_TERMS = ROOT / "data" / "manifest" / "usage_terms.json"

# 근거 종류: 지금은 원문 Chunk(primary)만. knowledge_card는 카드 스키마가 정해진 뒤에 쓴다(예약 값)
EVIDENCE_KINDS = ("primary", "knowledge_card")

# info_type: 이 근거를 답변에서 '누구의 무엇'으로 소개해야 하는가
INFO_TYPES = ("investor_statement", "institutional_view", "other_person_statement", "interviewer_question",
              "third_party_material", "regulatory_filing", "coauthored_research", "unknown")
# ① 문서 형식이 우선(공시는 본인 명의여도 법정 서식의 기재 사항이라 따로 둔다) ② 그 밖에는 attribution으로 정함
# research_paper(2026-12-05): 투자자가 저자 중 한 명인 공저 학술 논문 — 본인 단독 발언이 아니고 내용에 백테스트(가상의 과거 검증)가
# 들어갈 수 있어 따로 둔다. 실제 운용 성과로 소개하지 않는다
INFO_TYPE_BY_DOC_TYPE = {"regulatory_filing": "regulatory_filing", "research_paper": "coauthored_research"}
INFO_TYPE_BY_ATTRIBUTION = {
    "self": "investor_statement",
    "institution": "institutional_view",
    "other_person": "other_person_statement",
    "interviewer": "interviewer_question",
    "third_party": "third_party_material",
    "unknown": "unknown",
}

# 날짜: 공개 계열(그 자료를 볼 수 있게 된 시점 후보)과 회고 대상 시점은 다른 목록으로 넘긴다(섞지 않음)
AVAILABLE_DATE_KINDS = ("original_published", "republished", "platform_posted", "filed")
DOCUMENT_DATE_KINDS = ("signed", "written")        # 문서 작성 관련(공개일 아님)
PERIOD_DATE_KINDS = ("covers_period",)             # 글이 다루는 과거 시점(공개일 아님)

USAGE_NOT_RECORDED = "not_recorded"


def info_type(attribution: str | None, doc_type: str | None) -> str:
    if doc_type in INFO_TYPE_BY_DOC_TYPE:
        return INFO_TYPE_BY_DOC_TYPE[doc_type]
    return INFO_TYPE_BY_ATTRIBUTION.get(attribution or "unknown", "unknown")


def _date_entry(d: dict) -> dict:
    return {k: d[k] for k in ("kind", "value", "source", "part", "precision") if d.get(k) is not None}


def date_info(dm: dict, published_at: str | None, published_at_status: str | None) -> dict:
    """확인된(verified) 값만. 사본 날짜(of 있음)는 내용 일치가 same으로 확인된 경우만 공개 계열에 넣는다."""
    ok = [d for d in dm.get("dates") or [] if d.get("status") == "verified" and d.get("value")]
    available = [_date_entry(d) for d in ok if d.get("kind") in AVAILABLE_DATE_KINDS
                 and not (d.get("of") and d.get("content_match") != "same")]
    return {"published_at": published_at, "published_at_status": published_at_status,
            "available": available,
            "document": [_date_entry(d) for d in ok if d.get("kind") in DOCUMENT_DATE_KINDS],
            "covers_period": [_date_entry(d) for d in ok if d.get("kind") in PERIOD_DATE_KINDS]}


USE_SCOPE_KEYS = ("body_storage", "screen_excerpt", "external_llm", "fine_tuning")


@lru_cache(maxsize=4)
def _usage(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def usage_terms(path: Path | None = None) -> dict:
    p = Path(path or USAGE_TERMS)
    if not p.exists():
        return {}
    return _usage(str(p), p.stat().st_mtime)


def usage_entry(persona_id: str, doc_id: str, terms: dict | None = None) -> dict:
    terms = usage_terms() if terms is None else terms
    return (terms.get("documents", {}).get(persona_id) or {}).get(doc_id) or {}


def source_info(row: dict, dm: dict, doc_type: str | None, content_origin: str | None, usage: dict,
                terms: dict) -> dict:
    key = usage.get("source")
    label = ((terms.get("sources") or {}).get(key) or {}).get("label") if key else None
    return {"title": row.get("title") or dm.get("title"), "doc_type": doc_type, "url": dm.get("source_url"),
            "publisher_key": key, "publisher": label, "author": dm.get("author"), "content_origin": content_origin}


def verification(published_at_status: str | None, usage: dict) -> dict:
    """date_status: 공개일 확인 상태(verified / unverified / null=값 없음).
    usage_internal_rag: usage_terms.json의 internal_rag 단계 상태(allowed·restricted·unclear·not_reviewed, 기록 없으면
    not_recorded) — 이용 허가. availability: 같은 파일 access.availability(공개 접근 가능성, 기록 없으면 not_recorded).
    두 값은 다른 개념 — 접근 가능해도 이용 허가는 아닐 수 있다.
    usage_scope(2026-12-05): 같은 파일 use_scope의 상태만 — body_storage(본문 저장)·screen_excerpt(화면 발췌)·
    external_llm(외부 LLM API 전송)·fine_tuning(파인튜닝). 기록 없으면 각각 not_recorded."""
    ir = usage.get("internal_rag") or {}
    us = usage.get("use_scope") or {}
    return {"evidence_kind": "primary", "date_status": published_at_status,
            "usage_internal_rag": ir.get("status", USAGE_NOT_RECORDED), "usage_checked_at": ir.get("checked_at"),
            "availability": (usage.get("access") or {}).get("availability") or USAGE_NOT_RECORDED,
            "usage_scope": {k: (us.get(k) or {}).get("status", USAGE_NOT_RECORDED) for k in USE_SCOPE_KEYS}}
