"""RagService — 서비스(향후 API)용 검색·근거 패키지 진입점 (결정 024).

  svc = RagService()                       # 활성 버전·모델을 한 번만 로드(임베딩·리랭커 모델은 투자자 간 공유)
  out = svc.get_context("질문", "buffett")  # → dict(query, persona_id, index_run_id, model_revisions, results,
                                           #         context_package, rendered(기본 None), timings)

동작
- 인덱스: config/active_versions.json의 투자자별 활성 인덱스만 쓴다(검증 후 lazy load + 캐시). 최신 폴더로 대체하지 않는다.
- 검색·근거 정리는 기존 context.retrieve()·build_context()를 그대로 호출한다(필터 → Dense 30 → Reranker → 상위 5).
  근거 미리보기(context.render, 지시문 없음)는 options include_rendered=True일 때만 만든다(결정 026).
- 모델: active_versions.json models의 고정 revision, local_files_only(오프라인 캐시).
  장치(결정 042): 환경 변수 PERSONA_RAG_DEVICE(cpu·cuda·cuda:1 등)가 있으면 그 값, 없으면 GPU가 보이면 cuda, 아니면 cpu.
  GPU 번호는 코드에 적지 않는다 — 학과 서버는 실행할 때 CUDA_VISIBLE_DEVICES=0으로 정한다.
- 동시 요청 대비: 모델 추론 구간(질문 임베딩·재정렬)에 threading.Lock, 인덱스 로드에 별도 lock.
- LLM 답변 생성·프롬프트·메시지 형식·모델 길이 예산은 여기서 다루지 않는다(호출하는 쪽이 정함, 결정 026).

오류: retrieval.errors — UnknownPersonaError(UNKNOWN_PERSONA), PersonaDisabledError(PERSONA_DISABLED),
      InvalidQueryError(EMPTY_QUERY / QUERY_TOO_LONG / UNSUPPORTED_MODE), ActiveVersionError(ACTIVE_VERSION_MISSING /
      INDEX_NOT_FOUND / INDEX_MISMATCH / MODEL_REVISION_MISMATCH / CONFIG_MISMATCH).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Callable

from .active import active_entry, active_index_dir, load_active, model_spec
from .errors import ActiveVersionError, InvalidQueryError, PersonaDisabledError, UnknownPersonaError

MODES = ("general",)
CARD_MIN_SCORE = 0.1            # 카드 슬롯 Reranker 점수 하한(결정 027, mix v1 dev 1회 측정 — 잠정)
EXCLUSIONS_PATH = Path(__file__).resolve().parent.parent / "config" / "source_exclusions.json"   # 결정 041
MAX_QUERY_CHARS = 1000          # bge-m3 max_seq_length 1024 토큰 안쪽(한국어 1글자 ≈ 1토큰 이하) — 임시값


DEVICE_ENV = "PERSONA_RAG_DEVICE"   # 결정 042


def serving_device(value: str | None = None) -> str:
    """임베딩·재정렬 모델 장치. value(없으면 PERSONA_RAG_DEVICE)가 비었거나 auto면 GPU가 보일 때 cuda, 아니면 cpu."""
    v = (os.environ.get(DEVICE_ENV, "") if value is None else value).strip()
    if v and v.lower() != "auto":
        return v
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def source_exclusions(path: Path | str | None = None) -> list[str]:
    """원문 검색·발췌 후보에서 빼는 doc_id 목록(결정 041). 파일이 없으면 빈 목록."""
    p = Path(path) if path else EXCLUSIONS_PATH
    if not p.exists():
        return []
    return sorted((json.loads(p.read_text(encoding="utf-8")).get("exclude_from_sources") or {}).keys())


def _ms(t0: float) -> float:
    return round(1000 * (time.perf_counter() - t0), 1)


class RagService:
    def __init__(self, active_path: Path | str | None = None, *, index_root: Path | None = None,
                 embedder_factory: Callable | None = None, reranker_factory: Callable | None = None,
                 allow_disabled: bool = False, max_query_chars: int = MAX_QUERY_CHARS, doc_meta: dict | None = None,
                 exclude_doc_ids: list[str] | None = None):
        """embedder_factory(spec, index_embedder_cfg) / reranker_factory(spec, rerank_cfg): 테스트용 주입. 생략하면 실제 모델."""
        t0 = time.perf_counter()
        self.active = load_active(Path(active_path) if active_path else None)
        self.index_root = index_root
        self.allow_disabled = allow_disabled
        self.max_query_chars = max_query_chars
        self.doc_meta = doc_meta
        self.exclude_doc_ids = source_exclusions() if exclude_doc_ids is None else list(exclude_doc_ids)   # 결정 041
        self.device = serving_device()      # 결정 042: 실제 모델(_real_*)에만 쓰인다. 테스트용 factory는 무시해도 됨
        self.emb_spec = model_spec("embedding", self.active)
        self.rr_spec = model_spec("reranker", self.active)
        self._model_lock = threading.Lock()
        self._index_lock = threading.Lock()
        self._retrievers: dict = {}
        self._card_indexes: dict = {}
        self._loads = {"embedding": 0, "reranker": 0, "index": {}}
        self.timings = {}

        # 임베딩 설정: 활성 인덱스들의 index_run.json embedder가 모두 같아야 한 모델을 공유할 수 있다
        cfgs = {}
        for pid in self.active.get("personas", {}):
            try:          # 한 투자자의 인덱스가 없어도 서비스는 뜨고, 그 투자자 요청에서 오류를 낸다
                d = active_index_dir(pid, self.active, verify=False, index_root=index_root)
            except ActiveVersionError:
                continue
            e = json.loads((d / "index_run.json").read_text(encoding="utf-8"))["embedder"]
            cfgs[pid] = (e["model"], e["max_seq_length"], e.get("batch_size", 16))
        if not cfgs:
            raise ActiveVersionError("활성 인덱스를 하나도 찾지 못함", code="INDEX_NOT_FOUND")
        if len({c[:2] for c in cfgs.values()}) > 1:
            raise ActiveVersionError(f"활성 인덱스의 임베딩 모델·max_seq_length가 서로 다름: {cfgs}", code="CONFIG_MISMATCH")
        model, max_seq, batch = next(iter(cfgs.values()))
        if model != self.emb_spec["name"]:
            raise ActiveVersionError(f"인덱스 임베딩 모델 {model} ≠ 고정 모델 {self.emb_spec['name']}", code="MODEL_REVISION_MISMATCH")
        self.embedder_cfg = {"model": model, "max_seq_length": max_seq, "batch_size": batch}

        from .rerank import rerank_settings
        rcfgs = {pid: rerank_settings(pid) for pid in self.active.get("personas", {})}
        keys = {(c["model"], c["max_length"], c.get("revision")) for c in rcfgs.values()}
        if len(keys) > 1:
            raise ActiveVersionError(f"투자자별 Reranker 설정이 서로 달라 한 모델을 공유할 수 없음: {keys}", code="CONFIG_MISMATCH")
        self.rerank_cfg = next(iter(rcfgs.values()))
        if self.rerank_cfg["model"] == self.rr_spec["name"] and self.rerank_cfg.get("revision") != self.rr_spec["revision"]:
            raise ActiveVersionError("Reranker revision이 active_versions.json과 다름", code="MODEL_REVISION_MISMATCH")

        t1 = time.perf_counter()
        self.embedder = (embedder_factory or self._real_embedder)(self.emb_spec, self.embedder_cfg)
        self._loads["embedding"] += 1
        self.timings["embedder_load_ms"] = _ms(t1)
        t1 = time.perf_counter()
        self.reranker = (reranker_factory or self._real_reranker)(self.rr_spec, self.rerank_cfg)
        self._loads["reranker"] += 1
        self.timings["reranker_load_ms"] = _ms(t1)
        self.timings["init_ms"] = _ms(t0)

    # ---------------------------------------------------------------- 모델 (한 번만)
    def _real_embedder(self, spec: dict, cfg: dict):
        from .embed import Embedder
        return Embedder(spec["name"], device=self.device, batch_size=cfg["batch_size"], max_seq_length=cfg["max_seq_length"],
                        revision=spec["revision"], local_files_only=spec["local_files_only"])

    def _real_reranker(self, spec: dict, cfg: dict):
        from .rerank import CrossEncoderReranker
        r = CrossEncoderReranker(cfg["model"], max_length=cfg["max_length"], batch_size=cfg["batch_size"], device=self.device,
                                 revision=cfg.get("revision"), local_files_only=bool(cfg.get("local_files_only")))
        r.load()                    # 생성 시 로드(첫 요청 지연 방지)
        return r

    def load_counts(self) -> dict:
        return {"embedding": self._loads["embedding"], "reranker": self._loads["reranker"],
                "index": dict(self._loads["index"])}

    # ---------------------------------------------------------------- 인덱스 (투자자별 lazy load + 캐시)
    def _retriever(self, persona_id: str):
        r = self._retrievers.get(persona_id)
        if r is not None:
            return r, None
        with self._index_lock:
            r = self._retrievers.get(persona_id)
            if r is not None:
                return r, None
            t0 = time.perf_counter()
            from .search import Retriever
            d = active_index_dir(persona_id, self.active, verify=True, index_root=self.index_root)
            r = Retriever(d, embedder=self.embedder)
            self._retrievers[persona_id] = r
            self._loads["index"][persona_id] = self._loads["index"].get(persona_id, 0) + 1
            return r, _ms(t0)

    def _card_index(self, persona_id: str):
        """지식 카드 인덱스(active_versions.json knowledge 블록) — 요청이 있을 때만 로드, 캐시."""
        c = self._card_indexes.get(persona_id)
        if c is None:
            with self._index_lock:
                c = self._card_indexes.get(persona_id)
                if c is None:
                    from knowledge.index import CardIndex
                    c = CardIndex.load_active(persona_id, self.active, index_root=self.index_root)
                    self._card_indexes[persona_id] = c
        return c

    # ---------------------------------------------------------------- 검증
    def _check(self, question, persona_id: str, mode: str, allow_disabled: bool) -> str:
        from .personas import persona
        try:
            pcfg = persona(persona_id)
        except KeyError:
            raise UnknownPersonaError(f"알 수 없는 투자자: {persona_id}", persona_id=persona_id) from None
        if not pcfg.get("enabled") and not allow_disabled:
            raise PersonaDisabledError(f"사용하지 않는 투자자(enabled=false): {persona_id}", persona_id=persona_id)
        active_entry(persona_id, self.active)          # 활성 버전 없음 → ActiveVersionError(ACTIVE_VERSION_MISSING)
        if mode not in MODES:
            raise InvalidQueryError(f"지원하지 않는 mode: {mode}", code="UNSUPPORTED_MODE", mode=mode)
        q = question.strip() if isinstance(question, str) else ""
        if not q:
            raise InvalidQueryError("질문이 비어 있음", code="EMPTY_QUERY")
        if len(q) > self.max_query_chars:
            raise InvalidQueryError(f"질문이 너무 김({len(q)}자 > {self.max_query_chars}자)", code="QUERY_TOO_LONG",
                                    n_chars=len(q), max_chars=self.max_query_chars)
        return q

    # ---------------------------------------------------------------- 본체
    def get_context(self, question: str, persona_id: str, mode: str = "general", options: dict | None = None) -> dict:
        """options
          k, filter_mode, rerank_top_n  : retrieve() 옵션(생략 시 설정값: year+speaker_q, N30, 상위 5)
          rerank (bool)                 : False면 Dense만
          rerank_scores (dict)          : 저장된 Reranker 점수(chunk_id → 점수)로 재정렬(평가 재현용, 모델 계산 없음)
          allow_disabled (bool)         : enabled=false 투자자 허용(기본은 서비스 생성 값)
          context (dict)                : build_context 설정 덮어쓰기
          max_evidence_tokens / max_evidence_chars : 근거 길이 예산(호출하는 쪽이 정함, 없으면 자르지 않음)
          include_rendered (bool)       : True면 근거 미리보기 문자열(지시문 없음)을 rendered에 담음. 기본 False → None
          include_cards (bool)          : True면 지식 카드 슬롯(cards)을 채움(결정 027·028). 기본 False → None, 원문 결과는 그대로
          exclude_doc_ids (list)        : 원문 후보에서 뺄 doc_id(기본 config/source_exclusions.json, 결정 041). []이면 끔.
                                          카드에는 적용하지 않는다
          card_k (int, 기본 2)          : 카드 수 / card_candidates : 카드 Dense 후보 수(재정렬할 때)
          include_draft (bool)          : 효과 없음(호환용). 카드 파일에는 검수를 통과한 카드·주장만 있다(2026-12-07 결정 033)
          card_rerank (bool, 기본 True) : 카드를 Reranker로 재정렬(사용 가능한 카드 전부가 후보, 결정 027). False면 Dense
          card_min_score (기본 0.1)     : 재정렬 점수가 이보다 낮은 카드는 빼서 관련 카드 없는 질문엔 빈 슬롯. None이면 끔
          as_of (str YYYY-MM-DD)        : 과거 시점 질문(2026-12-05). 그 날짜에 아직 공개될 수 없었던 원문 근거·카드 주장을 뺀다 —
                                          원문은 확인된 공개일(date_info.available) 또는 회계연도 끝, 카드 주장은 다루는 기간 끝과
                                          공시 접수일(knowledge.index.claim_known_from)로 판단. 날짜를 모르는 근거는 남기고
                                          as_of_status='date_unverified'로 표시. 결과 as_of 블록에 뺀 수를 적는다. 없으면 거르지 않음
          (include_cards일 때 반환 linked_cards = {evidence_id: 그 문단을 직접 인용하는 노출 카드 목록} — 카드 슬롯·순위와 무관한 참조 정보)
        """
        from .context import build_context, render, retrieve
        o = dict(options or {})
        t0 = time.perf_counter()
        q = self._check(question, persona_id, mode, bool(o.get("allow_disabled", self.allow_disabled)))
        R, index_load_ms = self._retriever(persona_id)
        ropts = {k: o[k] for k in ("k", "filter_mode", "rerank_top_n", "rerank") if k in o}
        ropts["exclude_doc_ids"] = o["exclude_doc_ids"] if "exclude_doc_ids" in o else self.exclude_doc_ids
        scores = o.get("rerank_scores")
        use_model = scores is None and o.get("rerank", bool(self.rerank_cfg.get("enabled")))
        t1 = time.perf_counter()
        with self._model_lock:          # 질문 임베딩·재정렬(모델 추론) 구간
            r = retrieve(q, persona_id, ropts, retriever=R, reranker=self.reranker if use_model else None,
                         scores=scores)
        retrieve_ms = _ms(t1)
        t2 = time.perf_counter()
        copts = dict(o.get("context") or {})
        copts.update({k: o[k] for k in ("max_evidence_tokens", "max_evidence_chars") if k in o})
        pkg = build_context(q, r, persona_id, copts, doc_meta=self.doc_meta)
        context_ms = _ms(t2)
        rendered, render_ms = None, None
        if o.get("include_rendered", False):
            t3 = time.perf_counter()
            rendered = render(pkg)
            render_ms = _ms(t3)
        cards, card_ms = None, None
        if o.get("include_cards", False):
            t4 = time.perf_counter()
            C = self._card_index(persona_id)
            with self._model_lock:
                qv = self.embedder.encode_queries([q])[0]
                cards = C.search(qv, k=int(o.get("card_k", 2)), include_draft=bool(o.get("include_draft", False)),
                                 n_candidates=o.get("card_candidates") or len(C.cards), query=q,
                                 reranker=self.reranker if o.get("card_rerank", True) else None,
                                 min_score=o.get("card_min_score", CARD_MIN_SCORE), as_of=o.get("as_of"))
            card_ms = _ms(t4)
        entry = active_entry(persona_id, self.active)
        pkg_d = pkg.to_dict()
        _add_known_from(pkg_d)
        as_of_block = None
        if o.get("as_of"):
            as_of_block = _apply_as_of(pkg_d, r, str(o["as_of"]))
        linked_cards = None
        if o.get("include_cards", False):                  # 근거 문단을 직접 인용하는 카드(참조 정보, 순위 무관 — 2026-12-05).
            linked_cards = {}                              # context_package는 바꾸지 않고 evidence_id별로 따로 담는다
            for e in pkg_d.get("evidence", []):
                lc = C.cards_citing(e.get("chunk_ids") or [e.get("chunk_id")],
                                    include_draft=bool(o.get("include_draft", False)), as_of=o.get("as_of"))
                if lc:
                    linked_cards[e["evidence_id"]] = lc
        results = [{"rank": c["rank"], "chunk_id": c["chunk_id"], "doc_id": c["row"]["doc_id"],
                    "title": c["row"].get("title"), "fiscal_year": c["row"].get("fiscal_year"),
                    "speaker": c["row"].get("speaker"), "char_start": c["row"]["char_start"], "char_end": c["row"]["char_end"],
                    "dense_rank": c.get("dense_rank"), "dense_score": c.get("dense_score", c.get("score")),
                    "rerank_score": c.get("rerank_score")} for c in r["results"]]
        return {
            "query": q, "persona_id": persona_id, "mode": mode,
            "index_run_id": r["index_run_id"], "chunk_run_id": entry["chunk_run"],
            "model_revisions": {"embedding": {"name": self.emb_spec["name"], "revision": self.emb_spec["revision"]},
                                "reranker": {"name": self.rerank_cfg["model"], "revision": self.rerank_cfg.get("revision")}},
            "retrieval": {**{k: r[k] for k in ("filter_mode", "filters", "k", "rerank")},
                          "excluded_doc_ids": r.get("excluded_doc_ids", [])},
            "results": results,
            "context_package": pkg_d,
            "as_of": as_of_block,
            "rendered": rendered,
            "cards": cards,
            "linked_cards": linked_cards,
            "timings": {"index_load_ms": index_load_ms, "retrieve_ms": retrieve_ms, "context_ms": context_ms,
                        "render_ms": render_ms, "card_ms": card_ms, "total_ms": _ms(t0)},
        }


def _evidence_known_from(e: dict) -> str | None:
    """원문 근거가 공개될 수 있었던 가장 이른 날짜 — 문서 메타데이터 기준(knowledge.index.doc_known_from_info, 결정 035).
    없으면 None(미확인)."""
    from knowledge.index import doc_known_from_info
    return doc_known_from_info(e["doc_id"])[0]


def _add_known_from(pkg_d: dict) -> None:
    """원문 근거마다 known_from(공개될 수 있었던 가장 이른 날짜)·known_from_kind(verified·fiscal_year_end·retrieved_at·estimated·
    date_unverified)를 별도 필드로 붙인다. 확인된 날짜 필드(date_info·published_at)는 바꾸지 않는다(결정 035)."""
    from knowledge.index import doc_known_from_info
    for e in pkg_d.get("evidence", []):
        e["known_from"], e["known_from_kind"] = doc_known_from_info(e["doc_id"])


def _apply_as_of(pkg_d: dict, r: dict, as_of: str) -> dict:
    """as_of 옵션: 그 날짜 뒤에야 공개될 수 있었던 원문 근거를 근거 패키지와 검색 결과에서 뺀다(2026-12-05)."""
    keep, dropped, unknown = [], 0, 0
    drop_chunks = set()
    for e in pkg_d.get("evidence", []):
        kf = _evidence_known_from(e)
        if kf and kf > as_of:
            dropped += 1
            drop_chunks.update(e.get("chunk_ids") or [e.get("chunk_id")])
            continue
        e["as_of_status"] = "ok" if kf else "date_unverified"
        unknown += kf is None
        keep.append(e)
    pkg_d["evidence"] = keep
    r["results"] = [c for c in r["results"] if c["chunk_id"] not in drop_chunks]
    return {"as_of": as_of, "primary_dropped": dropped, "primary_date_unverified": unknown,
            "rule": "원문: known_from(확인된 공개일, 없으면 min(연도 끝, 수집일))이 as_of 이후면 제외 · 카드 주장: 다루는 기간 끝·공시 접수일이 as_of 이후면 제외 · "
                    "날짜 미확인은 남기고 as_of_status=date_unverified"}
