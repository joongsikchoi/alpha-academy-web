"""결정 024: RagService(모델 1회 로드·예외)·활성 버전 검증·Context Builder 날짜 표시 규칙 — 모델 없는 단위 테스트.

실행: python -m unittest tests.test_service -v
"""
import copy
import hashlib
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrieval.active import active_index_dir, resolve_index_dir  # noqa: E402
from retrieval.context import PromptTemplate, build_context, date_fields, provenance_fields  # noqa: E402
from retrieval.errors import (ActiveVersionError, InvalidQueryError, PersonaDisabledError,  # noqa: E402
                              RagServiceError, UnknownPersonaError)
from retrieval.service import RagService  # noqa: E402
from retrieval.store import NumpyVectorStore  # noqa: E402

DIM = 8


def vec(text: str) -> np.ndarray:
    rng = np.random.default_rng(int(hashlib.sha256(text.encode()).hexdigest()[:8], 16))
    v = rng.normal(size=DIM).astype(np.float32)
    return v / np.linalg.norm(v)


class FakeEmbedder:
    model_name = "fake/emb"

    def __init__(self):
        self.calls = 0

    def encode_queries(self, texts):
        self.calls += 1
        return np.stack([vec(t) for t in texts])


class FakeReranker:
    def __init__(self):
        self.calls = 0

    def score(self, query, passages):
        self.calls += 1
        return [len(p) % 7 + i / 100 for i, p in enumerate(passages)]


def rows_for(pid: str, n: int = 6) -> list[dict]:
    return [{"persona_id": pid, "chunk_id": f"{pid}_doc:c{i:04d}", "doc_id": f"{pid}_doc", "doc_type": "essay",
             "title": "T", "fiscal_year": 2000 + i, "chunk_type": "body", "speaker": pid, "section": f"S{i}",
             "page_start": None, "page_end": None, "char_start": i * 10, "char_end": i * 10 + 9, "core_start": i * 10,
             "extract_hash": "h", "block_ids": [], "n_tokens_embed_input": 5, "table_part": None,
             "context_prefix": None, "text": f"passage {pid} {i} " + "x" * i} for i in range(n)]


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class Env:
    """임시 index 폴더 + active_versions.json (buffett: enabled, dalio: enabled=false)."""

    def __init__(self, tmp: Path, pids=("buffett", "dalio")):
        self.tmp, self.index_root = tmp, tmp / "index"
        self.active = {"schema_version": "1.0",
                       "models": {"embedding": {"name": "fake/emb", "revision": "e" * 40, "local_files_only": True},
                                  "reranker": {"name": "fake/rr", "revision": "r" * 40, "local_files_only": True}},
                       "personas": {}}
        for pid in pids:
            run = "index_20990101T000000"
            d = self.index_root / pid / run
            rows = rows_for(pid)
            store = NumpyVectorStore(np.stack([vec(r["text"]) for r in rows]), rows)
            meta = store.save(d)
            (d / "index_run.json").write_text(json.dumps({
                "index_run_id": run, "chunk_run_id": "chunk_20990101T000000", "embed_input_mode": "title_section",
                "embedder": {"model": "fake/emb", "max_seq_length": 64, "batch_size": 2, "hf_cache_refs": {}},
                "store": meta}), encoding="utf-8")
            self.active["personas"][pid] = {"chunk_run": "chunk_20990101T000000", "index_run": run,
                                            "embeddings_npy_sha256": sha_file(d / "embeddings.npy"),
                                            "rows_jsonl_sha256": sha_file(d / "rows.jsonl"), "n_rows": len(rows)}
        self.write()

    @property
    def path(self) -> Path:
        return self.tmp / "active_versions.json"

    def write(self):
        self.path.write_text(json.dumps(self.active), encoding="utf-8")

    def service(self, **kw):
        self.emb_made, self.rr_made = [], []

        def ef(spec, cfg):
            self.emb_made.append((spec, cfg))
            return FakeEmbedder()

        def rf(spec, cfg):
            self.rr_made.append((spec, cfg))
            return FakeReranker()
        return RagService(self.path, index_root=self.index_root, embedder_factory=ef, reranker_factory=rf,
                          doc_meta={}, **kw)


class RagServiceTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.env = Env(Path(self._td.name))

    def tearDown(self):
        self._td.cleanup()

    def test_models_loaded_once(self):
        svc = self.env.service(allow_disabled=True)
        a = svc.get_context("가치란 무엇인가요?", "buffett")
        b = svc.get_context("가격과 가치는 어떻게 다른가요?", "buffett")
        svc.get_context("부채를 어떻게 보나요?", "dalio")
        self.assertEqual((len(self.env.emb_made), len(self.env.rr_made)), (1, 1))
        self.assertEqual(svc.load_counts(), {"embedding": 1, "reranker": 1, "index": {"buffett": 1, "dalio": 1}})
        self.assertIsNotNone(a["timings"]["index_load_ms"])
        self.assertIsNone(b["timings"]["index_load_ms"])           # 두 번째 호출은 캐시된 인덱스
        self.assertEqual(svc.reranker.calls, 3)
        for k in ("query", "persona_id", "index_run_id", "model_revisions", "results", "context_package", "rendered",
                  "timings"):
            self.assertIn(k, a)
        self.assertEqual(a["index_run_id"], "index_20990101T000000")
        self.assertEqual(len(a["results"]), 5)
        self.assertEqual(a["model_revisions"]["embedding"]["revision"], "e" * 40)
        self.assertIsNone(a["rendered"])                             # 결정 026: 미리보기는 요청할 때만
        self.assertIsNone(a["timings"]["render_ms"])
        p = svc.get_context("가치란 무엇인가요?", "buffett", options={"include_rendered": True})
        self.assertTrue(p["rendered"].startswith("[근거]\n[E1]"))                # 지시문 없이 근거 목록부터
        self.assertIn("[질문]\n가치란 무엇인가요?", p["rendered"])
        self.assertEqual(p["context_package"]["evidence"], a["context_package"]["evidence"])

    def test_budget_from_caller(self):
        """결정 026: 길이 예산은 호출하는 쪽이 정한다(없으면 자르지 않음). 이전 모델 의존 키는 거부."""
        svc = self.env.service()
        full = svc.get_context("가치란 무엇인가요?", "buffett")["context_package"]
        self.assertEqual((full["budget"]["max_evidence_tokens"], full["budget"]["max_evidence_chars"]), (None, None))
        self.assertEqual(full["dropped"]["budget"], [])
        first = full["evidence"][0]["n_tokens"]
        cut = svc.get_context("가치란 무엇인가요?", "buffett", options={"max_evidence_tokens": first})["context_package"]
        self.assertEqual([e["chunk_id"] for e in cut["evidence"]], [full["evidence"][0]["chunk_id"]])
        self.assertEqual(len(cut["dropped"]["budget"]), len(full["evidence"]) - 1)
        with self.assertRaises(ValueError):
            svc.get_context("가치란 무엇인가요?", "buffett", options={"context": {"model_context_tokens": 8192}})

    def test_same_as_direct_retrieve(self):
        """서비스 경로 = context.retrieve + build_context + render (검색 동작 변경 없음)."""
        from retrieval.context import render, retrieve
        from retrieval.search import Retriever
        svc = self.env.service()
        q = "가치란 무엇인가요?"
        got = svc.get_context(q, "buffett", options={"include_rendered": True})
        R = Retriever(self.env.index_root / "buffett" / "index_20990101T000000", embedder=FakeEmbedder())
        r = retrieve(q, "buffett", None, retriever=R, reranker=FakeReranker())
        self.assertEqual([x["chunk_id"] for x in got["results"]], [c["chunk_id"] for c in r["results"]])
        self.assertEqual(got["rendered"], render(build_context(q, r, "buffett", doc_meta={})))
        scores = {x["chunk_id"]: float(i) for i, x in enumerate(R.store.rows)}       # 후보 전부(6개)에 점수
        s = svc.get_context(q, "buffett", options={"rerank_scores": scores})
        self.assertEqual(s["retrieval"]["rerank"]["score_source"], "scores")
        d = svc.get_context(q, "buffett", options={"rerank": False})
        self.assertFalse(d["retrieval"]["rerank"]["on"])

    def test_serving_device(self):
        """결정 042: PERSONA_RAG_DEVICE가 있으면 그 값, 비었거나 auto면 GPU가 보일 때만 cuda. GPU 번호는 코드에 없음."""
        import os
        from unittest import mock
        from retrieval.service import DEVICE_ENV, serving_device
        self.assertEqual(serving_device("cpu"), "cpu")
        self.assertEqual(serving_device("cuda:1"), "cuda:1")
        fake = mock.MagicMock()
        for avail, want in ((True, "cuda"), (False, "cpu")):
            fake.cuda.is_available.return_value = avail
            with mock.patch.dict(sys.modules, {"torch": fake}):
                self.assertEqual(serving_device("auto"), want)
                self.assertEqual(serving_device(""), want)
                with mock.patch.dict(os.environ, {DEVICE_ENV: "cpu"}):
                    self.assertEqual(serving_device(), "cpu")
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop(DEVICE_ENV, None)
                    self.assertEqual(serving_device(), want)
        self.assertIn(self.env.service().device, ("cpu", "cuda") + (os.environ.get(DEVICE_ENV),))

    def test_source_exclusions(self):
        """결정 041: 제외 목록의 문서는 원문 후보에서 빠지고, options exclude_doc_ids=[]이면 끈다. 설정 파일에 달리오 5분 에세이."""
        from retrieval.service import source_exclusions
        self.assertIn("dalio_essay_countries_go_broke_5min", source_exclusions())
        svc = self.env.service(exclude_doc_ids=["buffett_doc"])
        got = svc.get_context("가치란 무엇인가요?", "buffett")
        self.assertEqual(got["results"], [])
        self.assertEqual(got["retrieval"]["excluded_doc_ids"], ["buffett_doc"])
        on = svc.get_context("가치란 무엇인가요?", "buffett", options={"exclude_doc_ids": []})
        self.assertEqual(len(on["results"]), 5)

    def test_exclusion_keeps_candidate_count(self):
        """제외해도 상위 k(재정렬 때는 후보 N)를 남은 문서로 채운다 — Dense 순서는 그대로."""
        from retrieval.context import retrieve

        class StubR:
            index_run = {"index_run_id": "x"}

            def candidates(self, qs, fs, n):
                self.asked = n
                return [[{"rank": i + 1, "score": 1.0 - i / 100, "chunk_id": f"c{i}",
                          "row": {"doc_id": "A" if i % 2 == 0 else "B"}} for i in range(n)]]

            def rank(self, q, cands, top_n, reranker=None, scores=None):
                return [{**c, "dense_rank": c["rank"], "dense_score": c["score"], "rerank_score": None} for c in cands], None
        R = StubR()
        r = retrieve("가치란?", "buffett", {"k": 3, "rerank": False, "exclude_doc_ids": ["A"]}, retriever=R)
        self.assertEqual([c["chunk_id"] for c in r["results"]], ["c1", "c3", "c5"])
        self.assertGreater(R.asked, 3)
        r0 = retrieve("가치란?", "buffett", {"k": 3, "rerank": False}, retriever=R)
        self.assertEqual((R.asked, [c["chunk_id"] for c in r0["results"]]), (3, ["c0", "c1", "c2"]))

    def test_errors(self):
        svc = self.env.service()
        with self.assertRaises(UnknownPersonaError) as c:
            svc.get_context("질문", "nobody")
        self.assertEqual(c.exception.code, "UNKNOWN_PERSONA")
        # enabled=false 동작은 설정 파일 값과 무관하게 확인(2026-12-04부터 실제 설정은 4인 모두 enabled)
        import retrieval.personas as P
        real = P.persona
        P.persona = lambda pid: {**real(pid), "enabled": False} if pid == "dalio" else real(pid)
        try:
            with self.assertRaises(PersonaDisabledError):
                svc.get_context("질문", "dalio")                     # enabled=false
            svc.get_context("질문", "dalio", options={"allow_disabled": True})
        finally:
            P.persona = real
        with self.assertRaises(ActiveVersionError) as c:
            svc.get_context("질문", "wood", options={"allow_disabled": True})   # 활성 버전 없음 → 최신 폴더로 대체 안 함
        self.assertEqual(c.exception.code, "ACTIVE_VERSION_MISSING")
        for q, code in (("", "EMPTY_QUERY"), ("   ", "EMPTY_QUERY"), (None, "EMPTY_QUERY"), ("가" * 1001, "QUERY_TOO_LONG")):
            with self.assertRaises(InvalidQueryError) as c:
                svc.get_context(q, "buffett")
            self.assertEqual(c.exception.code, code)
        with self.assertRaises(InvalidQueryError) as c:
            svc.get_context("질문", "buffett", mode="debate")
        self.assertEqual(c.exception.code, "UNSUPPORTED_MODE")
        self.assertTrue(issubclass(UnknownPersonaError, RagServiceError))
        self.assertEqual(c.exception.to_dict()["code"], "UNSUPPORTED_MODE")

    def test_four_personas_default_and_generation_free(self):
        """4인 모두 기본 설정(allow_disabled 없이)으로 호출되고, 생성 모델 없이 근거 패키지까지 만든다.
        투자자 추가는 config/personas.json 항목 + active_versions.json 활성 버전만으로 되는지 확인(코드 분기 없음)."""
        import retrieval.personas as P
        four = ["buffett", "dalio", "burry", "wood", "dennis", "asness"]   # 이름은 그대로(2026-12-05 데니스·애스니스 추가로 6인)
        self.assertEqual(sorted(P.all_personas(enabled_only=True)), sorted(four))      # 실제 설정: 6인 enabled
        env = Env(Path(self._td.name) / "four", pids=four)
        svc = env.service()
        for pid in four:
            out = svc.get_context("투자 판단 기준은 무엇인가요?", pid)
            self.assertEqual(out["persona_id"], pid)
            self.assertTrue(out["context_package"]["evidence"])
            self.assertIsNone(out["rendered"])
        self.assertEqual((len(env.emb_made), len(env.rr_made)), (1, 1))             # 검색 모델 2개만, 생성 모델 없음
        with self.assertRaises(UnknownPersonaError):
            svc.get_context("질문", "lynch")                                           # 등록 안 된 투자자

    def test_active_mismatch(self):
        cases = [("embeddings_npy_sha256", "0" * 64, "INDEX_MISMATCH"), ("rows_jsonl_sha256", "0" * 64, "INDEX_MISMATCH"),
                 ("n_rows", 99, "INDEX_MISMATCH"), ("chunk_run", "chunk_other", "INDEX_MISMATCH"),
                 ("index_run", "index_missing", "INDEX_NOT_FOUND")]
        orig = copy.deepcopy(self.env.active)
        for key, val, code in cases:
            with self.subTest(key=key):
                self.env.active = copy.deepcopy(orig)
                self.env.active["personas"]["buffett"][key] = val
                self.env.write()
                svc = self.env.service(allow_disabled=True)
                with self.assertRaises(ActiveVersionError) as c:
                    svc.get_context("질문", "buffett")
                self.assertEqual(c.exception.code, code)
                svc.get_context("질문", "dalio")                     # 다른 투자자는 영향 없음
        self.env.active = copy.deepcopy(orig)
        del self.env.active["personas"]["buffett"]
        with self.assertRaises(ActiveVersionError) as c:
            active_index_dir("buffett", self.env.active, index_root=self.env.index_root)
        self.assertEqual(c.exception.code, "ACTIVE_VERSION_MISSING")

    def test_resolve_explicit_index_run(self):
        with self.assertRaises(ActiveVersionError) as c:
            resolve_index_dir("buffett", "index_does_not_exist")
        self.assertEqual(c.exception.code, "INDEX_NOT_FOUND")

    def test_concurrent_index_load_once(self):
        svc = self.env.service()
        errs = []

        def work():
            try:
                svc.get_context("동시 요청 질문", "buffett")
            except Exception as e:      # pragma: no cover
                errs.append(e)
        ts = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(svc.load_counts()["index"], {"buffett": 1})


class DateRulesTest(unittest.TestCase):
    T = PromptTemplate()
    ROW = {"extract_hash": "x", "char_start": 0, "char_end": 1}

    def head(self, dm, doc_type="essay"):
        ev = {"title": "D", "fiscal_year": 2019, "source_type": doc_type, "speaker": "s", "attribution": "self",
              "text": "t", **date_fields(dm), **provenance_fields(dm, self.ROW)}
        return self.T.evidence_block("E1", ev).split("\n")[0]

    def test_unverified_published_not_shown(self):
        # 버핏 기존 문서처럼 dates[]·date_status 없이 published_at만 있음 → 확정값 아님
        f = date_fields({"published_at": "2015-02-28"})
        self.assertEqual((f["published_at"], f["published_at_status"]), (None, "unverified"))
        self.assertIn("공개일 미확인", self.head({"published_at": "2015-02-28"}))
        self.assertNotIn("2015-02-28", self.head({"published_at": "2015-02-28"}))
        self.assertNotIn("공개일", self.head({}))                       # 값이 없으면 표시 없음

    def test_verified_published_shown(self):
        dm = {"published_at": "2026-03-23", "date_status": "unverified",
              "dates": [{"value": "2026-03-23", "kind": "platform_posted", "status": "verified"}]}
        self.assertIn("| 공개일 2026-03-23 |", self.head(dm))
        self.assertIn("공개일 2024-02-24", self.head({"published_at": "2024-02-24", "date_status": "verified"}))
        bad = {"published_at": "2026-03-23", "dates": [{"value": "2026-03-23", "kind": "platform_posted", "status": "unverified"}]}
        self.assertIn("공개일 미확인", self.head(bad))
        pdfmeta = {"published_at": "2018-09-26", "dates": [{"value": "2018-09-26", "kind": "pdf_metadata", "status": "verified"}]}
        self.assertIn("공개일 미확인", self.head(pdfmeta))              # 파일 생성일은 공개일로 인정하지 않음

    def test_dates_meta_only_verified_kinds(self):
        dm = {"dates": [{"value": "2019-07-28", "kind": "written", "status": "verified", "part": "Exhibit C"},
                        {"value": "2020-04-10", "kind": "signed", "status": "verified"},
                        {"value": None, "kind": "filed", "status": "unverified"},
                        {"value": "2019", "kind": "covers_period", "status": "verified"},
                        {"value": "2019-08-30", "kind": "filed", "status": "unverified"}]}
        self.assertEqual(date_fields(dm)["dates"], [{"kind": "signed", "value": "2020-04-10"},
                                                    {"kind": "covers_period", "value": "2019"}])

    def test_filing_signed_vs_filed(self):
        dm = {"date_status": "verified", "original_published_at": "2019", "republished_at": "2020-04-10",
              "dates": [{"value": "2020-04-10", "kind": "signed", "status": "verified"},
                        {"value": None, "kind": "filed", "status": "unverified"}]}
        h = self.head(dm, "regulatory_filing")
        self.assertIn("| 원 작성 2019 | 서명일 2020-04-10 | 공시 접수일 미확인 |", h)
        self.assertNotIn("공시 2020-04-10", h)                          # 서명일을 공시일로 쓰지 않음
        filed = {"published_at": "2019-08-30", "date_status": "verified",
                 "dates": [{"value": "2019-08-30", "kind": "signed", "status": "verified"},
                           {"value": "2019-08-30", "kind": "filed", "status": "verified"}]}
        h = self.head(filed, "regulatory_filing")
        self.assertIn("| 서명일 2019-08-30 | 공시 접수일 2019-08-30 |", h)
        self.assertNotIn("공개일", h)                                   # 접수일과 같은 공개일은 중복 표시 안 함

    def test_original_and_republished(self):
        dm = {"published_at": "2026-02-24", "date_status": "verified", "original_published_at": "2021",
              "republished_at": "2026-02-24",
              "dates": [{"value": "2021", "kind": "original_published", "status": "verified"},
                        {"value": "2026-02-24", "kind": "republished", "status": "verified"}]}
        self.assertIn("| 공개일 2026-02-24 | 원 출간 2021 · 재게시 2026-02-24 |", self.head(dm))
        lecture = {"published_at": "2011-04-13", "date_status": "verified", "original_published_at": "2011-04-05",
                   "dates": [{"value": "2011-04-05", "kind": "original_published", "status": "verified"},
                             {"value": "2011-04-13", "kind": "platform_posted", "status": "verified"}]}
        self.assertIn("| 공개일 2011-04-13 | 원 발표 2011-04-05 |", self.head(lecture, "transcript"))
        cov = {"dates": [{"value": "1965-2014", "kind": "covers_period", "status": "verified"}]}
        self.assertIn("| 회고 대상 1965-2014 |", self.head(cov))

    def test_package_carries_date_meta(self):
        res = {"results": [{"rank": 1, "dense_rank": 1, "rerank_score": None, "row": {
            "chunk_id": "burry_x:c1", "doc_id": "burry_x", "title": "X", "doc_type": "regulatory_filing", "fiscal_year": 2019,
            "speaker": "burry", "char_start": 0, "char_end": 4, "extract_hash": "h", "text": "text"}}]}
        dm = {"burry_x": {"published_at": "2020-04-10", "date_status": "verified", "on_behalf_of": "Scion",
                          "author_role": "Managing Member",
                          "dates": [{"value": "2020-04-10", "kind": "signed", "status": "verified"}]}}
        e = build_context("질문", res, "burry", doc_meta=dm).to_dict()["evidence"][0]
        self.assertIsNone(e["published_at"])                            # 서명일과 같은 값이어도 공개일로 확정하지 않음
        self.assertEqual(e["published_at_status"], "unverified")
        self.assertEqual(e["dates"], [{"kind": "signed", "value": "2020-04-10"}])
        self.assertEqual((e["on_behalf_of"], e["author_role"]), ("Scion", "Managing Member"))


if __name__ == "__main__":
    unittest.main()
