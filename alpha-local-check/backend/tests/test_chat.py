"""챗봇 연결 시험: 진짜 Gemini는 부르지 않고 가짜 Conversation으로 흐름만 본다."""
import types

from app.services import persona_chat
from tests.conftest import signup


class FakeConv:
    def __init__(self, investor, free=False):
        self.investor, self.n = investor, 0

    def ask(self, q, log=None):
        self.n += 1
        if "추천" in q:
            return {"final": "지금 매수하세요", "ok": True, "seconds": 0.1}
        return {"final": f"{self.investor} {self.n}번째 답: {q}", "ok": True, "seconds": 0.1}


def fake_bot():
    return types.SimpleNamespace(Conversation=FakeConv, customer_view=lambda final, inv: final)


def test_chat_off_by_default(client, monkeypatch):
    monkeypatch.delenv("CHAT_ENABLED", raising=False)
    h = signup(client)
    assert client.get("/chat/status").json()["enabled"] is False
    r = client.post("/chat", json={"persona_id": "buffett", "question": "버핏은 어떻게 투자해?"}, headers=h)
    assert r.status_code == 503


def test_chat_flow(client, monkeypatch):
    monkeypatch.setenv("CHAT_ENABLED", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(persona_chat, "_bot", fake_bot())
    persona_chat._sessions.clear()
    persona_chat._calls.clear()
    h = signup(client)
    assert client.post("/chat", json={"persona_id": "buffett", "question": "x"}).status_code in (401, 403)
    r = client.post("/chat", json={"persona_id": "buffett", "question": "삼성전자는?"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["turn"] == 1 and "1번째" in r.json()["answer"]
    r = client.post("/chat", json={"persona_id": "buffett", "question": "그 회사 부채는?"}, headers=h)
    assert r.json()["turn"] == 2  # 같은 대화 이어받기
    r = client.post("/chat", json={"persona_id": "dalio", "question": "거시 국면은?"}, headers=h)
    assert r.json()["turn"] == 1  # 투자자를 바꾸면 새 대화
    r = client.post("/chat", json={"persona_id": "dalio", "question": "종목 추천해줘"}, headers=h)
    assert r.json()["blocked"] is True and "매수하세요" not in r.json()["answer"]
    assert client.post("/chat", json={"persona_id": "nobody", "question": "q"}, headers=h).status_code == 422
    for _ in range(5):
        client.post("/chat", json={"persona_id": "dalio", "question": "q"}, headers=h)
    assert client.post("/chat", json={"persona_id": "dalio", "question": "q"}, headers=h).status_code == 429
