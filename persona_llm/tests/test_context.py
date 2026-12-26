"""Context Builder v1 · 공통화(A) · 스키마 1.1(B)의 모델 없는 단위 테스트.

실행: python -m unittest tests.test_context -v
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests._devdata import needs  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrieval.context import (CharCounter, ContextPackage, EvidenceFormatter, PromptTemplate, analyze_query,  # noqa: E402
                               build_context, jaccard, render, retrieve, shingles)
from retrieval.filters import infer_filters, letter_years  # noqa: E402
from retrieval.personas import derive_attribution, persona, retrieval_settings  # noqa: E402
from retrieval.search import Retriever  # noqa: E402
from retrieval.store import NumpyVectorStore  # noqa: E402

# 합성 문장(원문 인용 아님, 2026-12-04 공유본 준비)
TEXT = ("Our plan is to own durable companies at reasonable prices. " * 8).strip()
DOC = "Value and price are measured on different days. " * 20


def row(cid, doc="buffett_letter_1990", s=0, e=100, fy=1990, speaker="buffett", text=None, h="h1", title=None):
    return {"chunk_id": cid, "doc_id": doc, "title": title or doc, "doc_type": "shareholder_letter", "fiscal_year": fy,
            "speaker": speaker, "char_start": s, "char_end": e, "extract_hash": h,
            "text": text if text is not None else DOC[s:e]}


def res(rows, scores=None):
    out = []
    for i, r in enumerate(rows, 1):
        out.append({"rank": i, "row": r, "dense_rank": i, "rerank_score": (scores or [None] * len(rows))[i - 1]})
    return {"results": out, "filter_mode": "none", "filters": {}, "k": len(rows), "rerank": {}, "index_run_id": "t"}


def pkg(q, rows, scores=None, **opts):
    return build_context(q, res(rows, scores), "buffett", opts, doc_meta={})


class CommonizeTest(unittest.TestCase):
    """(A) 공통화: 버핏 동작 동일 + 새 투자자 기본 동작."""

    def test_year_patterns_same_as_before(self):
        old_ko = r"((?:19|20)\d{2})\s*년(?:도)?\s*(?:의\s*)?(?:주주\s*)?(?:서한|편지|연례\s*서한)"
        old_en = (r"\b((?:19|20)\d{2})\s+(?:annual\s+)?(?:letter|shareholder letter)\b|"
                  r"\bletter\s+(?:for|of)\s+((?:19|20)\d{2})\b")
        p = retrieval_settings(persona("buffett"))["year_doc_patterns"]
        self.assertEqual((p["ko"], p["en"]), (old_ko, old_en))
        self.assertEqual(letter_years("1988년 주주서한", persona("buffett")), [1988])

    def test_single_speaker_persona_no_speaker_q_no_year(self):
        d = persona("dalio")
        q = "2026년 편지에서 달리오는 금을 어떻게 평가했나요?"
        self.assertEqual(infer_filters(q, "year+speaker_q", d), {})            # 화자 1명 → speaker_q 없음, 연도 필터 꺼짐
        self.assertEqual(infer_filters(q, "speaker", d), {"speakers": ["dalio"]})   # 명시 모드는 그대로
        self.assertEqual(infer_filters("1988년 주주서한에서 버핏은 무엇을 설명했나요?", "year+speaker_q", persona("buffett")),
                         {"fiscal_years": [1988], "speakers": ["buffett"]})

    @needs('data/manifest/buffett_extract_rules.json')
    def test_inbox_rules_from_rules_file(self):
        from collector.manifest import load_extract_rules
        from collector.verify import inbox_rules
        self.assertEqual(inbox_rules(load_extract_rules("buffett")),
                         {"encoding": "cp1252", "title_year": True, "count_terms": ["Munger"]})
        self.assertEqual(inbox_rules({}), {"encoding": "utf-8", "title_year": False, "count_terms": []})

    def test_persona_manifest_default(self):
        from collector.manifest import persona_paths
        self.assertTrue(str(persona_paths("buffett")["manifest"]).endswith("buffett_manifest.json"))
        self.assertTrue(str(persona_paths("dalio")["manifest"]).endswith("dalio_manifest.json"))

    @needs('data/manifest/buffett_extract_rules.json')
    def test_signature_regex_same_as_before(self):
        from extractor.inspect_pdf import signature_patterns
        rules = json.loads((ROOT / "data/manifest/buffett_extract_rules.json").read_text(encoding="utf-8"))
        sig = signature_patterns(rules["defaults"]["signature_names"])
        self.assertEqual(sig["buffett"].pattern, r"Warren\s+E\.\s+Buffett")
        self.assertEqual(sig["munger"].pattern, r"Charles\s+T\.\s+Munger")

    def test_save_metadata_keeps_other_persona_order(self):
        from collector.store import save_metadata
        recs = {"buffett_b": {"doc_id": "buffett_b", "persona_id": "buffett"},
                "buffett_a": {"doc_id": "buffett_a", "persona_id": "buffett"},
                "dalio_x": {"doc_id": "dalio_x", "persona_id": "dalio"}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.jsonl"
            save_metadata(recs, ["dalio_x"], p)
            self.assertEqual([json.loads(x)["doc_id"] for x in p.read_text().splitlines()], ["buffett_b", "buffett_a", "dalio_x"])
            one = {k: v for k, v in recs.items() if k.startswith("buffett")}
            save_metadata(one, ["buffett_a", "buffett_b"], p)                     # 한 투자자만: 이전 동작(manifest 순서)
            self.assertEqual([json.loads(x)["doc_id"] for x in p.read_text().splitlines()], ["buffett_a", "buffett_b"])


class SchemaTest(unittest.TestCase):
    """(B) 스키마 1.1."""

    def test_derive_attribution_buffett(self):
        b = persona("buffett")
        self.assertEqual(derive_attribution("buffett", b), "self")
        self.assertEqual(derive_attribution("munger", b), "other_person")
        self.assertEqual(derive_attribution("graham", b), "other_person")
        self.assertEqual(derive_attribution(None, b), "unknown")
        self.assertEqual(derive_attribution("someone", b), "unknown")
        self.assertEqual(derive_attribution("interviewer", b), "interviewer")

    def test_derive_attribution_new_persona(self):
        d = persona("dalio")
        self.assertEqual(derive_attribution("dalio", d), "self")
        self.assertEqual(derive_attribution("bridgewater", d), "institution")
        self.assertEqual(derive_attribution(None, d, "institution"), "institution")   # 화자 모름 → 문서 attribution

    @needs('data/manifest/burry_manifest.json')
    def test_manifest_1_1_validation(self):
        from collector.manifest import ManifestError, load_manifest, validate_manifest
        for p in ("dalio", "burry", "buffett"):
            load_manifest(ROOT / f"data/manifest/{p}_manifest.json")
        m = json.loads((ROOT / "data/manifest/burry_manifest.json").read_text(encoding="utf-8"))
        m["documents"][0]["attribution"] = "firm_authored"
        with self.assertRaises(ManifestError):
            validate_manifest(m)


class DedupTest(unittest.TestCase):
    def test_same_doc_overlap_merged_text_exact(self):
        p = pkg("질문", [row("a:c1", s=0, e=120), row("a:c2", s=100, e=220)])
        self.assertEqual(len(p.evidence), 1)
        e = p.evidence[0]
        self.assertEqual((e.char_start, e.char_end, e.text), (0, 220, DOC[0:220]))
        self.assertEqual(e.chunk_ids, ["a:c1", "a:c2"])

    def test_same_doc_gap_or_other_speaker_not_merged(self):
        self.assertEqual(len(pkg("질문", [row("a:c1", s=0, e=100), row("a:c3", s=150, e=250)]).evidence), 2)
        self.assertEqual(len(pkg("질문", [row("a:c1", s=0, e=100), row("a:c2", s=90, e=200, speaker="munger")]).evidence), 2)

    def test_near_duplicate_same_year_merged_also_in_kept(self):
        rows = [row("x:c1", doc="buffett_letter_1996", fy=1996, text=TEXT, h="h1"),
                row("om:c1", doc="buffett_owners_manual_1996", fy=1996, text=TEXT + " ", h="h2")]
        p = pkg("버핏은 어떤 기업을 사려 하나요?", rows)
        self.assertEqual(len(p.evidence), 1)
        self.assertEqual(p.evidence[0].chunk_id, "x:c1")                           # 질문에 연도 없음 → 순위 높은 쪽
        self.assertEqual(p.evidence[0].also_in[0]["doc_id"], "buffett_owners_manual_1996")

    def test_near_duplicate_different_years_kept_by_default(self):
        rows = [row("a:c1", doc="buffett_letter_1996", fy=1996, text=TEXT, h="h1"),
                row("b:c1", doc="buffett_letter_2014", fy=2014, text=TEXT, h="h2")]
        self.assertEqual(len(pkg("버핏은 어떤 기업을 사려 하나요?", rows).evidence), 2)

    def test_near_duplicate_cross_year_option_picks_question_year_not_oldest(self):
        rows = [row("a:c1", doc="buffett_letter_1996", fy=1996, text=TEXT, h="h1"),
                row("b:c1", doc="buffett_letter_2014", fy=2014, text=TEXT, h="h2")]
        p = pkg("2013년쯤 버핏은 어떤 기업을 사려 했나요?", rows, keep_cross_year_duplicates_default=False)
        self.assertEqual(len(p.evidence), 1)
        self.assertEqual(p.evidence[0].fiscal_year, 2014)                          # 질문 연도에 가까운 쪽(가장 오래된 것 아님)
        self.assertEqual(p.evidence[0].rank, 1)                                     # 위치는 묶음 중 가장 높은 순위
        self.assertEqual([a["fiscal_year"] for a in p.evidence[0].also_in], [1996])  # 다른 시기 정보 보존
        p2 = pkg("버핏은 어떤 기업을 사려 했나요?", rows, keep_cross_year_duplicates_default=False)
        self.assertEqual(p2.evidence[0].fiscal_year, 1996)                         # 연도 없음 → 순위 높은 쪽

    def test_comparative_question_never_merges(self):
        rows = [row("a:c1", doc="buffett_letter_1996", fy=1996, text=TEXT, h="h1"),
                row("b:c1", doc="buffett_owners_manual_1996", fy=1996, text=TEXT, h="h2")]
        for q in ("1992년과 2023년 사이 기대가 어떻게 바뀌었나요?", "How did his view change?", "이전과 비교하면?"):
            self.assertTrue(analyze_query(q, persona("buffett"))["comparative"], q)
            self.assertEqual(len(pkg(q, rows, keep_cross_year_duplicates_default=False).evidence), 2, q)

    def test_similar_but_different_not_merged(self):
        a = TEXT
        b = TEXT.replace("durable companies at reasonable prices", "reasonable companies at durable prices")
        self.assertLess(jaccard(shingles(a), shingles(b)), 0.9)
        rows = [row("a:c1", doc="d1", fy=1996, text=a, h="h1"), row("b:c1", doc="d2", fy=1996, text=b, h="h2")]
        self.assertEqual(len(pkg("질문", rows).evidence), 2)


class BudgetConfidenceTest(unittest.TestCase):
    def test_budget_drops_and_records(self):
        rows = [row(f"d{i}:c1", doc=f"d{i}", fy=1990 + i, s=0, e=900, h=f"h{i}") for i in range(5)]
        self.assertEqual(pkg("질문", rows).dropped["budget"], [])                 # 결정 026: 예산 없으면 자르지 않음
        p = pkg("질문", rows, max_evidence_tokens=700)
        self.assertFalse(p.budget["over_budget"])
        self.assertLessEqual(p.budget["evidence_tokens_used"], p.budget["max_evidence_tokens"])
        self.assertTrue(p.dropped["budget"])
        self.assertEqual(len(p.evidence) + len(p.dropped["budget"]), 5)
        self.assertEqual([e.evidence_id for e in p.evidence], [f"E{i}" for i in range(1, len(p.evidence) + 1)])
        c = pkg("질문", rows, max_evidence_chars=2000)
        self.assertLessEqual(c.budget["evidence_chars_used"], 2000)
        self.assertTrue(c.dropped["budget"])
        for legacy in ({"model_context_tokens": 2000}, {"answer_reserve_tokens": 500}):
            with self.assertRaises(ValueError):
                pkg("질문", rows, **legacy)

    def test_counter_swappable(self):
        class Words:
            name = "words"

            def count(self, t):
                return len(t.split())
        p = build_context("질문", res([row("a:c1")]), "buffett", counter=Words(), doc_meta={})
        self.assertEqual(p.budget["counter"], "words")
        self.assertEqual(CharCounter(4).count("abcdefgh"), 2)

    def test_confidence_is_reference_only(self):
        rows = [row("a:c1"), row("b:c1", doc="d2", h="h2", text=TEXT)]          # 서로 다른 문장(중복 아님)
        low = pkg("질문", rows, [0.001, 0.0005], confidence_bands={"high": 0.6, "medium": 0.05})
        self.assertEqual(low.retrieval_confidence["level"], "low")
        self.assertEqual(len(low.evidence), 2)                                      # 낮아도 근거를 막지 않음
        self.assertEqual(low.coverage, "not_assessed")
        self.assertEqual(pkg("질문", rows, [0.9, 0.1], confidence_bands={"high": 0.6, "medium": 0.05})
                         .retrieval_confidence["level"], "high")
        self.assertEqual(pkg("질문", rows, confidence_bands=None).retrieval_confidence["level"], "not_available")
        # 구간 미설정({} — None은 '설정값 사용'이라 2026-12-02 설정된 구간이 적용됨)
        self.assertEqual(pkg("질문", rows, [0.5, 0.1], confidence_bands={}).retrieval_confidence["level"], "not_calibrated")
        self.assertEqual(pkg("질문", rows, [0.5, 0.1]).retrieval_confidence["level"], "medium")   # 설정값(0.6 / 0.05)

    def test_no_results(self):
        p = pkg("질문", [])
        self.assertEqual((p.coverage, p.evidence), ("no_evidence", []))
        self.assertEqual(render(p), "[근거]\n(없음)\n\n[질문]\n질문\n")              # 지시문 없이 비어 있음만 표시


class RenderTest(unittest.TestCase):
    def test_render_preview_without_instructions(self):
        """결정 026: render는 근거 미리보기(근거 목록 + 질문)만. 답변 지시문·정책 문구는 없다."""
        rows = [row("a:c1"), row("m:c1", doc="buffett_letter_2014", fy=2014, speaker="munger", h="h2")]
        p = pkg("버핏은 무엇을 강조했나요?", rows)
        s = render(p)
        self.assertTrue(s.startswith("[근거]\n[E1]"))
        self.assertIn("투자자 본인 발언", s)
        self.assertIn("다른 인물의 글·발언 (munger)", s)
        for instruction in ("AI 해석", "매수·매도 권유", "교육용 도우미", "규칙"):
            self.assertNotIn(instruction, s)
        self.assertTrue(s.rstrip().endswith("버핏은 무엇을 강조했나요?"))
        self.assertIs(PromptTemplate, EvidenceFormatter)                           # 이전 이름 호환
        json.dumps(p.to_dict(), ensure_ascii=False)                                  # 패키지는 JSON으로 직렬화 가능
        import retrieval.context as C
        self.assertFalse(hasattr(C, "generate"))                                   # 생성 stub 없음(LLM 연동은 RAG 밖)

    def test_stored_rows_without_attribution_derived(self):
        r = row("g:c1", speaker="graham")
        self.assertNotIn("attribution", r)
        self.assertEqual(pkg("질문", [r]).evidence[0].attribution, "other_person")


class RetrieveTest(unittest.TestCase):
    def test_retrieve_matches_search_path(self):
        """retrieve()가 Retriever.search + 저장 점수 재정렬과 같은 상위 k를 내는지(모델 없음)."""
        from tests.test_rerank import make_retriever
        r = make_retriever()
        for x in r.store.rows:
            x.update({"doc_id": x["chunk_id"], "char_start": 0, "char_end": 6, "extract_hash": "h", "speaker": "buffett"})
        q = "질문"
        dense = r.search([q], 30)[0]
        scores = {h.row["chunk_id"]: float(i % 7) for i, h in enumerate(dense)}
        out = retrieve(q, "buffett", {"k": 5, "filter_mode": "none", "rerank_top_n": 30}, retriever=r, scores=scores)
        from retrieval.rerank import reorder
        want = reorder([{"rank": h.rank, "score": h.score, "chunk_id": h.row["chunk_id"]} for h in dense], scores, 30)[:5]
        self.assertEqual([c["chunk_id"] for c in out["results"]], [c["chunk_id"] for c in want])
        p = build_context(q, out, "buffett", doc_meta={})
        self.assertEqual(p.retrieval["rerank"]["score_source"], "scores")
        nr = retrieve(q, "buffett", {"k": 5, "filter_mode": "none", "rerank": False}, retriever=r)
        self.assertEqual([c["chunk_id"] for c in nr["results"]], [h.row["chunk_id"] for h in dense[:5]])


if __name__ == "__main__":
    unittest.main()
