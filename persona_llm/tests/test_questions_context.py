"""추출기 1.9·chunker 1.3: 녹취·인터뷰의 진행자 질문을 검색에서 빼고 답변의 맥락 머리말로 쓰는 규칙(questions_as_context),
한 블록에 붙은 두 화자 발언을 이름표 앞에서 나누는 block_overrides split_at."""
import unittest

from extractor.blocks import Block, assemble
from extractor.html_extract import apply_block_rules
from extractor.normalize import CharLog
from retrieval.chunk import chunk_doc, embed_input
from retrieval.sources import ExtractedDoc

CFG = {"min_chars": 1200, "max_chars": 1600, "overlap_max_chars": 240}
TURNS = [{"pattern": "HOST:", "speaker": "interviewer"}, {"pattern": "GUEST:", "speaker": "dalio"}]


def _blocks(texts):
    return [Block("paragraph", [t]) for t in texts]


def _doc(text, recs):
    return ExtractedDoc("dalio_t_x", "o1", "h1", "b1", text, recs, {"persona_id": "dalio"}, {"title": "T"})


class QuestionsAsContextTest(unittest.TestCase):
    TEXTS = ["HOST: Welcome. What is the economic machine?", "GUEST: It is a sample answer.",
             "The answer continues.", "HOST: And debt cycles?", "GUEST: A second sample answer."]

    def test_without_rule_output_unchanged(self):
        _, recs = assemble("dalio_t_x", _blocks(self.TEXTS), {"speaker_turns": TURNS}, "dalio")
        self.assertFalse(any("context_only" in r for r in recs))       # 규칙이 없으면 키를 쓰지 않음(1.8과 같은 출력)

    def test_questions_excluded_and_prefixed(self):
        text, recs = assemble("dalio_t_x", _blocks(self.TEXTS),
                              {"speaker_turns": TURNS, "questions_as_context": True}, "dalio")
        self.assertEqual([r.get("context_only", False) for r in recs], [True, False, False, True, False])
        chunks = chunk_doc(_doc(text, recs), CFG)
        q = [c for c in chunks if not c["searchable"]]
        a = [c for c in chunks if c["searchable"]]
        self.assertEqual({c["exclude_reason"] for c in q}, {"question_context"})
        self.assertEqual({c["speaker"] for c in a}, {"dalio"})
        self.assertEqual(a[0]["context_prefix"], "질문: HOST: Welcome. What is the economic machine?")
        self.assertEqual(a[-1]["context_prefix"], "질문: HOST: And debt cycles?")
        self.assertEqual(a[0]["text"], text[a[0]["char_start"]:a[0]["char_end"]])   # Chunk 본문은 원문 그대로
        self.assertIn("질문: HOST: Welcome.", embed_input(a[0]))                    # 머리말은 임베딩 입력에만


class SplitAtTest(unittest.TestCase):
    def test_split_two_speakers(self):
        rules = {"block_overrides": [{"page": None, "match_start": "HOST: One more question",
                                      "action": "split_at", "at": "GUEST: Okay."}]}
        out = apply_block_rules(_blocks(["HOST: One more question? GUEST: Okay. The answer is here."]), rules, CharLog())
        self.assertEqual([b.render() for b in out], ["HOST: One more question?", "GUEST: Okay. The answer is here."])
        _, recs = assemble("dalio_t_x", out, {"speaker_turns": TURNS}, "dalio")
        self.assertEqual([r["speaker"] for r in recs], ["interviewer", "dalio"])

    def test_marker_must_occur_once(self):
        rules = {"block_overrides": [{"page": None, "match_start": "HOST:", "action": "split_at", "at": "GUEST:"}]}
        with self.assertRaises(ValueError):
            apply_block_rules(_blocks(["HOST: a GUEST: b GUEST: c"]), rules, CharLog())


if __name__ == "__main__":
    unittest.main()
