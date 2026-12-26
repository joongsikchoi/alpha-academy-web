"""챗봇 하루 상한: 실제 Gemini를 부르지 않고 가짜 챗봇으로 확인한다."""
import sys
import types

import pytest

from app.services import persona_chat as pc


class FakeConv:
    def __init__(self, persona, free=True):
        self.persona = persona

    def ask(self, q):
        sys.modules["chat"].CALL_LOG += [{}, {}]  # 질문 하나에 Gemini 2번
        return {"final": "교육용 답변이에요.", "ok": True, "seconds": 0.1}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("CHAT_ENABLED", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setitem(sys.modules, "chat", types.SimpleNamespace(CALL_LOG=[]))
    bot = types.SimpleNamespace(Conversation=FakeConv, customer_view=lambda t, p: t)
    monkeypatch.setattr(pc, "_load", lambda: bot)
    monkeypatch.setattr(pc, "PER_USER_PER_MIN", 1000)
    pc._day.update(key="", calls=0, users={})
    pc._sessions.clear()
    return pc


def test_user_daily_limit(fake, monkeypatch):
    monkeypatch.setattr(pc, "USER_DAILY", 3)
    for i in range(3):
        assert pc.ask(1, "buffett", f"질문{i}", "s")["answer"]
    with pytest.raises(pc.ChatBusy, match="하루 3번"):
        pc.ask(1, "buffett", "또", "s")
    assert pc.ask(2, "buffett", "다른 사람", "s")["answer"]  # 다른 사람은 된다


def test_total_daily_calls(fake, monkeypatch):
    monkeypatch.setattr(pc, "DAILY_CALLS", 4)
    pc.ask(1, "dalio", "a", "s")
    pc.ask(2, "dalio", "b", "s")
    assert pc._day["calls"] == 4
    with pytest.raises(pc.ChatBusy, match="오후 5시"):
        pc.ask(3, "dalio", "c", "s")
    pc._day["key"] = "2000-01-01"  # 날이 바뀌면 다시 된다
    assert pc.ask(3, "dalio", "c", "s")["answer"]
