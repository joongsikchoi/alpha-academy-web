"""팀원 RAG(persona_rag_6p) → rag_slot 계약 search(query, investor, as_of, k) 어댑터.

실제 검색은 RAG 전용 venv에서 띄운 rag_server.py(127.0.0.1:8765)가 한다. 이 파일은 HTTP로 부르고 결과를 계약 형식으로 바꾼다.
서버가 꺼져 있으면 바로 오류를 내고, rag_slot이 잡아 "이번 답은 RAG 없이 씀" 메모로 바꾼다(챗봇은 계속 동작).

공개일(published_at) 정하는 규칙 — 미리보기(as_of 뒤 문서) 차단용, 늦게 잡는 쪽
  0) known_from(RAG가 근거마다 계산한 공개일; known_from_kind가 verified가 아니면 '(공개일 추정)')
  1) date_info.published_at(확인된 공개일)  2) date_info.available(확인된 공개 계열 날짜) 중 가장 이른 값
  3) fiscal_year Y → 연차 서한(shareholder_letter·annual_report)은 Y+1년 03-31, 그 밖은 (Y+PERSONA_RAG_FY_LAG)년 12-31로 추정
  4) 모두 없으면 빈 값 → rag_slot이 버린다(PERSONA_RAG_ALLOW_UNDATED=1이면 '날짜 미상'으로 통과)
  서버에도 as_of를 넘겨 팀원 규칙(확인된 공개일·회계연도 끝)으로 한 번 더 거른다.

외부 LLM 전송 허용(usage_terms.json use_scope.external_llm) — PERSONA_RAG_EXTERNAL_LLM
  default : 'restricted'(조건부·금지 조항 있음) 문서는 Gemini에 보내지 않음. unclear·not_reviewed·not_recorded는 보냄
  strict  : 'allowed'만 보냄(현재 allowed 문서가 없어 사실상 RAG 꺼짐)
  all     : 거르지 않음(학내 프로젝트 설정: run.sh·run.ps1이 비어 있으면 all로 둔다)

prompt_text(새 번들의 get_prompt_context: 카드 상위 5장 + 원문 3개 발췌, 화자·근거 성격 포함)
  서버가 주면 hits와 함께 그대로 돌려준다. 다만 원문 하나라도 위 날짜·외부 전송 규칙에 걸려 hits에서 빠졌으면
  그 글에도 들어 있으므로 prompt_text를 버리고 hits만 돌려준다(prompt_dropped에 이유).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

URL = os.environ.get("PERSONA_RAG_URL") or f"http://127.0.0.1:{os.environ.get('PERSONA_RAG_PORT') or 8765}"
RERANK = os.environ.get("PERSONA_RAG_RERANK", "1") == "1"
TOP_N = int(os.environ.get("PERSONA_RAG_TOP_N") or 0) or None      # 없으면 서버 기본(15)
FY_LAG = int(os.environ.get("PERSONA_RAG_FY_LAG") or 1)
EXT_POLICY = (os.environ.get("PERSONA_RAG_EXTERNAL_LLM") or "default").lower()
HTTP_TIMEOUT = float(os.environ.get("PERSONA_RAG_TIMEOUT") or 15) + 5  # rag_slot 시간 제한보다 조금 길게
LETTER_TYPES = ("shareholder_letter", "annual_report")
ALIAS = {"warren_buffett": "buffett", "버핏": "buffett", "ray_dalio": "dalio", "달리오": "dalio",
         "michael_burry": "burry", "버리": "burry", "cathie_wood": "wood", "캐시우드": "wood", "우드": "wood",
         "cliff_asness": "asness", "애스니스": "asness", "클리프 애스니스": "asness", "클리프애스니스": "asness",
         "richard_dennis": "dennis", "데니스": "dennis", "리처드 데니스": "dennis", "리처드데니스": "dennis",
         "워런 버핏": "buffett", "레이 달리오": "dalio", "마이클 버리": "burry", "캐시 우드": "wood"}


def _end_of(v) -> str:
    """'1988' → 1988-12-31, '1988-03' → 1988-03-31(월말 근사), 'YYYY-MM-DD'는 그대로."""
    v = str(v)[:10]
    return f"{v}-12-31" if len(v) == 4 else f"{v}-31" if len(v) == 7 else v


def _published(ev: dict) -> tuple[str, str]:
    if ev.get("known_from"):  # RAG가 계산해 둔 공개일 우선(연도만 있는 날짜로 올해 자료가 빠지던 문제)
        return _end_of(ev["known_from"]), "verified" if ev.get("known_from_kind") == "verified" else "estimated"
    di = ev.get("date_info") or {}
    if di.get("published_at"):
        return _end_of(di["published_at"]), "verified"
    avail = sorted(_end_of(d["value"]) for d in di.get("available") or [] if d.get("value"))
    if avail:
        return avail[0], "verified"
    fy = ev.get("fiscal_year")
    if isinstance(fy, int):
        if ev.get("doc_type") in LETTER_TYPES:   # 연차 서한은 다음 해 2~3월 공개(버핏 2007 서한 → 2008-02-29)
            return f"{fy + 1}-03-31", "estimated"
        return f"{fy + FY_LAG}-12-31", "estimated"
    return "", "none"


def _ext_ok(ev: dict) -> bool:
    st = ((ev.get("verification") or {}).get("usage_scope") or {}).get("external_llm", "not_recorded")
    if EXT_POLICY == "all":
        return True
    if EXT_POLICY == "strict":
        return st == "allowed"
    return st != "restricted"


def _post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(URL + path, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise ConnectionError(f"RAG 서버({URL})에 연결 못 함 — rag_server.py를 먼저 띄우세요") from e


def search(query: str, investor: str, as_of: str, k: int = 5) -> dict:
    pid = ALIAS.get(str(investor).strip().lower(), str(investor).strip().lower())
    payload = {"query": query, "investor": pid, "as_of": as_of, "k": min(max(k * 2, 6), 10), "rerank": RERANK}
    if TOP_N:
        payload["rerank_top_n"] = TOP_N
    out = _post("/search", payload)
    if out.get("error"):
        if out["error"].get("code") in ("UNKNOWN_PERSONA", "PERSONA_DISABLED", "ACTIVE_VERSION_MISSING"):
            return {"hits": []}
        raise RuntimeError(f"{out['error'].get('code')}: {out['error'].get('message')}")
    hits, per_doc, blocked = [], {}, {}
    for ev in out.get("evidence", []):
        if not _ext_ok(ev):
            blocked[ev.get("doc_id")] = "외부 전송 제한"
            continue
        pub, basis = _published(ev)
        if pub and as_of and pub > as_of:
            blocked[ev.get("doc_id")] = "기준일 뒤 공개"
            continue
        if len(hits) >= k or per_doc.get(ev["doc_id"], 0) >= 2:   # 한 문서에서 최대 2개(같은 서한만 채우지 않게)
            continue
        src = ev.get("source") or {}
        title = src.get("title") or ev.get("title") or ev["doc_id"]
        if ev.get("info_type") and ev["info_type"] != "investor_statement":
            title = f"[{ev['info_type']}] {title}"
        if basis == "estimated":
            title += " (공개일 추정)"
        per_doc[ev["doc_id"]] = per_doc.get(ev["doc_id"], 0) + 1
        hits.append({"doc_id": ev["doc_id"], "title": title, "published_at": pub, "text": ev.get("text") or "",
                     "investor": pid, "score": ev.get("rerank_score"), "url": src.get("url") or ev.get("url"),
                     **({"evidence_id": ev["evidence_id"]} if ev.get("evidence_id") else {})})
    res = {"hits": hits}
    if out.get("prompt_text"):
        items = out.get("prompt_items") or []
        bad = sorted({str(d) for d in blocked if d} & {str(i.get("doc_id")) for i in items if i.get("doc_id")})
        if bad:
            res["prompt_dropped"] = "; ".join(f"{d}: {blocked[d]}" for d in bad)
        else:
            res.update(prompt_text=out["prompt_text"], prompt_items=items)
    return res
