"""지식 카드 인덱스·카드 슬롯 테스트 (결정 027·028). 가짜 임베딩 — 모델 불필요. 실제 카드 파일(data/knowledge)을 쓴다."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from knowledge.index import CardIndex, activate, build, card_text, eligible
from knowledge.schema import read_cards
from retrieval.active import load_active
from retrieval.errors import ActiveVersionError
from tests.test_service import Env, vec
from tests._devdata import needs  # noqa: E402


class FakePassageEmbedder:
    model_name = "fake/emb"

    def encode_passages(self, texts, show_progress=False):
        return np.stack([vec(t) for t in texts])

    def encode_queries(self, texts):
        return np.stack([vec(t) for t in texts])

    def describe(self):
        return {"model": "fake/emb"}


class LenReranker:
    def score(self, query, passages):
        return [float(len(p)) for p in passages]


def _setup(tmp: Path, persona: str = "buffett", active: dict | None = None):
    a = copy.deepcopy(active if active is not None else load_active())
    a.pop("knowledge", None)
    path = tmp / "active_versions.json"
    path.write_text(json.dumps(a), encoding="utf-8")
    out, run = build(persona, FakePassageEmbedder(), out_root=tmp / "index")
    activate(persona, out, run, active_path=path)
    return json.loads(path.read_text(encoding="utf-8"))


@needs('data/knowledge/buffett.jsonl', 'data/index/buffett')
class CardIndexTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.active = _setup(self.tmp)
        self.idx = CardIndex.load_active("buffett", self.active, index_root=self.tmp / "index")
        self.idx.index_root = None                           # 원문 인덱스는 실제 활성 인덱스(data/index)
        self.cards = read_cards("buffett")

    def tearDown(self):
        self._td.cleanup()

    def test_eligibility(self):
        c = copy.deepcopy(self.cards[0])
        self.assertTrue(eligible(c))                        # 카드 파일의 카드는 모두 노출 대상(결정 033)
        c["claims"] = []
        self.assertFalse(eligible(c))

    def test_default_returns_cards(self):
        got = self.idx.search(vec("q"), k=3)
        self.assertEqual(len(got), 3)
        for e in got:
            self.assertEqual(e["review_type"], "ai_claude")
            for f in ("review_status", "ai_review", "summary_claims"):
                self.assertNotIn(f, e)

    def test_draft_search_and_evidence(self):
        q = card_text(self.cards[0])                         # 카드 텍스트 그대로 → 그 카드가 1위
        got = self.idx.search(vec(q), k=3, include_draft=True)
        self.assertEqual(len(got), 3)
        self.assertEqual(got[0]["card_id"], self.cards[0]["card_id"])
        e = got[0]
        self.assertEqual(e["evidence_kind"], "knowledge_card")
        self.assertEqual([c["claim_id"] for c in e["claims"]], [c["claim_id"] for c in self.cards[0]["claims"]])
        supported = {c["claim_id"] for c in self.cards[0]["claims"]}
        self.assertTrue(e["linked_primary"])
        for lp in e["linked_primary"]:
            self.assertTrue(set(lp["claim_ids"]) <= supported)
            self.assertTrue(lp["chunk_ids"], lp)            # 실제 활성 원문 인덱스에서 겹치는 Chunk를 찾음
            self.assertTrue(all(cid.startswith(lp["doc_id"] + ":") for cid in lp["chunk_ids"]))

    def test_rerank_reorders(self):
        got = self.idx.search(vec("q"), k=2, include_draft=True, n_candidates=10, query="q", reranker=LenReranker())
        self.assertEqual(len(got), 2)
        self.assertGreaterEqual(got[0]["rerank_score"], got[1]["rerank_score"])
        self.assertIsNotNone(got[0]["dense_rank"])

    def test_min_score(self):
        got = self.idx.search(vec("q"), k=3, include_draft=True, n_candidates=30, query="q", reranker=LenReranker(),
                              min_score=10 ** 9)
        self.assertEqual(got, [])

    def test_hash_checks(self):
        bad = copy.deepcopy(self.active)
        bad["knowledge"]["buffett"]["cards_file_sha256"] = "0" * 64
        with self.assertRaises(ActiveVersionError) as cm:
            CardIndex.load_active("buffett", bad, index_root=self.tmp / "index")
        self.assertEqual(cm.exception.code, "INDEX_MISMATCH")
        with self.assertRaises(ActiveVersionError) as cm:
            CardIndex.load_active("dalio", self.active, index_root=self.tmp / "index")
        self.assertEqual(cm.exception.code, "ACTIVE_VERSION_MISSING")


@needs('data/knowledge/buffett.jsonl', 'data/index/buffett')
class ServiceCardSlotTest(unittest.TestCase):
    """RagService: 카드 슬롯은 요청할 때만, 원문 결과는 그대로."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.env = Env(Path(self._td.name))
        out, run = build("buffett", FakePassageEmbedder(), out_root=self.env.index_root)
        activate("buffett", out, run, active_path=self.env.path)
        self.env.active = json.loads(self.env.path.read_text(encoding="utf-8"))

    def tearDown(self):
        self._td.cleanup()

    def test_default_off_and_primary_unchanged(self):
        svc = self.env.service()
        q = "버핏은 기업을 고를 때 무엇을 보나요?"
        a = svc.get_context(q, "buffett")
        self.assertIsNone(a["cards"])
        for ev in a["context_package"]["evidence"]:              # 결정 035: 원문 근거마다 known_from·known_from_kind(별도 필드)
            self.assertIn(ev["known_from_kind"], ("verified", "fiscal_year_end", "retrieved_at", "estimated", "date_unverified"))
            self.assertIn("known_from", ev)
        self.assertIsNone(a["timings"]["card_ms"])
        self.assertEqual(svc._card_indexes, {})                  # 요청이 없으면 카드 인덱스도 로드하지 않음
        b = svc.get_context(q, "buffett", options={"include_cards": True})
        self.assertTrue(b["cards"])
        self.assertTrue(all(x["review_type"] == "ai_claude" for x in b["cards"]))
        self.assertIsNone(a["linked_cards"])                    # 인용 카드(2026-12-05): 카드 요청 때만, evidence_id별 dict
        self.assertIsInstance(b["linked_cards"], dict)
        ev_ids = {e["evidence_id"] for e in b["context_package"]["evidence"]}
        self.assertLessEqual(set(b["linked_cards"]), ev_ids)
        c = svc.get_context(q, "buffett", options={"include_cards": True, "include_draft": True, "card_k": 3,
                                                    "card_rerank": False})
        self.assertEqual(len(c["cards"]), 3)
        for x in (b, c):
            self.assertEqual(x["results"], a["results"])
            self.assertEqual(x["context_package"], a["context_package"])
        d = svc.get_context(q, "buffett", options={"include_cards": True, "include_draft": True})   # 기본: 재정렬
        self.assertTrue(d["cards"])
        self.assertTrue(all(x["rerank_score"] >= 0.1 for x in d["cards"]))
        e = svc.get_context(q, "buffett", options={"include_cards": True, "include_draft": True, "card_min_score": 99})
        self.assertEqual(e["cards"], [])                         # 관련 카드 없음 → 빈 슬롯
        self.assertEqual(e["results"], a["results"])


if __name__ == "__main__":
    unittest.main()
