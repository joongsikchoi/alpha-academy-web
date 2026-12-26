"""2026-12-04 추가 자료(Wayback 사본·재게시본·제3자 녹취): 추출 규칙 class_blocks·speaker_turns와 manifest provenance 검사."""
import copy
import unittest

from collector.manifest import ManifestError, validate_manifest
from extractor.blocks import Block, assemble
from extractor.html_extract import extract_html
from extractor.normalize import CharLog

OLD_PAGE = b"""<html><body><table><tr><td><a href="/">MSN Home</a> Price 22 1/4</td>
<td><span class="heading3red">Sample rules</span>
<span class="normalloose">The sample row shows <b>15%</b> in bold.<table><tr><td><table><tr><td>x</td></tr></table>Discuss</td></tr></table><br>Second line.</span>
<span class="other">Discuss on the message board</span>
<span class="normalloose"><span class="normalloose">Nested</span> paragraph.</span></td></tr></table>
<script>var x = "<span class='normalloose'>no</span>";</script></body></html>"""


class ClassBlocksTest(unittest.TestCase):
    def test_only_marked_elements(self):
        rules = {"encoding": "utf-8", "class_blocks": {"normalloose": "paragraph", "heading3red": "heading"},
                 "class_blocks_skip_tags": ["table"]}
        blocks = extract_html(OLD_PAGE, rules, [], CharLog())
        self.assertEqual([(b.type, b.render()) for b in blocks],
                         [("heading", "Sample rules"),
                          ("paragraph", "The sample row shows 15% in bold. Second line."),
                          ("paragraph", "Nested paragraph.")])

    def test_without_rule_unchanged_path(self):
        blocks = extract_html(OLD_PAGE, {"encoding": "utf-8"}, [], CharLog())
        self.assertIn("MSN Home", " ".join(b.render() for b in blocks))   # 규칙이 없으면 기존 해석(페이지 전체)


class SpeakerTurnsTest(unittest.TestCase):
    def test_turns(self):
        blocks = [Block("paragraph", [t]) for t in
                  ("Intro by the site.", "Dave Nadig: What is disruptive innovation?", "Cathie Wood: It is ...",
                   "More of her answer.", "Dave Nadig: Thanks.")]
        rules = {"default_speaker": "third_party",
                 "speaker_turns": [{"pattern": r"Dave Nadig:", "speaker": "interviewer"},
                                   {"pattern": r"Cathie Wood:", "speaker": "wood"}]}
        _, recs = assemble("wood_x_y", blocks, rules, "wood")
        self.assertEqual([r["speaker"] for r in recs],
                         ["third_party", "interviewer", "wood", "wood", "interviewer"])
        _, recs = assemble("wood_x_y", blocks, {}, "wood")
        self.assertEqual({r["speaker"] for r in recs}, {"wood"})          # 규칙이 없으면 기존과 같음


class BoldSpeakerTest(unittest.TestCase):
    PAGE = (b"<p>Intro by the editor.</p><p><strong>Why did you sell?</strong></p><p>We sold because ...</p>"
            b"<p><b>And now?</b></p><p>Now we ...</p>")

    def test_bold_paragraphs_are_questions(self):
        rules = {"encoding": "utf-8", "bold_speaker": "interviewer", "default_speaker": "wood",
                 "speaker_turns": [{"pattern": "Intro by", "speaker": "third_party"}, {"pattern": "We sold", "speaker": "wood"}]}
        blocks = extract_html(self.PAGE, rules, [], CharLog())
        self.assertEqual([b.type for b in blocks], ["paragraph"] * 5)
        _, recs = assemble("wood_x_y", blocks, rules, "wood")
        self.assertEqual([r["speaker"] for r in recs], ["third_party", "interviewer", "wood", "interviewer", "wood"])
        blocks = extract_html(self.PAGE, {"encoding": "utf-8"}, [], CharLog())
        self.assertEqual([b.type for b in blocks][1], "heading")            # 규칙이 없으면 기존처럼 굵은 문단 = 제목


class ProvenanceTest(unittest.TestCase):
    DOC = {"doc_id": "burry_column_msn_20000809", "persona_id": "burry", "source_type": "PUBLIC_STATEMENT",
           "doc_type": "essay", "title": "t", "author": "Michael Burry",
           "source_url": "https://web.archive.org/web/20000815095207/http://moneycentral.msn.com/x.asp",
           "format": "html", "expected_content_type": "text/html", "language": "en", "enabled": True,
           "collection_method": "auto", "collection_method_reason": "r", "fiscal_year": 2000,
           "published_at": None, "available_at": None, "source_page_url": None, "version_label": None, "notes": None,
           "provenance": {"copy_kind": "web_archive_snapshot", "original_author": "Michael Burry",
                          "original_outlet": "MSN MoneyCentral Strategy Lab", "original_published": "2000-08-09",
                          "original_check": "original_unavailable", "original_check_note": "n",
                          "republisher": "Internet Archive Wayback Machine",
                          "republished_url": "https://web.archive.org/web/20000815095207/http://moneycentral.msn.com/x.asp",
                          "snapshot_at": "2000-08-15"}}

    def _m(self, doc):
        return {"schema_version": "1.1", "persona_id": "burry", "allowed_domains": ["web.archive.org"], "documents": [doc]}

    def test_valid_and_errors(self):
        validate_manifest(self._m(copy.deepcopy(self.DOC)))
        for change in ({"copy_kind": "mirror"}, {"original_check": "probably"}, {"original_published": "2000년"},
                       {"republisher": None}):
            d = copy.deepcopy(self.DOC)
            d["provenance"].update(change)
            with self.assertRaises(ManifestError):
                validate_manifest(self._m(d))
        d = copy.deepcopy(self.DOC)
        del d["provenance"]["original_check_note"]
        with self.assertRaises(ManifestError):
            validate_manifest(self._m(d))

    def test_new_date_sources(self):
        d = copy.deepcopy(self.DOC)
        d["dates"] = [{"value": "2000-08-15", "kind": "republished", "source": "web_archive",
                       "basis": "Wayback 사본 시각", "status": "verified"}]
        validate_manifest(self._m(d))


if __name__ == "__main__":
    unittest.main()
