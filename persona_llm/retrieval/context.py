"""Context Builder v1 — 검색 결과 → 모델과 무관한 근거 묶음(ContextPackage) (+ 선택: 근거 미리보기 문자열).

흐름 (docs/retrieval_guide.md 19절)
  retrieve(query, persona, opts)            필터 → Dense 상위 N → (저장 점수 또는 모델로) 재정렬 → 상위 k   [search.py와 같은 경로]
  build_context(query, results, persona)    ① 같은 문서의 겹치거나 바로 이어지는 Chunk 합침
                                            ② 서로 다른 문서의 거의 같은 문장만 합침(시기 정보는 also_in에 보존)
                                            ③ (선택) 호출하는 쪽이 준 길이 예산 안에서 순위대로 근거를 넣고 잘린 근거 id 기록
                                            ④ retrieval_confidence(참고 지표)·coverage(not_assessed) 기록
  ContextPackage.to_dict()                  JSON. LLM·토크나이저와 무관(기본 반환값 — 재현·평가·로그·연동용)
  render(package)                           근거 미리보기 문자열([근거] 목록 + [질문], 지시문 없음). 디버그·참고용

역할 분담(결정 026, 2026-12-04): 답변용 지시문·시스템 프롬프트·메시지 형식·모델 컨텍스트 길이·답변 예약 같은
모델 의존 값은 이 모듈이 정하지 않는다(프롬프트 작성·조합과 모델 실행은 LLM 담당 영역). 이 모듈은 근거와 그 구조화 정보만 만든다.

원칙
- Reranker 점수는 근거를 막는 기준으로 쓰지 않는다. 패키지에는 retrieval_confidence(high/medium/low, 참고)만 적는다.
  '질문에 필요한 정보가 근거에 다 있는가'(coverage)는 점수로 알 수 없으므로 'not_assessed'로 두고 생성 단계 과제로 남긴다.
  결과가 0건일 때만 'no_evidence'.
- 중복 정리에서 '가장 오래된 것 우선'을 쓰지 않는다. 다른 연도·시기 비교형 질문에서는 비슷해도 합치지 않는 것이 기본.
- 조사 문서·AI가 만든 요약은 근거에 넣지 않는다. 근거 = 인덱스의 원문 Chunk뿐.
- 설정값(임계값)은 config/personas.json defaults.context (임시값). 길이 예산(max_evidence_tokens·max_evidence_chars)은
  호출하는 쪽이 정하며 기본값은 없음(자르지 않음).
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Protocol

from .filters import infer_filters, letter_years
from . import evidence_types as ET
from .personas import context_settings, derive_attribution, persona, retrieval_settings

EXCLUDE_MARGIN = 60                         # 제외 문서 청크가 Dense 상위에 몰려도 N개를 채우도록 더 받는 수
PACKAGE_SCHEMA = "context_package/1.1"      # 1.1(결정 026): 근거 구조화 필드 추가(기존 필드는 그대로)


# ---------------------------------------------------------------- 길이 세기
class TokenCounter(Protocol):
    name: str

    def count(self, text: str) -> int: ...


@dataclass
class CharCounter:
    """모델과 무관한 기본 길이 추정: ceil(글자 수 / chars_per_token). 특정 LLM 토크나이저의 실제 토큰 수가 아니다.
    호출하는 쪽이 자기 모델 토크나이저로 세고 싶으면 같은 인터페이스(name, count)를 가진 객체를 build_context(counter=...)로
    넘긴다. 예: HFTokenCounter(AutoTokenizer.from_pretrained(...))."""
    chars_per_token: float = 3.5
    name: str = "char_estimate"

    def count(self, text: str) -> int:
        return math.ceil(len(text) / self.chars_per_token) if text else 0


class HFTokenCounter:
    """transformers 토크나이저 래퍼(선택). 이 모듈은 import하지 않으며, 쓰는 쪽에서 토크나이저를 넘긴다."""

    def __init__(self, tokenizer, name: str | None = None):
        self.tok, self.name = tokenizer, name or getattr(tokenizer, "name_or_path", "hf_tokenizer")

    def count(self, text: str) -> int:
        return len(self.tok(text, add_special_tokens=False)["input_ids"])


# ---------------------------------------------------------------- 자료 구조
@dataclass
class Evidence:
    evidence_id: str
    chunk_id: str
    doc_id: str
    title: str | None
    source_type: str | None          # 이전 이름(호환용, 폐기 예정) — 값은 doc_type과 같음. 새 코드는 doc_type을 쓴다(C6)
    published_at: str | None         # 확인된 공개일만(결정 024: dates[]의 verified 공개 계열 날짜와 같을 때), 아니면 null
    fiscal_year: int | None
    speaker: str | None
    attribution: str
    text: str
    char_start: int
    char_end: int
    extract_hash: str
    url: str | None
    dense_rank: int | None
    rerank_score: float | None
    rank: int                         # 검색 결과 순위(합친 경우 가장 높은 순위)
    # 결정 022: 원 출간·재게시(확인된 값만, documents.jsonl). content_origin은 근거 Chunk 구간 기준(mixed 문서는 블록 구간으로 판정)
    original_published_at: str | None = None
    republished_at: str | None = None
    date_status: str | None = None
    content_origin: str | None = None
    # 결정 023: 발언 주체의 기관 맥락(문서 단위, documents.jsonl). 본인 발언이 기관 대표 자격일 때만 값이 있음
    on_behalf_of: str | None = None
    author_role: str | None = None
    # 결정 024: published_at 확인 상태(verified / unverified / None=값 없음)와 dates[]의 확인된 날짜(DATE_KINDS만, verified만)
    published_at_status: str | None = None
    dates: list[dict] = field(default_factory=list)
    chunk_ids: list[str] = field(default_factory=list)      # 같은 문서에서 합친 Chunk들
    also_in: list[dict] = field(default_factory=list)       # 다른 문서의 거의 같은 문장(합쳐진 쪽) — 연도·doc_id 보존
    n_tokens: int | None = None
    # 결정 026: 근거 구조화 필드(추가만, 위 필드는 그대로). 값·규칙은 retrieval/evidence_types.py, 설명은 integration.md 5절
    doc_type: str | None = None                                     # C6: 문서 형식(shareholder_letter·essay·regulatory_filing …)
    evidence_kind: str = "primary"                                  # primary(원문 Chunk) / knowledge_card(예약)
    info_type: str | None = None                                    # investor_statement·institutional_view·… (attribution·doc_type)
    source: dict = field(default_factory=dict)                      # title·doc_type·url·publisher·author·content_origin
    date_info: dict = field(default_factory=dict)                   # verified만: available(공개 계열)·document·covers_period
    attribution_info: dict = field(default_factory=dict)            # speaker·attribution·on_behalf_of·author_role
    verification: dict = field(default_factory=dict)                # date_status·usage_internal_rag·evidence_kind


@dataclass
class ContextPackage:
    schema: str
    persona_id: str
    query: str
    created_at: str
    retrieval: dict
    query_analysis: dict
    evidence: list[Evidence]
    dropped: dict
    budget: dict
    retrieval_confidence: dict
    coverage: str
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- 1) 검색
def retrieve(query: str, persona_id: str, opts: dict | None = None, *, retriever=None,
             reranker=None, scores: dict[str, float] | None = None) -> dict:
    """search.Retriever와 같은 경로: 필터 → Dense 상위 N → 재정렬 → 상위 k.

    opts: k(기본 context.top_k), filter_mode(기본 retrieval.filter_mode), rerank_top_n(기본 rerank.top_n),
          rerank(True/False, 기본 rerank.enabled),
          exclude_doc_ids(원문 후보에서 뺄 doc_id 목록, 기본 없음 — 결정 041. 서비스는 config/source_exclusions.json을 넘김)
    scores: 저장된 Reranker 점수(chunk_id → 점수). 주면 모델 없이 재정렬(평가 재현용, 새 계산 없음).
    reranker: Reranker 객체. scores도 reranker도 없고 rerank가 켜져 있으면 config 모델을 직접 만든다(CPU에서 느림).
    """
    from .rerank import CrossEncoderReranker, rerank_settings
    o = dict(opts or {})
    pcfg = persona(persona_id)
    ccfg = context_settings(pcfg)
    rcfg = rerank_settings(persona_id)
    k = o.get("k") or ccfg.get("top_k", 5)
    mode = o.get("filter_mode") or retrieval_settings(pcfg)["filter_mode"]
    use_rr = o.get("rerank", bool(rcfg.get("enabled"))) or scores is not None or reranker is not None
    n = o.get("rerank_top_n") or rcfg.get("top_n", 30)
    if retriever is None:      # index_run을 명시하지 않으면 활성 버전(config/active_versions.json, 결정 024)
        from .active import resolve_index_dir
        from .search import Retriever
        retriever = Retriever(resolve_index_dir(persona_id, o.get("index_run")))
    f = infer_filters(query, mode, pcfg)
    want = max(k, n) if use_rr else k
    excl = set(o.get("exclude_doc_ids") or ())
    if not excl:
        cands = retriever.candidates([query], [f], want)[0]      # C1: search.Retriever와 같은 구현
    else:   # 원문 후보 제외(결정 041): Dense 후보를 넉넉히 받아 제외 문서를 빼고 want개로 맞춘다 → 재정렬 후보 수(N)는 그대로
        cands = retriever.candidates([query], [f], want + EXCLUDE_MARGIN)[0]
        cands = [c for c in cands if c["row"]["doc_id"] not in excl][:want]
    if use_rr and scores is None and reranker is None:
        reranker = CrossEncoderReranker(rcfg["model"], max_length=rcfg["max_length"], batch_size=rcfg["batch_size"],
                                        revision=rcfg.get("revision"), local_files_only=bool(rcfg.get("local_files_only")))
    cands, source = retriever.rank(query, cands, n, reranker=reranker if use_rr else None,
                                   scores=scores if use_rr else None)
    return {"query": query, "persona_id": persona_id, "filter_mode": mode, "filters": f, "k": k,
            "rerank": {"on": use_rr, "top_n": n if use_rr else None, "score_source": source,
                       "model": rcfg.get("model") if use_rr else None},
            "index_run_id": retriever.index_run.get("index_run_id"), "results": cands[:k],
            "excluded_doc_ids": sorted(excl)}


# ---------------------------------------------------------------- 2) 질문 분석(시기)
_ANY_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_COMPARE = re.compile(r"변화|변했|달라졌|달라진|달라지|바뀌|바뀐|비교|차이|이전과|과거와|예전과|전후|"
                      r"\bbefore\b|\bafter\b|\bchang(?:e|ed|es|ing)\b|\bcompar\w*|\bdiffer\w*|\bevolv\w*|\bshift\w*", re.I)


def analyze_query(query: str, persona_cfg: dict) -> dict:
    """질문에 나온 연도와 시기 비교형 여부(질문 문장만 사용)."""
    years = sorted({int(y) for y in _ANY_YEAR.findall(query)})
    compare = len(years) >= 2 or bool(_COMPARE.search(query))
    return {"years": years, "doc_years": letter_years(query, persona_cfg), "comparative": compare}


# ---------------------------------------------------------------- 3) 중복 정리
def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}))
    return re.sub(r"\s+", " ", s).strip()


def shingles(s: str, n: int = 5) -> set[str]:
    t = normalize_text(s)
    return {t[i:i + n] for i in range(max(1, len(t) - n + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 1.0


def _merge_same_doc(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """같은 문서·같은 화자에서 겹치거나(Overlap) 바로 맞닿은(앞 끝 = 뒤 시작) Chunk를 하나로 합친다.
    텍스트는 원문 위치 기준으로 이어 붙인다(Chunk 텍스트 = text.txt[char_start:char_end]이므로 원문과 정확히 같음).
    사이에 다른 글(제목 등)이 끼어 떨어져 있는 Chunk는 합치지 않는다(원문을 다시 읽지 않기 위해, v1)."""
    groups: dict[tuple, list[dict]] = {}
    for it in items:
        groups.setdefault((it["doc_id"], it["extract_hash"]), []).append(it)
    out, log = [], []
    for g in groups.values():
        g = sorted(g, key=lambda x: x["char_start"])
        cur = g[0]
        for nx in g[1:]:
            if nx["char_start"] <= cur["char_end"] and nx["speaker"] == cur["speaker"]:
                if nx["char_end"] > cur["char_end"]:
                    cur["text"] = cur["text"] + nx["text"][cur["char_end"] - nx["char_start"]:]
                    cur["char_end"] = nx["char_end"]
                log.append({"kept": cur["chunk_id"], "merged": nx["chunk_id"], "reason": "same_doc_overlap_or_adjacent"})
                cur["chunk_ids"] += nx["chunk_ids"]
                if nx["rank"] < cur["rank"]:
                    cur.update({k: nx[k] for k in ("rank", "chunk_id", "dense_rank")})
                if (nx["rerank_score"] or -1e9) > (cur["rerank_score"] or -1e9):
                    cur["rerank_score"] = nx["rerank_score"]
            else:
                out.append(cur)
                cur = nx
        out.append(cur)
    return sorted(out, key=lambda x: x["rank"]), log


def _merge_near_duplicates(items: list[dict], qa: dict, cfg: dict) -> tuple[list[dict], list[dict]]:
    """서로 다른 문서의 거의 같은 문장(문자 shingle Jaccard ≥ 임계값)만 합친다.
    - 시기 비교형 질문이면 합치지 않는다.
    - keep_cross_year_duplicates(기본 true)면 연도가 다른 것끼리는 합치지 않는다.
    - 대표: 질문에 연도가 있으면 그 연도에 가까운 것, 없으면 순위가 높은 것. 대표의 위치 = 묶음 중 가장 높은 순위.
    - 합쳐진 쪽의 doc_id·연도·chunk_id는 대표의 also_in에 모두 남긴다."""
    if qa["comparative"] or len(items) < 2:
        return items, []
    th, n = cfg.get("dedup_jaccard_threshold", 0.9), cfg.get("dedup_shingle_chars", 5)
    keep_years = cfg.get("keep_cross_year_duplicates_default", True)
    sh = [shingles(x["text"], n) for x in items]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a["doc_id"] == b["doc_id"]:
                continue
            if keep_years and a["fiscal_year"] != b["fiscal_year"]:
                continue
            if jaccard(sh[i], sh[j]) >= th:
                parent[find(j)] = find(i)
    groups: dict[int, list[int]] = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    out, log = [], []
    qy = qa["years"]
    for idx in groups.values():
        g = [items[i] for i in idx]
        if len(g) == 1:
            out.append(g[0])
            continue
        if qy:
            rep = min(g, key=lambda x: (min(abs((x["fiscal_year"] or 10 ** 4) - y) for y in qy), x["rank"]))
            why = "closest_to_question_year"
        else:
            rep = min(g, key=lambda x: x["rank"])
            why = "higher_rank"
        best_rank = min(x["rank"] for x in g)
        for x in g:
            if x is rep:
                continue
            rep["also_in"].append({"doc_id": x["doc_id"], "fiscal_year": x["fiscal_year"], "chunk_id": x["chunk_id"],
                                   "title": x["title"], "rank": x["rank"]})
            log.append({"kept": rep["chunk_id"], "merged": x["chunk_id"], "reason": f"near_duplicate({why})"})
        rep["rank"] = best_rank
        out.append(rep)
    return sorted(out, key=lambda x: x["rank"]), log


# ---------------------------------------------------------------- 4) 패키지 만들기
def _confidence(results: list[dict], bands: dict | None) -> dict:
    top = next((r.get("rerank_score") for r in results if r.get("rerank_score") is not None), None)
    d = {"top_rerank_score": top, "bands": bands,
         "note": "참고 지표. 근거 충분성·답변 가능 여부가 아니며 차단 기준으로 쓰지 않음 (retrieval_guide 19절)"}
    if top is None:
        d["level"] = "not_available"
    elif not bands:
        d["level"] = "not_calibrated"
    else:
        d["level"] = "high" if top >= bands["high"] else ("medium" if top >= bands["medium"] else "low")
    return d


def chunk_content_origin(dm: dict, row: dict) -> str | None:
    """결정 022: 문서 content_origin. mixed 문서는 content_origin_blocks 중 Chunk 구간과 겹치는 것들로 판정
    (하나면 그 값, 여럿이면 mixed, 겹치는 것이 없거나 추출본이 다르면 unknown)."""
    co = dm.get("content_origin")
    blocks = dm.get("content_origin_blocks")
    if co != "mixed" or not blocks:
        return co
    hit = {b["origin"] for b in blocks if b["extract_hash"] == row.get("extract_hash")
           and b["char_start"] < row["char_end"] and row["char_start"] < b["char_end"]}
    if not hit:
        return "unknown"
    return hit.pop() if len(hit) == 1 else "mixed"


# 결정 024: ContextPackage에 넘기는 dates[] 종류(확인된 값만). written·platform_posted·pdf_metadata 등은 넘기지 않는다
DATE_KINDS = ("original_published", "republished", "filed", "signed", "covers_period")
# published_at이 '확인된 공개일'인지 판단할 때 인정하는 dates[] 종류(같은 값 + status verified)
PUBLIC_DATE_KINDS = ("original_published", "republished", "platform_posted", "filed")


def date_fields(dm: dict) -> dict:
    """결정 024: 날짜는 status가 verified일 때만 확정값으로 넘긴다.
    - published_at: dates[]에 같은 값의 공개 계열 날짜(PUBLIC_DATE_KINDS)가 verified로 있으면 확정. dates[]가 없는 문서는
      문서 date_status가 verified일 때만 확정(버핏 기존 문서는 date_status가 없어 미확인으로 남음).
    - dates: DATE_KINDS 중 status verified이고 값이 있는 것만(kind, value, part·precision이 있으면 함께).
    미확인 날짜를 공개일로 쓰지 않는다."""
    pub = dm.get("published_at")
    dates = dm.get("dates") or []
    if not pub:
        status = None
    elif dates:
        ok = any(d.get("value") == pub and d.get("status") == "verified" and d.get("kind") in PUBLIC_DATE_KINDS
                 for d in dates)
        status = "verified" if ok else "unverified"
    else:
        status = "verified" if dm.get("date_status") == "verified" else "unverified"
    kept = [{k: d[k] for k in ("kind", "value", "part", "precision") if d.get(k) is not None}
            for d in dates if d.get("kind") in DATE_KINDS and d.get("status") == "verified" and d.get("value")]
    return {"published_at": pub if status == "verified" else None, "published_at_status": status, "dates": kept}


def provenance_fields(dm: dict, row: dict) -> dict:
    verified = dm.get("date_status") == "verified"
    return {"original_published_at": dm.get("original_published_at") if verified else None,
            "republished_at": dm.get("republished_at") if verified else None,
            "date_status": dm.get("date_status"), "content_origin": chunk_content_origin(dm, row),
            "on_behalf_of": dm.get("on_behalf_of"), "author_role": dm.get("author_role")}


def _structured(it: dict, row: dict, dm: dict, usage: dict, terms: dict) -> dict:
    """결정 026: 기존 필드에서 구조화 필드를 만든다(문서 단위 값이라 같은 문서 Chunk 합치기 후에도 그대로 맞음)."""
    it["doc_type"] = it["source_type"]
    it["evidence_kind"] = "primary"
    it["info_type"] = ET.info_type(it["attribution"], it["doc_type"])
    it["source"] = ET.source_info(row, dm, it["doc_type"], it["content_origin"], usage, terms)
    it["date_info"] = ET.date_info(dm, it["published_at"], it["published_at_status"])
    it["attribution_info"] = {k: it[k] for k in ("speaker", "attribution", "on_behalf_of", "author_role")}
    it["verification"] = ET.verification(it["published_at_status"], usage)
    return it


def build_context(query: str, retrieved: dict, persona_id: str, opts: dict | None = None, *,
                  counter: TokenCounter | None = None, template: "EvidenceFormatter | None" = None,
                  doc_meta: dict | None = None) -> ContextPackage:
    """retrieved: retrieve() 결과(또는 같은 모양 dict: results 항목에 row·rank·dense_rank·rerank_score).
    doc_meta: doc_id → documents.jsonl 기록(published_at·source_url). 생략하면 파일에서 읽는다.
    opts: context 설정 덮어쓰기. 길이 예산은 max_evidence_tokens(counter로 셈)·max_evidence_chars(글자 수) — 호출하는 쪽이
          정하며, 없으면 자르지 않는다(결정 026). 길이는 근거 블록(머리줄 + 본문, template.evidence_block) 기준.
    counter: 길이 세기(기본 CharCounter = 모델 무관 추정). template: 근거 블록 형식(기본 EvidenceFormatter, 지시문 없음)."""
    pcfg = persona(persona_id)
    cfg = context_settings(pcfg, opts)
    legacy = [k for k in ("model_context_tokens", "answer_reserve_tokens") if k in cfg]
    if legacy:          # 결정 026: 모델 의존 값은 더 이상 받지 않는다(조용히 무시하지 않음)
        raise ValueError(f"{legacy}는 더 이상 쓰지 않습니다. 길이 제한은 max_evidence_tokens 또는 max_evidence_chars로 넘기세요.")
    counter = counter or CharCounter(cfg.get("chars_per_token", 3.5))
    template = template or EvidenceFormatter()
    if doc_meta is None:
        from .sources import document_meta
        doc_meta = document_meta()
    qa = analyze_query(query, pcfg)
    terms = ET.usage_terms()
    items = []
    for r in retrieved["results"]:
        row = r["row"]
        dm = doc_meta.get(row["doc_id"], {})
        items.append(_structured({
            "chunk_id": row["chunk_id"], "doc_id": row["doc_id"], "title": row.get("title"),
            "source_type": row.get("doc_type") or dm.get("doc_type"), **date_fields(dm),
            "fiscal_year": row.get("fiscal_year"), "speaker": row.get("speaker"),
            # 스키마 1.1: 저장된 버핏 행에는 attribution이 없음 → 읽을 때 speaker에서 유도(파일은 다시 쓰지 않음)
            "attribution": row.get("attribution") or derive_attribution(row.get("speaker"), pcfg, dm.get("attribution")),
            "text": row["text"], "char_start": row["char_start"], "char_end": row["char_end"],
            "extract_hash": row["extract_hash"], "url": dm.get("source_url"),
            "dense_rank": r.get("dense_rank", r.get("rank")), "rerank_score": r.get("rerank_score"),
            "rank": r["rank"], "chunk_ids": [row["chunk_id"]], "also_in": [],
            **provenance_fields(dm, row)}, row, dm, ET.usage_entry(persona_id, row["doc_id"], terms), terms))
    n_in = len(items)
    items, log_same = _merge_same_doc(items)
    items, log_dup = _merge_near_duplicates(items, qa, cfg)

    # 길이 예산(선택, 결정 026): 호출하는 쪽이 준 값만 적용. 모델 컨텍스트 길이·지시문 길이·답변 예약은 여기서 계산하지 않는다
    max_tok, max_chr = cfg.get("max_evidence_tokens"), cfg.get("max_evidence_chars")
    kept, dropped_budget, used, used_chars = [], [], 0, 0
    for it in items:
        block = template.evidence_block("E?", it)
        ev_tokens, ev_chars = counter.count(block), len(block)
        if (max_tok is None or used + ev_tokens <= max_tok) and (max_chr is None or used_chars + ev_chars <= max_chr):
            kept.append(it)
            used += ev_tokens
            used_chars += ev_chars
            it["n_tokens"] = ev_tokens
        else:
            dropped_budget.append({"chunk_id": it["chunk_id"], "rank": it["rank"], "n_tokens": ev_tokens,
                                   "n_chars": ev_chars})
    evidence = [Evidence(evidence_id=f"E{i}", **it) for i, it in enumerate(kept, 1)]
    coverage = "no_evidence" if not evidence else "not_assessed"
    notes = []
    if qa["comparative"]:
        notes.append("시기 비교형 질문: 다른 문서의 비슷한 문장도 합치지 않음")
    return ContextPackage(
        schema=PACKAGE_SCHEMA, persona_id=persona_id, query=query,
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        retrieval={k: retrieved.get(k) for k in ("filter_mode", "filters", "k", "rerank", "index_run_id")}
        | {"n_results": n_in},
        query_analysis=qa,
        evidence=evidence,
        dropped={"merged_same_doc": log_same, "merged_near_duplicate": log_dup, "budget": dropped_budget},
        budget={"counter": counter.name, "chars_per_token": getattr(counter, "chars_per_token", None),
                "max_evidence_tokens": max_tok, "max_evidence_chars": max_chr,
                "evidence_budget_tokens": max_tok,          # 이전 키 이름 호환(= max_evidence_tokens, 없으면 null)
                "evidence_tokens_used": used, "evidence_chars_used": used_chars,
                "over_budget": (max_tok is not None and used > max_tok) or (max_chr is not None and used_chars > max_chr),
                "measured_on": "evidence_block(머리줄+본문)", "status": cfg.get("status")},
        retrieval_confidence=_confidence(retrieved["results"], cfg.get("confidence_bands")),
        coverage=coverage, notes=notes)


# ---------------------------------------------------------------- 5) 근거 미리보기 (디버그·참고용, 결정 026)
# 답변용 지시문·시스템 프롬프트는 여기서 만들지 않는다(프롬프트 작성·조합과 모델 실행은 LLM 담당 영역).
# 이전 SYSTEM_KO(규칙 1~6)의 답변 정책은 docs/integration.md '답변 정책과 표현 가이드'에 참고용으로 옮겼다.
ATTRIBUTION_LABEL_KO = {
    "self": "투자자 본인 발언", "other_person": "다른 인물의 글·발언", "institution": "기관 자료",
    "interviewer": "진행자·질문자 발언", "third_party": "제3자 자료", "unknown": "발언 주체 불명"}


class EvidenceFormatter:
    """근거 하나를 사람이 읽는 텍스트 블록으로 만든다(머리줄: 출처·연도·확인된 날짜·화자·구분 / 다음 줄: 원문).
    길이 예산 계산(build_context)과 미리보기(render)에 쓴다. 지시문은 넣지 않는다.
    실제 프롬프트(메시지 형식·근거 표기·지시문)는 호출하는 쪽이 ContextPackage의 구조화 필드로 직접 만든다."""
    name = "evidence_preview_ko_v1"

    def evidence_block(self, eid: str, e) -> str:
        g = (lambda k: e.get(k)) if isinstance(e, dict) else (lambda k: getattr(e, k, None))
        label = ATTRIBUTION_LABEL_KO.get(g("attribution"), g("attribution"))
        who = f" ({g('speaker')})" if g("attribution") == "other_person" and g("speaker") else ""
        if g("attribution") == "self" and g("on_behalf_of"):       # 결정 023: 예 '투자자 본인 발언 (Scion Asset Management, LLC 대표 자격)'
            who = f" ({g('on_behalf_of')} 대표 자격" + (f", {g('author_role')}" if g("author_role") else "") + ")"
        head = (f"[{eid}] 출처: {g('title') or g('doc_id')} | 연도 {g('fiscal_year') or '-'}"
                + ((self.provenance_text(g) + self.date_text(g)) if (g("doc_type") or g("source_type")) == "regulatory_filing"
                   else (self.date_text(g) + self.provenance_text(g)))   # 공시: 원 작성 → 서명일 → 공시 접수일 순
                + f" | 화자 {g('speaker') or '-'} | 구분 {label}{who}")
        also = g("also_in")
        if also:
            head += "\n    같은 내용이 다른 문서에도 있음: " + ", ".join(
                f"{a['title'] or a['doc_id']}({a['fiscal_year'] or '-'})" for a in also)
        return head + "\n" + g("text").strip()

    ORIGIN_KO = {"original_excerpt": "원 저작 본문", "new": "재게시 때 새로 쓴 글", "mixed": "원 저작 본문과 재게시 때 쓴 글이 섞임"}

    def date_text(self, g) -> str:
        """결정 024: 확인된 날짜만 확정값으로 표시.
        - 공개일: published_at(확인된 것만). 값은 있으나 미확인이면 '공개일 미확인'(날짜를 쓰지 않음).
        - 공시 문서(regulatory_filing): 서명일(signed)과 공시 접수일(filed)을 구분. 접수일이 확인되지 않으면 '공시 접수일 미확인'.
          확인된 접수일이 공개일과 같으면 공개일은 따로 쓰지 않는다.
        - 그 밖: 원 출간(발표) 시점이 확인됐고 공개일과 다르면 표시(원 출간·재게시가 둘 다 있으면 provenance_text가 표시).
        - covers_period(회고 대상 시점)가 확인됐으면 표시."""
        dates: dict[str, list[str]] = {}
        for d in g("dates") or []:
            v = d["value"] + (f"({d['part']})" if d.get("part") else "")
            if v not in dates.setdefault(d["kind"], []):
                dates[d["kind"]].append(v)
        pub = g("published_at")
        filing = (g("doc_type") or g("source_type")) == "regulatory_filing"
        parts = []
        if pub and not (filing and pub in dates.get("filed", [])):
            parts.append(f"공개일 {pub}")
        elif not pub and g("published_at_status") == "unverified":
            parts.append("공개일 미확인")
        if filing:
            parts += [f"서명일 {v}" for v in dates.get("signed", [])]
            parts += [f"공시 접수일 {v}" for v in dates.get("filed", [])] or ["공시 접수일 미확인"]
        else:
            orig = dates.get("original_published", [])
            both = g("original_published_at") and g("republished_at")
            if orig and not both and orig[0] != pub:
                label = "원 발표" if (g("doc_type") or g("source_type")) in ("transcript", "speech", "interview") else "원 출간"
                parts.append(f"{label} {orig[0]}")
        parts += [f"회고 대상 {v}" for v in dates.get("covers_period", [])]
        return "".join(f" | {p}" for p in parts)

    def provenance_text(self, g) -> str:
        """결정 022: 확인된(verified) 원 출간·재게시일이 둘 다 있을 때만 '원 출간 2021 · 재게시 2026-02-24'. 미확인은 표시 안 함.
        공시 문서는 결정 024부터 원 작성 시점만 여기서 표시하고, 서명일·공시 접수일은 date_text가 구분해 표시한다
        (이전의 '공시 {republished_at}'는 서명일을 공시일처럼 보이게 할 수 있어 쓰지 않음)."""
        orig, rep = g("original_published_at"), g("republished_at")
        co = g("content_origin")
        origin = f" (이 근거: {self.ORIGIN_KO[co]})" if co in self.ORIGIN_KO else ""
        if (g("doc_type") or g("source_type")) == "regulatory_filing":
            return f" | 원 작성 {orig}{origin}" if orig else ""
        if not (orig and rep):
            return ""
        return f" | 원 출간 {orig} · 재게시 {rep}{origin}"

    def render_frame(self, query: str, persona_cfg: dict | None = None, evidence_text: str = "") -> str:
        """미리보기 틀: [근거] 목록 + [질문]. 지시문 없음. persona_cfg는 이전 호출 호환용(쓰지 않음)."""
        return "[근거]\n" + (evidence_text or "(없음)") + "\n\n[질문]\n" + query + "\n"

    def render(self, package: ContextPackage, persona_cfg: dict | None = None) -> str:
        body = "\n\n".join(self.evidence_block(e.evidence_id, e) for e in package.evidence)
        return self.render_frame(package.query, persona_cfg, body)


# 이전 이름(호환용, 결정 026). 이름과 달리 지시문은 없고 근거 블록·미리보기만 만든다
PromptTemplate = EvidenceFormatter


def render(package: ContextPackage, template: EvidenceFormatter | None = None) -> str:
    """근거 미리보기 문자열(디버그·참고용): [근거] 목록 + [질문]. 답변 지시문은 넣지 않는다.
    RagService는 options include_rendered=True일 때만 돌려준다."""
    return (template or EvidenceFormatter()).render(package)
