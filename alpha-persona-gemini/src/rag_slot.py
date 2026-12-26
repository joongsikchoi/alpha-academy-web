"""RAG 접합부(플러그인 자리). 팀원이 만든 검색 구현을 다른 파일 수정 없이 끼워 넣는 곳.

[팀원이 구현할 것] 함수 하나:

    def search(query: str, investor: str, as_of: str, k: int = 5) -> list[dict]:
        '''query: 한국어 질문(투자자 이름·주제 포함), investor: buffett/dalio/wood/burry/asness/dennis,
        as_of: 'YYYY-MM-DD'(이 날짜 뒤에 공개된 문서는 돌려주면 안 됨), k: 최대 개수.
        돌려줄 값: [{"doc_id": str, "title": str, "published_at": "YYYY-MM-DD", "text": str,
                     "investor": str(선택), "score": float(선택), "url": str(선택)}, ...]'''

[끼우는 방법] 둘 중 하나(위가 우선)
  1) 환경 변수 PERSONA_RAG_MODULE="모듈:함수"  예) PERSONA_RAG_MODULE=my_rag:search  (모듈은 sys.path나 이 폴더에 있어야 함)
  2) 이 폴더에 rag_impl.py를 두고 그 안에 search 함수를 정의
  둘 다 없으면 꺼짐(챗봇 동작은 RAG가 없던 때와 똑같음).

[이름이 달라도 됨] 함수 인자 이름(q·question, investors 목록, date, top_k …), 반환 형식({"results": [...]}, (문서, 점수) 튜플,
  LangChain Document), 필드 이름(id·chunk_id → doc_id, content·page_content → text, date → published_at, title 없으면 doc_id)을
  알아서 맞춘다(ARG_ALIASES·FIELD_ALIASES). 그래도 안 맞으면 rag_impl.py에 몇 줄짜리 어댑터를 쓰면 된다.

[이 접합부가 대신 해 주는 것]
  - 결과 형식 검사(필수 키 없는 항목은 버림), text 길이 자르기
  - 미리보기 차단: published_at > as_of 인 항목 버림, 다른 투자자 항목 버림(investor 키가 있을 때, 'common'은 허용)
  - 예외·시간 초과(기본 15초, PERSONA_RAG_TIMEOUT)는 잡아서 빈 결과 + error 메모로 돌려줌 → 챗봇은 멈추지 않음
  - 구현이 {"hits": [...], "prompt_text": str, "prompt_items": [...]}를 돌려주면 prompt_text(카드·원문 발췌 한 덩어리)를
    자르지 않고 그대로 넘긴다(TEXT_MAX는 hits의 text에만). 단 prompt_items의 원문이 위 규칙(미래 문서·다른 투자자·형식)에
    걸려 빠졌으면 prompt_text는 버리고 hits만 넘긴다. prompt_text가 없으면(이전 번들) 예전과 같다.
[켜기/끄기] PERSONA_RAG_OFF=1 이면 구현이 있어도 꺼짐(최종 평가의 '챗봇, RAG 끔' 조건). 코드 수정 없이 바꾼다.
점검: python -X utf8 src/rag_slot.py "버핏의 안전마진" buffett
"""
from __future__ import annotations

import concurrent.futures as cf
import importlib
import importlib.util
import inspect
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQUIRED = ("doc_id", "title", "published_at", "text")
TEXT_MAX = 600
TIMEOUT_S = float(os.environ.get("PERSONA_RAG_TIMEOUT") or 15)
_POOL = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="rag")
_cache: dict = {}


def _load():
    """구현 함수와 출처 설명을 돌려준다. 없으면 (None, 이유)."""
    if "fn" in _cache:
        return _cache["fn"], _cache["src"]
    fn, src = None, "구현 없음(PERSONA_RAG_MODULE 미설정, rag_impl.py 없음)"
    spec = os.environ.get("PERSONA_RAG_MODULE", "").strip()
    try:
        if spec:
            mod_name, _, attr = spec.partition(":")
            if str(HERE) not in sys.path:
                sys.path.insert(0, str(HERE))
            fn = getattr(importlib.import_module(mod_name), attr or "search")
            src = f"PERSONA_RAG_MODULE={spec}"
        elif (HERE / "rag_impl.py").exists():
            sp = importlib.util.spec_from_file_location("rag_impl", HERE / "rag_impl.py")
            mod = importlib.util.module_from_spec(sp)
            sp.loader.exec_module(mod)
            fn, src = mod.search, "rag_impl.py"
    except Exception as e:  # noqa: BLE001  구현을 못 불러와도 챗봇은 RAG 없이 동작
        fn, src = None, f"불러오기 실패({type(e).__name__}: {str(e)[:120]})"
    _cache.update(fn=fn, src=src)
    return fn, src


def reset():
    """구현을 다시 찾는다(테스트·환경 변수 변경 뒤)."""
    _cache.clear()


def _off() -> bool:
    return os.environ.get("PERSONA_RAG_OFF", "").strip().lower() in ("1", "true", "yes", "on")


def enabled() -> bool:
    return not _off() and _load()[0] is not None


def _date(s) -> str:
    m = re.match(r"(\d{4})-?(\d{2})?-?(\d{2})?", str(s or ""))
    if not m:
        return ""
    return f"{m.group(1)}-{m.group(2) or '01'}-{m.group(3) or '01'}"


# ---- 이름 맞추기: 팀원 함수의 인자·반환 필드 이름이 달라도 그대로 받는다
ARG_ALIASES = {"query": ("query", "q", "question", "text", "prompt"),
               "investor": ("investor", "investors", "persona", "personas", "who"),
               "as_of": ("as_of", "asof", "date", "cutoff", "until", "before"),
               "k": ("k", "top_k", "topk", "n", "limit", "n_results")}
FIELD_ALIASES = {"evidence_id": ("evidence_id",),
                 "doc_id": ("doc_id", "id", "chunk_id", "source_id", "doc", "document_id"),
                 "title": ("title", "name", "doc_title", "source", "source_title"),
                 "published_at": ("published_at", "date", "published", "pub_date", "published_date", "year"),
                 "text": ("text", "content", "page_content", "chunk", "passage", "body", "snippet"),
                 "investor": ("investor", "persona"),
                 "score": ("score", "similarity", "relevance"),
                 "url": ("url", "link")}
ALLOW_UNDATED = os.environ.get("PERSONA_RAG_ALLOW_UNDATED") == "1"


def _call(fn, query, investor, as_of, k):
    """함수 인자 이름을 보고 맞춰 부른다(query/q/question, investor/investors, as_of/date, k/top_k …). 못 읽으면 위치 인자로."""
    vals = {"query": query, "investor": investor, "as_of": as_of, "k": k}
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return fn(query, investor, as_of, k)
    if any(p.kind == p.VAR_KEYWORD for p in params) and not any(p.name in sum(ARG_ALIASES.values(), ()) for p in params):
        return fn(**vals)
    kw = {}
    for prm in params:
        for key, names in ARG_ALIASES.items():
            if prm.name in names:
                v = vals[key]
                kw[prm.name] = [v] if key == "investor" and prm.name.endswith("s") else v
                break
        else:
            if prm.default is prm.empty and prm.kind not in (prm.VAR_POSITIONAL, prm.VAR_KEYWORD):
                return fn(query, investor, as_of, k)  # 모르는 필수 인자 → 계약 순서대로
    return fn(**kw)


def _as_items(raw) -> list:
    """list / {"hits"|"results"|"documents": list} / (문서, 점수) 튜플 / LangChain Document(page_content·metadata) 모두 받는다."""
    if isinstance(raw, dict):
        for key in ("hits", "results", "documents", "docs", "items", "matches"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
        else:
            return []
    out = []
    for h in raw if isinstance(raw, (list, tuple)) else []:
        score = None
        if isinstance(h, (list, tuple)) and len(h) == 2 and isinstance(h[1], (int, float)):
            h, score = h
        if not isinstance(h, dict):
            meta = dict(getattr(h, "metadata", None) or {})
            if hasattr(h, "page_content"):
                meta.setdefault("text", h.page_content)
            h = meta or (vars(h) if hasattr(h, "__dict__") else h)
        if isinstance(h, dict):
            h = {**(h.get("metadata") or {}), **h} if isinstance(h.get("metadata"), dict) else dict(h)
            if score is not None:
                h.setdefault("score", score)
        out.append(h)
    return out


def _norm(h: dict) -> dict:
    x = {}
    for key, names in FIELD_ALIASES.items():
        for n in names:
            if h.get(n) not in (None, ""):
                x[key] = h[n]
                break
    if x.get("doc_id") and not x.get("title"):
        x["title"] = str(x["doc_id"])
    if isinstance(x.get("investor"), (list, tuple)):
        x["investor"] = x["investor"][0] if len(x["investor"]) == 1 else None
    return {a: b for a, b in x.items() if b is not None}


def search(query: str, investor: str, as_of: str, k: int = 5) -> dict:
    """챗봇 쪽에서 부르는 함수(도구 rag_search). 항상 dict를 돌려주고 예외를 내지 않는다."""
    if _off():
        return {"enabled": False, "hits": [], "note": "rag 꺼짐: PERSONA_RAG_OFF=1"}
    fn, src = _load()
    if fn is None:
        return {"enabled": False, "hits": [], "note": f"rag 꺼짐: {src}"}
    k = max(1, min(int(k or 5), 8))
    t0 = time.time()
    try:
        raw = _POOL.submit(_call, fn, query, investor, as_of, k).result(timeout=TIMEOUT_S)
    except cf.TimeoutError:
        return {"enabled": True, "hits": [], "error": f"rag 시간 초과({TIMEOUT_S:.0f}초) — 이번 답은 RAG 없이 씀", "source": src,
                "seconds": round(time.time() - t0, 2)}
    except Exception as e:  # noqa: BLE001
        return {"enabled": True, "hits": [], "error": f"rag 오류({type(e).__name__}: {str(e)[:120]}) — 이번 답은 RAG 없이 씀", "source": src,
                "seconds": round(time.time() - t0, 2)}
    hits, dropped, dropped_ids = [], {"형식": 0, "날짜 없음": 0, "미래 문서": 0, "다른 투자자": 0}, set()
    for h in _as_items(raw):
        h = _norm(h) if isinstance(h, dict) else {}
        if not h.get("doc_id") or not h.get("text"):
            dropped["형식"] += 1
            if h.get("doc_id"):
                dropped_ids.add(str(h["doc_id"]))
            continue
        if not _date(h.get("published_at")):
            if not ALLOW_UNDATED:  # 공개일을 모르면 미리보기를 막을 수 없어 버린다(PERSONA_RAG_ALLOW_UNDATED=1이면 통과)
                dropped["날짜 없음"] += 1
                dropped_ids.add(str(h["doc_id"]))
                continue
            h["published_at"] = "날짜 미상"
        elif _date(h["published_at"]) > _date(as_of):
            dropped["미래 문서"] += 1
            dropped_ids.add(str(h["doc_id"]))
            continue
        if h.get("investor") and h["investor"] not in (investor, "common"):
            dropped["다른 투자자"] += 1
            dropped_ids.add(str(h["doc_id"]))
            continue
        if len(hits) >= k:
            continue
        x = {key: h[key] for key in ("doc_id", "title", "published_at", "text", "investor", "score", "url") if h.get(key) is not None}
        x["doc_id"], x["text"] = str(x["doc_id"]), str(x["text"])[:TEXT_MAX]
        if isinstance(h.get("evidence_id"), str):
            x["evidence_id"] = h["evidence_id"]
        hits.append(x)
    out = {"enabled": True, "query": query, "investor": investor, "as_of": as_of, "hits": hits,
           "seconds": round(time.time() - t0, 2), "source": src,
           "note": "원문 직접 인용은 15단어 이내로 한 번만, 인용 뒤에 [doc_id]를 붙임."}
    if isinstance(raw, dict) and isinstance(raw.get("prompt_text"), str) and raw["prompt_text"].strip():
        items = [i for i in raw.get("prompt_items") or [] if isinstance(i, dict)]
        bad = sorted(dropped_ids & {str(i.get("doc_id")) for i in items if i.get("doc_id")})
        if bad:  # 걸러 낸 원문이 글 안에 들어 있으면 글째 버린다(미래 문서·다른 투자자 발췌가 새지 않게)
            out["prompt_dropped"] = "걸러 낸 원문 포함: " + ", ".join(bad)
        else:
            out["prompt_text"], out["prompt_items"] = raw["prompt_text"], items
    if isinstance(raw, dict) and raw.get("prompt_dropped"):
        out["prompt_dropped"] = str(raw["prompt_dropped"])[:300]
    if any(dropped.values()):
        out["dropped"] = {a: b for a, b in dropped.items() if b}
    return out


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "안전마진"
    inv = sys.argv[2] if len(sys.argv) > 2 else "buffett"
    import json
    print(json.dumps(search(q, inv, "2026-12-01"), ensure_ascii=False, indent=1))
