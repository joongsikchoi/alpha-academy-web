"""질문 → Top-K Chunk 검색 (Embedder + NumpyVectorStore 조합, 선택적으로 Reranker).

실행 예: python -m retrieval.search "버핏이 말하는 오너 어닝은?" --k 5 [--filter none|year|year+speaker_q] [--chars 300]
        (--filter 생략 시 config/personas.json retrieval.filter_mode — 2026-12-02부터 year+speaker_q. 이전 기본은 none)
        [--rerank-top-n 20]   # N20 대체 설정 (기본은 config의 N30)
        [--no-rerank]         # Dense만 (재정렬 없음, 기존 Dense 검색과 완전히 같음)
흐름(C1, 2026-12-04: 한 경로): 메타데이터 필터 → Dense 상위 N개(Retriever.candidates) → (선택) 재정렬(Retriever.rank:
저장 점수 또는 모델) → 상위 k개. search·context.retrieve·evaluate·rerank_io가 모두 이 두 메서드를 쓴다.
config/personas.json의 rerank.enabled=true(현재 defaults, 결정 020)면 인자 없이 Dense 상위 top_n(30)개를 재정렬한다.
--no-rerank이거나 enabled=false면 기존 Dense 검색과 완전히 같다.
출력: 순위·점수·chunk_id·[화자]·섹션, 출처 줄(문서 제목·연도·페이지·화자·원문 위치), 영어 원문 앞부분
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from .chunk import embed_input
from .embed import Embedder
from .filters import FILTER_MODES, build_mask, infer_filters
from .active import check_index_embedder, pinned_model, resolve_index_dir
from .personas import persona, retrieval_settings
from .rerank import add_rerank_args, reorder, rerank, reranker_from_args
from .sources import DATA
from .store import Hit, NumpyVectorStore


class Retriever:
    def __init__(self, index_dir: Path, embedder: Embedder | None = None):
        import json
        self.index_dir = index_dir
        self.store = NumpyVectorStore.load(index_dir)
        self.index_run = json.loads((index_dir / "index_run.json").read_text(encoding="utf-8"))
        e = self.index_run["embedder"]
        # 인덱스를 만든 모델과 같은 모델·설정으로 질문을 임베딩해야 한다.
        # 모델 커밋은 config/active_versions.json 고정값(오프라인 캐시만, 결정 024). 인덱스를 만든 커밋과 다르면 오류
        pin = pinned_model(e["model"], "embedding")
        check_index_embedder(self.index_run, pin["revision"])
        self.embedder = embedder or Embedder(e["model"], batch_size=e["batch_size"], max_seq_length=e["max_seq_length"],
                                             revision=pin["revision"], local_files_only=pin["local_files_only"])
        if self.embedder.model_name != e["model"]:
            raise ValueError("질문 임베딩 모델이 인덱스 모델과 다름")
        self.embed_input_mode = self.index_run.get("embed_input_mode", "title_section")

    def dense(self, qv, n: int, filters: list[dict] | None = None) -> list[list[Hit]]:
        """질문 벡터 → (필터 마스크 적용 후) Dense 상위 n개. 필터는 후보를 고르기 **전에** 적용한다."""
        masks = [build_mask(self.store.rows, f) if f else None for f in filters] if filters else None
        return self.store.search(qv, n, masks=masks)

    def passage(self, row: dict) -> str:
        """Reranker 입력 문자열 = 인덱스를 만들 때의 임베딩 입력(chunk.embed_input, 같은 embed_input_mode)."""
        return embed_input(row, self.embed_input_mode)

    # ---- 검색 경로(C1): 아래 두 메서드가 유일한 구현. 다른 모듈은 이것을 호출한다 ----
    def candidates(self, queries: list[str], filters: list[dict] | None, n: int) -> list[list[dict]]:
        """① 질문 임베딩(한 번에) → ② 필터 마스크 → ③ Dense 상위 n. 후보 dict: rank, score, chunk_id, row.
        filters: 질문마다 filters.infer_filters 결과(dict) 또는 None. 정답 정보는 넣지 않는다."""
        import time
        t0 = time.perf_counter()
        qv = self.embedder.encode_queries(queries)
        t1 = time.perf_counter()
        hits = self.dense(qv, n, filters)
        self.last_timing = {"embed_seconds": t1 - t0, "search_seconds": time.perf_counter() - t1}   # 평가 기록용
        return [[{"rank": h.rank, "score": h.score, "chunk_id": h.row["chunk_id"], "row": h.row} for h in hs]
                for hs in hits]

    def rank(self, query: str, cands: list[dict], top_n: int | None, *, reranker=None,
             scores: dict[str, float] | None = None) -> tuple[list[dict], str | None]:
        """④ 재정렬: scores(저장 점수, chunk_id → 점수)가 있으면 그것으로, 없고 reranker가 있으면 모델로 상위 top_n을
        재정렬한다(rerank.reorder). 둘 다 없으면 Dense 순서 그대로(rerank_score None). 반환: (후보 목록, 점수 출처)."""
        if scores is not None:
            return reorder(cands, scores, top_n), "scores"
        if reranker is not None:
            return rerank(query, cands, reranker, top_n, passage_of=lambda c: self.passage(c["row"])), "model"
        return [{**c, "dense_rank": c["rank"], "dense_score": c["score"], "rerank_score": None} for c in cands], None

    def search(self, queries: list[str], k: int = 5, filters: list[dict] | None = None,
               reranker=None, rerank_top_n: int | None = None) -> list[list[Hit]]:
        """reranker가 없으면 Dense 상위 k개(기존 동작). 있으면 Dense 상위 rerank_top_n개를 재정렬한 뒤 상위 k개."""
        n = max(k, rerank_top_n) if reranker is not None else k
        out = []
        for q, cands in zip(queries, self.candidates(queries, filters, n)):
            rr, _ = self.rank(q, cands, rerank_top_n, reranker=reranker)
            out.append([Hit(rank=c["rank"], score=c["score"], row=c["row"], dense_rank=c["dense_rank"] if reranker else None,
                            rerank_score=c["rerank_score"]) for c in rr[:k]])
        return out


def main(argv=None) -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--index-run", default=None, help="생략하면 config/active_versions.json의 활성 인덱스(결정 024)")
    ap.add_argument("--filter", choices=FILTER_MODES, default=None,
                    help="질문 문장·투자자 설정으로 만든 메타데이터 필터. 생략하면 config retrieval.filter_mode(현재 year+speaker_q)")
    ap.add_argument("--chars", type=int, default=300, help="결과마다 보여 줄 원문 글자 수")
    add_rerank_args(ap, multi_top_n=False)
    args = ap.parse_args(argv)
    reranker, rcfg = reranker_from_args(ap, args)
    d = resolve_index_dir(args.persona, args.index_run)   # 생략하면 config/active_versions.json (최신 폴더로 대체 안 함)
    r = Retriever(d)
    pcfg = persona(args.persona)
    mode = args.filter or retrieval_settings(pcfg)["filter_mode"]
    print(f"필터 모드: {mode}" + ("" if args.filter else " (config retrieval.filter_mode)"))
    f = infer_filters(args.query, mode, pcfg)
    if f:
        print(f"필터: {f}")
    if reranker is not None:
        print(f"재정렬: {rcfg['model']} · Dense 상위 {rcfg['top_n']}개 · max_length {rcfg['max_length']}")
    for h in r.search([args.query], args.k, filters=[f], reranker=reranker,
                      rerank_top_n=rcfg["top_n"] if reranker else None)[0]:
        row = h.row
        rr = "" if h.rerank_score is None else f"  (rerank {h.rerank_score:.4f}, dense #{h.dense_rank})"
        print(f"#{h.rank}  {h.score:.4f}{rr}  {row['chunk_id']}  [{row['speaker']}] {row['section']}")
        print("    " + source_line(row))
        print("    " + row["text"][:args.chars].replace("\n", " ") + ("…" if len(row["text"]) > args.chars else ""))
    return 0


def source_line(row: dict) -> str:
    """출처 한 줄: 문서 제목 · 연도 · 페이지 · 화자 (페이지는 PDF만 있음, HTML 서한은 '-')."""
    ps, pe = row.get("page_start"), row.get("page_end")
    page = "-" if ps is None else (f"p.{ps}" if pe in (None, ps) else f"p.{ps}-{pe}")
    return (f"출처: {row.get('title') or row['doc_id']} | 연도 {row.get('fiscal_year') or '-'} | {page} | "
            f"화자 {row.get('speaker') or '-'} | 위치 {row['char_start']}-{row['char_end']}")


if __name__ == "__main__":
    raise SystemExit(main())
