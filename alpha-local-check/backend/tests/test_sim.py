"""과거 시뮬레이션 API: 휴장일 처리, 가상 매매와 같은 숫자, 미래 정보 차단, 표현 기준, 기록·통계."""
import json
from datetime import date, timedelta

from app import models
from app.policy import find_issues
from app.services.trading import fill_pending
from conftest import admin, signup

HOLIDAY = date(2026, 10, 9)  # 한글날(금) — 지수 없음


def _calendar(db, start=date(2026, 9, 1), end=date(2026, 11, 20)):
    d, i = start, 0
    while d <= end:
        if d.weekday() < 5 and d != HOLIDAY:
            db.add(models.IndexDaily(index_code="KOSPI", date=d, close=2500 + i, change_pct=0.0))
            db.add(models.IndexDaily(index_code="KOSDAQ", date=d, close=800 - i, change_pct=0.0))
            db.add(models.DailyPrice(code="005930", date=d, open=1, high=1, low=1, close=60000 + 100 * i, volume=1))
            db.add(models.DailyPrice(code="091990", date=d, open=1, high=1, low=1, close=30000 - 50 * i, volume=1))
            i += 1
        d += timedelta(days=1)
    db.add(models.Disclosure(rcept_no="20261015000001", code="005930", corp_name="삼성전자", title="분기보고서",
                             rcept_date=date(2026, 10, 15), url="https://dart.fss.or.kr/x"))
    db.commit()


def _pub(db, kind, pid, code, as_of, payload):
    db.add(models.AiContent(kind=kind, persona_id=pid, code=code, item_key="", as_of=as_of, batch_key=f"t/{as_of}",
                            payload=payload, status="published"))
    db.commit()


def test_sim_holiday_rolls_to_next_trading_day(client, db):
    _calendar(db)
    r = client.get("/sim", params={"code": "005930", "date": HOLIDAY.isoformat()})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["base_date"] == "2026-10-12" and j["base_date_note"]
    assert j["result"]["end_date"] == "2026-11-09"  # 10-12 + 28일
    # 4주 뒤가 휴장이면 다음 거래일: 09-11 + 28일 = 10-09(휴장) → 10-12
    j2 = client.get("/sim", params={"code": "005930", "date": "2026-09-11"}).json()
    assert j2["base_date"] == "2026-09-11" and j2["result"]["end_date"] == "2026-10-12"


def test_sim_numbers_match_virtual_trading(client, db):
    _calendar(db)
    h = signup(client)
    from sqlalchemy import select
    uid = db.scalar(select(models.AppUser.id))
    j = client.get("/sim", params={"code": "005930", "date": "2026-10-01"}, headers=h).json()
    res, base, end = j["result"], date.fromisoformat(j["base_date"]), date.fromisoformat(j["result"]["end_date"])
    p = res["practice"]
    assert p["amount"] == 10_000_000 and p["qty"] > 0
    # 같은 수량을 가상 매매로 기준일에 사고 4주 뒤에 팔면 현금 변화가 같아야 한다
    db.add(models.VtAccount(user_id=uid, initial_cash=10_000_000, cash=10_000_000.0))
    db.add(models.VtOrder(user_id=uid, client_ref="b" * 36, code="005930", side="buy", qty=p["qty"], fill_date=base))
    db.commit()
    fill_pending(db, base)
    db.add(models.VtOrder(user_id=uid, client_ref="s" * 36, code="005930", side="sell", qty=p["qty"], fill_date=end))
    db.commit()
    fill_pending(db, end)
    acc = db.get(models.VtAccount, uid)
    db.refresh(acc)
    assert abs((acc.cash - 10_000_000) - p["pnl"]) < 0.01
    fills = {f.side: f for f in db.scalars(select(models.VtFill))}
    assert fills["buy"].price == j["base_close"] and fills["sell"].price == res["end_close"]
    assert fills["buy"].fee == p["buy_fee"] and fills["sell"].fee == p["sell_fee"]
    # 지수 비교: 삼성전자는 KOSPI, 차이(%p) = 종목 - 지수
    ix = res["index"]
    assert ix["code"] == "KOSPI" and abs(ix["diff_pct_point"] - (res["price_change_pct"] - ix["change_pct"])) < 0.011
    assert res["path"]["rows"][0][0] == j["base_date"] and res["path"]["rows"][-1][0] == res["end_date"]
    assert [d["title"] for d in res["disclosures"]] == ["분기보고서"]
    assert res["after_fee_pct"] < res["price_change_pct"]
    # 코스닥 종목은 KOSDAQ 지수와 비교
    assert client.get("/sim", params={"code": "091990", "date": "2026-10-01"}).json()["result"]["index"]["code"] == "KOSDAQ"


def test_sim_personas_use_only_past_content(client, db):
    _calendar(db)
    card = {"text": "버핏은 해자와 장기 현금흐름을 먼저 본다는 점에서 이 회사를 설명합니다.", "points": ["[사실 · C1] 해자", "[추론 · BUF-P#(a)] 장기"],
            "meets_criteria": True, "sources": [{"title": "주주서한", "url": "https://x"}]}
    _pub(db, "opinion_card", "buffett", "005930", date(2026, 10, 2), card)
    _pub(db, "opinion_card", "buffett", "005930", date(2026, 10, 23), {**card, "text": "미래 해설"})
    _pub(db, "opinion_card", "dalio", "005930", date(2026, 9, 1), {**card, "text": "너무 오래된 해설"})
    _pub(db, "quant_dennis", "dennis", "005930", date(2026, 10, 2), {"code": "005930", "rule_condition_met": True,
                                                                      "data_check_ok": True})
    _pub(db, "quant_asness", "asness", "005930", date(2026, 10, 2), {"code": "005930", "combo_score": 40})
    h = signup(client)
    anon = client.get("/sim", params={"code": "005930", "date": "2026-10-05"}).json()
    assert anon["login_required"] and anon["result"]  # 로그인 전: 가격 결과는 보이고 해설·조건은 비어 있다
    assert all(x.get("commentary") is None and x.get("condition_met") is None and x["as_of"] is None for x in anon["personas"])
    j = client.get("/sim", params={"code": "005930", "date": "2026-10-05", "reveal": "false"}, headers=h).json()
    assert j["stage"] == "before" and j["result"] is None
    assert "2026-11" not in json.dumps(j)  # 결과 보기 전 단계에는 4주 뒤 날짜·가격이 없다
    v = {x["persona"]["id"]: x for x in j["personas"]}
    assert list(v) == ["buffett", "dalio", "wood", "burry", "dennis", "asness"]
    assert v["buffett"]["as_of"] == "2026-10-02" and v["buffett"]["commentary"]["text"].startswith("버핏은")
    assert v["buffett"]["commentary"]["points"] == ["[사실] 해자", "[추론] 장기"]  # 내부 코드는 지운다
    assert "meets_criteria" not in json.dumps(v["buffett"])  # LLM 4인은 철학 해설만
    assert v["dalio"]["commentary"] is None and v["wood"]["commentary"] is None
    assert v["dennis"]["condition_met"] is True and v["dennis"]["label"] == "조건 충족"
    assert v["asness"]["condition_met"] is False and v["asness"]["label"] == "조건 미충족"
    assert "combo_score" not in json.dumps(v["asness"])  # 퀀트는 충족/미충족만, 점수 없음
    # 표현 기준: 응답 전체에 매수·매도 라벨·금칙 표현이 없다
    full = client.get("/sim", params={"code": "005930", "date": "2026-10-05"}, headers=h).text
    txt = json.loads(full)
    assert "매수" not in full and "매도" not in full and "관망" not in full
    txt.pop("notices")  # 고지 문구("수익을 보장하지 않습니다")는 검사 대상에서 뺀다
    assert find_issues(json.dumps(txt, ensure_ascii=False)) == []


def test_sim_errors_and_admin_stats(client, db):
    _calendar(db)
    assert client.get("/sim", params={"code": "999999", "date": "2026-10-01"}).status_code == 404
    r = client.get("/sim", params={"code": "000660", "date": "2026-10-01"})  # 일봉 없는 종목
    assert r.status_code == 422 and r.json()["detail"]["error"] == "no_base_price"
    r = client.get("/sim", params={"code": "005930", "date": "2026-11-10"})  # 4주 뒤가 아직 없음
    d = r.json()["detail"]
    assert r.status_code == 422 and d["error"] == "result_not_ready"
    assert d["last_trading_day"] == "2026-11-20" and d["latest_selectable_date"] == "2026-10-23"
    assert client.get("/sim", params={"code": "005930", "date": "2026-10-23"}).status_code == 200
    assert client.get("/sim", params={"code": "005930", "date": "2099-01-01"}).json()["detail"]["error"] == "future_date"
    assert client.get("/sim", params={"code": "005930", "date": "2020-01-01"}).json()["detail"]["error"] == "too_early"  # 12-14: 2023-01-01 이전은 막음
    h = signup(client)
    client.get("/sim", params={"code": "005930", "date": "2026-10-01", "reveal": "false"}, headers=h)
    client.get("/sim", params={"code": "005930", "date": "2026-10-01"}, headers=h)
    s = client.get("/admin/stats/sim", headers=admin(client)).json()
    assert s["counts"]["before_ok"] == 1 and s["counts"]["result_ok"] == 2 and s["counts"]["result_error"] == 4
    assert s["logged_in_users"] == 1
    assert s["top_stocks"][0] == {"code": "005930", "name": "삼성전자", "count": 3}
    assert client.get("/admin/stats/sim", headers=h).status_code == 403


def test_sim_random_picks_priced_stock_with_result(client, db):
    """랜덤 시작은 일봉이 있는 종목, 4주 뒤 종가까지 있는 기준일만 고른다(시세 없는 종목은 고르지 않음)."""
    _calendar(db)
    seen = set()
    for _ in range(15):
        r = client.get("/sim/random")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["code"] in ("005930", "091990")
        seen.add(j["code"])
        assert date.fromisoformat(j["date"]) <= date(2026, 11, 20) - timedelta(days=28)
        assert client.get("/sim", params={"code": j["code"], "date": j["date"]}).status_code == 200
    assert "result" not in client.get("/sim/random").json()  # 결과는 /sim 에서만


def test_sim_random_without_prices_is_404(client, db):
    assert client.get("/sim/random").status_code == 404


def test_stocks_has_price_filter(client, db):
    _calendar(db)
    all_ = client.get("/stocks", params={"size": 200}).json()
    priced = client.get("/stocks", params={"size": 200, "has_price": True}).json()
    assert {s["code"] for s in priced["items"]} <= {"005930", "091990"} and priced["total"] >= 1
    assert all_["total"] >= priced["total"]


def test_market_summary_computed_for_unsaved_dates(client, db):
    """market_summary 저장본이 없는 거래일도 지수·일봉으로 요청 때 계산한다. 휴장일은 404."""
    _calendar(db)
    j = client.get("/market/summary/2026-10-15").json()
    assert j["date"] == "2026-10-15" and "KOSPI" in j["indices"]
    assert j["breadth"]["up"] + j["breadth"]["down"] + j["breadth"]["flat"] == 2 and j["disclosure_count"] == 1
    assert client.get(f"/market/summary/{HOLIDAY.isoformat()}").status_code == 404
    today = client.get("/market/today").json()
    assert today["date"] == "2026-11-20"
    dates = client.get("/market/dates", params={"days": 30}).json()
    assert dates[0] == "2026-11-20" and HOLIDAY.isoformat() not in dates


def test_market_summary_index_ohlv_and_breadth_by_market(client, db):
    """지수 시가·고가·저가·거래량(없으면 null)과 코스피·코스닥별 등락 수. 전체 breadth는 그대로."""
    _calendar(db)
    r = db.get(models.IndexDaily, ("KOSPI", date(2026, 10, 15)))
    r.open, r.high, r.low, r.volume = 2520.0, 2540.5, 2510.25, 456789
    db.commit()
    j = client.get("/market/summary/2026-10-15").json()
    k = j["indices"]["KOSPI"]
    assert (k["open"], k["high"], k["low"], k["volume"]) == (2520.0, 2540.5, 2510.25, 456789)
    q = j["indices"]["KOSDAQ"]
    assert q["open"] is None and q["volume"] is None  # 수집 전 행
    assert j["breadth_by_market"] == {"KOSPI": {"up": 1, "down": 0, "flat": 0},
                                      "KOSDAQ": {"up": 0, "down": 1, "flat": 0}}
    assert j["breadth"] == {"up": 1, "down": 1, "flat": 0}
    rows = client.get("/market/indices", params={"days": 365 * 5}).json()
    row = next(x for x in rows if x["index"] == "KOSPI" and x["date"] == "2026-10-15")
    assert row["high"] == 2540.5 and row["volume"] == 456789
    assert find_issues(json.dumps(j, ensure_ascii=False)) == []


def test_profile_hides_future_information(client, db):
    """재무는 공시일, 지표는 월말 날짜가 기준일 이전인 것만."""
    _calendar(db)
    for y, d in ((2024, date(2025, 3, 11)), (2025, date(2026, 10, 6))):
        db.add(models.StockFinancial(code="005930", year=y, rcept_date=d, fs_div="CFS", revenue=1e12, assets=2e12))
    for d, per in ((date(2026, 8, 31), 10.0), (date(2026, 9, 30), 11.0), (date(2026, 10, 30), 12.0)):
        db.add(models.StockMetric(code="005930", date=d, marcap=1e14, shares=1, per=per, pbr=1.0, bps=None))
    db.commit()
    j = client.get("/stocks/005930/profile", params={"as_of": "2026-10-05"}).json()
    assert [f["year"] for f in j["financials"]] == [2024] and j["metric"]["date"] == "2026-09-30"
    j = client.get("/stocks/005930/profile", params={"as_of": "2026-10-06"}).json()
    assert [f["year"] for f in j["financials"]] == [2025, 2024]  # 공시 당일부터 보인다
    assert client.get("/stocks/005930/profile", params={"as_of": "2025-01-01"}).json()["metric"] is None
    j = client.get("/stocks/000660/profile", params={"as_of": "2026-10-05"}).json()
    assert j["financials"] == [] and j["metric"] is None and "코스피" in j["overview"]
    assert client.get("/stocks/999999/profile").status_code == 404
    assert find_issues(json.dumps(j, ensure_ascii=False)) == []


def test_market_trend_stops_at_base_date(client, db):
    _calendar(db)
    r = client.get("/stocks/005930/market-trend", params={"as_of": "2026-10-12", "days": 3})
    assert [i["date"] for i in r.json()["items"]] == ["2026-10-12", "2026-10-08", "2026-10-07"]  # 휴장일 제외
    assert "disclosure_count" not in r.text and "매수" not in r.text
