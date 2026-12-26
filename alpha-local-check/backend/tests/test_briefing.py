"""매일 브리핑 자동 생성: 없는 인물만 만들고, 자료에 없는 수치·금지 표현은 올리지 않는다"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "batch"))
import make_briefing as mb  # noqa: E402

from app import models  # noqa: E402

DAY = date(2026, 12, 11)
GOOD = "코스피가 5,064.32로 5.36% 내린 하루였어요. 이 관점에서는 기업의 현금 흐름과 부채를 차분히 살펴봐야 한다고 봐요."


def _market(db):
    db.query(models.AiContent).filter_by(kind="briefing").delete()
    db.query(models.IndexDaily).delete()
    db.query(models.DailyPrice).delete()
    db.add(models.IndexDaily(index_code="KOSPI", date=DAY, close=5064.32, change_pct=-5.36))
    db.commit()


def _rows(db):
    return {r.persona_id: r for r in db.query(models.AiContent).filter_by(kind="briefing", as_of=DAY)}


def test_auto_publish_and_rerun(client, db, monkeypatch):
    _market(db)
    calls = []
    monkeypatch.setattr(mb, "ask", lambda *a: calls.append(1) or {"text": GOOD, "used_principles": []})
    assert mb.make(db, None, True) == (DAY, mb.PERSONAS, {})
    assert {r.status for r in _rows(db).values()} == {"published"}
    items = client.get("/briefings/today").json()["items"]
    assert [i["persona"]["id"] for i in items] == mb.PERSONAS
    assert all(i["briefing"]["as_of"] == str(DAY) for i in items)
    assert mb.make(db, None, True) == (DAY, [], {}) and len(calls) == 4  # 다시 돌려도 새 요청 없음


def test_without_auto_publish_waits_for_review(client, db, monkeypatch):
    _market(db)
    monkeypatch.setattr(mb, "ask", lambda *a: {"text": GOOD, "used_principles": []})
    mb.make(db, None, False)
    assert {r.status for r in _rows(db).values()} == {"pending"}


def test_rejects_wrong_numbers_and_banned_words(client, db, monkeypatch):
    _market(db)
    for text in (GOOD.replace("5.36", "7.77"), GOOD.replace("살펴봐야", "매수하세요, 살펴봐야")):
        monkeypatch.setattr(mb, "ask", lambda *a, t=text: {"text": t, "used_principles": []})
        _, done, failed = mb.make(db, None, True)
        assert done == [] and set(failed) == set(mb.PERSONAS) and not _rows(db)


def test_one_failure_keeps_the_rest(client, db, monkeypatch):
    _market(db)

    def ask(_c, system, _u):
        if "마이클 버리 관점" in system:
            raise RuntimeError("Gemini 응답 503")
        return {"text": GOOD, "used_principles": []}
    monkeypatch.setattr(mb, "ask", ask)
    _, done, failed = mb.make(db, None, True)
    assert len(done) == 3 and list(failed) == ["burry"]
