"""검색 평가: Hit@5, Recall@5, MRR@5, Complete@5 (docs/evaluation_design.md 5·6절 규칙).

실행
  python -m retrieval.evaluate                                   # 버핏 dev v8(기본 평가셋)
  python -m retrieval.evaluate --persona dalio --questions eval/questions_retrieval_dev_dalio_v1.jsonl \
      --baseline-run eval_runs/<이전 실행>.json                  # 다른 투자자 평가 + 기존 결과와 상위 5 비교
  (구 평가셋 v1~v6은 2026-12-04 보관소로 이동: ../persona_llm_archive/20261204/, MANIFEST.json)
출력: eval_runs/{run_id}.json (전체 기록), eval_runs/{run_id}.md (사람이 읽는 요약). 기존 결과 파일은 덮어쓰지 않음.

재정렬(선택, docs/retrieval_guide.md 15절) — 흐름은 search.py와 같다: 필터 → Dense 상위 N → 재정렬 → 상위 k
  --rerank-model M [--rerank-top-n N ...] [--rerank-max-length L]   : 모델을 직접 실행해 재정렬
  --rerank-scores scores.jsonl --rerank-top-n 10 20 30 50          : 서버에서 저장한 점수로 재정렬(모델 불필요)
  N마다 실행 기록 하나(run_id 끝에 _rr{N}). Dense 상위 N개만 다시 정렬하고 N 밖은 Dense 순서 그대로 뒤에 둔다.
  --rerank-top-n을 생략하면 config/personas.json의 rerank.top_n(현재 30, 결정 020 잠정 기본)을 쓴다.
  config의 rerank.enabled=true(현재 defaults)면 rerank 옵션이 없어도 모델을 직접 실행해 재정렬한다(CPU에서 매우 느림).
  --no-rerank : Dense만. 기존 Dense 기준선과 코드 경로·결과가 완전히 같다(실행 기록의 "rerank"는 null).

두 가지 판정 방식 (6.6절)
- legacy  : gold_evidence의 근거를 모두 필수로 보고 근거 단위로 계산 (v1 방식)
- grouped : gold.required_groups 사이는 AND, 그룹 안 alternatives 사이는 OR. 보충 근거(supplementary)는 지표 제외
            Hit = 충족한 그룹이 하나라도 있음, Recall = 충족 그룹 수 / 그룹 수,
            Complete = 모든 그룹 충족, MRR = 1 / 처음 그룹을 충족한 순위
같은 실행 안에서 같은 질문 임베딩·같은 검색 결과로 세 가지를 함께 계산해 점수 변화를 나눈다.
  A = v1 정답 + legacy  (기존 결과 재현 확인: 검색 시스템이 그대로인지)
  B = v2 정답 + legacy  (정답 근거 수정 효과 = B − A)
  C = v2 정답 + grouped (판정 방식 변경 효과 = C − B)

매칭 규칙 요약
- doc_id가 같은 Chunk만 후보 (규칙 1)
- Chunk의 extract_hash == gold의 extract_hash 이면 위치 매칭(1차), 아니면 정규화 문자열 매칭(보조) (규칙 3)
- coverage_k(g) = 상위 k개 중 같은 문서 Chunk들이 g를 덮는 구간 합집합 / |g|, θ 이상이면 찾음 (규칙 2·5)
- gold는 최대 1회만 계산, Hit·MRR 순위 = 어떤 gold든 처음 θ에 도달한 순위 (규칙 4)
- 주 지표 θ=0.5, 엄격 기준 θ=1.0 함께 보고
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import shutil
import time
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .active import resolve_index_dir
from .filters import FILTER_MODES, build_mask, infer_filters
from .personas import persona
from .rerank import add_rerank_args, load_scores, reorder, reranker_from_args
from .search import Retriever
from .sources import DATA, ROOT, read_jsonl, sha256_file, write_json

K = 5
DIAG_K = 50            # 실패 분석용: 정답 Chunk가 몇 위에 있었는지 50위까지 확인
TOPK_LIST = (5, 10, 20, 30, 50)   # Top-K별 정답 근거 확보율 (Reranker 등 재정렬의 상한 확인용)
THETAS = (0.5, 1.0)
NORMALIZATION_VERSION = "v1"


# ---------- 문자열 매칭(보조) ----------
def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "‐": "-"}))
    return re.sub(r"\s+", " ", s).strip()


def string_cover_tokens(quote: str, chunk_text: str) -> set[int]:
    """quote 토큰 중 chunk 안에 연속으로 나타나는 구간이 덮는 토큰 위치 집합 (5.4 ②)."""
    q, c = normalize(quote), normalize(chunk_text)
    toks = q.split(" ")
    if q in c:
        return set(range(len(toks)))
    covered: set[int] = set()
    i = 0
    while i < len(toks):
        best = 0
        for j in range(len(toks), i, -1):           # i에서 시작하는 가장 긴 연속 구간
            if j - i <= best:
                break
            if " ".join(toks[i:j]) in c:
                best = j - i
                break
        if best >= 3:                               # 3토큰 미만의 우연한 일치는 무시
            covered.update(range(i, i + best))
            i += best
        else:
            i += 1
    return covered


# ---------- 매칭 ----------
def union_len(iv: list[tuple[int, int]]) -> int:
    total, cur_s, cur_e = 0, None, None
    for s, e in sorted(iv):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


def gold_rank(g: dict, retrieved: list[dict], theta: float) -> tuple[int | None, float, str]:
    """g의 순위(누적 coverage가 처음 θ 이상이 되는 순위), 최종 coverage, 사용한 방법."""
    gs, ge = g["char_start"], g["char_start"] + len(g["quote"])
    n_tok = len(normalize(g["quote"]).split(" "))
    iv: list[tuple[int, int]] = []
    tok_cov: set[int] = set()
    method = None
    cov = 0.0
    for r in retrieved:
        if r["doc_id"] != g["doc_id"]:
            continue
        if r["extract_hash"] == g["extract_hash"] and g.get("char_start") is not None:
            method = method or "position"
            o_s, o_e = max(gs, r["char_start"]), min(ge, r["char_end"])
            if o_e > o_s:
                iv.append((o_s, o_e))
            cov = union_len(iv) / (ge - gs)
        else:
            method = method or "string"
            tok_cov |= string_cover_tokens(g["quote"], r["text"])
            cov = len(tok_cov) / n_tok
        if cov >= theta - 1e-9:
            return r["rank"], cov, method
    return None, cov, method or "none"


def score_question(q: dict, retrieved: list[dict], theta: float, k: int = K) -> dict:
    top = [r for r in retrieved if r["rank"] <= k]
    matches = []
    for i, g in enumerate(q["gold_evidence"]):
        rank, cov, method = gold_rank(g, top, theta)
        matches.append({"gold_index": i, "doc_id": g["doc_id"], "matched": rank is not None, "rank": rank,
                        "coverage": round(cov, 3), "method": method})
    ranks = [m["rank"] for m in matches if m["matched"]]
    n_gold = len(matches)
    return {"gold_matches": matches, "hit@5": int(bool(ranks)),
            "recall@5": (len(ranks) / n_gold) if n_gold else None,
            "mrr@5": (1.0 / min(ranks)) if ranks else 0.0}


def score_grouped(q: dict, retrieved: list[dict], theta: float, k: int = K) -> dict:
    """필수 그룹 AND / 그룹 안 OR. 그룹의 순위 = 그룹 안 근거들 중 가장 먼저 θ에 도달한 순위.
    대체 근거끼리 coverage를 합치지 않는다(각각 하나의 완결된 근거이므로)."""
    top = [r for r in retrieved if r["rank"] <= k]
    groups = []
    for g in q["gold"]["required_groups"]:
        alts = []
        for a in g["alternatives"]:
            rank, cov, method = gold_rank(a, top, theta)
            alts.append({"evidence_id": a["evidence_id"], "matched": rank is not None, "rank": rank,
                         "coverage": round(cov, 3), "method": method})
        ranks = [x["rank"] for x in alts if x["matched"]]
        groups.append({"group_id": g["group_id"], "satisfied": bool(ranks), "rank": min(ranks) if ranks else None,
                       "alternatives": alts})
    supp = []
    for sp in q["gold"].get("supplementary", []):
        rank, cov, method = gold_rank(sp, top, theta)
        supp.append({"evidence_id": sp["evidence_id"], "matched": rank is not None, "rank": rank, "coverage": round(cov, 3)})
    g_ranks = [g["rank"] for g in groups if g["satisfied"]]
    n = len(groups)
    return {"groups": groups, "supplementary": supp,
            "hit@5": int(bool(g_ranks)), "recall@5": len(g_ranks) / n if n else None,
            "complete@5": int(len(g_ranks) == n and n > 0),
            "mrr@5": (1.0 / min(g_ranks)) if g_ranks else 0.0,
            "supplementary_found": (sum(x["matched"] for x in supp) / len(supp)) if supp else None}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def aggregate(per_q: list[dict], key: str) -> dict:
    out = {"n": len(per_q), "hit@5": mean([p[key]["hit@5"] for p in per_q]),
           "recall@5": mean([p[key]["recall@5"] for p in per_q]), "mrr@5": mean([p[key]["mrr@5"] for p in per_q]),
           # legacy에는 Complete가 없으므로 '모든 근거를 찾음(recall=1)'으로 같은 개념을 계산해 비교에 쓴다
           "complete@5": mean([p[key].get("complete@5", int(p[key]["recall@5"] == 1)) for p in per_q])}
    sf = [p[key].get("supplementary_found") for p in per_q]
    if any(x is not None for x in sf):
        out["supplementary_found"] = mean(sf)
    return out


def diagnose(q: dict, diag: list[dict]) -> list[dict]:
    """정답 근거를 (θ=0.5로) 덮는 Chunk가 50위 안에서 처음 나타나는 순위와 점수."""
    out = []
    for i, g in enumerate(q["gold_evidence"]):
        gs, ge = g["char_start"], g["char_start"] + len(g["quote"])
        first = None
        for r in diag:
            if r["doc_id"] == g["doc_id"] and r["extract_hash"] == g["extract_hash"]:
                ov = max(0, min(ge, r["char_end"]) - max(gs, r["char_start"]))
                if ov / (ge - gs) >= 0.5:
                    first = {"rank": r["rank"], "score": r["score"], "chunk_id": r["chunk_id"]}
                    break
        out.append({"gold_index": i, "first_covering_chunk_in_top50": first})
    return out


SCHEMES = ("legacy", "grouped")


def evaluate_set(questions: list[dict], hits_by_q: dict[str, list[dict]]) -> list[dict]:
    """질문별로 legacy(θ 0.5·1.0)와, v2 정답이면 grouped(θ 0.5·1.0)까지 계산."""
    per_q = []
    for q in questions:
        retrieved = hits_by_q[q["question"]]
        rec = {"qid": q["qid"], "lang": q["lang"], "type": q["type"], "parallel_qid": q.get("parallel_qid"),
               "question": q["question"], "n_gold": len(q["gold_evidence"]),
               "gold_docs": sorted({g["doc_id"] for g in q["gold_evidence"]})}
        for th in THETAS:
            rec[f"legacy_theta_{th}"] = score_question(q, retrieved, th)
            rec[f"theta_{th}"] = rec[f"legacy_theta_{th}"]          # v1 결과 파일과 같은 키 (하위 호환)
            if q.get("gold"):
                rec[f"grouped_theta_{th}"] = score_grouped(q, retrieved, th)
        if q.get("gold"):
            # Top-K별 확보율: 상위 k개 안에 필수 그룹을 몇 개 확보했는가 (θ=0.5, 그룹 방식)
            rec["topk_grouped_theta_0.5"] = {}
            for kk in TOPK_LIST:
                s = score_grouped(q, retrieved, 0.5, kk)
                rec["topk_grouped_theta_0.5"][str(kk)] = {m: s[m] for m in ("hit@5", "recall@5", "complete@5")}
            rec["n_groups"] = len(q["gold"]["required_groups"])
            rec["n_supplementary"] = len(q["gold"].get("supplementary", []))
        rec["retrieved"] = [{k: v for k, v in r.items() if k not in ("text", "extract_hash")} for r in retrieved[:K]]
        rec["top5_docs_match_gold_doc"] = [r["doc_id"] in rec["gold_docs"] for r in retrieved[:K]]
        rec["diagnosis"] = diagnose(q, retrieved)
        per_q.append(rec)
    return per_q


def metric_block(per_q: list[dict], key: str) -> dict:
    ko = [p for p in per_q if p["lang"] == "ko"]
    en = [p for p in per_q if p["lang"] == "en"]
    by_type = defaultdict(list)
    for p in ko:
        by_type[p["type"]].append(p)
    pairs = [(p, next(x for x in en if x["qid"] == p["parallel_qid"])) for p in ko
             if p.get("parallel_qid") and any(x["qid"] == p["parallel_qid"] for x in en)]
    kp, ep = aggregate([a for a, _ in pairs], key), aggregate([b for _, b in pairs], key)
    return {
        "ko": aggregate(ko, key), "en": aggregate(en, key),
        "ko_by_type": {t: aggregate(v, key) for t, v in sorted(by_type.items())},
        "cross_lingual": {"n_pairs": len(pairs), "ko": kp, "en": ep,
                          **{f"gap_{m}": round(kp[m] - ep[m], 4) for m in ("hit@5", "recall@5", "mrr@5", "complete@5")}},
    }


def topk_block(per_q: list[dict]) -> dict:
    """언어별 Top-K 확보율 평균 (키 이름의 @5는 계산 함수의 이름일 뿐, 값은 각 k 기준)."""
    out = {}
    for lang in ("ko", "en"):
        ps = [p for p in per_q if p["lang"] == lang and "topk_grouped_theta_0.5" in p]
        if not ps:
            continue
        out[lang] = {str(kk): {m.split("@")[0]: round(sum(p["topk_grouped_theta_0.5"][str(kk)][m] for p in ps) / len(ps), 4)
                               for m in ("hit@5", "recall@5", "complete@5")} for kk in TOPK_LIST}
        out[lang]["n"] = len(ps)
    return out


def ranking_check(per_q: list[dict], baseline: dict) -> dict:
    """같은 질문 문장에 대해 상위 5개 Chunk·점수가 기존 실행과 같은지 (검색 시스템이 바뀌지 않았는지)."""
    base = {p["question"]: p for p in baseline["per_question"]}
    same, diff, skipped = [], [], []
    for p in per_q:
        b = base.get(p["question"])
        if b is None:
            skipped.append(p["qid"])
            continue
        a_ids = [(r["chunk_id"], round(r["score"], 4)) for r in p["retrieved"]]
        b_ids = [(r["chunk_id"], round(r["score"], 4)) for r in b["retrieved"]]
        (same if a_ids == b_ids else diff).append(p["qid"])
    return {"baseline_run_id": baseline["run_id"], "same_top5": len(same), "different_top5": diff,
            "not_in_baseline(question_changed)": skipped,
            "baseline_index_run_id": baseline.get("index_run_id")}


def check_test_guard(questions_path: str, final_test: bool) -> None:
    """봉인된 test 세트(eval/test/)는 --final-test 없이 평가하지 않는다 (결정 018: 튜닝·기술 선정에 사용 금지)."""
    norm = str(questions_path).replace("\\", "/")
    if "eval/test/" in norm and not final_test:
        raise SystemExit("오류: eval/test/의 봉인된 test 세트는 --final-test 플래그 없이 평가할 수 없습니다. "
                         "test 세트는 최종 확인에만 1회 사용합니다(docs/decisions/018-test-set-seal.md).")


def main(argv=None) -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--questions", default="eval/questions_retrieval_dev_v8.jsonl")
    ap.add_argument("--compare-questions", default=None, help="비교용 이전 평가셋(v1). 같은 검색 결과로 legacy 방식 계산")
    ap.add_argument("--baseline-run", default=None, help="기존 평가 결과 JSON. 검색 결과(상위 5개)가 같은지 확인")
    ap.add_argument("--index-run", default=None, help="생략하면 config/active_versions.json의 활성 인덱스(결정 024)")
    ap.add_argument("--filter", default="none", choices=FILTER_MODES,
                    help="메타데이터 필터. 조건은 질문 문장·투자자 설정에서만 만든다(정답 정보 사용 안 함)")
    ap.add_argument("--label", default=None, help="실험 이름 (결과 파일에 기록)")
    ap.add_argument("--final-test", action="store_true",
                    help="봉인된 test 세트(eval/test/) 평가 허용. 최종 확인에만 1회 사용 (결정 018)")
    add_rerank_args(ap, multi_top_n=True)
    ap.add_argument("--rerank-scores", default=None,
                    help="rerank_io score로 저장한 scores.jsonl. 이 점수로 Dense 상위 N개만 재정렬(모델 불필요)")
    args = ap.parse_args(argv)
    check_test_guard(args.questions, args.final_test)
    if args.rerank_scores:
        check_test_guard(args.rerank_scores, args.final_test)
    reranker, rcfg = reranker_from_args(ap, args, scores_given=bool(args.rerank_scores))
    rerank_on = reranker is not None or bool(args.rerank_scores)
    if reranker is not None and args.rerank_model is None:
        print(f"알림: config rerank.enabled=true라 모델을 직접 실행해 재정렬합니다(Dense 상위 {args.rerank_top_n or rcfg['top_n']}). "
              "CPU에서는 질의당 수십 초입니다. 저장 점수는 --rerank-scores, Dense만은 --no-rerank")
    top_ns = (args.rerank_top_n or [rcfg["top_n"]]) if rerank_on else []
    if any(n < 1 or n > DIAG_K for n in top_ns):
        ap.error(f"--rerank-top-n은 1~{DIAG_K} 사이여야 합니다")

    qpath = ROOT / args.questions
    questions = [q for q in read_jsonl(qpath) if q.get("gold_evidence")]
    cpath = ROOT / args.compare_questions if args.compare_questions else None
    cmp_questions = [q for q in read_jsonl(cpath) if q.get("gold_evidence")] if cpath else []
    index_dir = resolve_index_dir(args.persona, args.index_run)   # 생략하면 활성 버전(결정 024)
    retr = Retriever(index_dir)

    if rerank_on and cmp_questions:
        ap.error("--compare-questions와 rerank 옵션은 함께 쓸 수 없습니다")
    texts = list(dict.fromkeys([q["question"] for q in questions] + [q["question"] for q in cmp_questions]))
    t0 = time.perf_counter()
    pcfg = persona(args.persona)
    filters_by_text = {t: infer_filters(t, args.filter, pcfg) for t in texts}
    # C1: search.Retriever.candidates(질문 임베딩 → 필터 → Dense 상위 DIAG_K)와 같은 구현
    cands = retr.candidates(texts, [filters_by_text[t] for t in texts], DIAG_K)
    t_embed, t_search = retr.last_timing["embed_seconds"], retr.last_timing["search_seconds"]
    hits_by_q = {}
    for text, cs in zip(texts, cands):
        hits_by_q[text] = [{"rank": c["rank"], "score": round(c["score"], 4), **{k: c["row"][k] for k in
                            ("chunk_id", "doc_id", "speaker", "section", "char_start", "char_end", "extract_hash", "text")}}
                           for c in cs]

    if not rerank_on:
        return _finish_run(args, questions, cmp_questions, qpath, cpath, retr, hits_by_q, filters_by_text,
                           texts, t_embed, t_search, rerank_rec=None, run_suffix="")
    # ---- 재정렬: 질문마다 Dense 상위 max(N)개의 점수를 구한 뒤(모델 또는 저장된 점수), N마다 상위 N개만 재정렬 ----
    nmax = max(top_ns)
    t2 = time.perf_counter()
    if args.rerank_scores:
        spath = ROOT / args.rerank_scores
        by_qid = load_scores(spath)
        srun = _scores_run_info(spath)
        _check_scores_match(srun, retr, args, qpath)
        scores_by_text = {}
        for q in questions:
            if q["qid"] not in by_qid:
                raise SystemExit(f"오류: 점수 파일에 {q['qid']}가 없습니다")
            scores_by_text[q["question"]] = by_qid[q["qid"]]
        rk = srun.get("reranker") or {}
        source = {"source": "scores_file", "scores_file": args.rerank_scores,
                  "scores_sha256": sha256_file(spath),
                  **{k: rk.get(k) for k in ("model", "requested_revision", "hf_cache_refs", "max_length",
                                            "batch_size", "device", "dtype")}}
    else:
        rows = {r["chunk_id"]: r for r in retr.store.rows}
        scores_by_text = {}
        for t in texts:
            head = hits_by_q[t][:nmax]
            sc = reranker.score(t, [retr.passage(rows[c["chunk_id"]]) for c in head])
            scores_by_text[t] = {c["chunk_id"]: x for c, x in zip(head, sc)}
        source = {"source": "live", **reranker.describe()}
    t_rerank = time.perf_counter() - t2
    for n in top_ns:
        hq = {t: reorder(hits_by_q[t], scores_by_text[t], n) for t in texts}
        rec = {**source, "top_n": n, "top_n_list": top_ns, "embed_input_mode": retr.embed_input_mode,
               "passage_input": "chunk.embed_input(row, embed_input_mode)",
               "timing": {"rerank_seconds_total": round(t_rerank, 2),
                          "rerank_ms_per_query": round(1000 * t_rerank / len(texts), 1),
                          "scored_top_n": nmax,
                          "rerank_timing_note": ("저장된 점수 사용: 모델 실행 시간이 아님(실행 시간은 rerank_io time)"
                                                 if args.rerank_scores else "Dense 상위 max(N)개를 한 번 점수화한 시간(모델 로드 포함)")}}
        _finish_run(args, questions, cmp_questions, qpath, cpath, retr, hq, filters_by_text,
                    texts, t_embed, t_search, rerank_rec=rec, run_suffix=f"_rr{n}")
    return 0


def _scores_run_info(spath: Path) -> dict:
    """scores.jsonl 옆의 run.json(rerank_io score가 남긴 실행 정보). 없으면 빈 dict."""
    p = spath.parent / "run.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    m = spath.parent / "meta.json"          # 공유 점수 폴더(rerank_io score, 키별 재사용): 필터와 무관
    if m.exists():
        meta = json.loads(m.read_text(encoding="utf-8"))
        return {"shared_meta": meta, "reranker": {"model": meta["model"], "requested_revision": meta["revision"],
                                                  "max_length": meta["max_length"]}}
    return {}


def _check_scores_match(srun: dict, retr: Retriever, args, qpath: Path) -> None:
    """점수 파일이 같은 인덱스·필터·평가셋으로 만든 후보에서 나왔는지 확인(다르면 중단)."""
    meta = srun.get("shared_meta")
    if meta:                                 # 점수는 (qid, chunk_id)별이라 필터와 무관 — 인덱스·평가셋만 확인
        probs = []
        from .rerank_io import compatible_sets      # meta.json extensions: 호환 확인된 인덱스·평가셋 (rerank_io score --extend)
        idx_ok, q_ok = compatible_sets(meta)
        if retr.index_run["index_run_id"] not in idx_ok:
            probs.append(f"index_run {sorted(idx_ok)} ≠ {retr.index_run['index_run_id']}")
        if sha256_file(qpath) not in q_ok:
            probs.append("평가셋 sha256 다름")
        if probs:
            raise SystemExit("오류: 점수 파일이 이 평가 조건과 맞지 않습니다: " + "; ".join(probs))
        return
    man = srun.get("candidates_manifest")
    if not man:
        print("경고: 점수 파일 옆에 run.json(후보 manifest)이 없어 인덱스·필터·평가셋 일치를 확인하지 못했습니다")
        return
    probs = []
    if man["index"]["index_run_id"] != retr.index_run["index_run_id"]:
        probs.append(f"index_run {man['index']['index_run_id']} ≠ {retr.index_run['index_run_id']}")
    if man["filter_mode"] != args.filter:
        probs.append(f"filter {man['filter_mode']} ≠ {args.filter}")
    if man["questions"]["sha256"] != sha256_file(qpath):
        probs.append("평가셋 sha256 다름")
    if probs:
        raise SystemExit("오류: 점수 파일이 이 평가 조건과 맞지 않습니다: " + "; ".join(probs))


def _finish_run(args, questions, cmp_questions, qpath, cpath, retr, hits_by_q, filters_by_text,
                texts, t_embed, t_search, rerank_rec, run_suffix) -> int:
    """검색 결과(hits_by_q) → 지표·비교·실행 기록 저장. 재정렬 여부와 무관하게 같은 계산."""
    per_q = evaluate_set(questions, hits_by_q)
    for p in per_q:
        p["applied_filter"] = filters_by_text[p["question"]]
    grouped = any(q.get("gold") for q in questions)
    metrics = {"legacy_theta_0.5": metric_block(per_q, "legacy_theta_0.5"),
               "legacy_theta_1.0": metric_block(per_q, "legacy_theta_1.0")}
    if grouped:
        metrics["grouped_theta_0.5"] = metric_block(per_q, "grouped_theta_0.5")
        metrics["grouped_theta_1.0"] = metric_block(per_q, "grouped_theta_1.0")
    main_key = "grouped_theta_0.5" if grouped else "legacy_theta_0.5"
    # v1 결과 파일과 같은 이름의 요약 (하위 호환)
    mm = metrics[main_key]
    metrics["retrieval_main"] = {"coverage_threshold": 0.5, "scheme": main_key.split("_")[0], "questions": "한국어 A 유형", **mm["ko"]}
    metrics["retrieval_by_type"] = mm["ko_by_type"]
    if grouped:
        metrics["topk_grouped_theta_0.5"] = topk_block(per_q)
    metrics["retrieval_en"] = {"coverage_threshold": 0.5, **mm["en"]}
    metrics["cross_lingual"] = mm["cross_lingual"]
    skey = main_key
    metrics["failures_hit@5_theta_0.5"] = [p["qid"] for p in per_q if not p[skey]["hit@5"]]
    metrics["incomplete_theta_0.5"] = [p["qid"] for p in per_q if p[skey]["hit@5"] and
                                       not p[skey].get("complete@5", int(p[skey]["recall@5"] == 1))]

    comparison = None
    if cmp_questions:
        cmp_per_q = evaluate_set(cmp_questions, hits_by_q)
        A = metric_block(cmp_per_q, "legacy_theta_0.5")
        B = metrics["legacy_theta_0.5"]
        C = metrics.get("grouped_theta_0.5", B)
        def d(x, y):
            return {m: (round(y[m] - x[m], 4) if x.get(m) is not None and y.get(m) is not None else None)
                    for m in ("hit@5", "recall@5", "mrr@5", "complete@5")}
        comparison = {
            "compare_questions": {"path": args.compare_questions, "sha256": sha256_file(cpath)},
            "A_v1_gold_legacy": {"ko": A["ko"], "en": A["en"]},
            "B_v2_gold_legacy": {"ko": B["ko"], "en": B["en"]},
            "C_v2_gold_grouped": {"ko": C["ko"], "en": C["en"]},
            "effect_gold_revision(B-A)": {"ko": d(A["ko"], B["ko"]), "en": d(A["en"], B["en"])},
            "effect_scheme_change(C-B)": {"ko": d(B["ko"], C["ko"]), "en": d(B["en"], C["en"])},
            "total(C-A)": {"ko": d(A["ko"], C["ko"]), "en": d(A["en"], C["en"])},
            "retrieval_system_change": "없음 — 같은 index_run, 같은 질문 임베딩·검색 결과로 A·B·C를 계산",
            "per_question_A": {p["qid"]: {k: p["legacy_theta_0.5"][k] for k in ("hit@5", "recall@5", "mrr@5")} for p in cmp_per_q},
        }
    rcheck = None
    if args.baseline_run:
        baseline = json.loads((ROOT / args.baseline_run).read_text(encoding="utf-8"))
        rcheck = ranking_check(per_q, baseline)
        if comparison:
            bm = baseline["metrics"]["retrieval_main"]
            a = comparison["A_v1_gold_legacy"]["ko"]
            rcheck["A_reproduces_baseline_metrics"] = all(abs(a[m] - bm[m]) < 1e-9 for m in ("hit@5", "recall@5", "mrr@5"))
            rcheck["ranking_check_v1_questions"] = ranking_check(cmp_per_q, baseline)

    run_id = "retrieval_" + datetime.now().strftime("%Y%m%dT%H%M%S") + run_suffix
    statuses = sorted({q.get("review_status", "draft") for q in questions})
    review_status = statuses[0] if len(statuses) == 1 else "mixed:" + ",".join(statuses)
    changed = [q["qid"] for q in questions if q.get("question_v1")]
    if comparison:
        comparison["question_changed_qids"] = changed
        comparison["note_B-A"] = ("B−A에는 정답 근거 수정과 함께, 질문 문장을 고친 문항의 검색어 변화가 포함됨"
                                  if changed else "질문 문장 변경 없음")
    run = {
        "run_id": run_id, "status": RUN_STATUS.get(review_status, f"review_status={review_status}"),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "question_set": {"path": args.questions, "sha256": sha256_file(qpath),
                         "split": "dev", "review_status": review_status, "n": len(questions),
                         "snapshot": f"eval_runs/{run_id}.questions.jsonl",
                         "gold_version": 2 if grouped else 1},
        "chunk_run_id": retr.index_run["chunk_run_id"], "index_run_id": retr.index_run["index_run_id"],
        "embedder": {k: retr.index_run["embedder"][k] for k in ("model", "hf_cache_refs", "embedding_type", "dim",
                                                                "max_seq_length", "query_instruction")},
        "generation_config": None, "label": args.label,
        "retrieval_config": {"k": K, "diag_k": DIAG_K, "filter_mode": args.filter,
                             "embed_input_mode": retr.index_run.get("embed_input_mode", "title_section"),
                             "chunk_run_id": retr.index_run["chunk_run_id"]},
        "matching_config": {"coverage_thresholds": list(THETAS), "main_threshold": 0.5, "k": K,
                            "normalization_version": NORMALIZATION_VERSION, "doc_id_must_match": True,
                            "main_scheme": main_key.split("_")[0],
                            "gold_group_semantics": ("required_groups AND, alternatives OR, supplementary 제외 (6.6)"
                                                     if grouped else "all_required")},
        "timing": {"query_embed_seconds_total": round(t_embed, 2), "query_embed_ms_per_query": round(1000 * t_embed / len(texts), 1),
                   "search_ms_per_query": round(1000 * t_search / len(texts), 3), "n_indexed": len(retr.store.rows),
                   **({"dense_search_seconds_total": round(t_search, 4), **rerank_rec["timing"]} if rerank_rec else {})},
        "rerank": ({k: v for k, v in rerank_rec.items() if k != "timing"} if rerank_rec else None),
        "metrics": metrics, "comparison": comparison, "ranking_check": rcheck, "per_question": per_q,
    }
    out_dir = ROOT / "eval_runs"
    out_json = out_dir / f"{run_id}.json"
    if out_json.exists():
        raise RuntimeError(f"{out_json} 이미 있음 — 덮어쓰지 않습니다")
    # 평가셋 파일은 이후 수정될 수 있으므로, 이 실행에 쓴 질문·정답 근거를 그대로 복사해 둔다(결과 재현용)
    shutil.copyfile(qpath, out_dir / f"{run_id}.questions.jsonl")
    write_json(out_json, run)
    write_report(out_dir / f"{run_id}.md", run, retr)
    print(json.dumps({"run_id": run_id, "main": metrics["retrieval_main"], "comparison": {k: v for k, v in (comparison or {}).items()
                      if k.startswith(("A_", "B_", "C_", "effect", "total"))}, "ranking_check": rcheck},
                     ensure_ascii=False, indent=2))
    print(f"기록: eval_runs/{run_id}.json, eval_runs/{run_id}.md")
    return 0


RUN_STATUS = {
    "draft": "provisional_baseline (검수자 검토 전 잠정 기준선)",
    "reviewed": "baseline_candidate (검수자 문항별 검토 반영, 최종 확인 후 Baseline 확정)",
    "final": "baseline (확정)",
}
REPORT_BANNER = {
    "draft": "> **잠정 Baseline**: 평가 질문·정답 근거가 검수자 검토 전(draft)이므로, 검토 후 다시 계산합니다. dev 세트 결과입니다.",
    "reviewed": "> dev 세트 결과입니다. 비교 기준(Baseline)은 `retrieval_20261201T190702`(결정 017)입니다.",
    "final": "> **Baseline (확정)**: dev 세트 결과입니다.",
}


def _f(x):
    return "–" if x is None else f"{x:.3f}"


def write_report(path: Path, run: dict, retr: Retriever) -> None:
    m = run["metrics"]
    grouped = run["question_set"]["gold_version"] == 2
    rows = {r["chunk_id"]: r for r in retr.store.rows}
    L = [f"# 검색 평가 — {run['run_id']}", "",
         REPORT_BANNER.get(run["question_set"]["review_status"], f"> 평가셋 상태: {run['question_set']['review_status']}"), "",
         f"- 질문: `{run['question_set']['path']}` ({run['question_set']['n']}문항, 정답 v{run['question_set']['gold_version']}, sha256 {run['question_set']['sha256'][:12]}…)"
         + (f" · 사본 `{run['question_set']['snapshot']}`" if run["question_set"].get("snapshot") else ""),
         f"- chunk_run: `{run['chunk_run_id']}` · index_run: `{run['index_run_id']}` · 모델: {run['embedder']['model']} (dense, {run['embedder']['dim']}차원)",
         f"- 판정: {run['matching_config']['gold_group_semantics']}, doc_id 일치 전제, 위치 매칭, θ=0.5(주)·1.0(엄격), k=5"]
    rc_ = run.get("retrieval_config") or {}
    if rc_:
        L.append(f"- 검색 설정: 실험 `{run.get('label') or '-'}` · 임베딩 머리말 `{rc_.get('embed_input_mode')}` · 메타데이터 필터 `{rc_.get('filter_mode')}`")
    rr = run.get("rerank")
    if rr:
        L.append(f"- 재정렬: `{rr.get('model')}` · Dense 상위 {rr['top_n']}개 재정렬 · max_length {rr.get('max_length')} · "
                 f"점수 출처 {rr['source']}" + (f" (`{rr['scores_file']}`)" if rr.get("scores_file") else ""))
    L.append("")
    L += ["## 지표", "", "| 방식 | θ | 언어 | n | Hit@5 | Recall@5 | MRR@5 | Complete@5 | 보충 근거 발견 |", "|---|---|---|---|---|---|---|---|---|"]
    for key in [k for k in ("grouped_theta_0.5", "grouped_theta_1.0", "legacy_theta_0.5", "legacy_theta_1.0") if k in m]:
        sch, th = key.split("_theta_")
        for lang in ("ko", "en"):
            a = m[key][lang]
            L.append(f"| {'그룹(v2)' if sch == 'grouped' else '기존(모두 필수)'} | {th} | {'한국어' if lang == 'ko' else '영어'} | {a['n']} | "
                     f"{_f(a['hit@5'])} | {_f(a['recall@5'])} | {_f(a['mrr@5'])} | {_f(a['complete@5'])} | {_f(a.get('supplementary_found'))} |")
    mk = "grouped_theta_0.5" if grouped else "legacy_theta_0.5"
    L += ["", f"### 유형별 (한국어, {mk})", "", "| 유형 | n | Hit@5 | Recall@5 | MRR@5 | Complete@5 |", "|---|---|---|---|---|---|"]
    for t, a in m[mk]["ko_by_type"].items():
        L.append(f"| {t} | {a['n']} | {_f(a['hit@5'])} | {_f(a['recall@5'])} | {_f(a['mrr@5'])} | {_f(a['complete@5'])} |")
    tk = m.get("topk_grouped_theta_0.5")
    if tk:
        L += ["", "### Top-K별 정답 근거 확보율 (그룹 방식, θ=0.5)", "",
              "상위 k개 안에 필수 그룹이 확보된 비율입니다. 재정렬(Reranker 등)로 상위 5개까지 끌어올릴 수 있는 상한을 봅니다.", "",
              "| 언어 | 지표 | " + " | ".join(f"@{kk}" for kk in TOPK_LIST) + " |", "|---|---|" + "---|" * len(TOPK_LIST)]
        for lang, a in tk.items():
            for met in ("hit", "recall", "complete"):
                L.append(f"| {'한국어' if lang == 'ko' else '영어'} | {met.capitalize()} | " +
                         " | ".join(_f(a[str(kk)][met]) for kk in TOPK_LIST) + " |")
    c = m[mk]["cross_lingual"]
    L += ["", f"교차 언어 격차 (병렬 {c['n_pairs']}쌍, 한국어 − 영어, {mk}): Hit@5 {c['gap_hit@5']:+.2f}, Recall@5 {c['gap_recall@5']:+.2f}, "
          f"MRR@5 {c['gap_mrr@5']:+.2f}, Complete@5 {c['gap_complete@5']:+.2f}", ""]
    cmp = run.get("comparison")
    if cmp:
        L += ["## 점수 변화 분해 (θ=0.5)", "",
              "같은 검색 결과(같은 index_run·질문 임베딩)로 세 가지를 계산했습니다. 검색 시스템 자체의 성능 변화는 없습니다.", "",
              "| 구분 | 언어 | Hit@5 | Recall@5 | MRR@5 | Complete@5 |", "|---|---|---|---|---|---|"]
        for name, k in (("A. v1 정답 + 기존 방식", "A_v1_gold_legacy"), ("B. v2 정답 + 기존 방식", "B_v2_gold_legacy"),
                        ("C. v2 정답 + 그룹 방식", "C_v2_gold_grouped")):
            for lang in ("ko", "en"):
                a = cmp[k][lang]
                L.append(f"| {name} | {lang} | {_f(a['hit@5'])} | {_f(a['recall@5'])} | {_f(a['mrr@5'])} | {_f(a['complete@5'])} |")
        for name, k in (("정답 근거 수정 효과 (B − A)", "effect_gold_revision(B-A)"), ("판정 방식 변경 효과 (C − B)", "effect_scheme_change(C-B)"),
                        ("합계 (C − A)", "total(C-A)")):
            for lang in ("ko", "en"):
                a = cmp[k][lang]
                L.append(f"| {name} | {lang} | {a['hit@5']:+.3f} | {a['recall@5']:+.3f} | {a['mrr@5']:+.3f} | {a['complete@5']:+.3f} |")
        if cmp.get("question_changed_qids"):
            L += ["", f"주의: 질문 문장을 고친 문항({', '.join(cmp['question_changed_qids'])})은 A와 B·C의 검색어가 다릅니다. "
                      "그래서 B − A에는 정답 근거 수정과 함께 이 문항들의 검색어 변화가 들어 있습니다(검색 시스템 변화는 아님)."]
        L.append("")
    rc = run.get("ranking_check")
    if rc:
        L += ["## 검색 결과 동일성 확인", "",
              f"- 기존 실행 `{rc['baseline_run_id']}`와 비교: 같은 질문 문장 {rc['same_top5']}개의 상위 5개 Chunk·점수가 동일, 다른 문항 {rc['different_top5'] or '없음'}",
              f"- 질문 문장이 바뀌어 비교하지 않은 문항: {rc['not_in_baseline(question_changed)'] or '없음'}"]
        if "A_reproduces_baseline_metrics" in rc:
            L.append(f"- v1 정답 + 기존 방식(A)이 기존 지표를 그대로 재현: {'예' if rc['A_reproduces_baseline_metrics'] else '아니오'}")
        L.append("")
    L += ["## 문항별 결과 (θ=0.5)", ""]
    if grouped:
        L += ["| qid | 그룹 수 | 충족 그룹(순위) | Hit | Recall | MRR | Complete | 보충 | 기존 방식 Recall |", "|---|---|---|---|---|---|---|---|---|"]
        for p in run["per_question"]:
            s = p["grouped_theta_0.5"]
            gs = ", ".join(f"{g['group_id']}:{g['rank'] or '–'}" for g in s["groups"])
            sup = f"{sum(x['matched'] for x in s['supplementary'])}/{len(s['supplementary'])}" if s["supplementary"] else "–"
            L.append(f"| {p['qid']} | {p['n_groups']} | {gs} | {s['hit@5']} | {s['recall@5']:.2f} | {s['mrr@5']:.2f} | {s['complete@5']} | {sup} | "
                     f"{p['legacy_theta_0.5']['recall@5']:.2f} |")
    else:
        L += ["| qid | Hit | Recall | MRR | 근거별 순위 |", "|---|---|---|---|---|"]
        for p in run["per_question"]:
            s = p["legacy_theta_0.5"]
            ranks = ", ".join(str(g["rank"]) if g["matched"] else "–" for g in s["gold_matches"])
            L.append(f"| {p['qid']} | {s['hit@5']} | {s['recall@5']:.2f} | {s['mrr@5']:.2f} | {ranks} |")
    L += ["", "## 실패·불완전 문항의 상위 5개", ""]
    for p in run["per_question"]:
        s = p[mk]
        if s["hit@5"] and s.get("complete@5", int(s["recall@5"] == 1)):
            continue
        L += [f"### {p['qid']} — Hit {s['hit@5']}, Recall {s['recall@5']:.2f}", "", f"질문: {p['question']}", "",
              f"정답 문서: {', '.join(p['gold_docs'])}", ""]
        for r in p["retrieved"]:
            txt = rows[r["chunk_id"]]["text"][:160].replace("\n", " ")
            L.append(f"{r['rank']}. `{r['chunk_id']}` {r['score']:.3f} · {r['section']} — {txt}…")
        L.append("")
    path.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
