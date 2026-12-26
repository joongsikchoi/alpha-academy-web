"""여러 파일 원본(raw_parts)·part별 추출(extractor 1.6) 단위 테스트 (2026-12-03 밤).

- manifest raw_parts 검증(이름 중복·파일 이름 형식)
- 실제 등록 문서 3건(버리 SEC 첨부 서한): 재추출 결과가 저장된 extract_hash와 같은지(결정성),
  공시 서식 본문이 추출되지 않았는지, 편지지 주소가 빠졌는지, 서한 순서(C→D→E)
- part 원본 해시가 기록과 다르면 추출을 멈추는지
"""
import copy
import json
import unittest
from pathlib import Path

from collector.manifest import ManifestError, validate_manifest
from extractor.extract import load_rules, run_extraction
from retrieval.sources import current_extractions, document_meta

from tests._devdata import needs  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
TLRD, SCN, SC6 = "burry_filing_tlrd_13d_2019", "burry_filing_scion_capital_13da_2004", "burry_filing_scion_capital_13da_2004_ex99_6"

BASE = {"doc_id": TLRD, "persona_id": "burry", "source_type": "REGULATORY_FILING", "doc_type": "regulatory_filing",
        "title": "t", "author": "a", "source_url": "https://www.sec.gov/x.htm", "format": "html",
        "expected_content_type": "text/html", "language": "en", "enabled": True, "collection_method": "manual",
        "collection_method_reason": "r", "fiscal_year": None, "published_at": None, "available_at": None,
        "source_page_url": None, "version_label": None, "notes": None}


def _m(**extra):
    return {"schema_version": "1.1", "persona_id": "burry", "allowed_domains": ["sec.gov"],
            "documents": [{**copy.deepcopy(BASE), **extra}]}


class RawPartsManifestTest(unittest.TestCase):
    def test_valid(self):
        validate_manifest(_m(raw_parts=[{"part": "Exhibit C", "file": f"{TLRD}_ex99_c.html"},
                                        {"part": "Exhibit D", "file": f"{TLRD}_ex99_d.html"}]))

    def test_rejects(self):
        for parts in ([{"part": "A", "file": f"{TLRD}_a.html"}, {"part": "A", "file": f"{TLRD}_b.html"}],   # 이름 중복
                      [{"part": "A", "file": "other_doc_a.html"}],                                          # 다른 doc_id
                      [{"part": "A", "file": f"{TLRD}_a.pdf"}],                                              # 형식 다름
                      [{"part": "A", "file": f"sub/{TLRD}_a.html"}],                                         # 경로 포함
                      []):
            with self.assertRaises(ManifestError, msg=str(parts)):
                validate_manifest(_m(raw_parts=parts))


@needs('data/raw/burry', 'data/manifest/burry_extract_rules.json')
class PartsExtractionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_rules("burry")
        cls.meta = document_meta()
        cls.cur = current_extractions("burry")

    def test_deterministic_and_content(self):
        for d in (TLRD, SCN, SC6):
            res = run_extraction(self.meta[d], self.rules)
            self.assertEqual(res["extract_hash"], self.cur[d]["extract_hash"], d)
            self.assertNotIn("SCHEDULE 13D", res["text"], d)          # 공시 서식 본문은 추출 안 함
            self.assertNotIn("Stevens Creek", res["text"])             # 편지지 주소 제외
            self.assertNotIn("CC:", res["text"])                       # CC 명단 제외
        t = run_extraction(self.meta[TLRD], self.rules)["text"]
        self.assertLess(t.index("EXHIBIT C"), t.index("EXHIBIT D"))
        self.assertLess(t.index("EXHIBIT D"), t.index("EXHIBIT E"))
        self.assertEqual(t.count("Sincerely,"), 3)
        parts = [p["part"] for p in run_extraction(self.meta[TLRD], self.rules)["config"]["parts"]]
        self.assertEqual(parts, ["Exhibit C", "Exhibit D", "Exhibit E"])

    def test_part_hash_mismatch_stops(self):
        rec = copy.deepcopy(self.meta[TLRD])
        rec["raw_parts"][0]["content_hash"] = "0" * 64
        with self.assertRaises(ValueError):
            run_extraction(rec, self.rules)

    def test_missing_part_stops(self):
        rec = copy.deepcopy(self.meta[TLRD])
        rec["raw_parts"] = rec["raw_parts"][1:]
        with self.assertRaises(ValueError):
            run_extraction(rec, self.rules)


if __name__ == "__main__":
    unittest.main()
