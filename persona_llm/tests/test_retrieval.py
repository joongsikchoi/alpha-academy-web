"""검색 파이프라인의 모델 없는 부분(매칭 규칙, 벡터 저장소, 문장 분할) 단위 테스트.

실행: python -m unittest tests.test_retrieval -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.chunk import is_mixed_two_column, sentence_starts, split_long  # noqa: E402
from retrieval.evaluate import aggregate, check_test_guard, gold_rank, score_grouped, score_question, string_cover_tokens  # noqa: E402
from retrieval.filters import build_mask, infer_filters, letter_years  # noqa: E402
from retrieval.store import NumpyVectorStore  # noqa: E402

H = "h1"


def ch(rank, doc, s, e, h=H, text=""):
    return {"rank": rank, "doc_id": doc, "char_start": s, "char_end": e, "extract_hash": h, "text": text}


class MatchingTest(unittest.TestCase):
    def test_design_example_5_6(self):
        """evaluation_design.md 5.6 예시: quote 200자, θ=0.5 → 순위 4."""
        g = {"doc_id": "A", "quote": "x" * 200, "char_start": 1000, "extract_hash": H}
        ret = [ch(1, "B", 1000, 1200),            # 다른 문서: 무시
               ch(2, "A", 900, 1060),             # 앞 60자 → 0.30
               ch(3, "A", 0, 500),                # 무관
               ch(4, "A", 1040, 1140),            # [40,140) → 합집합 [0,140) = 0.70
               ch(5, "A", 1000, 1200)]
        rank, cov, method = gold_rank(g, ret, 0.5)
        self.assertEqual((rank, method), (4, "position"))
        self.assertAlmostEqual(cov, 0.70)
        rank, cov, _ = gold_rank(g, ret, 1.0)
        self.assertEqual(rank, 5)

    def test_no_double_count_and_mrr(self):
        q = {"gold_evidence": [
            {"doc_id": "A", "quote": "y" * 100, "char_start": 0, "extract_hash": H},
            {"doc_id": "A", "quote": "z" * 100, "char_start": 500, "extract_hash": H},
            {"doc_id": "C", "quote": "w" * 100, "char_start": 0, "extract_hash": H}]}
        ret = [ch(1, "B", 0, 1000), ch(2, "A", 0, 700), ch(3, "A", 0, 700)]   # 2위가 근거 2개를 함께 덮음
        s = score_question(q, ret, 0.5)
        self.assertEqual(s["hit@5"], 1)
        self.assertAlmostEqual(s["recall@5"], 2 / 3)
        self.assertAlmostEqual(s["mrr@5"], 0.5)

    def test_outside_top5_is_zero(self):
        q = {"gold_evidence": [{"doc_id": "A", "quote": "y" * 10, "char_start": 0, "extract_hash": H}]}
        ret = [ch(i, "B", 0, 10) for i in range(1, 6)] + [ch(6, "A", 0, 10)]
        s = score_question(q, ret, 0.5)
        self.assertEqual((s["hit@5"], s["recall@5"], s["mrr@5"]), (0, 0.0, 0.0))

    def test_string_fallback(self):
        q = "We keep leverage low. We will decline risky deals."   # 합성 문장(9토큰)
        self.assertEqual(len(string_cover_tokens(q, "… we  keep leverage low. We will decline risky deals. …")), 9)
        g = {"doc_id": "A", "quote": q, "char_start": 0, "extract_hash": "old"}
        rank, cov, method = gold_rank(g, [ch(1, "A", 0, 10, h="new", text="We keep leverage low. Other text here.")], 0.5)
        self.assertEqual(method, "string")
        self.assertIsNone(rank)                       # 4/9 토큰 < 0.5
        self.assertAlmostEqual(cov, 4 / 9, places=3)


class ChunkHelpersTest(unittest.TestCase):
    def test_sentence_starts_abbrev(self):
        t = "Mr. Smith bought Coca-Cola Co. shares. Then he waited. “Fine,” he said."
        starts = sentence_starts(t)
        self.assertEqual([t[s:s + 4] for s in starts], ["Mr. ", "Then", "“Fin"])

    def test_split_long_respects_sentences(self):
        t = ("Alpha beta gamma delta. " * 30).strip()
        pieces = split_long(0, len(t), t, 200)
        self.assertTrue(all(e - s <= 200 for s, e in pieces))
        self.assertTrue(all(t[e - 1] == "." for s, e in pieces))
        self.assertEqual(pieces[0][0], 0)
        self.assertEqual(pieces[-1][1], len(t))

    def test_mixed_two_column(self):
        mixed = ("Cash and equivalents ........ . $ 5,765 Notes payable ........... ...... $ 965\n"
                 "Accounts and notes receivable ...... 8,264 Other current liabilities ......... 9,734\n")
        single = "Berkadia (our 50% share) ............. $ 122 $ 80 $ 35\nClayton ........ 558 416 255\n"
        self.assertTrue(is_mixed_two_column(mixed))
        self.assertFalse(is_mixed_two_column(single))


class StoreTest(unittest.TestCase):
    def test_search_save_load(self):
        rng = np.random.default_rng(0)
        v = rng.normal(size=(20, 8)).astype(np.float32)
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        rows = [{"chunk_id": f"c{i}"} for i in range(20)]
        s = NumpyVectorStore(v, rows)
        hits = s.search(v[7], k=3)[0]
        self.assertEqual(hits[0].row["chunk_id"], "c7")
        self.assertAlmostEqual(hits[0].score, 1.0, places=5)
        self.assertTrue(hits[0].score >= hits[1].score >= hits[2].score)
        with tempfile.TemporaryDirectory() as d:
            import json
            meta = s.save(Path(d))
            (Path(d) / "index_run.json").write_text(json.dumps({"store": meta}), encoding="utf-8")
            s2 = NumpyVectorStore.load(Path(d))
            self.assertEqual(s2.search(v[3], 1)[0][0].row["chunk_id"], "c3")

    def test_rejects_unnormalized(self):
        with self.assertRaises(ValueError):
            NumpyVectorStore(np.ones((2, 4), dtype=np.float32), [{"chunk_id": "a"}, {"chunk_id": "b"}])



def ev(eid, doc, s, n=100):
    return {"evidence_id": eid, "doc_id": doc, "quote": "q" * n, "char_start": s, "extract_hash": H}


class GroupedMatchingTest(unittest.TestCase):
    """필수 그룹 AND / 그룹 안 대체 근거 OR / 보충 근거 제외 (evaluation_design 6.6)."""

    def setUp(self):
        self.q = {"gold": {
            "required_groups": [
                {"group_id": "g1", "alternatives": [ev("a", "A", 0), ev("b", "B", 0)]},   # 대체 근거 2개
                {"group_id": "g2", "alternatives": [ev("c", "A", 1000)]}],
            "supplementary": [ev("s", "C", 0)]}}

    def test_alternative_satisfies_group(self):
        ret = [ch(1, "X", 0, 10), ch(2, "B", 0, 200)]            # g1의 대체 근거 b만 찾음
        s = score_grouped(self.q, ret, 0.5)
        self.assertEqual((s["hit@5"], s["recall@5"], s["complete@5"], s["mrr@5"]), (1, 0.5, 0, 0.5))

    def test_complete_requires_all_groups(self):
        ret = [ch(1, "A", 900, 1200), ch(2, "A", 0, 200)]       # g2 1위, g1(a) 2위
        s = score_grouped(self.q, ret, 0.5)
        self.assertEqual((s["recall@5"], s["complete@5"], s["mrr@5"]), (1.0, 1, 1.0))
        self.assertEqual([g["rank"] for g in s["groups"]], [2, 1])

    def test_group_counted_once(self):
        ret = [ch(1, "A", 0, 200), ch(2, "B", 0, 200)]          # g1의 대체 근거 둘 다 찾아도 그룹 1개
        s = score_grouped(self.q, ret, 0.5)
        self.assertEqual((s["recall@5"], s["complete@5"]), (0.5, 0))

    def test_supplementary_not_in_metrics(self):
        ret = [ch(1, "C", 0, 200)]                              # 보충 근거만 찾음
        s = score_grouped(self.q, ret, 0.5)
        self.assertEqual((s["hit@5"], s["recall@5"], s["mrr@5"]), (0, 0.0, 0.0))
        self.assertEqual(s["supplementary_found"], 1.0)

    def test_alternatives_coverage_not_pooled(self):
        """서로 다른 대체 근거의 부분 coverage를 더해서 그룹을 충족시키지 않는다."""
        q = {"gold": {"required_groups": [{"group_id": "g1", "alternatives": [ev("a", "A", 0), ev("b", "A", 500)]}]}}
        ret = [ch(1, "A", 0, 40), ch(2, "A", 500, 540)]         # 각각 40%
        self.assertEqual(score_grouped(q, ret, 0.5)["hit@5"], 0)

    def test_aggregate_complete_for_legacy(self):
        per_q = [{"k": {"hit@5": 1, "recall@5": 1.0, "mrr@5": 1.0}}, {"k": {"hit@5": 1, "recall@5": 0.5, "mrr@5": 0.5}}]
        self.assertEqual(aggregate(per_q, "k")["complete@5"], 0.5)


class TopKTest(unittest.TestCase):
    def test_grouped_k_extends_cutoff(self):
        q = {"gold": {"required_groups": [{"group_id": "g1", "alternatives": [ev("a", "A", 0)]}]}}
        ret = [ch(i, "X", 0, 10) for i in range(1, 8)] + [ch(8, "A", 0, 200)]
        self.assertEqual(score_grouped(q, ret, 0.5)["hit@5"], 0)
        self.assertEqual(score_grouped(q, ret, 0.5, 10)["hit@5"], 1)   # 값은 k=10 기준 (키 이름만 @5)


class FilterTest(unittest.TestCase):
    """필터는 질문 문장·투자자 설정만 쓴다 (정답 정보 미사용)."""
    P = {"persona_id": "buffett", "primary_speaker": "buffett"}

    def test_letter_years(self):
        self.assertEqual(letter_years("1988년 주주서한에서 대규모로 매수한 종목은?"), [1988])
        self.assertEqual(letter_years("2023년 서한과 1992년도의 주주 서한"), [1992, 2023])
        self.assertEqual(letter_years("In the 2023 letter, what did he say?"), [2023])
        self.assertEqual(letter_years("the letter for 1992"), [1992])
        self.assertEqual(letter_years("1965년 멍거의 조언"), [])            # 서한을 지목하지 않은 연도는 무시
        self.assertEqual(letter_years("1992년에서 2023년 사이 기대가 어떻게 바뀌었나"), [])

    def test_infer_filters_modes(self):
        q = "1988년 주주서한에서 매수한 종목은?"
        self.assertEqual(infer_filters(q, "none", self.P), {})
        self.assertEqual(infer_filters(q, "year", self.P), {"fiscal_years": [1988]})
        self.assertEqual(infer_filters(q, "speaker", self.P), {"speakers": ["buffett"]})
        self.assertEqual(infer_filters(q, "year+speaker", self.P), {"fiscal_years": [1988], "speakers": ["buffett"]})
        self.assertEqual(infer_filters("오너 어닝이란?", "year", self.P), {})
        with self.assertRaises(ValueError):
            infer_filters(q, "gold", self.P)

    def test_speaker_q_only_for_own_view(self):
        """speaker_q: 투자자 본인 견해 질문에만 화자 필터 (2026-12-02 후보 규칙, 기본값 아님)."""
        P = {**self.P, "name_aliases_ko": ["버핏", "워런 버핏"], "name_aliases_en": ["Buffett", "Warren Buffett"],
             "other_speaker_aliases": {"munger": ["멍거", "찰리", "Munger", "Charlie"]}}
        on = ["버핏은 부채를 활용하는 것에 대해 어떤 태도를 보이나요?", "버핏의 견해는?",
              "버핏은 하인즈 인수가 사모펀드 거래와 어떻게 다르다고 했나요?", "What is Buffett's attitude toward debt?",
              "How did Buffett describe his favorite holding period?"]
        off = ["2023년 주주서한에서 버핏은 찰리 멍거가 어떤 역할을 했다고 회고했나요?",   # 다른 화자
               "버핏과 멍거는 무엇을 강조했나요?", "버크셔는 1988년에 무엇을 샀나요?",          # 회사 차원·화자 미특정
               "2014년 주주서한에는 워런 버핏 외에 누가 글을 실었나요?",
               "Besides Warren Buffett, who contributed a separate essay?",
               "According to the 2024 letter, how much did Berkshire pay?", "오너 어닝이란?"]
        for q in on:
            self.assertEqual(infer_filters(q, "speaker_q", P), {"speakers": ["buffett"]}, q)
        for q in off:
            self.assertEqual(infer_filters(q, "speaker_q", P), {}, q)
        self.assertEqual(infer_filters("1988년 주주서한에서 버핏은 무엇을 설명했나요?", "year+speaker_q", P),
                         {"fiscal_years": [1988], "speakers": ["buffett"]})
        self.assertEqual(infer_filters("버핏의 견해는?", "year", P), {})          # 기존 모드는 그대로

    def test_filters_ignore_gold(self):
        """정답 미참조 보장 (결정 019): infer_filters 입력은 (질문 문장, 모드, 투자자 설정)뿐이고,
        evaluate·rerank_io처럼 질문 레코드에서 q['question']만 넘기므로 gold를 빼거나 바꿔도 결과가 같다."""
        import inspect
        self.assertEqual(list(inspect.signature(infer_filters).parameters), ["question", "mode", "persona_cfg"])
        P = {**self.P, "name_aliases_ko": ["버핏"], "name_aliases_en": ["Buffett"],
             "other_speaker_aliases": {"munger": ["멍거", "Munger"]}}
        base = {"qid": "x", "question": "2014년 주주서한에서 버핏은 후계 구도를 어떻게 설명했나요?",
                "gold_evidence": [{"doc_id": "buffett_letter_2014", "speaker": "buffett", "char_start": 0}],
                "gold": {"required_groups": [{"group_id": "g1", "alternatives": [{"doc_id": "buffett_letter_2014"}]}]}}
        variants = [base, {k: v for k, v in base.items() if k not in ("gold", "gold_evidence")},
                    {**base, "gold_evidence": [{"doc_id": "buffett_letter_1988", "speaker": "munger", "char_start": 9}],
                     "gold": {"required_groups": [{"group_id": "g1", "alternatives": [{"doc_id": "buffett_letter_1988"}]}]}}]
        rows = [{"fiscal_year": 2014, "speaker": "buffett"}, {"fiscal_year": 2014, "speaker": "munger"},
                {"fiscal_year": 1988, "speaker": "munger"}]
        for mode in ("year+speaker_q", "year", "speaker_q"):
            outs = [infer_filters(v["question"], mode, P) for v in variants]
            self.assertTrue(all(o == outs[0] for o in outs), mode)
            masks = [build_mask(rows, o) for o in outs]
            self.assertTrue(all((m is None and masks[0] is None) or m.tolist() == masks[0].tolist() for m in masks))
        self.assertEqual(infer_filters(base["question"], "year+speaker_q", P),
                         {"fiscal_years": [2014], "speakers": ["buffett"]})

    def test_speaker_q_excludes_graham(self):
        """1990 부록 A(그레이엄 글, speaker=graham, 2026-12-02): 버핏 견해 질문은 graham Chunk를 빼고,
        화자를 특정하지 않은 질문은 graham Chunk를 남긴다."""
        P = {**self.P, "name_aliases_ko": ["버핏"], "name_aliases_en": ["Buffett"],
             "other_speaker_aliases": {"munger": ["멍거", "Munger"]}}
        rows = [{"fiscal_year": 1990, "speaker": "buffett"}, {"fiscal_year": 1990, "speaker": "graham"},
                {"fiscal_year": 2014, "speaker": "munger"}]
        own = infer_filters("1990년 주주서한에서 버핏은 회계 장난을 어떻게 평가했나요?", "year+speaker_q", P)
        self.assertEqual(build_mask(rows, own).tolist(), [True, False, False])
        fact = infer_filters("1990년 주주서한 부록의 U.S. Steel 풍자문은 어떤 회계 방법을 제안하나요?", "year+speaker_q", P)
        self.assertEqual(fact, {"fiscal_years": [1990]})
        self.assertEqual(build_mask(rows, fact).tolist(), [True, True, False])
        self.assertIsNone(build_mask(rows, infer_filters("What did the U.S. Steel satire propose?", "speaker_q", P)))

    def test_build_mask(self):
        rows = [{"fiscal_year": 1988, "speaker": "buffett"}, {"fiscal_year": 2014, "speaker": "munger"},
                {"fiscal_year": 1988, "speaker": "munger"}]
        self.assertIsNone(build_mask(rows, {}))
        self.assertEqual(build_mask(rows, {"fiscal_years": [1988]}).tolist(), [True, False, True])
        self.assertEqual(build_mask(rows, {"fiscal_years": [1988], "speakers": ["buffett"]}).tolist(), [True, False, False])

    def test_masked_search(self):
        rng = np.random.default_rng(0)
        v = rng.normal(size=(6, 8)).astype(np.float32)
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        st = NumpyVectorStore(v, [{"chunk_id": f"c{i}", "fiscal_year": 1988 if i % 2 else 2014} for i in range(6)])
        q = v[[0, 0]]
        m = build_mask(st.rows, {"fiscal_years": [1988]})
        res = st.search(q, k=5, masks=[None, m])
        self.assertEqual(res[0][0].row["chunk_id"], "c0")                  # 필터 없음: 자기 자신이 1위
        self.assertEqual(len(res[1]), 3)                                    # 허용 행이 3개뿐
        self.assertTrue(all(h.row["fiscal_year"] == 1988 for h in res[1]))
        self.assertEqual(st.search(q[:1], k=5, masks=[np.zeros(6, bool)]), [[]])


class EmbedCacheTest(unittest.TestCase):
    def _vec(self, n, seed=0):
        v = np.random.default_rng(seed).normal(size=(n, 8)).astype(np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def test_add_get_reload_and_partial_shard(self):
        from retrieval.embed_cache import EmbeddingCache
        with tempfile.TemporaryDirectory() as d:
            c = EmbeddingCache("m", "r1", root=Path(d))
            ks = [c.key(t) for t in ("a", "b", "a")]
            c.add(ks, self._vec(3), [{}] * 3)                      # 같은 호출 안의 중복은 1번만
            self.assertEqual(len(c), 2)
            (c.dir / "shard_zzz.npy").write_bytes(b"broken")      # 짝 jsonl 없는 shard: 무시돼야 함
            c2 = EmbeddingCache("m", "r1", root=Path(d))
            self.assertEqual(len(c2), 2)
            np.testing.assert_allclose(c2.get(ks[1]), self._vec(3)[1])
            self.assertEqual(len(EmbeddingCache("m", "r2", root=Path(d))), 0)   # 모델 커밋이 다르면 재사용 안 함
            self.assertNotEqual(c.key("a"), EmbeddingCache("m2", "r1", root=Path(d)).key("a"))

    def test_encode_with_cache_resumes(self):
        import types
        from retrieval import embed_cache, index
        calls = []

        class FakeEmb:
            model_name, dim = "fake", 8
            model = types.SimpleNamespace(max_seq_length=1024)
            def describe(self):
                return {"hf_cache_refs": {"main": "r"}}
            def encode_passages(self, texts, show_progress=False):
                calls.append(len(texts))
                v = np.array([[hash(t) % 97 + 1.0] + [1.0] * 7 for t in texts], dtype=np.float32)
                return v / np.linalg.norm(v, axis=1, keepdims=True)

        with tempfile.TemporaryDirectory() as d:
            old_root, old_data = index.ROOT, index.DATA
            orig_init = embed_cache.EmbeddingCache.__init__
            embed_cache.EmbeddingCache.__init__ = lambda self, m, r, root=Path(d) / "c": orig_init(self, m, r, root)
            index.DATA = Path(d)
            index.ROOT = Path(d)
            try:
                chunks = [{"chunk_id": f"c{i}", "n_tokens_embed_input": i} for i in range(5)]
                inputs = [f"t{i}" for i in range(5)]
                args = types.SimpleNamespace(no_cache=False, checkpoint_every=2)
                v1, info1 = index.encode_with_cache(FakeEmb(), chunks, inputs, "index_a", args)
                self.assertEqual((info1["hits"], info1["computed"], calls), (0, 5, [2, 2, 1]))
                v2, info2 = index.encode_with_cache(FakeEmb(), chunks + [{"chunk_id": "c5"}], inputs + ["t5"], "index_b", args)
                self.assertEqual((info2["hits"], info2["computed"]), (5, 1))   # 증분: 새 Chunk 1개만 계산
                np.testing.assert_allclose(v2[:5], v1)
            finally:
                embed_cache.EmbeddingCache.__init__ = orig_init
                index.DATA, index.ROOT = old_data, old_root


class TableSplitTest(unittest.TestCase):
    def test_split_keeps_positions_and_header(self):
        from retrieval.chunk import split_table
        head = "                (in millions)\n        ----------\n Year      Sales    Profit\n"
        rows = "".join(f" {1990 + i} ......  {i},000   {i}00\n" for i in range(60))
        text = head + rows.rstrip("\n") + "\n\nNote: data are for calendar years."
        tb = {"char_start": 0, "char_end": len(head + rows.rstrip("\n"))}
        nb = {"char_start": tb["char_end"] + 2, "char_end": len(text)}
        spans, h, note = split_table(text, [tb, nb], 400)
        self.assertGreater(len(spans), 1)
        self.assertEqual(spans[0][0], 0)
        self.assertEqual(spans[-1][1], len(text))
        self.assertTrue(all(e - s <= 400 or i == len(spans) - 1 for i, (s, e) in enumerate(spans[:-1])))
        for (a, b), (c, d) in zip(spans, spans[1:]):
            self.assertTrue(text[b:c].strip() == "")             # 조각 사이에는 줄바꿈만 (누락 없음)
            self.assertEqual(text[c - 1], "\n")                 # 줄 경계에서만 자름
        self.assertEqual(h, "(in millions)\nYear Sales Profit")  # 단위·열 제목 보존, 구분선 제외
        self.assertEqual(note, "Note: data are for calendar years.")

    def test_resplit_when_token_limit_exceeded(self):
        """CHUNKER 1.2: 글자 기준으로 나눈 조각의 임베딩 입력이 토큰 한도를 넘으면 더 작게 다시 나눈다."""
        from retrieval import chunk
        from retrieval.sources import ExtractedDoc
        head = " Year      Sales\n"
        rows = "".join(f" {1990 + i} . . . . . . . .  {i},000\n" for i in range(80))
        text = head + rows.rstrip("\n")
        blk = {"block_id": "d:b0001", "seq": 1, "type": "table", "char_start": 0, "char_end": len(text),
               "speaker": "buffett", "heading_path": ["S"], "section": "S", "part": None,
               "page_start": 1, "page_end": 1}
        doc = ExtractedDoc("d", "o", "h", "bh", text, [blk], {}, {"title": "T", "fiscal_year": 2000})
        cfg = {"min_chars": 1200, "max_chars": 1600, "overlap_max_chars": 240,
               "table_max_chars": 1200, "table_max_tokens": 900}
        old = chunk._TOKEN_LEN
        chunk._TOKEN_LEN = len                       # 글자 수를 토큰 수로 가정
        chunk.TABLE_RESPLITS.clear()
        try:
            parts = chunk.chunk_doc(doc, cfg)
        finally:
            chunk._TOKEN_LEN = old
        self.assertTrue(all(len(chunk.embed_input(c)) <= 900 for c in parts))
        self.assertEqual(chunk.TABLE_RESPLITS[0]["block_id"], "d:b0001")
        self.assertEqual(parts[0]["char_start"], 0)
        self.assertEqual(parts[-1]["char_end"], len(text))


class TestFinalTestGuard(unittest.TestCase):
    """봉인된 test 세트(eval/test/)는 --final-test 없이 평가하지 않는다 (결정 018)."""

    def test_blocks_test_set_without_flag(self):
        for path in ("eval/test/questions_retrieval_test_v1.jsonl", r"eval\test\questions_retrieval_test_v1.jsonl"):
            with self.assertRaises(SystemExit):
                check_test_guard(path, final_test=False)

    def test_allows_with_flag_and_dev_sets(self):
        check_test_guard("eval/test/questions_retrieval_test_v1.jsonl", final_test=True)
        check_test_guard("eval/questions_retrieval_dev_v3.jsonl", final_test=False)


if __name__ == "__main__":
    unittest.main()
