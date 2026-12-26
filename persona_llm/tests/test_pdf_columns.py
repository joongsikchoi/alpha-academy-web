"""추출기 1.8: 다단 편집 PDF 규칙(pdf.columns·pdf.keep_size_range·PDF bold_speaker/bold_answer_speaker).
테스트용 PDF는 직접 만든다(외부 파일·라이브러리 불필요)."""
import tempfile
import unittest
from pathlib import Path

from extractor.blocks import assemble
from extractor.normalize import CharLog
from extractor.pdf_extract import extract_pdf


def _pdf(items, width=600, height=800) -> bytes:
    """items = [(x, y_from_top, size, bold, text)] → 1쪽 PDF 바이트."""
    ops = []
    for x, y, size, bold, text in items:
        t = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"BT /{'F2' if bold else 'F1'} {size} Tf {x} {height - y} Td ({t}) Tj ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] "
             f"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>").encode(),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


# 두 단(왼쪽 x 40~280, 오른쪽 x 320~560). 같은 높이에 두 단의 줄이 나란히 있고, 큰 글자 제목과 단 경계에 걸친 9pt 사진 설명이 있다.
ITEMS = [
    (40, 60, 24, False, "Big Title Spanning"),
    (40, 120, 10, True, "Why do you write principles?"),
    (320, 120, 10, False, "and that is why the second column"),
    (40, 134, 10, False, "I write them down to learn"),
    (320, 134, 10, False, "continues here after the first."),
    (40, 148, 10, False, "from my mistakes over time and"),
    (270, 200, 9, False, "Ray Dalio"),
]


class PdfColumnsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.pdf"
        self.path.write_bytes(_pdf(ITEMS))

    def tearDown(self):
        self.tmp.cleanup()

    def _text(self, rules):
        blocks, _ = extract_pdf(self.path, {"pdf": {"x_tolerance": 1.5, "y_tolerance": 4, **rules}}, [], CharLog())
        return blocks, " ".join(b.render() for b in blocks)

    def test_without_rules_lines_cross_columns(self):
        _, t = self._text({})
        self.assertIn("principles? and that is why", t.replace("  ", " "))     # 단을 가로질러 줄이 섞임(기존 동작)

    def test_columns_and_size_filter(self):
        rules = {"columns": [[0, 300], [300, 600]], "keep_size_range": [9.5, 10.5]}
        blocks, t = self._text(rules)
        self.assertNotIn("Big Title", t)                                          # 큰 제목 제외
        self.assertNotIn("Dalio", t)                                              # 단 경계에 걸친 9pt 설명 제외
        self.assertLess(t.index("from my mistakes"), t.index("and that is why"))  # 왼쪽 단을 다 읽고 오른쪽 단
        log = CharLog()
        extract_pdf(self.path, {"pdf": {"x_tolerance": 1.5, "y_tolerance": 4, **rules}}, [], log)
        self.assertTrue(any(r["kind"] == "rule_drop_size_chars" and "Ray Dalio" in r["text"] for r in log.removed))

    def test_bold_question_and_answer_speaker(self):
        rules = {"pdf": {"x_tolerance": 1.5, "y_tolerance": 4, "columns": [[0, 300], [300, 600]],
                         "keep_size_range": [9.5, 10.5]},
                 "bold_speaker": "interviewer", "bold_answer_speaker": "dalio", "default_speaker": "third_party"}
        blocks, _ = extract_pdf(self.path, rules, [], CharLog())
        self.assertEqual(blocks[0].type, "paragraph")                             # 굵은 짧은 질문이 제목이 되지 않음
        _, recs = assemble("dalio_x_y", blocks, rules, "dalio")
        self.assertEqual(recs[0]["speaker"], "interviewer")
        self.assertEqual({r["speaker"] for r in recs[1:]}, {"dalio"})


if __name__ == "__main__":
    unittest.main()
