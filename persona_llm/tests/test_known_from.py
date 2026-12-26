"""원문 문서 known_from 규칙(결정 035, 2026-12-07) — 실제 문서 메타데이터를 쓴다. 모델 불필요."""
import json
import unittest
from pathlib import Path

from knowledge.index import PERSONAS, claim_known_from, doc_known_from_info
from knowledge.schema import read_cards
from tests._devdata import needs

ROOT = Path(__file__).resolve().parents[1]


@needs("data/metadata/documents.jsonl", *[f"data/knowledge/{p}.jsonl" for p in PERSONAS])
class KnownFromTest(unittest.TestCase):
    def test_year_only_verified_does_not_override_exact_date(self):
        """확인된 날짜 '2026'(연도만)과 '2026-05-18'이 함께 있으면 5-18 — 이전에는 문자열 정렬로 2026-12-31이었다."""
        self.assertEqual(doc_known_from_info("dalio_substack_long_island_university_commencement"),
                         ("2026-05-18", "verified"))

    def test_verified_date_not_pushed_to_year_end(self):
        """연중 공개 글은 공개일 그대로(이전: 회계연도 말과 비교해 늦은 쪽)."""
        self.assertEqual(doc_known_from_info("burry_column_msn_20010328"), ("2001-03-28", "verified"))

    def test_year_only_document(self):
        self.assertEqual(doc_known_from_info("buffett_letter_2007"), ("2007-12-31", "fiscal_year_end"))

    def test_estimates_for_undated_docs(self):
        """결정 035 보완(2026-12-08): 날짜가 전혀 없는 문서만 추정 파일 값을 쓰고, 대조 못 한 달리오 5분 에세이는 미확인 유지."""
        self.assertEqual(doc_known_from_info("dennis_encyclopedia_wikipedia"), ("2026-12-05", "retrieved_at"))
        self.assertEqual(doc_known_from_info("dennis_profile_fia_hall_of_fame"), ("2026-12-05", "retrieved_at"))
        self.assertEqual(doc_known_from_info("buffett_owners_manual_1999"), ("1999-01-31", "estimated"))
        self.assertEqual(doc_known_from_info("buffett_owners_manual_pdf"), ("2018-02-24", "estimated"))
        self.assertEqual(doc_known_from_info("dalio_essay_countries_go_broke_5min"), (None, "date_unverified"))

    def test_estimates_only_for_docs_without_dates(self):
        """추정 파일에 든 문서는 확인된 날짜·회계연도가 없어야 한다(확인된 날짜를 추정으로 덮지 않음)."""
        est = json.loads((ROOT / "data/manifest/known_from_estimates.json").read_text(encoding="utf-8"))["documents"]
        rows = {d["doc_id"]: d for d in (json.loads(x) for x in
                (ROOT / "data/metadata/documents.jsonl").read_text(encoding="utf-8").splitlines() if x.strip())}
        for doc_id, e in est.items():
            d = rows[doc_id]
            self.assertIn(e["kind"], ("retrieved_at", "estimated"))
            self.assertTrue(e["basis"])
            self.assertFalse(d.get("fiscal_year"), doc_id)
            self.assertFalse([x for x in d.get("dates") or [] if x.get("status") == "verified" and x.get("value")], doc_id)

    def test_never_after_retrieval(self):
        rows = [json.loads(x) for x in (ROOT / "data/metadata/documents.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip()]
        for d in rows:
            kf, kind = doc_known_from_info(d["doc_id"])
            self.assertIn(kind, ("verified", "fiscal_year_end", "retrieved_at", "estimated", "date_unverified"))
            if kf and d.get("retrieved_at"):
                self.assertLessEqual(kf, d["retrieved_at"][:10], d["doc_id"])

    def test_current_cards_visible_today(self):
        """가장 늦은 수집일(2026-12-05) 기준으로 빠지는 카드 주장 없음(이전: 달리오 Substack 근거 주장들이 2026-12-31로 빠짐).
        2026-12-08 결정 035 보완 뒤로 위키백과·FIA 근거 데니스 주장은 수집일(12-05)부터 보이므로 기준일을 12-01 → 12-05로 옮김."""
        late = [(c["card_id"], cl["claim_id"]) for p in PERSONAS for c in read_cards(p) for cl in c["claims"]
                if (claim_known_from(c, cl)[0] or "") > "2026-12-05"]
        self.assertEqual(late, [])


if __name__ == "__main__":
    unittest.main()
