"""공시·기록 사례(13F·주주서한 표·SEC 등록 기록) 테스트(2026-12-05 저녁, 2026-12-07 간결 카드 반영).
- 삭제한 카드(제외·폐기 17장)와 비노출 내용 차단은 tests/test_cards.py.
- 공시 사례 카드의 노출 주장은 출처 추적 정보(등록 자료 제목·주소·공시 접수일·접수번호·위치 설명)를 함께 돌려준다.
- as_of: 그 날짜에 아직 공개되지 않았던 공시 주장은 빠지고, 남는 주장이 없으면 카드도 빠진다.
실제 카드 파일(data/knowledge)과 등록부를 쓴다 — 모델·인덱스 불필요."""
import unittest

from knowledge.index import PERSONAS, CardIndex, claim_known_from, eligible
from knowledge.schema import read_cards
from tests._devdata import needs

PATHS = [f"data/knowledge/{p}.jsonl" for p in PERSONAS] + ["data/manifest/secondary_sources.json"]

def _index(persona, cards):
    idx = CardIndex(persona, None, cards, None, {})
    idx._chunk_rows = {}
    return idx


def _hit(card_id):
    return {"card_id": card_id, "dense_rank": 1, "dense_score": 0.5, "rerank_score": None}


@needs(*PATHS)
class FilingCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = {p: {c["card_id"]: c for c in read_cards(p)} for p in PERSONAS}
        cls.idx = {p: _index(p, list(cls.cards[p].values())) for p in PERSONAS}

    def card(self, cid):
        return self.cards[cid.split(".")[0]][cid]

    def ev(self, cid, as_of=None):
        return self.idx[cid.split(".")[0]].evidence(_hit(cid), 1, as_of=as_of)

    def test_scion_registration_only(self):
        e = self.ev("burry.case.scion_deregistration_2025")
        self.assertEqual([c["claim_id"] for c in e["claims"]], ["c1"])      # 청산·사유·뉴스레터 주장은 삭제(등록 종료 사실만)
        src = e["claims"][0]["sources"][0]
        self.assertEqual(src["source_id"], "burry_iapd_scion_167772")
        self.assertIn("167772", src["url"])
        self.assertIn("Terminated", src["locator"])
        self.assertEqual(e["claims"][0]["known_from"], "2025-11-10")
        self.assertIsNotNone(e["summary_ko"])

    def test_option_rows_traceable(self):
        e = self.ev("burry.case.option_rows_13f")
        self.assertEqual([c["claim_id"] for c in e["claims"]], ["c1", "c2"])
        f1 = e["claims"][0]["sources"][0]["filing"]
        self.assertEqual((f1["form"], f1["filed"], f1["period_of_report"]), ("13F-HR", "2021-05-17", "2021-03-31"))
        self.assertIn("0001567619-21-010281", f1["accession"])
        self.assertIn("110,000", e["claims"][0]["text_ko"])
        self.assertIn("Call", e["claims"][0]["sources"][0]["locator"])

    def test_as_of_drops_unpublished_filings(self):
        cid = "burry.case.option_rows_13f"
        self.assertEqual(self.ev(cid, as_of="2021-04-30")["claims"], [])                 # 2021-05-17 접수 전
        e = self.ev(cid, as_of="2021-06-01")
        self.assertEqual([c["claim_id"] for c in e["claims"]], ["c1"])                   # 2025 공시 주장은 아직 없음
        self.assertIsNone(e["summary_ko"])                                               # 요약 근거 c2가 빠지면 요약도 없음
        self.assertEqual(e["claims"][0]["as_of_status"], "ok")
        tesla = self.card("burry.case.tesla_put_2021")
        self.assertEqual(claim_known_from(tesla, tesla["claims"][0]), ("2021-05-17", "filing"))
        lth = self.card("buffett.philosophy.long_term_holding")                         # 1951년 일을 1995년 서한에서 말한 주장
        c3 = next(c for c in lth["claims"] if c["claim_id"] == "c3")
        self.assertEqual(claim_known_from(lth, c3), ("1995-12-31", "primary"))

    def test_buffett_year_end_holdings(self):
        e = self.ev("buffett.case.year_end_holdings_2019_2021")
        self.assertEqual([c["claim_id"] for c in e["claims"]], ["c1", "c2"])
        self.assertTrue(all(s["kind"] == "primary" for s in e["claims"][0]["sources"]))
        self.assertEqual(len(e["linked_primary"]), 10)
        self.assertEqual(self.ev("buffett.case.year_end_holdings_2019_2021", as_of="2020-06-30")["claims"], [])


if __name__ == "__main__":
    unittest.main()


@needs("config/active_versions.json", *PATHS)
class CardsCitingTest(unittest.TestCase):
    """근거 문단 → 그 문단을 직접 인용하는 노출 카드(linked_cards, 2026-12-05). 모델 불필요(카드 인덱스 파일만)."""

    def test_holy_grail_cited_by_dalio_passage(self):
        c = CardIndex.load_active("dalio")
        ids = [x["card_id"] for x in c.cards_citing(["dalio_substack_investment_principles:c0008"])]
        self.assertIn("dalio.rule.holy_grail_15_bets", ids)

    def test_cites_only_card_claims(self):
        for p in PERSONAS:
            c = CardIndex.load_active(p)
            c._overlapping_chunks("x", 0, 0)                                    # 원문 Chunk 목록 로드
            all_chunks = [r["chunk_id"] for rows in c._chunk_rows.values() for r in rows]
            for x in c.cards_citing(all_chunks):
                card = c.cards[x["card_id"]]
                self.assertTrue(eligible(card), x["card_id"])
                self.assertLessEqual(set(x["claim_ids"]), {cl["claim_id"] for cl in card["claims"]}, x["card_id"])
        self.assertEqual(CardIndex.load_active("burry").cards_citing([]), [])
