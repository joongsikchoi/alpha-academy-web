"""chunk_run의 검색 대상 Chunk를 임베딩해 NumPy 인덱스(index_run)를 만든다.

실행: python -m retrieval.index [--chunk-run chunk_YYYYmmddTHHMMSS] [--batch 16]
      --chunk-run을 생략하면 config/active_versions.json의 활성 chunk_run을 쓴다(결정 024, 이전에는 가장 최근 폴더).
출력: data/index/{persona}/{index_run_id}/ (embeddings.npy, rows.jsonl, index_run.json)
      data/logs/index/{index_run_id}.progress.jsonl (진행률: 처리 수, 캐시 사용 수, 속도, 남은 시간, 메모리)

임베딩 캐시(embed_cache.py): 같은 모델·같은 입력 문자열의 벡터는 다시 계산하지 않는다(증분 갱신).
캐시에 없는 Chunk만 길이순으로 --checkpoint-every개씩 계산하고, 묶음마다 캐시에 저장한다(중간 저장).
중간에 멈추면 같은 명령을 다시 실행하면 된다: 저장된 묶음은 캐시에서 읽는다. --no-cache로 끌 수 있다.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

from .chunk import EMBED_INPUT_MODES, embed_input
from .embed import Embedder
from .sources import DATA, ROOT, read_jsonl, write_json
from .store import NumpyVectorStore

ROW_FIELDS = ["persona_id", "chunk_id", "doc_id", "doc_type", "title", "fiscal_year", "chunk_type", "speaker", "attribution",
              "section", "part",
              "page_start", "page_end", "char_start", "char_end", "core_start", "extract_hash", "block_ids",
              "n_tokens_embed_input", "table_part", "context_prefix", "text"]


def latest_run(parent: Path, prefix: str) -> Path:
    runs = sorted(p for p in parent.glob(prefix + "*") if p.is_dir())
    if not runs:
        raise FileNotFoundError(f"{parent}에 {prefix}* 폴더가 없음")
    return runs[-1]


def rss_mb() -> float | None:
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().rss / 2**20, 1)
    except ImportError:
        return None


def encode_with_cache(emb, chunks: list[dict], inputs: list[str], run_id: str, args):
    """캐시에 있는 벡터는 읽고, 없는 것만 묶음 단위로 계산·저장한다. 진행률은 jsonl로 남긴다."""
    import numpy as np
    from .embed_cache import EmbeddingCache
    n = len(inputs)
    log_p = DATA / "logs" / "index" / f"{run_id}.progress.jsonl"
    log_p.parent.mkdir(parents=True, exist_ok=True)
    if args.no_cache:
        v = emb.encode_passages(inputs)
        return v, {"enabled": False, "hits": 0, "computed": n}
    rev = emb.describe()["hf_cache_refs"].get("main")
    cache = EmbeddingCache(emb.model_name, rev)
    keys = [cache.key(t) for t in inputs]
    out = np.zeros((n, emb.dim), dtype=np.float32)
    miss = []
    for i, k in enumerate(keys):
        v = cache.get(k)
        if v is None:
            miss.append(i)
        else:
            out[i] = v
    hits = n - len(miss)
    miss.sort(key=lambda i: chunks[i].get("n_tokens_embed_input", 0))   # 길이순: padding 감소
    t0 = time.perf_counter()
    done = 0
    step = max(1, args.checkpoint_every)

    def log(event: str) -> None:
        el = time.perf_counter() - t0
        rate = el / done if done else None
        rec = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "event": event, "total": n,
               "cache_hits": hits, "to_compute": len(miss), "computed": done,
               "seconds": round(el, 1), "sec_per_chunk": round(rate, 3) if rate else None,
               "eta_seconds": round(rate * (len(miss) - done)) if rate else None, "rss_mb": rss_mb()}
        with log_p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"[{event}] 계산 {done}/{len(miss)} (캐시 {hits}/{n})"
              + (f", {rec['sec_per_chunk']}초/개, 남은 약 {rec['eta_seconds']}초" if rate else ""), flush=True)

    log("start")
    for s0 in range(0, len(miss), step):
        idx = miss[s0:s0 + step]
        v = emb.encode_passages([inputs[i] for i in idx], show_progress=False)
        cache.add([keys[i] for i in idx], v,
                  [{"n_tokens": chunks[i].get("n_tokens_embed_input"), "source": f"index:{run_id}",
                    "chunk_id": chunks[i]["chunk_id"], "max_seq_length": emb.model.max_seq_length} for i in idx])
        out[idx] = v
        done += len(idx)
        log("checkpoint")
    log("done")
    return out, {"enabled": True, "dir": cache.dir.relative_to(ROOT).as_posix(), "revision": rev, "hits": hits,
                 "computed": len(miss), "checkpoint_every": step,
                 "progress_log": log_p.relative_to(ROOT).as_posix()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--chunk-run", default=None)
    ap.add_argument("--model", default="BAAI/bge-m3")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-seq-length", type=int, default=1024)
    ap.add_argument("--embed-input", default="title_section", choices=sorted(EMBED_INPUT_MODES),
                    help="임베딩 입력 머리말: title_section(Baseline) / section / none")
    ap.add_argument("--label", default=None, help="실험 이름 (index_run.json에 기록)")
    ap.add_argument("--no-cache", action="store_true", help="임베딩 캐시를 쓰지 않음(전부 새로 계산, 캐시에도 저장 안 함)")
    ap.add_argument("--checkpoint-every", type=int, default=128, help="이 개수만큼 계산할 때마다 캐시에 저장")
    args = ap.parse_args(argv)

    if args.chunk_run:
        chunk_dir = DATA / "chunks" / args.persona / args.chunk_run
    else:                      # 결정 024: 생략하면 활성 chunk_run (최신 폴더 아님)
        from .active import active_chunk_dir
        chunk_dir = active_chunk_dir(args.persona)
    chunk_run = json.loads((chunk_dir / "chunk_run.json").read_text(encoding="utf-8"))
    chunks = [c for c in read_jsonl(chunk_dir / "chunks.jsonl") if c["searchable"]]
    # 길이가 비슷한 것끼리 배치하면 padding이 줄어 빨라진다 (sentence-transformers가 내부에서 길이순 정렬)
    inputs = [embed_input(c, args.embed_input) for c in chunks]
    from .sources import document_meta
    dmeta = document_meta()
    for c in chunks:   # 메타데이터 필터용 필드 (Chunk 파일에 없는 값은 문서 메타데이터에서)
        c["persona_id"] = args.persona
        c["doc_type"] = dmeta.get(c["doc_id"], {}).get("doc_type")

    m0 = rss_mb()
    from .active import pinned_model
    pin = pinned_model(args.model, "embedding")      # 결정 024: 고정 커밋, 오프라인 캐시만
    emb = Embedder(args.model, batch_size=args.batch, max_seq_length=args.max_seq_length,
                   revision=pin["revision"], local_files_only=pin["local_files_only"])
    m1 = rss_mb()
    over = [c["chunk_id"] for c in chunks if c.get("n_tokens_embed_input", 0) > args.max_seq_length]
    if over:
        raise SystemExit(f"max_seq_length({args.max_seq_length}) 초과 Chunk가 있어 잘림이 발생함: {over}")
    t0 = time.perf_counter()
    run_id = "index_" + datetime.now().strftime("%Y%m%dT%H%M%S")
    vecs, cache_info = encode_with_cache(emb, chunks, inputs, run_id, args)
    enc_s = time.perf_counter() - t0
    m2 = rss_mb()

    rows = [{k: c.get(k) for k in ROW_FIELDS} for c in chunks]
    store = NumpyVectorStore(vecs, rows)
    out = DATA / "index" / args.persona / run_id
    store_meta = store.save(out)
    run = {
        "index_run_id": run_id, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "chunk_run_id": chunk_run["chunk_run_id"], "chunks_file_sha256": chunk_run["chunks_file_sha256"],
        "n_chunks_total": chunk_run["stats"]["n_chunks"], "n_indexed": len(rows),
        "embed_input_mode": args.embed_input, "embed_input_format": EMBED_INPUT_MODES[args.embed_input],
        "label": args.label, "embedder": emb.describe(), "store": store_meta,
        "store_type": "numpy_exact_cosine",
        "embed_cache": cache_info,
        "timing": {"model_load_seconds": round(emb.load_seconds, 1), "encode_seconds": round(enc_s, 1),
                   "seconds_per_chunk": round(enc_s / max(1, len(rows)), 3)},
        "memory_rss_mb": {"before_model": m0, "after_model": m1, "after_encode": m2},
    }
    write_json(out / "index_run.json", run)
    print(json.dumps({k: run[k] for k in ("index_run_id", "chunk_run_id", "n_indexed", "timing", "memory_rss_mb")},
                     ensure_ascii=False, indent=2))
    print(f"기록: {out.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
