"""간결 카드(2026-12-07 결정 033) 테스트 — 실제 카드 파일(data/knowledge)을 쓴다. 모델·인덱스 불필요.
- 재검수 안전장치: 카드 내용이 검수 통과 당시 지문(tests/fixtures/card_fingerprints.json)과 같아야 한다.
- 삭제한 카드(제외 14 + 폐기 3)는 파일·연관 카드 어디에도 없다.
- 데니스 본인 발언과 터틀 참가자(커티스 페이스) 기록이 근거 성격·출처 화자로 구분된다.
- 버리 Scion 카드는 SEC 등록 종료 사실과 그 출처만 남는다."""
import json
import unittest

from knowledge.index import PERSONAS
from knowledge.schema import FINGERPRINTS_PATH, card_fingerprint, read_cards, read_fingerprints
from tests._devdata import needs

PATHS = [f"data/knowledge/{p}.jsonl" for p in PERSONAS]

DELETED = {  # 2026-12-07 RAG 담당 지시로 삭제 — Claude AI 검수 exclude 14장 + deprecated 3장(이력은 Git)
    "dalio.case.cash_is_trash_reversal_2022", "dalio.case.gold_bitcoin_2025", "dalio.failure.covid_2020",
    "burry.failure.scion_closure_2025", "burry.process.core_strategies", "burry.philosophy.assets_and_avoidance",
    "burry.philosophy.holding_concentration_benchmark",
    "wood.case.zillow_2021", "wood.case.roku_2024", "wood.case.coinbase_2025", "wood.case.arkg_genomics_2020",
    "wood.case.zoom_2022", "wood.failure.roku_fy2024_loss", "wood.failure.coinbase_2022", "wood.failure.teladoc_2022",
    "wood.philosophy.no_fixed_avoidance", "wood.criterion.benchmark_difference",
}
COUNTS = {"buffett": 22, "dalio": 20, "burry": 30, "wood": 23, "dennis": 11, "asness": 9}   # 6인 노출 115장(12-08 보충 3장, 퀀트 보강 데니스 1장 포함)


@needs(*PATHS, str(FINGERPRINTS_PATH.relative_to(FINGERPRINTS_PATH.parents[2])))
class CardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = {p: read_cards(p) for p in PERSONAS}
        cls.by = {c["card_id"]: c for p in PERSONAS for c in cls.cards[p]}

    def test_counts(self):
        self.assertEqual({p: len(v) for p, v in self.cards.items()}, COUNTS)

    def test_reviewed_fingerprints(self):
        """카드를 고치면 실패 — 고친 카드·주장을 다시 검수한 뒤 python -m knowledge.validate --persona all --record-review"""
        fp = read_fingerprints()
        self.assertEqual(set(fp), set(self.by), "검수 지문 목록과 카드 목록이 다름")
        changed = [cid for cid, c in self.by.items() if card_fingerprint(c) != fp[cid]]
        self.assertEqual(changed, [], "검수 후 내용이 바뀐 카드 — 재검수 필요")

    def test_deleted_cards_absent(self):
        blob = json.dumps(self.cards, ensure_ascii=False)
        for cid in DELETED:
            self.assertNotIn(cid, self.by)
            self.assertNotIn(f'"{cid}"', blob)                               # related 등 어디에도
            self.assertNotIn(f'"{cid.split(".", 1)[1]}"', blob)
        for c in self.by.values():
            for r in c["related"]:
                self.assertIn(r, self.by, (c["card_id"], r))

    def test_scion_only_registration_fact(self):
        c = self.by["burry.case.scion_deregistration_2025"]
        self.assertEqual([x["claim_id"] for x in c["claims"]], ["c1"])
        blob = json.dumps(c, ensure_ascii=False)
        for w in ("Cassandra", "뉴스레터", "운용 종료\"", "공시 한계"):             # 청산·운용 종료는 "기록에 없다"는 한계 문장으로만
            self.assertNotIn(w, blob)
        s1 = c["sources"][0]
        self.assertEqual(s1["ref"]["source_id"], "burry_iapd_scion_167772")
        self.assertIn("167772", s1["url"])
        self.assertEqual(s1["date"], "2025-11-10")

    def test_dennis_speaker_kept(self):
        """데니스 본인 발언(investor_statement)은 데니스가 말한 원문 구간에, 커티스 페이스 기록 구간은 본인 발언이 아닌 주장에만."""
        n_faith = n_self = 0
        for c in self.cards["dennis"]:
            src = {s["sid"]: s for s in c["sources"]}
            for cl in c["claims"]:
                for e in cl["evidence"]:
                    s = src[e["sid"]]
                    if s["ref"]["kind"] != "primary":
                        continue
                    if "curtis_faith" in s["speakers"]:
                        n_faith += 1
                        self.assertNotEqual(cl["claim_basis"], "investor_statement", (c["card_id"], cl["claim_id"]))
                        self.assertIn("Curtis Faith", s["title"])
                    if cl["claim_basis"] == "investor_statement":
                        n_self += 1
                        self.assertIn("dennis", s["speakers"], (c["card_id"], cl["claim_id"]))
        self.assertGreater(n_faith, 5)
        self.assertGreater(n_self, 3)

    def test_summary_null_only_where_dropped(self):
        """요약이 비노출 주장에 기대던 카드 3장은 요약 없음(새 요약은 검수 전이라 쓰지 않음)."""
        self.assertEqual(sorted(c["card_id"] for c in self.by.values() if c["summary_ko"] is None),
                         ["burry.case.dotcom_value_2000", "burry.case.greenspan_critique_2010",
                          "burry.philosophy.where_the_value_is_2001"])

    def test_no_investor_name_prefix(self):
        """결정 039: 제목을 투자자 이름으로 시작하지 않음(검증기 name_prefix 규칙). 요약은 시험 결과 역효과라 규칙에서 뺌."""
        from knowledge.schema import investor_name_prefix
        rx = investor_name_prefix()
        bad = [(cid, f) for cid, c in self.by.items() for f in ("title_ko", "title_en")
               if isinstance(c.get(f), str) and rx.match(c[f])]
        self.assertEqual(bad, [])
        self.assertTrue(rx.match("버핏은 …") and rx.match("Cathie Wood on …") and not rx.match("변동성은 …"))


if __name__ == "__main__":
    unittest.main()
