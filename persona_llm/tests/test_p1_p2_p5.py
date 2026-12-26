"""P1(차트 잔여 block_overrides)·P2(결정 022 표시)·P5(B1 보정·검증 세트 동결) 단위 테스트 (2026-12-03)."""
import hashlib
import json
import unittest
from pathlib import Path

from collector.manifest import ManifestError, validate_manifest
from extractor.blocks import Block
from extractor.html_extract import apply_block_rules
from extractor.normalize import CharLog
from retrieval.context import PromptTemplate, chunk_content_origin, provenance_fields

from tests._devdata import needs  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def _blk(text, typ="table", page=5):
    return Block(typ, text.split("\n"), page, page)


class BlockOverrideTest(unittest.TestCase):
    def test_drop_retype_keep(self):
        blocks = [_blk("Tight\n3%"), _blk("Row A 73%\nRow B 60%"), _blk("Chart Title\n20%\n10%"), _blk("Body text.", "paragraph")]
        rules = {"block_overrides": [
            {"page": 5, "match": "Tight\n3%", "action": "drop"},
            {"page": 5, "match": "Row A 73%\nRow B 60%", "action": "retype", "type": "paragraph"},
            {"page": 5, "match": "Chart Title\n20%\n10%", "action": "keep_tokens", "keep": ["Chart Title"]}]}
        log = CharLog()
        out = apply_block_rules(blocks, rules, log)
        self.assertEqual([b.type for b in out], ["paragraph", "paragraph", "paragraph"])
        self.assertEqual(out[1].render(), "Chart Title")
        removed = sorted(r["text"] for r in log.removed)
        self.assertEqual(removed, sorted(["Tight\n3%", "20%", "10%"]))

    def test_keep_tokens_cannot_add_text(self):
        rules = {"block_overrides": [{"page": 5, "match": "Chart Title\n20%", "action": "keep_tokens", "keep": ["Chart Name"]}]}
        with self.assertRaises(ValueError):
            apply_block_rules([_blk("Chart Title\n20%")], rules, CharLog())

    def test_unmatched_override_stops(self):
        rules = {"block_overrides": [{"page": 9, "match": "Tight\n3%", "action": "drop"}]}
        with self.assertRaises(ValueError):
            apply_block_rules([_blk("Tight\n3%")], rules, CharLog())

    def test_no_rules_unchanged(self):
        blocks = [_blk("Tight\n3%")]
        self.assertIs(apply_block_rules(blocks, {}, CharLog()), blocks)


class ProvenanceTest(unittest.TestCase):
    DM = {"date_status": "verified", "original_published_at": "2021", "republished_at": "2026-02-24",
          "content_origin": "mixed",
          "content_origin_blocks": [
              {"extract_hash": "h", "char_start": 0, "char_end": 100, "origin": "new"},
              {"extract_hash": "h", "char_start": 102, "char_end": 1000, "origin": "original_excerpt"}]}

    def test_block_origin(self):
        self.assertEqual(chunk_content_origin(self.DM, {"extract_hash": "h", "char_start": 0, "char_end": 90}), "new")
        self.assertEqual(chunk_content_origin(self.DM, {"extract_hash": "h", "char_start": 200, "char_end": 400}), "original_excerpt")
        self.assertEqual(chunk_content_origin(self.DM, {"extract_hash": "h", "char_start": 50, "char_end": 400}), "mixed")
        self.assertEqual(chunk_content_origin(self.DM, {"extract_hash": "other", "char_start": 0, "char_end": 90}), "unknown")

    def test_display_only_verified(self):
        t = PromptTemplate()
        ev = {**provenance_fields(self.DM, {"extract_hash": "h", "char_start": 200, "char_end": 400}), "source_type": "essay"}
        self.assertEqual(t.provenance_text(ev.get), " | 원 출간 2021 · 재게시 2026-02-24 (이 근거: 원 저작 본문)")
        unver = {**self.DM, "date_status": "unverified"}
        ev2 = {**provenance_fields(unver, {"extract_hash": "h", "char_start": 200, "char_end": 400}), "source_type": "essay"}
        self.assertEqual(t.provenance_text(ev2.get), "")
        self.assertEqual(t.provenance_text({}.get), "")          # 버핏 등 필드 없는 근거: 표시 없음

    def test_manifest_rejects_unverified_dates(self):
        doc = {"doc_id": "dalio_x_y", "persona_id": "dalio", "source_type": "PUBLIC_STATEMENT", "doc_type": "essay",
               "title": "t", "author": "a", "source_url": "https://raydalio.substack.com/p/x", "format": "html",
               "expected_content_type": "text/html", "language": "en", "enabled": True, "collection_method": "manual",
               "collection_method_reason": "r", "fiscal_year": None, "published_at": None, "available_at": None,
               "source_page_url": None, "version_label": None, "notes": None,
               "original_published_at": "2021", "date_status": "unverified"}
        m = {"schema_version": "1.1", "persona_id": "dalio", "allowed_domains": ["raydalio.substack.com"], "documents": [doc]}
        with self.assertRaises(ManifestError):
            validate_manifest(m)
        doc["date_status"] = "verified"
        validate_manifest(m)
        doc["original_published_at"] = "21년"
        with self.assertRaises(ManifestError):
            validate_manifest(m)


@needs('eval')
class B1SetsFrozenTest(unittest.TestCase):
    def test_sha_and_shape(self):
        files = sorted((ROOT / "eval").glob("questions_unanswerable_b1_*_v1.jsonl"))
        files = [f for f in files if "_calib_" in f.name or "_valid_" in f.name]
        self.assertEqual(len(files), 6)
        seen = set()
        for f in files:
            sha = hashlib.sha256(f.read_bytes()).hexdigest()
            recorded = (f.parent / (f.name + ".sha256")).read_text(encoding="utf-8").split()[0]
            self.assertEqual(sha, recorded, f.name)
            rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(rows), 5)
            for r in rows:
                self.assertEqual(r["expected_behavior"], "abstain")
                self.assertFalse(r["revision_log"][0]["post_result"])
                self.assertNotIn((r["persona"], r["question"]), seen)
                seen.add((r["persona"], r["question"]))


if __name__ == "__main__":
    unittest.main()
