"""RAG 구현 예시(가짜). 접합부(rag_slot.py)에 무엇을 넣으면 되는지 보여 주는 용도이며 실제 검색 품질은 없다.

data/summaries/*.yaml(팀 요약)에서 질문 단어가 많이 겹치는 문서를 고른다.
써 보기:  PowerShell에서  $env:PERSONA_RAG_MODULE = "rag_impl_example:search"  뒤 bot.py 실행
진짜 구현은 이 파일을 본떠 rag_impl.py로 만들거나(같은 이름의 search 함수), PERSONA_RAG_MODULE로 가리키면 된다.
"""
from __future__ import annotations

import re

import method_tools as M


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[가-힣A-Za-z]{2,}", s or "")}


def search(query: str, investor: str, as_of: str, k: int = 5) -> list[dict]:
    q = _words(query)
    scored = []
    for doc_id, it in M.summaries().items():
        if it.get("investor") not in (investor, "common"):
            continue
        body = f"{it.get('title', '')} {it.get('text', '')}"
        s = len(q & _words(body))
        if s:
            scored.append((s, doc_id, it))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [{"doc_id": d, "title": it.get("title", ""), "published_at": it.get("published_at", ""), "text": it.get("text", ""),
             "investor": it.get("investor"), "score": float(s), "url": it.get("url") or None}
            for s, d, it in scored[:k]]
