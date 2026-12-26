"""주 1회 의견 카드·논쟁: 한 주에 한 번만, 검사 통과분만 게시, 계산과 다른 글은 올리지 않는다"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "batch"))
import card_tables as ct  # noqa: E402
import make_cards as mc  # noqa: E402
import make_debate as md  # noqa: E402
import weekly  # noqa: E402
from conftest import signup  # noqa: E402

from app import models as m  # noqa: E402

FRI = date(2026, 12, 11)
CODES = [f"9{i:04d}0" for i in range(8)]


@pytest.fixture
def market(db):
    """8종목 400일치 시세와 월말 지표. 끝나면 지운다."""
    def clear():
        db.rollback()
        for t in (m.DailyPrice, m.IndexDaily, m.StockMetric):
            db.query(t).delete()
        db.query(m.AiContent).filter(m.AiContent.kind.in_(("opinion_card", "quant_dennis", "quant_asness", "debate"))).delete()
        db.query(m.StockFinancial).filter(m.StockFinancial.code.in_(CODES)).delete()
        db.query(m.Stock).filter(m.Stock.code.in_(CODES)).delete()
        db.commit()
    clear()
    days = [d for i in range(430, -1, -1) if (d := FRI - timedelta(days=i)).weekday() < 5]
    for n, c in enumerate(CODES):
        db.add(m.Stock(code=c, name=f"시험{n}", market="KOSPI", sector="화학", is_listed=True))
        db.flush()
        px = 10000 * (n + 1)
        for i, d in enumerate(days):
            p = px * (1 + 0.0005 * (n - 3) * i / 2 + 0.01 * ((i * (n + 3)) % 5 - 2) / 2)
            db.add(m.DailyPrice(code=c, date=d, open=p, high=p * 1.01, low=p * .99, close=p, volume=1_000_000))
            if d == date(2026, 11, 27):
                db.add(m.StockMetric(code=c, date=d, marcap=p * 1e7, shares=10_000_000, per=8.0 + n, pbr=.5 + n / 4, bps=p / (.5 + n / 4)))
        for y in (2023, 2024, 2025):
            db.add(m.StockFinancial(code=c, year=y, rcept_date=date(y + 1, 3, 10), fs_div="CFS", revenue=1e12 * (y - 2020), assets=2e11,
                                    capex=5e10, net_income=1e10, equity=1e11))
    for i, d in enumerate(days):
        db.add(m.IndexDaily(index_code="KOSPI", date=d, close=5000 + 30 * ((i * 7) % 11), change_pct=0.0))
        db.add(m.IndexDaily(index_code="KOSDAQ", date=d, close=700 + i % 5, change_pct=0.0))
    db.commit()
    yield db
    clear()


def _card(code, met="", extra=""):
    return {"code": code, "summary": f"이 종목은 기준에 {met}비추어 차분히 살펴볼 점이 있어요.{extra}", "points": ["[사실 · C1] 표의 값이에요.", "[추론 · P1] 더 확인해야 한다고 봐요."],
            "check_questions": ["무엇으로 버나요?", "빚은 얼마나 되나요?"], "used_principles": []}


def _ask(calls, **kw):
    def ask(_c, _s, user, _schema):
        calls.append(user)
        return {"cards": [_card(c, **kw) for c in CODES if f"({c})" in user]}
    return ask


def test_target_day(market):
    db, t = market, weekly.target_day
    assert t(db, FRI) == FRI and t(db, FRI + timedelta(days=3)) == FRI          # 금요일 수집 뒤, 다음 월요일 아침
    db.query(m.DailyPrice).filter(m.DailyPrice.date == FRI).delete()
    db.commit()
    assert t(db, FRI) == FRI - timedelta(days=7)                                # 금요일 장이 안 끝났으면 지난주
    assert t(db, FRI + timedelta(days=1)) == FRI - timedelta(days=1)            # 금요일이 휴일이었던 주
    db.rollback()


def test_cards_once_a_week(market, monkeypatch):
    calls = []
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", _ask(calls))
    day, done, failed = mc.make(market, None, True, 50, FRI)
    assert day == FRI and not failed and {k: done[k] for k in mc.PERSONAS} == dict.fromkeys(mc.PERSONAS, 8)  # 보통주 전부
    assert done["dennis"] and done["asness"] and done["rule"] == 0 and len(calls) == 4  # 8종목 = 1번씩 × 4명
    rows = market.query(m.AiContent).filter_by(as_of=FRI, kind="opinion_card").all()
    assert {r.status for r in rows} == {"published"} and all(r.check_status == "pass" for r in rows)
    assert mc.make(market, None, True, 50, FRI + timedelta(days=3)) == (FRI, {"rule": 0}, {}) and len(calls) == 4  # 다시 돌려도 새 요청 없음


def test_cards_rotate_oldest_first(market, monkeypatch):
    """하루 몫만 AI로 쓰고 나머지는 규칙 카드로 채운다. 다음 날은 AI 카드가 없는(가장 오래된) 종목부터."""
    calls = []
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", _ask(calls))
    _, done, _ = mc.make(market, None, True, 3, FRI)
    big = {c for (c,) in market.query(m.AiContent.code).filter_by(kind="opinion_card", persona_id="buffett", item_key="")}
    assert done["buffett"] == 3 and big == set(CODES[-3:])          # 시가총액 큰 3종목 먼저
    assert done["rule"] == 5 * 4                                    # 나머지 5종목 × 4명은 규칙 카드
    rule = market.query(m.AiContent).filter_by(kind="opinion_card", persona_id="buffett", item_key="rule").first()
    assert rule.status == "published" and rule.payload["rule_only"] and "개 중" in rule.payload["text"]
    # 다음 거래일 시세가 들어오면 AI 카드가 없는 종목부터 쓴다(규칙 카드는 '안 쓴 것'으로 본다)
    nxt = FRI + timedelta(days=3)
    for c in CODES:
        last = market.query(m.DailyPrice).filter_by(code=c, date=FRI).one()
        market.add(m.DailyPrice(code=c, date=nxt, open=last.close, high=last.close, low=last.close, close=last.close, volume=1_000_000))
    market.add(m.IndexDaily(index_code="KOSPI", date=nxt, close=5000, change_pct=0.0))
    market.add(m.IndexDaily(index_code="KOSDAQ", date=nxt, close=700, change_pct=0.0))
    market.commit()
    _, done, _ = mc.make(market, None, True, 3, nxt)
    got = {c for (c,) in market.query(m.AiContent.code).filter_by(kind="opinion_card", persona_id="buffett", item_key="", as_of=nxt)}
    assert got == set(CODES[2:5]) and done["rule"] == 0             # 다음 큰 3종목, 규칙 카드는 7일 안 것이 있어 다시 안 넣음
    market.query(m.DailyPrice).filter_by(date=nxt).delete()
    market.query(m.IndexDaily).filter_by(date=nxt).delete()
    market.commit()


def test_daily_share_counts_cards_made_today(market, monkeypatch):
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", _ask([]))
    monkeypatch.setattr(mc, "ROUND_DAYS", 4)                         # 8종목 ÷ 4일 = 하루 2종목
    mc.make(market, None, True, None, FRI)
    assert mc.made_today(market, weekly.kst_today()) == 2


def test_cards_wait_without_auto_publish(market, monkeypatch):
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", _ask([]))
    mc.make(market, None, False, 50, FRI)
    assert {r.status for r in market.query(m.AiContent).filter_by(as_of=FRI)} == {"pending"}


@pytest.mark.parametrize("extra", [" 연 수익률은 77.7%예요.", " 지금 매수하세요."])
def test_bad_cards_are_dropped(market, monkeypatch, extra):
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", _ask([], extra=extra))
    _, done, failed = mc.make(market, None, True, 50, FRI)
    assert set(done) == {"dennis", "asness", "rule"} and len(failed) == 32


def test_met_count_must_match():
    c = {"principles": [], "criteria": []}
    block = mc.stock_block("시험", "900000", FRI, "[기준 충족표] 5개 중 2개 충족")
    assert mc.check_card(_card("900000", extra=" 5개 중 2개 충족이에요."), block, c) == ""
    assert "충족 개수" in mc.check_card(_card("900000", extra=" 2개 중 5개 충족이에요."), block, c)


def test_broken_tag_is_repaired():
    for t in ("[사실 p W-C1] 값", "[사실 · W-C1] 값", "[사실 W-C1] 값", "[사실 ㆍ W-C1] 값", "[사실· W-C1] 값",
              "- [사실 · W-C1] 값", "│ 사실 · W-C1 │ 값", "[ 사실 · W-C1 ] 값", "[fact · W-C1] 값"):
        assert mc.clean({"points": [t]})["points"] == ["[사실 · W-C1] 값"], t
    assert mc.clean({"points": ["[사실 · roe_latest] 값"]})["points"] == ["[사실 · roe_latest] 값"]


def test_disappear_is_not_advice():
    assert not mc.find_issues("경쟁력이 사라지면 어떻게 될까요?") and mc.find_issues("지금 사라")


def test_stops_after_two_failed_calls(market, monkeypatch):
    calls = []

    def ask(*a):
        calls.append(1)
        raise RuntimeError("Gemini 응답 429")
    monkeypatch.setattr(mc, "CALL_GAP_S", 0)
    monkeypatch.setattr(mc, "ask", ask)
    _, done, failed = mc.make(market, None, True, 50, FRI)
    assert len(calls) == 2 and failed and "buffett" not in done


def test_split_stock_is_excluded():
    d = date(2026, 1, 1)
    rows = [(d + timedelta(days=i), 101.0, 100.0 if i < 50 else 20.0, 1000) for i in range(100)]
    assert not ct.continuous(rows) and ct.dennis("분할", "900000", rows, rows[-1][0]) is None


def _api(issue, day, _log):
    ids = ["buffett", "burry", "wood", "dalio", "asness", "dennis"]
    body = "이 방식에서는 정해 둔 기준을 차례대로 점검하고 자료를 더 확인해야 한다고 봅니다. " * 3
    return {"id": f"debate-{weekly.week_id(day)}", "week": weekly.week_id(day), "issue": issue | {"related_stocks": []}, "disclaimer": "AI가 재구성한 해석",
            "opinions": [{"persona_id": i, "name": i, "headline": "기준을 봅니다", "body": body, "stance": "neutral", "stance_label": "중립", "style": "x"} for i in ids],
            "matchups": [{"personas": [a, b], "turns": [{"from": a, "to": b, "body": body}, {"from": b, "to": a, "body": body}]} for a, b in zip(ids[::2], ids[1::2])],
            "summary": {"headline": "h", "agree": [], "disagree": ["d"], "settle": ["s"]}}


def test_debate_once_a_week(market, client, monkeypatch):
    monkeypatch.delenv("NAVER_CLIENT_ID", raising=False)
    n = []
    run = lambda *a: n.append(1) or _api(*a)  # noqa: E731
    week, msg = md.make(market, True, FRI, lambda *_: None, run)
    assert week == "2026-W50" and "게시" in msg
    assert md.make(market, True, FRI + timedelta(days=3), lambda *_: None, run)[0] is None and len(n) == 1
    d = client.get("/debates", headers=signup(client, "weekly@x.kr")).json()
    assert len(d) == 1 and d[0]["as_of"] == str(FRI)


def test_incomplete_debate_waits_for_review(market, client):
    def run(*a):
        api = _api(*a)
        api["opinions"][2]["body"] = "짧음"
        return api
    _, msg = md.make(market, True, FRI, lambda *_: None, run)
    assert "검수 대기" in msg and client.get("/debates", headers=signup(client, "weekly@x.kr")).json() == []


def test_disclosure_issue_picks_theme_with_big_companies(market):
    def add(code, title, d, n):
        market.add(m.Disclosure(rcept_no=f"2026121{n:04d}", code=code, corp_name=f"회사{code}", title=title, rcept_date=d,
                                url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={n}"))
    for i, c in enumerate(CODES[:4]):  # 대형사 4곳 유상증자
        add(c, "주요사항보고서(유상증자결정)", FRI - timedelta(days=i), i)
    add(CODES[5], "[기재정정]주요사항보고서(주식소각결정)", FRI, 50)  # 1곳뿐인 주제는 못 고른다
    add(CODES[0], "주요사항보고서(유상증자결정)", FRI - timedelta(days=9), 60)  # 지난주 공시는 세지 않는다
    market.commit()
    try:
        i = md.disclosure_issue(market, FRI)
        assert i["title"] == "유상증자·전환사채 발행 공시 4건, 대형사 4곳" and i["source"]["mode"] == "dart"
        assert "유상증자 4건" in i["summary"] and len(i["articles"]) == 4 and i["articles"][0]["url"].startswith("https://dart")
        assert md.disclosure_issue(market, FRI, i["title"]) is None  # 지난주와 같은 주제는 피한다
        assert md.pick_issue(market, FRI, lambda *_: None)["source"]["mode"] == "dart"
    finally:
        market.query(m.Disclosure).filter(m.Disclosure.code.in_(CODES)).delete()
        market.commit()


def test_flagged_debate_is_made_again(market, client):
    n = []

    def run(*a):
        n.append(1)
        api = _api(*a)
        if len(n) == 1:
            api["opinions"][0]["body"] += " 확실한 수익을 줍니다."
        return api
    _, msg = md.make(market, True, FRI, lambda *_: None, run)
    assert len(n) == 2 and "게시" in msg
