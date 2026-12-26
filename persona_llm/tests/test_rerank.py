"""Reranker 연동의 모델 없는 단위 테스트 (가짜 Reranker 사용, 다운로드·모델 로드 없음).

실행: python -m unittest tests.test_rerank -v
"""
import hashlib
import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrieval.evaluate import check_test_guard, score_grouped  # noqa: E402
from retrieval.filters import infer_filters  # noqa: E402
from retrieval.rerank import CrossEncoderReranker, reorder, rerank, rerank_settings  # noqa: E402
from retrieval.rerank_io import refuse_test_path  # noqa: E402
from retrieval.search import Retriever  # noqa: E402
from retrieval.store import NumpyVectorStore  # noqa: E402


class FakeReranker:
    """passage 문자열의 해시로 결정적인 점수를 주는 가짜 Reranker. 받은 입력을 기록한다."""

    def __init__(self, fn=None):
        self.fn = fn or (lambda q, p: int(hashlib.sha256((q + "|" + p).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF)
        self.calls = []

    def score(self, query, passages):
        self.calls.append((query, list(passages)))
        return [self.fn(query, p) for p in passages]


class FakeEmbedder:
    model_name = "fake"

    def __init__(self, vecs):
        self.vecs = vecs

    def encode_queries(self, texts):
        return np.stack([self.vecs[t] for t in texts]).astype(np.float32)


def make_retriever(n=30, dim=16, seed=0):
    """모델 없이 Retriever를 만든다: 임의 단위벡터 저장소 + 질문 → 벡터 사전."""
    rng = np.random.default_rng(seed)
    v = rng.normal(size=(n, dim)).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    rows = [{"chunk_id": f"c{i:02d}", "title": "T", "section": f"S{i}", "context_prefix": None, "text": f"text {i}",
             "fiscal_year": 1988 if i % 3 == 0 else 2014} for i in range(n)]
    q = rng.normal(size=dim).astype(np.float32)
    q /= np.linalg.norm(q)
    r = Retriever.__new__(Retriever)                # __init__은 인덱스 폴더·임베딩 모델을 읽으므로 우회
    r.store = NumpyVectorStore(v, rows)
    r.embedder = FakeEmbedder({"1988년 주주서한에서 무엇을 샀나요?": q, "질문": q})
    r.embed_input_mode = "title_section"
    r.index_run = {"embed_input_mode": "title_section"}
    return r


def cands(n):
    return [{"rank": i + 1, "score": 1 - i / 100, "chunk_id": f"c{i:02d}", "passage": f"p{i}"} for i in range(n)]


class RerankOrderTest(unittest.TestCase):
    def test_no_rerank_equals_dense_search(self):
        r = make_retriever()
        f = [infer_filters("질문", "none", {"primary_speaker": "buffett"})]
        old = r.store.search(r.embedder.encode_queries(["질문"]), 5, masks=None)          # 기존 search 경로
        new = r.search(["질문"], 5, filters=f)
        self.assertEqual([(h.rank, h.score, h.row["chunk_id"]) for h in old[0]],
                         [(h.rank, h.score, h.row["chunk_id"]) for h in new[0]])
        self.assertTrue(all(h.dense_rank is None and h.rerank_score is None for h in new[0]))

    def test_rerank_only_within_top_n(self):
        c = cands(10)
        inv = FakeReranker(lambda q, p: int(p[1:]))           # Dense 순위가 낮을수록 높은 점수
        out = rerank("q", c, inv, top_n=4)
        self.assertEqual([x["dense_rank"] for x in out], [4, 3, 2, 1, 5, 6, 7, 8, 9, 10])
        self.assertEqual([x["rank"] for x in out], list(range(1, 11)))
        self.assertEqual(len(inv.calls[0][1]), 4)               # 상위 4개만 점수화
        self.assertIsNone(out[5]["rerank_score"])
        self.assertEqual(out[0]["dense_score"], c[3]["score"])
        # Retriever 경로: k=5, top_n=3 → 상위 3개는 Dense 상위 3개 안에서만, 4·5위는 Dense 4·5위 그대로
        r = make_retriever()
        dense = r.search(["질문"], 10)[0]
        hs = r.search(["질문"], 5, reranker=FakeReranker(lambda q, p: -len(p) + hash(p) % 7), rerank_top_n=3)[0]
        top3 = {h.row["chunk_id"] for h in dense[:3]}
        self.assertEqual({h.row["chunk_id"] for h in hs[:3]}, top3)
        self.assertEqual([h.row["chunk_id"] for h in hs[3:]], [h.row["chunk_id"] for h in dense[3:5]])

    def test_no_document_outside_top_n_enters(self):
        c = cands(20)
        scores = {x["chunk_id"]: (100.0 if x["rank"] > 5 else 1.0) for x in c}   # N 밖 문서에 큰 점수
        out = reorder(c, scores, top_n=5)
        self.assertEqual(sorted(x["dense_rank"] for x in out[:5]), [1, 2, 3, 4, 5])

    def test_filter_applied_before_candidates(self):
        r = make_retriever()
        q = "1988년 주주서한에서 무엇을 샀나요?"
        f = infer_filters(q, "year", {"primary_speaker": "buffett"})
        self.assertEqual(f, {"fiscal_years": [1988]})
        fake = FakeReranker()
        hs = r.search([q], 5, filters=[f], reranker=fake, rerank_top_n=8)[0]
        self.assertTrue(all(h.row["fiscal_year"] == 1988 for h in hs))
        allowed = {r.passage(x) for x in r.store.rows if x["fiscal_year"] == 1988}
        self.assertEqual(len(fake.calls[0][1]), 8)                  # 필터 후에도 후보 N개를 채움
        self.assertTrue(set(fake.calls[0][1]) <= allowed)           # Reranker는 필터를 통과한 passage만 봄
        # 후보 = 필터 적용 후 Dense 상위 8개 (필터 없이 뽑은 상위 8개에서 거르는 것이 아님)
        dense_f = r.search([q], 8, filters=[f])[0]
        self.assertEqual(set(fake.calls[0][1]), {r.passage(h.row) for h in dense_f})

    def test_passage_is_embed_input(self):
        r = make_retriever()
        fake = FakeReranker()
        r.search(["질문"], 3, reranker=fake, rerank_top_n=3)
        self.assertTrue(all(p.startswith("T | S") and "\n\ntext " in p for p in fake.calls[0][1]))

    def test_score_reuse_equals_live_rerank(self):
        c = cands(50)
        fake = FakeReranker(lambda q, p: (int(p[1:]) * 37) % 11 / 11)   # 동점 포함
        all50 = {x["chunk_id"]: fake.fn("q", x["passage"]) for x in c}   # 서버: 50개 전체를 한 번 점수화
        for n in (10, 20, 30, 50):
            reuse = reorder(c, all50, n)
            live = rerank("q", c, fake, n)
            self.assertEqual(reuse, live)
            self.assertEqual(sorted(x["dense_rank"] for x in reuse[:n]), list(range(1, n + 1)))
        # 평가 지표도 같은지 (그룹 방식)
        g = {"doc_id": "D", "quote": "x" * 10, "char_start": 0, "extract_hash": "h", "evidence_id": "e"}
        q = {"gold": {"required_groups": [{"group_id": "g1", "alternatives": [g]}]}}
        def as_hits(lst):
            return [{**x, "doc_id": "D", "char_start": 0 if x["chunk_id"] == "c07" else 100,
                     "char_end": 10 if x["chunk_id"] == "c07" else 110, "extract_hash": "h", "text": ""} for x in lst]
        self.assertEqual(score_grouped(q, as_hits(reorder(c, all50, 10)), 0.5),
                         score_grouped(q, as_hits(rerank("q", c, fake, 10)), 0.5))

    def test_missing_score_raises(self):
        with self.assertRaises(KeyError):
            reorder(cands(5), {"c00": 1.0}, 3)


class GuardAndConfigTest(unittest.TestCase):
    def test_test_paths_refused(self):
        for p in ("eval/test/questions_test_v2.jsonl", "eval\\test\\x.jsonl", str(ROOT / "eval" / "test" / "a.jsonl"),
                  "eval/test"):
            with self.assertRaises(SystemExit):
                refuse_test_path(p)
        refuse_test_path("eval/questions_retrieval_dev_v6.jsonl", "data/rerank/candidates/dev_v6_nofilter_top50", None)
        with self.assertRaises(SystemExit):
            check_test_guard("eval/test/scores.jsonl", final_test=False)

    def test_default_is_n30_provisional(self):
        """결정 020: 공통 기본값 enabled=true, top_n=30(잠정), N20은 대체 설정. 버핏은 덮어쓰기 없이 기본값을 따른다."""
        cfg = rerank_settings("buffett")
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["top_n"], 30)
        self.assertEqual(cfg["alternative_top_n"], 20)
        self.assertTrue(cfg["status"].startswith("provisional"))
        self.assertEqual(cfg["model"], "BAAI/bge-reranker-v2-m3")
        self.assertEqual(cfg["max_length"], 1024)
        self.assertEqual(rerank_settings("buffett", {"top_n": 7, "max_length": None})["top_n"], 7)
        from retrieval.personas import persona
        self.assertNotIn("rerank", persona("buffett"))

    def test_cli_default_and_no_rerank(self):
        import argparse
        from retrieval.rerank import add_rerank_args, reranker_from_args
        ap = argparse.ArgumentParser()
        ap.add_argument("--persona", default="buffett")
        add_rerank_args(ap, multi_top_n=True)
        rr, cfg = reranker_from_args(ap, ap.parse_args([]))          # 인자 없음 → 설정대로 N30 재정렬(모델은 지연 로드)
        self.assertIsInstance(rr, CrossEncoderReranker)
        self.assertFalse(rr.loaded)
        self.assertEqual(cfg["top_n"], 30)
        rr, cfg = reranker_from_args(ap, ap.parse_args(["--rerank-top-n", "20"]))   # N20 대체 설정
        self.assertIsInstance(rr, CrossEncoderReranker)
        self.assertEqual(cfg["top_n_list"], [20])
        rr, cfg = reranker_from_args(ap, ap.parse_args(["--no-rerank"]))           # Dense만
        self.assertIsNone(rr)
        self.assertFalse(cfg["enabled"])
        _, cfg = reranker_from_args(ap, ap.parse_args([]), scores_given=True)        # 저장 점수: 모델 없음, top_n 30
        self.assertEqual(cfg["top_n"], 30)
        with redirect_stderr(io.StringIO()):
            for bad in (["--no-rerank", "--rerank-top-n", "20"], ["--no-rerank", "--rerank-model", "m"]):
                with self.assertRaises(SystemExit):
                    reranker_from_args(ap, ap.parse_args(bad))
            with self.assertRaises(SystemExit):
                reranker_from_args(ap, ap.parse_args(["--no-rerank"]), scores_given=True)
        rr, cfg = reranker_from_args(ap, ap.parse_args(["--rerank-model", "m", "--rerank-top-n", "10", "20"]))
        self.assertIsInstance(rr, CrossEncoderReranker)
        self.assertFalse(rr.loaded)
        self.assertEqual(cfg["top_n_list"], [10, 20])

    def test_score_keys_skip_existing(self):
        """이미 저장된 (qid, chunk_id, model, revision, max_length) 쌍은 다시 계산하지 않는다. 끊긴 마지막 줄은 무시."""
        import tempfile
        from retrieval.rerank_io import append_jsonl, read_score_keys, todo_pairs
        recs = [{"qid": "q1", "candidates": [{"chunk_id": f"c{i}", "dense_rank": i} for i in range(1, 6)]},
                {"qid": "q2", "candidates": [{"chunk_id": "c1", "dense_rank": 1}]}]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "scores.jsonl"
            append_jsonl(p, [{"qid": "q1", "chunk_id": c, "rerank_score": 0.5, "model": "m", "revision": "r", "max_length": 1024}
                             for c in ("c1", "c2")])
            with p.open("a", encoding="utf-8") as f:
                f.write('{"qid": "q1", "chunk_id": "c3", "rerank')          # 강제 종료로 끊긴 줄
            done = read_score_keys(p)
        self.assertEqual(len(done), 2)
        todo = todo_pairs(recs, done, "m", "r", 1024, max_rank=4)
        self.assertEqual([(r["qid"], [c["chunk_id"] for c in cs]) for r, cs in todo], [("q1", ["c3", "c4"]), ("q2", ["c1"])])
        other = todo_pairs(recs, done, "m", "r", 512, qids={"q1"})            # max_length가 다르면 다른 키
        self.assertEqual(len(other[0][1]), 5)

    def test_cross_encoder_lazy_no_import(self):
        """생성만 하면 torch·sentence_transformers·transformers를 import하지 않는다(→ 다운로드 불가능)."""
        code = ("import sys; from retrieval.rerank import CrossEncoderReranker; "
                "r = CrossEncoderReranker('BAAI/bge-reranker-v2-m3', max_length=512); "
                "bad = [m for m in ('torch', 'sentence_transformers', 'transformers', 'huggingface_hub') if m in sys.modules]; "
                "assert not bad, bad; assert not r.loaded; print('ok')")
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("ok", out.stdout)


if __name__ == "__main__":
    unittest.main()
