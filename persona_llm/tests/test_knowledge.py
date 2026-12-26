"""지식 카드 형식·검증기 테스트 (결정 028, 2026-12-07 결정 033 간결 카드). 모델 불필요."""
import unittest
from pathlib import Path

from knowledge.schema import (CARD_KEYS, CLAIM_BASES, CLAIM_KEYS, PrimaryResolver, read_cards, registry,
                              source_display, validate_card, validate_persona, validate_registry)

from tests._devdata import needs  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
PERSONAS = ("buffett", "dalio", "burry", "wood", "dennis", "asness")


def _reg():
    return {"sources": {
        "team_x": {"persona_ids": ["buffett"], "source_type": "team_research", "content_kind": "team_research"},
        "news_a": {"persona_ids": ["buffett"], "source_type": "news", "content_kind": "reporting",
                   "content_checked_at": "2026-12-04", "derived_from": []},
        "news_b_copy_of_a": {"persona_ids": ["buffett"], "source_type": "news", "content_kind": "reporting",
                             "content_checked_at": "2026-12-04", "derived_from": ["news_a"]},
        "news_c": {"persona_ids": ["buffett"], "source_type": "news", "content_kind": "reporting",
                   "content_checked_at": "2026-12-04", "derived_from": []},
        "own_unchecked": {"persona_ids": ["buffett"], "source_type": "interview_transcript",
                          "content_kind": "investor_own_words", "content_checked_at": None},
        "own_checked": {"persona_ids": ["buffett"], "source_type": "interview_transcript",
                        "content_kind": "investor_own_words", "content_checked_at": "2026-12-04"},
    }}


def _card(**claim):
    """팀 해석(partial) 주장 1개 — 팀 조사 문서 + 확인된 기사 근거."""
    c = {"claim_id": "c1", "text_ko": "주장", "claim_basis": "team_inference", "support_status": "partial",
         "evidence": [{"sid": "S1", "locator": "4-1#1"}, {"sid": "S2"}]}
    c.update(claim)
    return {"card_id": "buffett.philosophy.test", "persona_id": "buffett", "card_type": "philosophy", "title_ko": "시험",
            "summary_ko": "요약", "claims": [c],
            "sources": [{"sid": "S1", "ref": {"kind": "secondary", "source_id": "team_x"}},
                        {"sid": "S2", "ref": {"kind": "secondary", "source_id": "news_a"}}],
            "aliases": [], "tags": [], "related": []}


def _rules(card, reg=None, resolver=None):
    return {i["rule"] for i in validate_card(card, persona_id="buffett", reg=reg or _reg(), resolver=resolver)
            if i["level"] == "error"}


def _add_source(card, sid, source_id):
    card["sources"].append({"sid": sid, "ref": {"kind": "secondary", "source_id": source_id}})
    card["claims"][0]["evidence"].append({"sid": sid})


class SchemaRulesTest(unittest.TestCase):
    def test_minimal_card_ok(self):
        self.assertEqual(_rules(_card()), set())

    def test_review_fields_not_allowed(self):
        """검수 기록·작성 메모는 카드에 두지 않는다(결정 033)."""
        for k in ("review_status", "ai_review", "auto_check", "notes", "summary_claims", "schema", "origin"):
            c = _card()
            c[k] = None
            self.assertIn("unknown_key", _rules(c), k)
        for k in ("claude_check", "ai_check", "auto_check", "note", "interpreter_type", "summarizes"):
            c = _card()
            c["claims"][0][k] = None
            self.assertIn("unknown_key", _rules(c), k)
        c = _card()
        c["claims"][0]["evidence"][0]["note"] = "메모"
        self.assertIn("evidence", _rules(c))

    def test_only_usable_statuses(self):
        for st in ("unchecked", "unsupported", "conflicting"):
            self.assertIn("support_status", _rules(_card(support_status=st)), st)
        self.assertIn("no_claims", _rules(dict(_card(), claims=[], sources=[])))

    def test_inference_never_supported(self):
        self.assertIn("inference_supported", _rules(_card(support_status="supported")))

    def test_team_research_alone_cannot_support(self):
        c = _card()
        c["claims"][0]["evidence"] = [{"sid": "S1"}]
        c["sources"] = c["sources"][:1]
        self.assertIn("team_only_support", _rules(c))

    def test_unused_source_and_related(self):
        c = _card()
        _add_source(c, "S3", "news_c")
        c["claims"][0]["evidence"].pop()
        self.assertIn("unused_source", _rules(c))
        c = _card()
        c["related"] = ["buffett.case.nope"]
        self.assertIn("related", {i["rule"] for i in validate_card(c, persona_id="buffett", reg=_reg(), resolver=None,
                                                                   all_card_ids={c["card_id"]})})

    def test_investor_statement_needs_checked_own_words(self):
        res = PrimaryResolver()
        c = _card(claim_basis="investor_statement", support_status="supported")
        c["sources"][1]["ref"]["source_id"] = "own_unchecked"
        self.assertIn("basis_support", _rules(c, resolver=res))   # 내용 확인(content_checked_at) 안 된 자료로는 supported 불가
        c["sources"][1]["ref"]["source_id"] = "own_checked"
        c["sources"] = [dict(s, **source_display(s["ref"], _reg(), res)) for s in c["sources"]]
        self.assertNotIn("basis_support", _rules(c, resolver=res))

    def test_popular_needs_two_independent_roots(self):
        res = PrimaryResolver()

        def run(ids):
            c = _card(claim_basis="popular_characterization", support_status="supported")
            c["sources"][1]["ref"]["source_id"] = ids[0]
            _add_source(c, "S3", ids[1])
            return _rules(c, resolver=res)
        self.assertIn("basis_support", run(["news_a", "news_b_copy_of_a"]))   # 같은 뿌리 → 1개로 셈
        self.assertNotIn("basis_support", run(["news_a", "news_c"]))

    def test_duplicate_source_in_card(self):
        c = _card()
        _add_source(c, "S3", "team_x")
        self.assertIn("ref_dup", _rules(c))

    def test_constants(self):
        self.assertEqual(len(CLAIM_BASES), 8)          # unverified_fact(미확인 사실)은 노출 대상이 아니라 뺌
        self.assertEqual(CARD_KEYS, ("card_id", "persona_id", "card_type", "title_ko", "title_en", "summary_ko", "claims",
                                     "sources", "aliases", "tags", "related"))
        self.assertEqual(CLAIM_KEYS, ("claim_id", "text_ko", "claim_basis", "support_status", "applies_period", "evidence"))


@needs('data/extracted')
class PrimaryRefTest(unittest.TestCase):
    def setUp(self):
        self.res = PrimaryResolver()
        self.doc = self.res.doc("buffett_letter_2007")
        a = 16209                       # 원문 문장을 코드에 두지 않고 추출 텍스트의 위치로 구간을 잡음(공유본 인용 제거)
        q = self.doc.text[a:a + 61]
        self.ref = {"kind": "primary", "doc_id": "buffett_letter_2007", "char_start": a, "char_end": a + len(q), "quote": q}

    def _errs(self, ref, display=True, **claim):
        c = _card(**claim)
        s = {"sid": "S3", "ref": ref}
        if display:
            try:
                s.update(source_display(ref, _reg(), self.res))
            except Exception:
                pass
        c["sources"].append(s)
        c["claims"][0]["evidence"].append({"sid": "S3"})
        return _rules(c, resolver=self.res)

    def test_valid_primary_supports_investor_statement(self):
        self.assertEqual(self._errs(self.ref, claim_basis="investor_statement", support_status="supported"), set())

    def test_quote_span_display_checked(self):
        self.assertIn("quote", self._errs(dict(self.ref, quote="something else")))
        self.assertIn("span", self._errs(dict(self.ref, char_end=10 ** 9), display=False))
        self.assertIn("primary_ref", self._errs(dict(self.ref, extract_hash="0" * 64)))   # 추출 해시는 카드에 두지 않음
        self.assertIn("display", self._errs(self.ref, display=False))                       # 표시 필드가 메타데이터와 다름

    def test_institution_span_cannot_back_investor_statement(self):
        d = self.res.doc("dalio_report_all_weather_story")
        a = 19160                       # 기관(Bridgewater) 문서의 한 문장 위치
        q = d.text[a:a + 66]
        ref = {"kind": "primary", "doc_id": d.doc_id, "char_start": a, "char_end": a + len(q), "quote": q}
        self.assertIn("basis_support", self._errs(ref, claim_basis="investor_statement", support_status="supported"))
        self.assertNotIn("basis_support", self._errs(ref, claim_basis="institutional_view",
                                                     support_status="supported"))

    def test_self_letter_in_filing_counts_as_statement(self):
        d = self.res.doc("burry_filing_gamestop_13d_2020")
        a = 292                         # 13D 첨부 서한의 한 문장 위치
        q = d.text[a:a + 58]
        self.assertTrue({"regulatory_filing", "investor_statement"} <= self.res.span_info_types(d.doc_id, a, a + len(q)))


@needs('data/extracted', 'data/manifest/secondary_sources.json', *[f"data/knowledge/{p}.jsonl" for p in PERSONAS])
class DataFilesTest(unittest.TestCase):
    """저장된 카드 6인·등록부가 검증을 통과하는지(회귀)."""

    def test_registry_valid(self):
        reg = registry()
        self.assertEqual([i for i in validate_registry(reg) if i["level"] == "error"], [])
        for p in PERSONAS:
            self.assertIn(f"team_research_{p}_v0_1", reg["sources"])

    def test_cards_valid(self):
        res, reg = PrimaryResolver(), registry()
        all_ids = {c["card_id"] for p in PERSONAS for c in read_cards(p)}
        for p in PERSONAS:
            cards = read_cards(p)
            self.assertGreaterEqual(len(cards), 9, p)
            errs = [i for i in validate_persona(p, cards=cards, reg=reg, resolver=res, all_card_ids=all_ids)
                    if i["level"] == "error"]
            self.assertEqual(errs, [], p)
            for c in cards:                                  # 필드 순서 고정(읽기 쉬운 순서)
                self.assertEqual(list(c), [k for k in CARD_KEYS if k in c], c["card_id"])
                for cl in c["claims"]:
                    self.assertEqual(list(cl), [k for k in CLAIM_KEYS if k in cl], (c["card_id"], cl["claim_id"]))


if __name__ == "__main__":
    unittest.main()
