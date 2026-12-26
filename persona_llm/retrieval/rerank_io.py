"""Reranker 서버 실행용 입력·출력 (후보 파일 생성 → 서버 점수화 → 점수 재사용 평가 / 실행 시간 측정).

명령 (persona_llm 폴더, HF_HUB_OFFLINE=1)
  python -m retrieval.rerank_io candidates --index-run index_20261202T154739 \
      --questions eval/questions_retrieval_dev_v8.jsonl --filter year+speaker_q --top-n 30 [--label 이름]
      → data/rerank/candidates/<label>/{candidates.jsonl, manifest.json}   (질문 임베딩만 계산, 로컬에서 실행)
  python -m retrieval.rerank_io truncation --candidates data/rerank/candidates/<label> [--max-lengths 512 1024 1280]
      → data/rerank/candidates/<label>/truncation.json   (bge-m3 토크나이저로 (질문, passage) 잘림 점검, 모델 불필요)
  python -m retrieval.rerank_io score --candidates data/rerank/candidates/<label> [--qids ..] [--max-rank 10] [--threads 4] [--device cpu]
      → data/rerank/scores/<모델>_<revision 8자리>_ml<max_length>/{scores.jsonl, meta.json, runs.jsonl}
        (같은 (qid, chunk_id, model, revision, max_length)는 건너뛰고, --save-every 쌍마다 이어 씀)
  python -m retrieval.rerank_io time --candidates data/rerank/candidates/<label> --top-n 10 20 30 50
      → data/rerank/timing/<label>/timing.json   (서버: N마다 실제 재정렬, 질의당 p50·p95, 모델 로드 시간 별도)
점수 재사용 평가는 retrieval.evaluate --rerank-scores <scores.jsonl> --rerank-top-n 10 20 30 50.

규칙
- eval/test/(봉인 test 세트)가 들어간 경로는 어떤 명령에서도 거부한다(결정 018).
- 출력 폴더가 이미 있으면 덮어쓰지 않고 멈춘다.
- passage = chunk.embed_input(row, index_run의 embed_input_mode) — 임베딩 입력과 같은 문자열(rerank.py 설명 참고).
- n_tokens_pair: 로컬 bge-m3 토크나이저로 센 (질문, passage) 쌍 토큰 수(특수 토큰 포함, 잘림 없음).
  bge-reranker-v2-m3 토크나이저와 같음을 확인했다(2026-12-02, revision 953dc6f6: vocab·표본 토큰 동일).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from .filters import FILTER_MODES
from .sources import DATA, ROOT, read_jsonl, write_json, write_jsonl

OUT = DATA / "rerank"
TOKENIZER = "BAAI/bge-m3"
CODE_FILES = ("retrieval/rerank_io.py", "retrieval/rerank.py", "retrieval/search.py", "retrieval/chunk.py",
              "retrieval/filters.py", "retrieval/store.py")


def refuse_test_path(*paths) -> None:
    """eval/test/ 아래 경로면 중단(문자열 검사 + 실제 위치 검사)."""
    test_dir = (ROOT / "eval" / "test").resolve()
    for p in paths:
        if p is None:
            continue
        norm = str(p).replace("\\", "/")
        rp = Path(p) if Path(p).is_absolute() else ROOT / p
        try:
            inside = rp.resolve().is_relative_to(test_dir)
        except OSError:
            inside = False
        if "eval/test/" in norm or norm.rstrip("/").endswith("eval/test") or inside:
            raise SystemExit(f"오류: 봉인된 test 세트 경로(eval/test/)는 Reranker 입출력에 쓸 수 없습니다: {p}")


from .sources import sha256_file  # noqa: E402  (C8: 파일 해시 함수 하나로, 이 모듈 이름으로도 계속 쓸 수 있음)


def code_version() -> dict:
    return {f: sha256_file(ROOT / f)[:16] for f in CODE_FILES if (ROOT / f).exists()}


def new_dir(d: Path) -> Path:
    if d.exists():
        raise SystemExit(f"오류: {d.relative_to(ROOT)} 이미 있음 — 덮어쓰지 않습니다(--label로 다른 이름을 주세요)")
    d.mkdir(parents=True)
    return d


def load_tokenizer(name: str = TOKENIZER):
    """토크나이저도 임베딩 모델과 같은 고정 커밋(config/active_versions.json, 오프라인 캐시)으로 읽는다(C8)."""
    from transformers import AutoTokenizer
    from .active import pinned_model
    pin = pinned_model(name, "embedding")
    return AutoTokenizer.from_pretrained(name, revision=pin["revision"], local_files_only=pin["local_files_only"])


def read_candidates(cdir: Path) -> tuple[dict, list[dict]]:
    refuse_test_path(cdir)
    man = json.loads((cdir / "manifest.json").read_text(encoding="utf-8"))
    refuse_test_path(man["questions"]["path"])
    cpath = cdir / "candidates.jsonl"
    if sha256_file(cpath) != man["candidates_sha256"]:
        raise SystemExit("오류: candidates.jsonl 해시가 manifest와 다름")
    return man, read_jsonl(cpath)


# ---------- 점수 폴더 호환 확장 (2026-12-02, 자료 추가 후 기존 점수 재사용) ----------
# Cross-encoder 점수는 (질문 문장, passage) 쌍으로만 정해진다. 새 인덱스에서 기존 chunk_id의 passage(embed_input)가
# 모두 같고, 새 평가셋에서 기존 qid의 질문 문장이 모두 같으면 기존 점수를 그대로 쓸 수 있다.
# 이 경우에만 meta.json에 "extensions"(호환 인덱스·평가셋)를 한 줄 더하고, 원래 키(index_run_id 등)는 바꾸지 않는다.

def compatible_sets(meta: dict) -> tuple[set, set]:
    ext = meta.get("extensions", [])
    return ({meta["index_run_id"], *(e["index_run_id"] for e in ext)},
            {meta["questions_sha256"], *(e["questions_sha256"] for e in ext)})


def _passages(index_run_id: str, persona: str, mode: str) -> dict[str, str]:
    from .chunk import embed_input
    rows = read_jsonl(DATA / "index" / persona / index_run_id / "rows.jsonl")
    return {r["chunk_id"]: embed_input(r, mode) for r in rows}


def _questions_by_sha(shas: set) -> dict[str, str]:
    """호환 평가셋(sha256)의 qid → 질문 문장. 후보 파일 manifest에 적힌 평가셋 경로에서 찾는다."""
    out: dict[str, str] = {}
    for mp in sorted((OUT / "candidates").glob("*/manifest.json")):
        q = json.loads(mp.read_text(encoding="utf-8"))["questions"]
        qp = ROOT / q["path"]
        if q["sha256"] in shas and qp.exists() and sha256_file(qp) == q["sha256"]:
            out.update({r["qid"]: r["question"] for r in read_jsonl(qp)})
    return out


def extend_meta(meta_path: Path, meta: dict, man: dict) -> dict:
    """새 인덱스·평가셋이 기존 점수와 호환되는지 확인하고 meta.json에 extensions를 더한다(아니면 중단)."""
    idx_ok, q_ok = compatible_sets(meta)
    entry: dict = {"index_run_id": man["index"]["index_run_id"], "questions_sha256": man["questions"]["sha256"],
                   "questions_path": man["questions"]["path"], "candidates_label": man["label"]}
    if entry["index_run_id"] not in idx_ok:
        old = _passages(meta["index_run_id"], meta["persona"], meta["embed_input_mode"])
        new = _passages(entry["index_run_id"], meta["persona"], meta["embed_input_mode"])
        bad = [c for c, t in old.items() if new.get(c) != t]
        if bad:
            raise SystemExit(f"오류: 새 인덱스에서 기존 chunk {len(bad)}개의 passage가 다름(예: {bad[:3]}) — 점수 재사용 불가")
        entry["verified_index"] = {"base": meta["index_run_id"], "same_passages": len(old), "new_chunks": len(new) - len(old)}
    if entry["questions_sha256"] not in q_ok:
        ref = _questions_by_sha(q_ok)
        cur = {r["qid"]: r["question"] for r in read_jsonl(ROOT / entry["questions_path"])}
        if not ref:
            raise SystemExit("오류: 기존 평가셋 파일을 찾지 못해 질문 문장을 비교할 수 없음")
        bad = [q for q in cur if q in ref and cur[q] != ref[q]]
        if bad:
            raise SystemExit(f"오류: 질문 문장이 바뀐 qid {bad[:5]} — 점수 재사용 불가")
        entry["verified_questions"] = {"same_question_text": sum(q in ref for q in cur), "new_qids": sum(q not in ref for q in cur)}
    if "verified_index" in entry or "verified_questions" in entry:
        entry["added_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        meta = {**meta, "extensions": [*meta.get("extensions", []), entry]}
        write_json(meta_path, meta)
        print(f"meta.json 확장: {json.dumps(entry, ensure_ascii=False)}", flush=True)
    return meta


def pct(xs: list[float], p: float) -> float:
    """선형 보간 백분위수 (numpy.percentile 기본 방식과 같음)."""
    s = sorted(xs)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


# ---------- candidates ----------
def cmd_candidates(args) -> int:
    refuse_test_path(args.questions, args.label)
    from .filters import infer_filters
    from .personas import persona
    from .search import Retriever
    qpath = ROOT / args.questions
    questions = [q for q in read_jsonl(qpath) if q.get("gold_evidence")]     # evaluate.py와 같은 문항 집합
    index_dir = DATA / "index" / args.persona / args.index_run
    label = args.label or f"{qpath.stem}_{args.filter}_top{args.top_n}"
    out = new_dir(OUT / "candidates" / label)
    retr = Retriever(index_dir)
    pcfg = persona(args.persona)
    texts = [q["question"] for q in questions]
    filters = [infer_filters(t, args.filter, pcfg) for t in texts]
    hits = retr.candidates(texts, filters, args.top_n)       # C1: search.Retriever.candidates(임베딩 → 필터 → Dense 상위 top_n)
    t_embed = retr.last_timing["embed_seconds"]
    tok = load_tokenizer()
    recs = []
    for q, f, hs in zip(questions, filters, hits):
        cands = []
        for h in hs:
            passage = retr.passage(h["row"])
            n_pair = len(tok(q["question"], passage, add_special_tokens=True, truncation=False)["input_ids"])
            cands.append({"chunk_id": h["chunk_id"], "doc_id": h["row"]["doc_id"], "dense_rank": h["rank"],
                          "dense_score": round(h["score"], 6), "passage": passage, "n_tokens_pair": n_pair})
        recs.append({"qid": q["qid"], "lang": q["lang"], "query": q["question"], "filter": f, "candidates": cands})
    write_jsonl(out / "candidates.jsonl", recs)
    ir = retr.index_run
    man = {
        "kind": "rerank_candidates", "label": label, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "persona": args.persona,
        "index": {"index_run_id": ir["index_run_id"], "chunk_run_id": ir["chunk_run_id"],
                  "index_run_json_sha256": sha256_file(index_dir / "index_run.json"),
                  "vectors_sha256": ir["store"]["vectors_sha256"], "row_chunk_ids_sha256": ir["store"]["row_chunk_ids_sha256"],
                  "embed_input_mode": retr.embed_input_mode},
        "questions": {"path": args.questions, "sha256": sha256_file(qpath), "n": len(questions)},
        "embedder": {k: ir["embedder"].get(k) for k in ("model", "hf_cache_refs", "max_seq_length", "dim")},
        "filter_mode": args.filter, "top_n": args.top_n,
        "passage_input": f"chunk.embed_input(row, '{retr.embed_input_mode}')",
        "n_tokens_pair": {"tokenizer": TOKENIZER, "special_tokens": True, "truncation": False,
                          "note": "bge-reranker-v2-m3도 같은 토크나이저라는 가정 — 서버에서 실제 reranker 토크나이저로 확인 필요"},
        "query_embed_seconds": round(t_embed, 2),
        "candidates_sha256": sha256_file(out / "candidates.jsonl"),
        "code_version": code_version(), "env": {"HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE")},
    }
    write_json(out / "manifest.json", man)
    n = [c["n_tokens_pair"] for r in recs for c in r["candidates"]]
    print(json.dumps({"out": str(out.relative_to(ROOT)), "questions": len(recs), "pairs": len(n),
                      "max_tokens_pair": max(n), "p95_tokens_pair": round(pct(n, 95), 1)}, ensure_ascii=False, indent=2))
    return 0


# ---------- truncation ----------
def gold_spans(q: dict) -> list[dict]:
    """필수 그룹의 근거(대체 근거 포함) 위치. evaluate.py와 같이 끝 = char_start + len(quote)."""
    out = []
    for g in (q.get("gold") or {}).get("required_groups", []):
        for a in g["alternatives"]:
            if a.get("char_start") is not None:
                out.append({"evidence_id": a["evidence_id"], "doc_id": a["doc_id"], "extract_hash": a["extract_hash"],
                            "start": a["char_start"], "end": a["char_start"] + len(a["quote"])})
    return out


def cut_doc_pos(tok, query: str, passage: str, row: dict, max_length: int) -> tuple[int | None, bool]:
    """max_length로 (질문, passage)를 longest_first 방식으로 자를 때 남는 passage 끝의 문서 위치(원문 char).
    잘리지 않으면 None. 두 번째 값: 질문까지 잘렸는지.
    CrossEncoder(sentence-transformers)는 쌍 입력을 truncation='longest_first'로 자른다."""
    enc = tok(query, passage, truncation="longest_first", max_length=max_length, return_offsets_mapping=True)
    full = tok(query, passage, truncation=False)
    if len(full["input_ids"]) <= max_length:
        return None, False
    seq = enc.sequence_ids()
    p_ends = [enc["offset_mapping"][i][1] for i, s in enumerate(seq) if s == 1]
    q_kept = sum(1 for s in seq if s == 0)
    q_full = len(tok(query, add_special_tokens=False)["input_ids"])
    cut_in_passage = p_ends[-1] if p_ends else 0
    text_start = len(passage) - len(row["text"])               # passage = 머리말(+표 머리글) + 본문, 본문이 끝에 있음
    return row["char_start"] + max(0, cut_in_passage - text_start), q_kept < q_full


def cmd_truncation(args) -> int:
    man, recs = read_candidates(Path(args.candidates) if Path(args.candidates).is_absolute() else ROOT / args.candidates)
    cdir = Path(args.candidates) if Path(args.candidates).is_absolute() else ROOT / args.candidates
    out_path = cdir / "truncation.json"
    if out_path.exists():
        raise SystemExit(f"오류: {out_path.relative_to(ROOT)} 이미 있음 — 덮어쓰지 않습니다")
    from .store import NumpyVectorStore
    rows = {r["chunk_id"]: r for r in NumpyVectorStore.load(DATA / "index" / man["persona"] / man["index"]["index_run_id"]).rows}
    qs = {q["qid"]: q for q in read_jsonl(ROOT / man["questions"]["path"])}
    tok = load_tokenizer()
    lens = sorted(args.max_lengths)
    all_n = [c["n_tokens_pair"] for r in recs for c in r["candidates"]]
    by_len = {L: {"truncated_candidates": 0, "query_truncated": 0, "gold_chunks_truncated": 0,
                  "gold_quote_partially_cut": 0, "gold_quote_fully_cut": 0, "cases": []} for L in lens}
    gold_n, gold_records = [], []
    for r in recs:
        q = qs[r["qid"]]
        spans = gold_spans(q)
        for c in r["candidates"]:
            row = rows[c["chunk_id"]]
            assert c["passage"].endswith(row["text"]) and row["char_end"] - row["char_start"] == len(row["text"])
            ov = [(s, max(s["start"], row["char_start"]), min(s["end"], row["char_end"])) for s in spans
                  if s["doc_id"] == row["doc_id"] and s["extract_hash"] == row["extract_hash"]]
            ov = [x for x in ov if x[2] > x[1]]                       # 정답 quote와 겹치는 Chunk = 정답 Chunk
            if ov:
                gold_n.append(c["n_tokens_pair"])
                gold_records.append({"qid": r["qid"], "chunk_id": c["chunk_id"], "dense_rank": c["dense_rank"],
                                     "n_tokens_pair": c["n_tokens_pair"],
                                     "evidence_ids": [s["evidence_id"] for s, _, _ in ov]})
            for L in lens:
                if c["n_tokens_pair"] <= L:
                    continue
                b = by_len[L]
                b["truncated_candidates"] += 1
                if not ov:
                    continue
                cut, q_cut = cut_doc_pos(tok, r["query"], c["passage"], row, L)
                b["query_truncated"] += int(q_cut)
                b["gold_chunks_truncated"] += 1
                for s, o_s, o_e in ov:
                    status = "intact" if o_e <= cut else ("fully_cut" if o_s >= cut else "partially_cut")
                    if status == "partially_cut":
                        b["gold_quote_partially_cut"] += 1
                    elif status == "fully_cut":
                        b["gold_quote_fully_cut"] += 1
                    b["cases"].append({"qid": r["qid"], "chunk_id": c["chunk_id"], "dense_rank": c["dense_rank"],
                                       "n_tokens_pair": c["n_tokens_pair"], "evidence_id": s["evidence_id"],
                                       "quote_in_chunk": [o_s, o_e], "cut_at_doc_char": cut, "status": status})
    safe = [L for L in lens if by_len[L]["gold_quote_partially_cut"] + by_len[L]["gold_quote_fully_cut"] == 0]
    rep = {
        "kind": "rerank_truncation_check", "candidates_label": man["label"], "filter_mode": man["filter_mode"],
        "top_n": man["top_n"], "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tokenizer": TOKENIZER, "truncation_strategy": "longest_first (sentence-transformers CrossEncoder 기본)",
        "assumption": "bge-reranker-v2-m3 토크나이저 = bge-m3 토크나이저 — 서버에서 확인 필요",
        "gold_definition": "필수 그룹 근거(대체 근거 포함)의 quote 구간과 위치가 겹치는 후보 Chunk(doc_id·extract_hash 일치)",
        "all_pairs": {"n": len(all_n), "max": max(all_n), "p95": round(pct(all_n, 95), 1), "p50": round(pct(all_n, 50), 1)},
        "gold_pairs": {"n": len(gold_n), "max": max(gold_n) if gold_n else None,
                       "p95": round(pct(gold_n, 95), 1) if gold_n else None},
        "by_max_length": {str(L): v for L, v in by_len.items()},
        "min_safe_max_length_among_checked": safe[0] if safe else None,
        "min_max_length_no_gold_chunk_truncated": max(gold_n) if gold_n else None,
        "gold_chunks": gold_records,
    }
    write_json(out_path, rep)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("gold_chunks", "by_max_length")}, ensure_ascii=False, indent=2))
    for L, v in by_len.items():
        print(f"max_length {L}: 잘리는 후보 {v['truncated_candidates']}/{len(all_n)}, 잘리는 정답 Chunk {v['gold_chunks_truncated']}, "
              f"정답 quote 일부 잘림 {v['gold_quote_partially_cut']}, 전부 잘림 {v['gold_quote_fully_cut']}, 질문 잘림 {v['query_truncated']}")
    print(f"기록: {out_path.relative_to(ROOT)}")
    return 0


# ---------- score (서버) ----------
def make_reranker(args, man: dict):
    from .rerank import CrossEncoderReranker, rerank_settings
    cfg = rerank_settings(man["persona"], {"model": args.model, "max_length": args.max_length,
                                           "batch_size": args.batch_size, "revision": args.revision})
    return CrossEncoderReranker(cfg["model"], max_length=cfg["max_length"], batch_size=cfg["batch_size"],
                                device=args.device, revision=cfg.get("revision"), dtype=args.dtype)


def _cdir(p: str) -> Path:
    refuse_test_path(p)
    return Path(p) if Path(p).is_absolute() else ROOT / p


SCORE_KEY = ("qid", "chunk_id", "model", "revision", "max_length")


def resolve_revision(model: str, revision: str | None) -> str | None:
    """명시한 revision이 없으면 로컬 HF 캐시의 refs/main 커밋 해시(네트워크 없이). 로컬 폴더 모델이면 None."""
    if revision:
        return revision
    from .embed import hf_cache_revision
    return hf_cache_revision(model).get("main")


def scores_dir_name(model: str, revision: str | None, max_length: int) -> str:
    """data/rerank/scores/<모델 이름 끝부분>_<revision 앞 8자리>_ml<max_length>"""
    return f"{Path(model).name}_{(revision or 'norev')[:8]}_ml{max_length}"


def read_score_keys(path: Path) -> set[tuple]:
    """기존 scores.jsonl의 (qid, chunk_id, model, revision, max_length) 키 집합. 마지막 줄이 중간에 끊겼으면(강제 종료) 무시."""
    keys = set()
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                keys.add(tuple(r.get(k) for k in SCORE_KEY))
    return keys


def todo_pairs(recs: list[dict], done: set[tuple], model: str, revision: str | None, max_length: int,
               qids: list[str] | None = None, max_rank: int | None = None) -> list[tuple[dict, list[dict]]]:
    """점수를 새로 계산할 (질의, 후보 목록). 이미 같은 키가 있으면 건너뛴다. qids·max_rank로 일부만 고를 수 있다."""
    out = []
    for r in recs:
        if qids is not None and r["qid"] not in qids:
            continue
        cs = [c for c in r["candidates"] if (max_rank is None or c["dense_rank"] <= max_rank)
              and (r["qid"], c["chunk_id"], model, revision, max_length) not in done]
        if cs:
            out.append((r, cs))
    return out


def append_jsonl(path: Path, rows: list[dict]) -> None:
    """한 묶음을 이어 쓰고 바로 디스크에 반영(중간에 멈춰도 이미 쓴 점수는 남는다)."""
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _proc_stats():
    """psutil이 있으면 현재 RSS·최대 작업 집합(MB)과 누적 CPU 시간(초). 없으면 None."""
    try:
        import psutil
    except ImportError:
        return None
    p = psutil.Process()
    mi, ct = p.memory_info(), p.cpu_times()
    return {"rss_mb": mi.rss / 2**20, "peak_mb": getattr(mi, "peak_wset", mi.rss) / 2**20, "cpu_s": ct.user + ct.system}


def cmd_score(args) -> int:
    """(qid, chunk_id, model, revision, max_length) 키로 점수를 한 파일에 모은다.
    같은 키가 이미 있으면 건너뛰고(필터 없음·연도 필터 후보 파일에서 겹치는 쌍도 한 번만 계산),
    --save-every 쌍마다 이어 쓴다(중간에 멈춰도 계산한 점수가 남음). 실행마다 runs.jsonl에 기록을 한 줄 더한다."""
    cdir = _cdir(args.candidates)
    man, recs = read_candidates(cdir)
    refuse_test_path(args.out)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("경고: HF_HUB_OFFLINE=1이 아닙니다. 모델 파일이 없으면 다운로드를 시도할 수 있습니다")
    if args.threads:
        import torch
        torch.set_num_threads(args.threads)
    from .rerank import rerank_settings
    cfg = rerank_settings(man["persona"], {"model": args.model, "max_length": args.max_length,
                                           "batch_size": args.batch_size, "revision": args.revision})
    args.revision = rev = resolve_revision(cfg["model"], cfg.get("revision"))
    model, L = cfg["model"], cfg["max_length"]
    out = (ROOT / args.out) if args.out else OUT / "scores" / scores_dir_name(model, rev, L)
    out.mkdir(parents=True, exist_ok=True)
    meta_path = out / "meta.json"
    meta = {"model": model, "revision": rev, "max_length": L, "persona": man["persona"],
            "index_run_id": man["index"]["index_run_id"], "embed_input_mode": man["index"]["embed_input_mode"],
            "questions_sha256": man["questions"]["sha256"]}
    if meta_path.exists():                      # 같은 폴더에는 같은 모델·인덱스·질문의 점수만 모은다
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        idx_ok, q_ok = compatible_sets(old)
        diff = {k: (old.get(k), v) for k, v in meta.items() if old.get(k) != v
                and not (k == "index_run_id" and v in idx_ok) and not (k == "questions_sha256" and v in q_ok)}
        soft = set(diff) <= {"index_run_id", "questions_sha256"}
        if diff and soft and args.extend:
            extend_meta(meta_path, old, man)    # passage·질문 문장이 같은지 확인한 뒤에만 확장
        elif diff:
            raise SystemExit(f"오류: {out.relative_to(ROOT)}의 기존 점수와 설정이 다름 {diff}"
                             + (" (인덱스·평가셋만 다르면 --extend로 호환 확인 후 재사용)" if soft else ""))
    else:
        write_json(meta_path, meta)
    spath = out / "scores.jsonl"
    done = read_score_keys(spath)
    qids = set(args.qids) if args.qids else None
    todo = todo_pairs(recs, done, model, rev, L, qids, args.max_rank)
    n_todo = sum(len(cs) for _, cs in todo)
    print(f"기존 점수 {len(done)}쌍, 이번에 계산할 쌍 {n_todo}개 ({len(todo)}문항)", flush=True)
    rr = make_reranker(args, man)
    st0 = _proc_stats()
    t0 = time.perf_counter()
    if n_todo:
        rr.load()
    t_load = time.perf_counter() - t0
    st1 = _proc_stats()
    per_q, toks, n_written, peak = [], [], 0, (st1 or {}).get("peak_mb")
    t1 = time.perf_counter()
    for r, cs in todo:
        tq = time.perf_counter()
        for i in range(0, len(cs), args.save_every):
            part = cs[i:i + args.save_every]
            s = rr.score(r["query"], [c["passage"] for c in part])
            append_jsonl(spath, [{"qid": r["qid"], "chunk_id": c["chunk_id"], "rerank_score": x, "model": model,
                                  "revision": rev, "max_length": L, "candidates": man["label"],
                                  "dense_rank": c["dense_rank"], "n_tokens_pair": c["n_tokens_pair"]}
                                 for c, x in zip(part, s)])
            n_written += len(part)
        per_q.append({"qid": r["qid"], "n_pairs": len(cs), "seconds": round(time.perf_counter() - tq, 3)})
        toks += [c["n_tokens_pair"] for c in cs]
        st = _proc_stats()
        if st:
            peak = max(peak or 0, st["peak_mb"])
        el = time.perf_counter() - t1
        print(f"  {r['qid']}: {len(cs)}쌍 {per_q[-1]['seconds']:.1f}초 | 누적 {n_written}/{n_todo}쌍, 경과 {el / 60:.1f}분"
              f"{f', RSS {st["rss_mb"]:.0f}MB' if st else ''}", flush=True)
    t_score = time.perf_counter() - t1
    st2 = _proc_stats()
    secs = [q["seconds"] for q in per_q]
    timing = {"threads": args.threads, "model_load_seconds": round(t_load, 2) if n_todo else None,
              "score_seconds_total": round(t_score, 2), "n_queries": len(per_q), "n_pairs": n_written,
              "s_per_query_mean": round(statistics.fmean(secs), 2) if secs else None,
              "s_per_query_max": round(max(secs), 2) if secs else None,
              "ms_per_pair_mean": round(1000 * t_score / n_written, 1) if n_written else None,
              "ms_per_token_mean": round(1000 * t_score / sum(toks), 3) if toks else None,
              "tokens_pair_mean": round(statistics.fmean(toks), 1) if toks else None,
              "tokens_pair_max": max(toks) if toks else None, "per_query": per_q,
              "note": "첫 질의에 워밍업 포함. n_tokens_pair는 후보 파일 값(bge-m3 토크나이저, 잘림 전)"}
    if st0 and st2:
        import psutil
        timing["memory"] = {"rss_before_load_mb": round(st0["rss_mb"]), "rss_after_load_mb": round(st1["rss_mb"]),
                            "rss_end_mb": round(st2["rss_mb"]), "peak_working_set_mb": round(peak)}
        timing["cpu"] = {"cpu_seconds_during_scoring": round(st2["cpu_s"] - st1["cpu_s"], 1),
                         "avg_cores_busy": round((st2["cpu_s"] - st1["cpu_s"]) / t_score, 2) if t_score else None,
                         "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False)}
    run = {"kind": "rerank_scores_run", "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "candidates_dir": str(cdir.relative_to(ROOT)) if cdir.is_relative_to(ROOT) else str(cdir),
           "candidates_label": man["label"], "candidates_sha256": man["candidates_sha256"],
           "selection": {"qids": sorted(qids) if qids else None, "max_rank": args.max_rank},
           "skipped_existing": sum(len([c for c in r["candidates"] if (qids is None or r["qid"] in qids)
                                        and (args.max_rank is None or c["dense_rank"] <= args.max_rank)])
                                   for r in recs) - n_todo,
           "reranker": rr.describe(), "timing": timing, "code_version": code_version(),
           "env": {"HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE")}}
    append_jsonl(out / "runs.jsonl", [run])
    print(json.dumps({"out": str(out.relative_to(ROOT)), **{k: v for k, v in timing.items() if k != "per_query"},
                      "device": run["reranker"].get("device")}, ensure_ascii=False, indent=2))
    return 0


# ---------- time (서버) ----------
def cmd_time(args) -> int:
    from .rerank import rerank
    cdir = _cdir(args.candidates)
    man, recs = read_candidates(cdir)
    refuse_test_path(args.label)
    if max(args.top_n) > man["top_n"]:
        raise SystemExit(f"오류: --top-n은 후보 수 {man['top_n']} 이하여야 합니다")
    if args.qids:
        missing = set(args.qids) - {r["qid"] for r in recs}
        if missing:
            raise SystemExit(f"오류: 후보 파일에 없는 qid {sorted(missing)}")
        recs = [r for r in recs if r["qid"] in set(args.qids)]
    if args.max_queries:
        recs = recs[:args.max_queries]
    out = new_dir(OUT / "timing" / (args.label or man["label"]))
    if args.threads:
        import torch
        torch.set_num_threads(args.threads)
    e2e = time_embed_search(man, recs, args.warmup) if args.e2e else None   # 임베딩 모델을 먼저 쓰고 해제(동시 적재 안 함)
    rr = make_reranker(args, man)
    t0 = time.perf_counter()
    rr.load()
    t_load = time.perf_counter() - t0                       # import + 모델 로드
    sync = _cuda_sync()
    for r in recs[:args.warmup]:                            # 워밍업(측정 제외): 첫 실행의 초기화 비용 제거
        rr.score(r["query"], [c["passage"] for c in r["candidates"][:max(args.top_n)]])
    res = {}
    for n in args.top_n:
        ts = []
        for r in recs:
            cands = [{"rank": c["dense_rank"], "score": c["dense_score"], "chunk_id": c["chunk_id"], "passage": c["passage"]}
                     for c in r["candidates"]]
            sync()
            t = time.perf_counter()
            rerank(r["query"], cands, rr, n)                # 실제 재정렬(점수화 + 정렬)
            sync()
            ts.append(1000 * (time.perf_counter() - t))
        res[str(n)] = {"n_queries": len(ts), "ms_p50": round(pct(ts, 50), 1), "ms_p95": round(pct(ts, 95), 1),
                       "ms_mean": round(statistics.fmean(ts), 1), "ms_max": round(max(ts), 1),
                       "per_query_ms": {r["qid"]: round(x, 1) for r, x in zip(recs, ts)}}
        if e2e:
            tot = [e2e["per_query_ms"][r["qid"]] + x for r, x in zip(recs, ts)]
            res[str(n)]["e2e_ms_p50"] = round(pct(tot, 50), 1)
            res[str(n)]["e2e_ms_max"] = round(max(tot), 1)
        print(f"  N={n}: p50 {res[str(n)]['ms_p50']:.0f}ms, max {res[str(n)]['ms_max']:.0f}ms", flush=True)
    rep = {"kind": "rerank_timing", "label": out.name, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "candidates_dir": str(cdir.relative_to(ROOT)) if cdir.is_relative_to(ROOT) else str(cdir),
           "candidates_manifest": {k: man[k] for k in ("label", "filter_mode", "top_n", "index", "questions")},
           "reranker": rr.describe(), "model_load_seconds": round(t_load, 2), "warmup_queries": args.warmup,
           "threads": args.threads, "qids": [r["qid"] for r in recs],
           "per_query_rerank_ms_by_top_n": res, "embed_search": e2e,
           "note": ("e2e = 질의 1개씩 (질문 임베딩 + Dense 검색) 시간 + 같은 질의의 재정렬 시간(따로 측정해 더함; 두 모델을 동시에 올리지 않음). "
                    "모델 로드 시간은 제외. 질의마다 한 번의 predict 호출") if e2e else
                   "질문 임베딩·Dense 검색 시간은 미포함(evaluate 실행 기록의 timing 참고). 질의마다 한 번의 predict 호출",
           "code_version": code_version(), "env": {"HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE")}}
    write_json(out / "timing.json", rep)
    print(json.dumps({"model_load_seconds": rep["model_load_seconds"], "device": rep["reranker"].get("device"), **res},
                     ensure_ascii=False, indent=2))
    return 0


def time_embed_search(man: dict, recs: list[dict], warmup: int) -> dict:
    """질의 1개씩 질문 임베딩 + (필터 적용) Dense 검색 시간(ms). 임베딩 모델 로드 시간은 따로 기록하고, 끝나면 모델을 해제한다."""
    import gc
    from .search import Retriever
    index_dir = DATA / "index" / man["persona"] / man["index"]["index_run_id"]
    t0 = time.perf_counter()
    retr = Retriever(index_dir)
    t_load = time.perf_counter() - t0
    n = man["top_n"]
    for r in recs[:warmup]:
        retr.dense(retr.embedder.encode_queries([r["query"]]), n, [r["filter"]])
    emb, srch, same = {}, {}, True
    for r in recs:
        t = time.perf_counter()
        qv = retr.embedder.encode_queries([r["query"]])
        t2 = time.perf_counter()
        hits = retr.dense(qv, n, [r["filter"]])[0]
        t3 = time.perf_counter()
        emb[r["qid"]], srch[r["qid"]] = 1000 * (t2 - t), 1000 * (t3 - t2)
        same &= [h.row["chunk_id"] for h in hits] == [c["chunk_id"] for c in r["candidates"]]
    del retr
    gc.collect()
    tot = [emb[q] + srch[q] for q in emb]
    return {"embedder_load_seconds": round(t_load, 2), "top_n": n,
            "embed_ms_p50": round(pct(list(emb.values()), 50), 1), "embed_ms_max": round(max(emb.values()), 1),
            "search_ms_p50": round(pct(list(srch.values()), 50), 2), "search_ms_max": round(max(srch.values()), 2),
            "per_query_ms": {q: round(emb[q] + srch[q], 1) for q in emb},
            "embed_search_ms_p50": round(pct(tot, 50), 1), "embed_search_ms_max": round(max(tot), 1),
            "same_candidates_as_file": same}


def _cuda_sync():
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.synchronize
    except ImportError:
        pass
    return lambda: None


def main(argv=None) -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m retrieval.rerank_io")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates", help="Dense 후보 파일 생성(질문 임베딩만, 로컬)")
    c.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    c.add_argument("--index-run", required=True)
    c.add_argument("--questions", required=True)
    c.add_argument("--filter", choices=FILTER_MODES, default="none")
    c.add_argument("--top-n", type=int, default=50)
    c.add_argument("--label", default=None)
    t = sub.add_parser("truncation", help="(질문, passage) 토큰 수와 max_length별 잘림 점검(모델 불필요)")
    t.add_argument("--candidates", required=True)
    t.add_argument("--max-lengths", type=int, nargs="+", default=[512, 1024, 1280])
    for name, hlp in (("score", "후보 전체 점수화 → scores.jsonl (서버)"), ("time", "N별 실제 재정렬 시간 측정 (서버)")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--candidates", required=True)
        s.add_argument("--model", default=None, help="모델 이름 또는 로컬 폴더(기본: config/personas.json defaults.rerank.model)")
        s.add_argument("--revision", default=None)
        s.add_argument("--max-length", type=int, default=None)
        s.add_argument("--batch-size", type=int, default=None)
        s.add_argument("--device", default=None)
        s.add_argument("--dtype", choices=("float32", "float16", "bfloat16"), default=None)
        s.add_argument("--threads", type=int, default=None, help="torch.set_num_threads (CPU)")
        if name == "score":
            s.add_argument("--out", default=None,
                           help="점수 폴더(기본: data/rerank/scores/<모델>_<revision 8자리>_ml<max_length>)")
            s.add_argument("--qids", nargs="+", default=None, help="이 문항만 점수화")
            s.add_argument("--max-rank", type=int, default=None, help="dense_rank가 이 값 이하인 후보만")
            s.add_argument("--save-every", type=int, default=50, help="이 쌍 수마다 scores.jsonl에 이어 쓰기")
            s.add_argument("--extend", action="store_true",
                           help="기존 점수 폴더와 인덱스·평가셋만 다를 때, 기존 chunk passage·qid 질문 문장이 같음을 확인하고 이어 씀")
        else:
            s.add_argument("--label", default=None)
        if name == "time":
            s.add_argument("--top-n", type=int, nargs="+", default=[10, 20, 30, 50])
            s.add_argument("--warmup", type=int, default=3)
            s.add_argument("--max-queries", type=int, default=None)
            s.add_argument("--qids", nargs="+", default=None, help="이 문항만 측정")
            s.add_argument("--e2e", action="store_true",
                           help="질의 1개씩 질문 임베딩 + Dense 검색 시간도 측정해 재정렬 시간과 합산(임베딩 모델 먼저 사용 후 해제)")
    args = ap.parse_args(argv)
    return {"candidates": cmd_candidates, "truncation": cmd_truncation, "score": cmd_score, "time": cmd_time}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
