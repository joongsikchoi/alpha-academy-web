"""RAG 접합부(rag_slot.py) 점검. Gemini를 부르지 않는다(도구 단계 LLM 라운드 0, 프롬프트 조립·검사만).

실행(프로젝트 루트에서): .venv/bin/python -X utf8 tests/test_rag_slot.py   (윈도우: .venv\\Scripts\\python.exe)
(pytest가 있으면 pytest tests/test_rag_slot.py 도 됨)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE)]
os.environ.pop("PERSONA_RAG_MODULE", None)

import bot  # noqa: E402
import checks  # noqa: E402
import rag_slot  # noqa: E402

Q = "버핏의 투자법"


def _use(spec: str | None):
    if spec:
        os.environ["PERSONA_RAG_MODULE"] = spec
    else:
        os.environ.pop("PERSONA_RAG_MODULE", None)
    rag_slot.reset()


def _gather(concept=True, q=Q, stocks=None):
    calls, _ = bot.gather("buffett", q, llm_rounds=0, concept=concept, stocks=stocks)
    return calls


def test_disabled_no_call():
    _use(None)
    if (HERE.parent / "src" / "rag_impl.py").exists():
        print("  (rag_impl.py가 있어 꺼짐 시험은 건너뜀)")
        return
    assert not rag_slot.enabled()
    calls = _gather()
    assert all(c["name"] != "rag_search" for c in calls)
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    assert "[원문 검색]" not in bt["user"] and "rag_search" not in bt["user"]
    import tools as T
    assert all(t["function"]["name"] != "rag_search" for t in T.TOOLS)


def test_enabled_hits_in_prompt_and_citations_pass():
    _use("_rag_fake:search")
    assert rag_slot.enabled()
    calls = _gather()
    rc = [c for c in calls if c["name"] == "rag_search"]
    assert len(rc) == 1, [c["name"] for c in calls]
    hits = rc[0]["result"]["hits"]
    ids = [h["doc_id"] for h in hits]
    assert ids == ["rag_test_doc_1"], ids  # 미래 문서·다른 투자자·형식 오류는 걸러짐
    assert rc[0]["result"]["dropped"] == {"형식": 1, "미래 문서": 1, "다른 투자자": 1}
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    assert "rag_test_doc_1" in bt["user"] and "[원문 검색]" in bt["user"]
    ans = (bt["head"] + "\n\n② 판단 단계별 원칙\n1) 능력 범위 안의 사업만 평가합니다 [brk_letter_1996]. 시험 문서도 같은 점을 말합니다 [rag_test_doc_1].\n"
           "③ 실제 공시 행동(13F)에서 보이는 것\n보유 기업은 자기자본비율이 낮았습니다.\n출처: get_principles / rag_search / brk_letter_1996 / rag_test_doc_1")
    v = checks.check(ans, bt["tool_texts"], Q, set(), concept=True)
    assert not any("doc_id" in p or "인용" in p for p in v["problems"]), v["problems"]
    # 종목 질문에서도 원칙 단계용으로 한 번 부른다
    calls2 = _gather(concept=False, q="삼성전자 버핏 기준으로 봐줘", stocks=[{"code": "005930", "name": "삼성전자"}])
    assert sum(c["name"] == "rag_search" for c in calls2) == 1


def test_long_quote_flagged_only_with_rag():
    _use("_rag_fake:search")
    calls = _gather()
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    long = '"' + " ".join(["단어"] * 20) + '"'
    ans = (bt["head"] + f"\n\n② 판단 단계별 원칙\n{long} [rag_test_doc_1] [brk_letter_1996]\n③ 실제 공시 행동(13F)에서 보이는 것\n없음\n출처: x")
    v = checks.check(ans, bt["tool_texts"], Q, set(), concept=True)
    assert any("15단어" in p for p in v["problems"]), v["problems"]


def test_exception_graceful():
    _use("_rag_fake:search_boom")
    calls = _gather()
    r = next(c["result"] for c in calls if c["name"] == "rag_search")
    assert r["hits"] == [] and "rag 오류" in r["error"]
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    assert "[원문 검색]" not in bt["user"]


def test_timeout_graceful():
    _use("_rag_fake:search_slow")
    old = rag_slot.TIMEOUT_S
    rag_slot.TIMEOUT_S = 0.5
    try:
        r = rag_slot.search("x", "buffett", "2026-12-01")
        assert r["hits"] == [] and "시간 초과" in r["error"]
    finally:
        rag_slot.TIMEOUT_S = old


def test_bad_module_disabled():
    _use("no_such_module:search")
    assert not rag_slot.enabled()
    assert "불러오기 실패" in rag_slot.search("x", "buffett", "2026-12-01")["note"]


def test_example_impl():
    _use("rag_impl_example:search")
    r = rag_slot.search("버핏의 안전마진과 내재가치", "buffett", "2026-12-01")
    assert r["hits"] and all(h["published_at"] <= "2026-12-01" for h in r["hits"])
    r2 = rag_slot.search("버핏의 안전마진과 내재가치", "buffett", "1975-01-01")
    assert all(h["published_at"] <= "1975-01-01" for h in r2["hits"])


def test_other_names_adapted():
    _use("_rag_fake:search_other_names")
    r = rag_slot.search("버핏 ROE", "buffett", "2026-12-01", 3)
    assert [h["doc_id"] for h in r["hits"]] == ["team_chunk_7"], r
    h = r["hits"][0]
    assert h["text"].startswith("자기자본이익률") and h["published_at"] == "1988-03-01" and h["title"] == "team_chunk_7"
    assert r["dropped"] == {"날짜 없음": 1}


def test_langchain_style():
    _use("_rag_fake:search_langchain")
    r = rag_slot.search("해자", "buffett", "2026-12-01")
    assert r["hits"] and r["hits"][0]["doc_id"] == "lc_doc_1" and r["hits"][0]["score"] == 0.81, r
    assert rag_slot.search("해자", "buffett", "2000-01-01")["hits"] == []  # 2007 문서는 2000 기준일에 안 보임


# ---------------------------------------------------------------- 새 RAG 번들(get_prompt_context, 2026-12-08)
def test_prompt_text_passthrough_untruncated():
    import _rag_fake
    _use("_rag_fake:search_prompt")
    r = rag_slot.search("버핏 능력 범위", "buffett", "2026-12-01", 3)
    assert r["prompt_text"] == _rag_fake.PROMPT_TEXT and len(r["prompt_text"]) > rag_slot.TEXT_MAX  # 자르지 않음
    assert r["prompt_items"] == _rag_fake.PROMPT_ITEMS
    assert all(len(h["text"]) <= rag_slot.TEXT_MAX for h in r["hits"])  # hits만 600자
    assert [h.get("evidence_id") for h in r["hits"]] == ["E1", "E2"]


def test_prompt_text_dropped_when_source_filtered():
    _use("_rag_fake:search_prompt_future")
    r = rag_slot.search("버핏 능력 범위", "buffett", "2026-12-01", 3)
    assert "prompt_text" not in r and "rag_test_doc_2" in r["prompt_dropped"], r
    assert [h["doc_id"] for h in r["hits"]] == ["rag_test_doc_1"]
    calls = _gather()
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    rs = next(x for x in bt["shown"] if x["name"] == "rag_search")["result"]
    assert "hits" in rs and "context" not in rs   # 예전 방식으로 돌아감


def test_off_switch():
    _use("_rag_fake:search_prompt")
    os.environ["PERSONA_RAG_OFF"] = "1"
    try:
        assert not rag_slot.enabled()
        assert rag_slot.search("x", "buffett", "2026-12-01")["enabled"] is False
        assert all(c["name"] != "rag_search" for c in _gather())
    finally:
        os.environ.pop("PERSONA_RAG_OFF")
    assert rag_slot.enabled()


def test_compact_context_sources_and_hint():
    import _rag_fake
    _use("_rag_fake:search_prompt")
    calls = _gather()
    for concept in (True, False):
        bt = bot.build_turn("buffett", Q, calls, concept=concept)
        rs = next(x for x in bt["shown"] if x["name"] == "rag_search")["result"]
        assert rs["context"] == _rag_fake.PROMPT_TEXT, "context가 잘림"
        assert rs["sources"] == [{"evidence_id": "E1", "doc_id": "rag_test_doc_1", "title": "시험 문서 1", "published_at": "2000-03-01"},
                                 {"evidence_id": "E2", "doc_id": "rag_test_doc_2", "title": "[third_party] 시험 문서 2",
                                  "published_at": "2001-05-01"}], rs["sources"]
        assert "hits" not in rs
        assert "[K1]·[E1] 같은 번호" in bt["user"] and "본인의 말로 소개하지 마세요" in bt["user"]
    # 폴백 답도 sources로 원문을 적는다
    txt = bot.fallback_concept("buffett", Q, calls, bt["shown"], used_llm=False)
    assert "rag_test_doc_1" in txt


def test_budget_drops_rag_whole_not_truncated():
    import _rag_fake
    _use("_rag_fake:search_prompt")
    calls = _gather()
    old = bot.PROMPT_BUDGET_TOKENS
    try:
        bt0 = bot.build_turn("buffett", Q, calls, concept=True)
        need = bot.est_tokens(bt0["system"] + "\n\n".join(bt0["tool_texts"]))
        bot.PROMPT_BUDGET_TOKENS = need - 50   # 조금 모자라게
        bt = bot.build_turn("buffett", Q, calls, concept=True)
        rs = [x for x in bt["shown"] if x["name"] == "rag_search"]
        assert not rs or rs[0]["result"]["context"] == _rag_fake.PROMPT_TEXT  # 있으면 통째, 없으면 통째로 빠짐
        bot.PROMPT_BUDGET_TOKENS = 500         # 아주 작게: rag_search는 빠져야 함
        bt = bot.build_turn("buffett", Q, calls, concept=True)
        assert all(x["name"] != "rag_search" for x in bt["shown"])
        assert "[원문 검색]" not in bt["user"]
    finally:
        bot.PROMPT_BUDGET_TOKENS = old


def test_strip_rag_ids():
    s = "버핏은 능력 범위를 중시합니다 [E1]. 안전마진도 봅니다(K2). 둘 다 [K1, K3] 참고 [brk_letter_1996]."
    out = bot.strip_rag_ids(s)
    assert "E1" not in out and "K2" not in out and "K1" not in out and "[brk_letter_1996]" in out, out


def test_free_answer_rule_and_strip():
    _use("_rag_fake:search_prompt")
    calls = _gather()
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    seen = {}

    def fake_post(payload):
        seen["user"] = payload["messages"][-1]["content"]
        return {"choices": [{"message": {"content": "버핏의 방식으로 보면 이해할 수 있는 사업만 봅니다 [E1]. 가격과 가치의 차이도 봅니다 [K2]."}}]}
    out = bot.free_answer("buffett", Q, bt, calls, post=fake_post)
    assert "[원문 검색 자료 쓰는 법]" in seen["user"] and "본인의 말로 소개하지 말고" in seen["user"]
    assert "[E1]" not in out["final"] and "[K2]" not in out["final"], out["final"]
    assert "rag_search" in out["shown_names"]


def test_qa_log_line():
    import json
    import tempfile
    _use("_rag_fake:search_prompt")
    calls = _gather()
    bt = bot.build_turn("buffett", Q, calls, concept=True)
    out = {"final": "시험 문서 1에서 버핏은 능력 범위를 말합니다.", "answer_for_scoring": "시험 문서 1에서 버핏은 능력 범위를 말합니다.",
           "ok": True, "fallback": False, "seconds": 1.2, "shown_names": [x["name"] for x in bt["shown"]]}
    with tempfile.TemporaryDirectory() as d:
        os.environ["PERSONA_QA_LOG"] = d
        try:
            p = bot.write_qa_log(bot._LogMeta("buffett", "2026-12-01", True), Q, out, calls)
            p2 = bot.write_qa_log(bot._LogMeta("buffett", "2026-12-01", True), "두 번째", {"final": "x"}, [])
        finally:
            os.environ.pop("PERSONA_QA_LOG")
        lines = [json.loads(x) for x in open(p, encoding="utf-8")]
        if os.name == "posix":
            assert (os.stat(p).st_mode & 0o777) == 0o600, oct(os.stat(p).st_mode)   # 질문·답이 들어 있어 본인만 읽게
    assert p == p2 and len(lines) == 2
    rec = lines[0]
    assert rec["question"] == Q and rec["investor"] == "buffett" and rec["mode"] == "free" and rec["answer"] == out["final"]
    rag = rec["rag"]
    assert rag["status"] == "사용" and rag["prompt_used"] and rag["in_prompt"] and rag["cited_guess"], rag
    assert [i["evidence_id"] for i in rag["prompt_items"]] == ["K1", "K2", "E1", "E2"]
    assert lines[1]["rag"]["status"] == "미호출"
    os.environ["PERSONA_QA_LOG"] = "0"
    try:
        assert bot.write_qa_log(bot._LogMeta("buffett", "2026-12-01", True), Q, out, calls) is None
    finally:
        os.environ.pop("PERSONA_QA_LOG")
    # 오류·시간 초과 구분
    err = [{"name": "rag_search", "args": {}, "result": {"enabled": True, "hits": [], "error": "rag 시간 초과(15초) — 이번 답은 RAG 없이 씀"}}]
    assert bot.rag_log_info(err, {})["status"] == "시간 초과"
    err[0]["result"]["error"] = "rag 오류(ConnectionError: x) — 이번 답은 RAG 없이 씀"
    assert bot.rag_log_info(err, {})["status"] == "검색 실패"
    none = [{"name": "rag_search", "args": {}, "result": {"enabled": True, "hits": []}}]
    assert bot.rag_log_info(none, {})["status"] == "자료 없음"


def test_rag_impl_adapter():
    """rag_impl.search: known_from 우선, 전체 이름 별칭, 걸러진 원문이 있으면 prompt_text 버림(서버는 가짜 _post)."""
    import importlib.util
    sp = importlib.util.spec_from_file_location("rag_impl_t", HERE.parent / "src" / "rag_impl.py")
    ri = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(ri)
    assert ri._published({"known_from": "2026-03-01", "known_from_kind": "verified", "fiscal_year": 2026}) == ("2026-03-01", "verified")
    assert ri._published({"known_from": "2026-03-01", "known_from_kind": "fiscal_year_end"}) == ("2026-03-01", "estimated")
    assert ri.ALIAS["리처드 데니스"] == "dennis" and ri.ALIAS["클리프 애스니스"] == "asness"
    ev = [{"doc_id": "d1", "text": "a", "known_from": "2000-01-01", "known_from_kind": "verified", "evidence_id": "E1"},
          {"doc_id": "d2", "text": "b", "known_from": "2030-01-01", "known_from_kind": "verified", "evidence_id": "E2"}]
    items = [{"evidence_id": "E1", "doc_id": "d1"}, {"evidence_id": "E2", "doc_id": "d2"}, {"evidence_id": "K1", "card_id": "c"}]
    sent = {}

    def fake(path, payload):
        sent.update(payload)
        return {"evidence": [dict(e) for e in ev], "prompt_text": "[K1] … [E1] … [E2] …", "prompt_items": items}
    ri._post = fake
    r = ri.search("q", "리처드 데니스", "2026-12-01", 3)
    assert sent["investor"] == "dennis"
    assert [h["doc_id"] for h in r["hits"]] == ["d1"] and "prompt_text" not in r and "d2" in r["prompt_dropped"], r
    ev[1]["known_from"] = "2001-01-01"
    r = ri.search("q", "dennis", "2026-12-01", 3)
    assert r["prompt_text"] and r["prompt_items"] == items and len(r["hits"]) == 2
    ri.EXT_POLICY = "strict"   # 외부 전송 규칙에 걸려도 같은 처리
    r = ri.search("q", "dennis", "2026-12-01", 3)
    assert r["hits"] == [] and "prompt_text" not in r and "외부 전송" in r["prompt_dropped"]


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"통과 {name}")
            except AssertionError as e:
                fails += 1
                print(f"실패 {name}: {e}")
    _use(None)
    print("전부 통과" if not fails else f"실패 {fails}개")
    sys.exit(1 if fails else 0)
