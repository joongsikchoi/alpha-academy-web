"""프롬프트용 근거 형식(retrieval/prompt_evidence.py, 2026-12-07 결정 032) 테스트.
실제 카드 파일로 근거 성격 라벨·quote_policy·글자 예산이 맞는지 본다(모델·인덱스 불필요)."""
import json
import unittest

from knowledge.index import BASIS_LABELS, PERSONAS, CardIndex, eligible
from knowledge.schema import read_cards
from retrieval import prompt_evidence as P
from tests._devdata import needs

PATHS = [f"data/knowledge/{p}.jsonl" for p in PERSONAS] + ["data/manifest/usage_terms.json", "config/personas.json"]


def _index(persona, cards):
    idx = CardIndex(persona, None, cards, None, {})
    idx._chunk_rows = {}
    return idx


def _ctx(persona, cards=(), evidence=(), linked=None, as_of=None):
    return {"persona_id": persona, "query": "q", "cards": list(cards), "linked_cards": linked or {},
            "context_package": {"evidence": list(evidence), "retrieval_confidence": {"level": "low"}},
            "as_of": {"as_of": as_of} if as_of else None}


def _terms(persona, statuses):
    return {"documents": {persona: {d: {"use_scope": {"external_llm": {"status": s}}} for d, s in statuses.items()}}}


class ClipTest(unittest.TestCase):
    def test_sentence_boundary(self):
        t = "First sentence here. Second one is longer than it should be for the cap. Third."
        self.assertEqual(P.clip_sentences(t, 30), "First sentence here.")
        self.assertEqual(P.clip_sentences(t, 500), t)

    def test_long_first_sentence_word_cut(self):
        out = P.clip_sentences("word " * 100, 50)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 50)
        self.assertNotIn("wor…", out)


class PolicyTest(unittest.TestCase):
    def test_policies(self):
        for st, exp in [("restricted", (False, True, False)), ("unclear", (True, True, False)),
                        ("allowed", (True, True, True)), ("excluded", (False, False, False)),
                        ("not_recorded", (True, True, False))]:
            got = tuple(P.quote_allowed(st, p) for p in ("omit_restricted", "all", "allowed_only"))
            self.assertEqual(got, exp, st)

    def test_bad_policy(self):
        with self.assertRaises(ValueError):
            P.to_prompt_evidence(_ctx("buffett"), quote_policy="nope", terms={})


@needs(*PATHS)
class SyntheticSourceTest(unittest.TestCase):
    def _ev(self, eid, info_type, speaker, st, author=None):
        return {"evidence_id": eid, "doc_id": f"doc_{eid}", "info_type": info_type, "text": "Alpha one. Beta two. " * 30,
                "attribution_info": {"speaker": speaker}, "source": {"title": "T", "author": author},
                "date_info": {"published_at": None}, "fiscal_year": 2003,
                "verification": {"usage_scope": {"external_llm": st}}}

    def test_other_person_not_investor(self):
        pe = P.to_prompt_evidence(_ctx("dennis", evidence=[
            self._ev("E1", "other_person_statement", "curtis_faith", "unclear", "Curtis Faith (OriginalTurtles.org)"),
            self._ev("E2", "investor_statement", "dennis", "unclear")]), terms={})
        a, b = pe["items"]
        self.assertNotIn("본인 발언으로", b["attribution"])
        self.assertEqual(b["attribution"], "리처드 데니스 본인 발언")
        self.assertIn("투자자 발언 아님", a["attribution"])
        self.assertIn("Curtis Faith", a["attribution"])
        self.assertIn("본인 발언으로 소개하지 않음", a["attribution"])
        self.assertLessEqual(len(a["excerpt"]), 300)
        self.assertEqual(a["source"]["date_kind"], "fiscal_year")

    def test_get_prompt_context_helper(self):
        """챗봇용 헬퍼: get_context 옵션(카드 임베딩 상위, 재정렬 없음)과 원문 개수·글자·토큰 예산이 반영되는지."""
        evs = [self._ev(f"E{i}", "investor_statement", "dalio", "unclear") for i in range(1, 6)]
        calls = []

        class FakeSvc:
            def get_context(self, q, pid, options=None):
                calls.append(dict(options))
                return _ctx(pid, evidence=evs, as_of=options.get("as_of")) | {"timings": {"total_ms": 1}}
        r = P.get_prompt_context(FakeSvc(), "q", "dalio", as_of="2026-12-01", n_sources=3, excerpt_chars=200, card_k=5,
                                 excerpt_mode="head", terms={})
        self.assertEqual(calls[-1], {"include_cards": True, "card_k": 5, "card_rerank": False, "k": 3, "as_of": "2026-12-01"})
        src = [i for i in r["prompt_evidence"]["items"] if i["kind"] == "source"]
        self.assertEqual(len(src), 3)
        self.assertTrue(all(len(i["excerpt"]) <= 200 for i in src))
        self.assertEqual(r["text"].count("[E"), 3)
        self.assertEqual(P.PROMPT_CONTEXT_DEFAULTS, {"n_sources": 3, "excerpt_chars": 300, "card_k": 5, "excerpt_mode": "focus"})
        self.assertIn("evidence", r["context_package"])          # 챗봇 서버가 기존 evidence 응답을 유지할 수 있게
        r0 = P.get_prompt_context(FakeSvc(), "q", "dalio", n_sources=0, card_k=0, terms={})
        self.assertEqual((calls[-1], r0["text"]), ({"include_cards": False}, ""))
        r1 = P.get_prompt_context(FakeSvc(), "q", "dalio", n_sources=5, max_tokens=150, excerpt_mode="head", terms={})
        self.assertLessEqual(r1["est_tokens"], 150)
        self.assertTrue(r1["skipped"])

    def test_focus_excerpt(self):
        """결정 040: 질문과 가까운 문장 중심 발췌 — 원래 순서·문장 경계 유지, 건너뛴 앞뒤는 '…' 표시."""
        text = "Alpha one is here. Beta two is here. Gamma answer sentence. Delta four is here. Epsilon five is here."
        score = lambda ss: [1.0 if "Gamma" in x else (0.5 if "Delta" in x else 0.0) for x in ss]
        ex = P.focus_excerpt(text, 50, score)
        self.assertEqual(ex, "… Gamma answer sentence. Delta four is here. …")
        self.assertEqual(P.focus_excerpt("Short one.", 50, score), "Short one.")
        self.assertTrue(P.focus_excerpt(text, 300, score).startswith("Alpha"))            # 다 들어가면 앞에서부터 전부

        class Emb:
            def encode_queries(self, qs):
                import numpy as np
                return np.array([[1.0, 0.0]])

            def encode_passages(self, ss, show_progress=False):
                import numpy as np
                return np.array([[1.0, 0.0] if "Gamma" in x else [0.0, 1.0] for x in ss])
        ev = self._ev("E1", "investor_statement", "dalio", "unclear")
        ev["text"] = text

        class FakeSvc:
            embedder = Emb()

            def get_context(self, q, pid, options=None):
                return _ctx(pid, evidence=[ev])
        r = P.get_prompt_context(FakeSvc(), "q", "dalio", n_sources=1, excerpt_chars=40, card_k=0, excerpt_mode="focus", terms={})
        it = r["prompt_evidence"]["items"][0]
        self.assertIn("Gamma answer sentence.", it["excerpt"])
        self.assertEqual(r["prompt_evidence"]["excerpt_mode"], "focus")
        with self.assertRaises(ValueError):
            P.to_prompt_evidence(_ctx("dalio", evidence=[ev]), excerpt_mode="focus", terms={})

    def test_restricted_source_policies(self):
        ctx = _ctx("dalio", evidence=[self._ev("E1", "investor_statement", "dalio", "restricted"),
                                      self._ev("E2", "investor_statement", "dalio", "unclear")])
        self.assertEqual(P.DEFAULT_QUOTE_POLICY, "all")                         # 결정 034: 이번 학내 프로젝트는 전부 허용
        self.assertEqual(len(P.to_prompt_evidence(ctx, terms={})["items"]), 2)
        pe = P.to_prompt_evidence(ctx, quote_policy="omit_restricted", terms={})  # 공개 서비스 전 재검토용
        self.assertEqual([i["evidence_id"] for i in pe["items"]], ["E2"])
        self.assertEqual(pe["omitted"][0]["ref"], "E1")
        self.assertEqual(len(P.to_prompt_evidence(ctx, quote_policy="all", terms={})["items"]), 2)
        self.assertEqual(P.to_prompt_evidence(ctx, quote_policy="allowed_only", terms={})["items"], [])


@needs(*PATHS)
class RealCardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = {p: read_cards(p) for p in PERSONAS}

    def _all_exposed(self, p):
        idx = _index(p, self.cards[p])
        out = []
        for c in self.cards[p]:
            if not eligible(c):
                continue
            ev = idx.evidence({"card_id": c["card_id"], "dense_rank": 1, "dense_score": 0.5, "rerank_score": None},
                              len(out) + 1)
            if ev["claims"]:
                out.append(ev)
        return out

    def test_labels(self):
        """(비노출 내용 차단은 카드 파일 단계에서 — tests/test_cards.py, 결정 033)"""
        for p in PERSONAS:
            exposed = self._all_exposed(p)
            self.assertEqual(len(exposed), len(self.cards[p]))
            pe = P.to_prompt_evidence(_ctx(p, exposed), quote_policy="all")
            for it in pe["items"]:
                for cl in it["claims"]:
                    self.assertEqual(cl["basis_label"], BASIS_LABELS[cl["basis"]])
                self.assertEqual(it["review"], {"type": "ai_claude", "label": "Claude AI 검수"})
                self.assertLessEqual(len(it["key_quotes"]), 2)
                for q in it["key_quotes"]:
                    self.assertLessEqual(len(q["text"]), 200)
                    if q["basis"] != "investor_statement":
                        self.assertNotIn("본인 발언\"", json.dumps(q["attribution"], ensure_ascii=False))
                        self.assertFalse(q["attribution"].endswith(" 본인 발언"), (it["card_id"], q))

    def test_dennis_participant_records_not_investor(self):
        pe = P.to_prompt_evidence(_ctx("dennis", self._all_exposed("dennis")), quote_policy="all")
        for it in pe["items"]:
            for q in it["key_quotes"]:
                if "faith" in q["doc_id"] or "turtle" in q["doc_id"]:
                    self.assertNotEqual(q["basis"], "investor_statement", q)
                    self.assertIn("본인 발언으로 소개하지 않음", q["attribution"])

    def test_restricted_quotes_omitted_summary_kept(self):
        for p in PERSONAS:
            exposed = self._all_exposed(p)
            pe = P.to_prompt_evidence(_ctx(p, exposed), quote_policy="omit_restricted")
            for it in pe["items"]:
                for q in it["key_quotes"]:
                    self.assertNotEqual(q["external_llm"], "restricted")
            self.assertEqual(len(pe["items"]), len(exposed))                       # 카드는 남고 인용만 빠짐
            for o in pe["omitted"]:
                self.assertEqual(o["external_llm"], "restricted")

    def test_text_budget_whole_items(self):
        pe = P.to_prompt_evidence(_ctx("buffett", self._all_exposed("buffett")), quote_policy="all")
        full = P.to_text(pe)
        small = P.to_text(pe, max_chars=len(full["text"]) // 3)
        self.assertTrue(small["skipped"])
        self.assertLessEqual(len(small["text"]), len(full["text"]) // 3)
        for eid in small["included"]:
            self.assertIn(f"[{eid}]", small["text"])
        for eid in small["skipped"]:
            self.assertNotIn(f"[{eid}]", small["text"])
        tok = P.to_text(pe, max_tokens=300)
        self.assertLessEqual(tok["est_tokens"], 300)


    def test_summary_only_mode(self):
        """card_detail='summary'(결정 036): 제목·요약·근거 성격만. 요약 없는 카드는 주장 문장으로 대신."""
        for p in PERSONAS:
            exposed = self._all_exposed(p)
            pe = P.to_prompt_evidence(_ctx(p, exposed), card_detail="summary", terms={})
            self.assertEqual(len(pe["items"]), len(exposed))
            self.assertEqual(pe["card_detail"], "summary")
            for it, card in zip(pe["items"], exposed):
                self.assertEqual((it["claims"], it["key_quotes"], it["sources"]), ([], [], []))
                self.assertTrue(it["summary"])
                if card["summary_ko"]:
                    self.assertEqual((it["summary"], it["summary_source"]), (card["summary_ko"], "team_summary"))
                else:
                    self.assertEqual(it["summary_source"], "claims")
                    self.assertEqual(it["summary"], " ".join(c["text_ko"] for c in card["claims"]))
                t = P.item_text(it)
                self.assertEqual(len(t.splitlines()), 3)
                self.assertTrue(t.splitlines()[2].startswith("근거 성격: "))
                # 첫 줄에 투자자 이름. 근거 성격 줄은 라벨 나열(개수 표시는 데이터로만 — 결정 040에서 되돌림)
                bc = it["basis_counts"]
                self.assertEqual(sum(x["n"] for x in bc), len(card["claims"]))
                self.assertIn(it["investor_name"], t.splitlines()[0])
                self.assertEqual(t.splitlines()[2], "근거 성격: " + " · ".join(it["basis_labels"]))
        with self.assertRaises(ValueError):
            P.to_prompt_evidence(_ctx("buffett"), card_detail="nope", terms={})
        n = sum(1 for p in PERSONAS for c in self.cards[p] if c["summary_ko"] is None)
        self.assertEqual(n, 3)

    def test_basis_summary_format(self):
        c = lambda *bs: [{"basis": b} for b in bs]
        S = lambda *bs: P.basis_summary(P.basis_counts(c(*bs)))
        self.assertEqual(S("investor_statement", "team_inference", "investor_statement", "investor_statement",
                           "investor_statement"), "주로 투자자 직접 발언 4/5 · 팀·AI 종합 해석(투자자 발언 아님) 1/5")
        self.assertEqual(S("investor_statement", "investor_statement"), "모두 투자자 직접 발언 2/2")
        self.assertEqual(S("team_inference", "investor_statement"),
                         "같은 비중: 투자자 직접 발언 1/2 · 팀·AI 종합 해석(투자자 발언 아님) 1/2")
        self.assertEqual(S(), "")


if __name__ == "__main__":
    unittest.main()
