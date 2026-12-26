"""개발 경로(--strict·--dev·bot.ask) 답 개선 점검 — RAG 팀원 요청서(2026-12-09) A1·A2·A3·B1~B4. Gemini를 부르지 않는다.

실행(프로젝트 루트에서): .venv/bin/python -X utf8 tests/test_dev_path.py   (pytest tests/test_dev_path.py 도 됨)
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE)]
os.environ.setdefault("PERSONA_QA_LOG", "0")
os.environ.pop("PERSONA_RAG_AS_OF", None)

import bot  # noqa: E402
import checks  # noqa: E402
import present  # noqa: E402
import rag_slot  # noqa: E402

TODAY_REAL = dt.date.today().isoformat()


def _use(spec):
    os.environ["PERSONA_RAG_MODULE"] = spec
    rag_slot.reset()


# ---- A1
def test_a1_rag_server_keeps_hf_home():
    code = "import sys; sys.path.insert(0, %r); import rag_server, os; print(rag_server.HF_HOME, os.environ['HF_HOME'])" % str(HERE.parent / "src")
    env = {k: v for k, v in os.environ.items() if k not in ("HF_HOME", "PERSONA_RAG_HF_HOME")}
    out = subprocess.run([sys.executable, "-c", code], env={**env, "HF_HOME": "/x/models"}, capture_output=True, text=True).stdout.split()
    assert out == ["/x/models", "/x/models"], out
    out = subprocess.run([sys.executable, "-c", code], env={**env, "HF_HOME": "/x/models", "PERSONA_RAG_HF_HOME": "/y"},
                         capture_output=True, text=True).stdout.split()
    assert out == ["/y", "/y"], out


# ---- A2
def test_a2_rag_as_of_rules():
    assert bot.rag_as_of("터틀 방식에서는 언제 손절했어요?") == TODAY_REAL
    assert bot.rag_as_of("2008년 서한에서 버핏은 뭐라고 했나요?") == TODAY_REAL       # 연도만: 날짜 지정 아님
    assert bot.rag_as_of("2020-03-31 기준으로 버핏 방식은?") == "2020-03-31"
    assert bot.rag_as_of("2008년 말 기준으로 보면") == "2008-12-31"
    assert bot.rag_as_of("2015년 6월 시점에서") == "2015-06-30"
    assert bot.rag_as_of("2019년 3월 5일 기준") == "2019-03-05"
    assert bot.rag_as_of("2099년 기준") == TODAY_REAL                              # 미래 날짜는 무시
    assert bot.rag_as_of("버핏의 투자법", "2010-01-01") == "2010-01-01"           # 호출자가 준 과거 기준일
    os.environ["PERSONA_RAG_AS_OF"] = "2026-12-01"
    try:
        assert bot.rag_as_of("2020-03-31 기준") == "2026-12-01"                    # 평가용 고정값이 가장 우선
    finally:
        os.environ.pop("PERSONA_RAG_AS_OF")


def test_a2_gather_passes_rag_as_of_only_to_rag():
    _use("_rag_fake:search")
    calls, _ = bot.gather("dennis", "터틀 방식에서는 언제 손절했어요?", llm_rounds=0, concept=True)
    rc = next(c for c in calls if c["name"] == "rag_search")
    assert rc["args"]["as_of"] == TODAY_REAL
    assert all(c["args"].get("as_of") in (None, bot.TODAY) for c in calls if c["name"] != "rag_search")


# ---- B1·A3
def test_b1_dev_clean():
    calls = [{"name": "rag_search", "args": {}, "result": {"hits": [{"doc_id": "dennis_turtle_2007", "title": "[third_party] Way of the Turtle",
                                                                       "published_at": "2007-03-01"}]}}]
    raw = ("① 데니스의 판단 순서: …\n\n② 기준별 실제 수치\n- 매출 성장률 업종 안 백분위(rev_g_sp) 80, PER 업종 5분위(per_sector5) 2 [PB-BUF-1].\n"
           "- 이 종목은 추세에 가깝습니다(근거 문장 조회 근거 문장). 한국 규칙 [KR-01]\n"
           "- 손절은 2N입니다 [dennis_turtle_2007].\n출처: get_principles / kr_market_rules / rag_search / brk_letter_1989 / dennis_turtle_2007 / 2026-Q3")
    out = bot.dev_clean(raw, calls)
    for bad in ("rev_g_sp", "per_sector5", "PB-BUF-1", "KR-01", "근거 문장 조회", "get_principles", "rag_search", "[dennis_turtle_2007]", "brk_letter"):
        assert bad not in out, (bad, out)
    assert "(Way of the Turtle(2007))" in out and "버크셔 주주서한(1989)" in out and "투자 원칙 자료" in out and "2026-Q3" in out, out
    os.environ["BOT_RAW_FINAL"] = "1"
    try:
        assert bot.dev_clean(raw, calls) == raw
    finally:
        os.environ.pop("BOT_RAW_FINAL")


def test_b1_customer_view_too():
    out = present.customer_view("백분위(rev_g_sp)는 80입니다. 패턴에 가깝습니다(근거 문장 조회 근거 문장).\n출처: get_principles", "버핏")
    assert "rev_g_sp" not in out and "( " not in out and "근거 문장 조회" not in out, out


# ---- B2·B3·B4
def test_b2_sections_follow_question():
    _use("_rag_fake:search")
    q = "버핏은 투자 실수를 어떻게 받아들였나요?"
    calls, _ = bot.gather("buffett", q, llm_rounds=0, concept=True)
    bt = bot.build_turn("buffett", q, calls, concept=True)
    assert "③·④ 섹션은 제목째 쓰지 마세요" in bt["user"], bt["user"][:600]
    assert bt["quarters"] == []        # 13F 섹션을 안 쓰면 기준 분기도 요구하지 않음
    fb = bot.fallback_concept("buffett", q, calls, bt["shown"], used_llm=False)
    assert "③" not in fb and "④" not in fb and "②" in fb
    q2 = "버핏의 13F 보유 종목을 보면 한국 주식에는 어떻게 적용하나요?"
    calls2, _ = bot.gather("buffett", q2, llm_rounds=0, concept=True)
    bt2 = bot.build_turn("buffett", q2, calls2, concept=True)
    assert "제목째 쓰지 마세요" not in bt2["user"]
    # 검사: 투자법 답은 ②만 있어도 섹션 누락이 아님
    v = checks.check("① …\n\n핵심 답: …\n\n② 판단 단계별 원칙\n1) … [brk_letter_1996] [brk_letter_1989]\n출처: get_principles",
                     bt["tool_texts"], q, set(), concept=True)
    assert not any("섹션" in p for p in v["problems"]), v["problems"]


def test_b2_b4_length_and_number_rules_in_prompts():
    for sp in (bot.system_prompt("buffett", split=False), bot.system_prompt("buffett", split=True), bot.system_prompt_concept("dennis")):
        assert "1,000~1,300자" in sp and "핵심 답:" in sp and "AUC·샤프" in sp
        assert "15~25줄" not in sp and "25~40줄" not in sp
    assert "1~2개만" in bot.system_prompt_concept("buffett")


def test_b3_core_first_and_final():
    head = bot.section1("buffett")
    body = "핵심 답: 버핏은 실수를 서한에서 밝혔습니다 [brk_letter_1989].\n\n② 판단 단계별 원칙\n1) … [brk_letter_1996]\n출처: get_principles / brk_letter_1989"
    out = bot.core_first(head + "\n\n" + body, head)
    assert out.startswith("핵심 답: 버핏은") and out.index(head) > 0 and out.index(head) < out.index("②")
    assert bot.core_first(head + "\n\n② …", head) == head + "\n\n② …"   # 핵심 답이 없으면 그대로
    _use("_rag_fake:search")
    q = "버핏은 투자 실수를 어떻게 받아들였나요?"
    calls, _ = bot.gather("buffett", q, llm_rounds=0, concept=True)

    def post(payload):
        return {"choices": [{"message": {"content": body}}], "usage": {}}
    r = bot.answer("buffett", q, calls, post=post, concept=True)
    assert r["ok"], [a["validation"]["problems"] for a in r["attempts"]]
    assert r["final"].startswith("핵심 답:") and "brk_letter" not in r["final"] and "버크셔 주주서한" in r["final"]
    assert "[brk_letter_1989]" in r["final_raw"] and "[brk_letter_1989]" in r["answer_for_scoring"]   # 채점용은 원본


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
    print("전부 통과" if not fails else f"실패 {fails}개")
    sys.exit(1 if fails else 0)
