from datetime import date, datetime, timedelta
from uuid import uuid4

from app import models
from app.timeutil import kst_today
from app.services.ingest import load_new
from app.services.storage import LocalSource
from app.services.trading import fill_pending, target_fill_date
from conftest import admin, signup


def test_health_and_personas(client):
    assert client.get("/health").json()["status"] == "ok"
    ps = client.get("/personas").json()
    assert [p["id"] for p in ps] == ["buffett", "dalio", "wood", "burry", "dennis", "asness"]


def test_auth_flow(client):
    h = signup(client)
    assert client.get("/auth/me", headers=h).json()["nickname"] == "학생"
    assert client.post("/auth/signup", json={"email": "u@x.kr", "password": "password1", "nickname": "a",
                                             "consent": True}).status_code == 409
    assert client.post("/auth/signup", json={"email": "z@x.kr", "password": "password1", "nickname": "a",
                                             "consent": False}).status_code == 400
    r = client.post("/auth/login", json={"email": "u@x.kr", "password": "password1"}).json()
    r2 = client.post("/auth/refresh", json={"refresh_token": r["refresh_token"]})
    assert r2.status_code == 200
    # 사용자 토큰으로 관리자 API 불가
    assert client.get("/admin/dashboard", headers=h).status_code == 403


def test_email_signup_can_be_closed(client, monkeypatch):
    from app.routers import auth
    monkeypatch.setattr(auth, "EMAIL_SIGNUP", False)
    r = client.post("/auth/signup", json={"email": "n@x.kr", "password": "password1", "nickname": "a", "consent": True})
    assert r.status_code == 404
    assert client.post("/auth/login", json={"email": "n@x.kr", "password": "password1"}).status_code == 401


def test_withdraw_removes_only_my_data(client, db):
    from app.db import Base
    h, other = signup(client), signup(client, "other@x.kr")
    uid, oid = (client.get("/auth/me", headers=x).json()["id"] for x in (h, other))
    for i in (uid, oid):
        db.add(models.VtAccount(user_id=i, initial_cash=100, cash=100.0))
        o = models.VtOrder(user_id=i, client_ref=str(uuid4()), code="005930", side="buy", qty=1, fill_date=date(2026, 12, 1))
        db.add(o)
        db.flush()
        db.add(models.VtFill(order_id=o.id, user_id=i, code="005930", side="buy", qty=1, price=1, fee=0,
                             trade_date=date(2026, 12, 1)))
        db.add(models.BasketItem(user_id=i, code="005930", weight=1))
        db.add(models.Note(user_id=i, client_ref=str(uuid4()), body="메모", review_due=date(2026, 12, 29)))
        db.add(models.SimLog(user_id=i, code="005930", base_date=date(2026, 1, 5), stage="before", status="ok"))
    db.commit()
    assert client.delete("/me").status_code == 401
    assert client.delete("/me", headers=h).status_code == 204
    db.expire_all()
    for t in Base.metadata.sorted_tables:
        for fk in t.foreign_keys:
            if fk.column.table.name == "app_user":
                assert db.query(t).filter(fk.parent == uid).count() == 0, t.name
    assert db.get(models.AppUser, uid) is None and db.query(models.SimLog).count() == 2
    assert db.query(models.Note).filter_by(user_id=oid).count() == 1 and db.query(models.VtFill).count() == 1
    assert client.get("/auth/me", headers=h).status_code == 401  # 남은 토큰도 못 쓴다
    assert client.get("/auth/me", headers=other).status_code == 200


def test_diagnosis_and_idempotency(client):
    h = signup(client)
    cfg = client.get("/diagnosis/config").json()
    assert len(cfg["items"]) == 6 and len(cfg["personas"]) == 6
    ref = str(uuid4())
    body = {"client_ref": ref, "answers": [2, 2, 3, 2, 2, 3]}  # 규칙·기계적 쪽 답
    r = client.post("/me/diagnosis", json=body, headers=h).json()
    assert r["top_persona"] in ("dennis", "asness")
    r2 = client.post("/me/diagnosis", json=body, headers=h).json()
    assert r2["id"] == r["id"]  # 같은 client_ref 재전송은 한 번만 저장
    assert client.post("/me/diagnosis", json={"client_ref": str(uuid4()), "answers": [0]}, headers=h).status_code == 400


def test_basket_summary(client):
    h = signup(client)
    r = client.put("/me/basket", json={"items": [{"code": "005930", "weight": 6}, {"code": "000660", "weight": 3},
                                                 {"code": "035720", "weight": 1}]}, headers=h).json()
    s = r["summary"]
    assert s["count"] == 3 and abs(s["top_weight"] - 0.6) < 1e-9
    assert s["max_sector"] == "정보기술" and s["warnings"]
    assert client.put("/me/basket", json={"items": [{"code": "999999", "weight": 1}]}, headers=h).status_code == 400


def _prices(db, d, closes):
    for code, c in closes.items():
        db.add(models.DailyPrice(code=code, date=d, open=c, high=c, low=c, close=c, volume=100))
    db.add(models.IndexDaily(index_code="KOSPI", date=d, close=2500, change_pct=0.1))
    db.commit()


def test_virtual_trading(client, db):
    h = signup(client)
    d0 = date(2026, 11, 24)
    _prices(db, d0, {"005930": 100000, "000660": 200000})
    acc = client.get("/me/vt/account", headers=h).json()
    assert acc["cash"] == 10_000_000 and acc["badge"] == "연습 체결"
    # 매수 주문 2건: 하나는 잔고 초과(접수 단계에서 거절), 하나는 정상
    assert client.post("/me/vt/orders", json={"client_ref": str(uuid4()), "code": "000660", "side": "buy", "qty": 100},
                       headers=h).status_code == 400
    ref = str(uuid4())
    o = client.post("/me/vt/orders", json={"client_ref": ref, "code": "005930", "side": "buy", "qty": 10}, headers=h).json()
    assert o["status"] == "pending"
    assert client.post("/me/vt/orders", json={"client_ref": ref, "code": "005930", "side": "buy", "qty": 10},
                       headers=h).json()["id"] == o["id"]
    # 매도는 보유 전엔 불가
    assert client.post("/me/vt/orders", json={"client_ref": str(uuid4()), "code": "005930", "side": "sell", "qty": 1},
                       headers=h).status_code == 400
    # 12-14: 체결 전 주문은 취소할 수 있고, 취소한 주문은 체결되지 않는다(두 번 취소하면 400)
    c = client.post("/me/vt/orders", json={"client_ref": str(uuid4()), "code": "005930", "side": "buy", "qty": 1}, headers=h).json()
    assert client.delete(f"/me/vt/orders/{c['id']}", headers=h).json()["status"] == "cancelled"
    assert client.delete(f"/me/vt/orders/{c['id']}", headers=h).status_code == 400
    # 체결일을 시험 날짜로 맞추고 종가 체결
    d1 = date(2026, 11, 25)
    _prices(db, d1, {"005930": 101000})  # 000660 은 이날 시세 없음 (거래정지 가정)
    db.query(models.VtOrder).update({"fill_date": d1})
    db.commit()
    s = fill_pending(db, d1)
    assert s["filled"] == 1
    acc = client.get("/me/vt/account", headers=h).json()
    assert acc["holdings"][0]["qty"] == 10 and acc["holdings"][0]["avg_price"] == 101000
    assert acc["cash"] == round(10_000_000 - 1_010_000 * 1.0025)
    # 거래정지 종목 주문은 체결일에 거절
    db.add(models.VtOrder(user_id=1, client_ref=str(uuid4()), code="000660", side="buy", qty=1, fill_date=d1))
    db.commit()
    assert fill_pending(db, d1)["rejected"] == 1
    # 휴장일(지수 없음)이면 다음 거래일로 미룸
    db.add(models.VtOrder(user_id=1, client_ref=str(uuid4()), code="005930", side="sell", qty=5, fill_date=date(2026, 11, 26)))
    db.commit()
    assert fill_pending(db, date(2026, 11, 26))["deferred"] == 1
    orders = client.get("/me/vt/orders", headers=h).json()
    assert any(x["status"] == "rejected" and "종가" in x["reject_reason"] for x in orders)
    assert any(x.get("fill", {}).get("price") == 101000 for x in orders)
    # 11-30: 주문 메모·거래별 노트·자산 기록·초기화
    filled = next(x for x in orders if x.get("fill"))
    n = client.post("/me/notes", json={"client_ref": str(uuid4()), "code": "005930", "order_id": filled["id"], "body": "첫 노트"}, headers=h).json()
    n2 = client.post("/me/notes", json={"client_ref": str(uuid4()), "code": "005930", "order_id": filled["id"], "body": "고친 노트"}, headers=h).json()
    assert n2["id"] == n["id"] and n2["body"] == "고친 노트" and n2["order_id"] == filled["id"]
    assert client.put(f"/me/notes/{n['id']}", json={"body": "다시"}, headers=h).json()["body"] == "다시"
    acc = client.get("/me/vt/account", headers=h).json()
    assert len(acc["history"]) == 2 and acc["history"][0]["total"] == 10_000_000
    assert acc["history"][1]["total"] == acc["cash"] + 1_010_000
    m = client.post("/me/vt/orders", json={"client_ref": str(uuid4()), "code": "005930", "side": "buy", "qty": 1, "memo": " 이유 "}, headers=h).json()
    assert m["memo"] == "이유"
    assert client.post("/me/vt/reset", headers=h).json()["ok"]
    acc = client.get("/me/vt/account", headers=h).json()
    assert acc["cash"] == 10_000_000 and not acc["holdings"] and len(acc["history"]) == 1
    assert client.get("/me/vt/orders", headers=h).json() == [] and client.get("/me/notes", headers=h).json() == []


def test_fill_date_cutoff():
    # 2026-11-25(수) 15:29 KST = 06:29 UTC → 당일, 15:31 → 다음 날, 금요일 밤 → 월요일
    assert target_fill_date(datetime(2026, 11, 25, 6, 29)) == date(2026, 11, 25)
    assert target_fill_date(datetime(2026, 11, 25, 6, 31)) == date(2026, 11, 26)
    assert target_fill_date(datetime(2026, 11, 27, 12, 0)) == date(2026, 11, 30)


def test_notes_with_disclosures(client, db):
    h = signup(client)
    n = client.post("/me/notes", json={"client_ref": str(uuid4()), "code": "005930", "persona_id": "buffett",
                                       "body": "현금 흐름이 꾸준해 보여 4주 뒤 다시 보기"}, headers=h).json()
    assert n["review_due"] == (kst_today() + timedelta(days=28)).isoformat()
    db.add(models.Disclosure(rcept_no="20991231000001", code="005930", corp_name="삼성전자", title="분기보고서",
                             rcept_date=date.today() + timedelta(days=3), url="https://dart.fss.or.kr/x"))
    db.commit()
    d = client.get(f"/me/notes/{n['id']}", headers=h).json()
    assert d["disclosures_between"][0]["title"] == "분기보고서"
    assert client.put(f"/me/notes/{n['id']}/review", json={"review_body": "생각보다 변동이 컸다"}, headers=h).status_code == 200


def test_events_dedupe(client):
    h = signup(client)
    ev = [{"client_ref": str(uuid4()), "type": "view", "target": "stock:005930", "at": "2026-11-25T01:00:00Z"}]
    assert client.post("/me/events", json={"events": ev}, headers=h).json()["saved"] == 1
    assert client.post("/me/events", json={"events": ev}, headers=h).json()["skipped"] == 1


def _write(p, name, text):
    p.mkdir(parents=True, exist_ok=True)
    (p / name).write_text(text, encoding="utf-8")


def _handoff(tmp_path):
    w = tmp_path / "handoff/weekly/2026-11-21"
    _write(w, "dennis_signals_user.csv", "code,name,date,rule_condition_met,data_check_ok,past_n,past_win_rate,past_payoff,past_avg_net,stats_asof\n"
           "005930,삼성전자,2026-11-21,True,True,1200,0.41,2.1,0.012,2026-11-21\n")
    _write(w, "dennis_signals_admin.csv", "code,name,date,close,breakout_level,N,ref_stop,exit_level_10d,score_lgbm,filter_pass\n"
           "005930,삼성전자,2026-11-21,100000,99000,2500,95000,97000,0.61,True\n")
    _write(w, "asness_scores_user.csv", "code,name,signal_date,mom,mom_pct100,PBR,value_pct100,combo_score\n"
           "5930,삼성전자,2026-10-31,0.2,80.0,1.2,60.0,75.0\n")
    _write(w, "summary.json", '{"dennis": {"date": "2026-11-21", "n_signals": 1, "n_filter_pass": 1}, "asness": {"n": 1}}')
    _write(w, "llm_weekly.json", """{"opinion_cards": [
      {"persona_id": "buffett", "code": "005930", "text": "버크셔식 기준에서 보면 현금 흐름이 꾸준한 편입니다.", "meets_criteria": true, "sources": [{"title": "주주서한"}]},
      {"persona_id": "burry", "code": "005930", "text": "지금 매수하세요. 목표가 12만원.", "sources": [{"title": "x"}]}],
     "debates": [{"id": "d1", "title": "반도체, 지금 비싼가?", "turns": [{"persona_id": "buffett", "text": "가격보다 사업을 봅니다."}], "sources": [{"title": "y"}]}],
     "faq": [{"persona_id": "buffett", "id": "q1", "question": "왜 오래 보유하나요?", "answer": "복리 효과 때문입니다.", "sources": [{"title": "z"}]}]}""")
    _write(w, "_SUCCESS", "")
    dd = tmp_path / "handoff/daily/2026-11-25"
    _write(dd, "briefing.json", '{"as_of": "2026-11-25", "briefings": [{"persona_id": "buffett", "text": "오늘 코스피는 내렸습니다. 기준일 2026-11-25.", "sources": [{"title": "시장 요약"}]}]}')
    # _SUCCESS 없는 폴더는 아직 업로드 중이라 건너뜀
    _write(tmp_path / "handoff/daily/2026-11-26", "briefing.json", "{}")
    _write(dd, "_SUCCESS", "")
    return LocalSource(str(tmp_path))


def test_handoff_review_publish(client, db, tmp_path, monkeypatch):
    uh = signup(client)
    src = _handoff(tmp_path)
    recs = load_new(db, src)
    assert [r.status for r in recs] == ["loaded", "loaded"]
    assert load_new(db, src) == []  # 두 번 적재 안 함
    rows = db.query(models.AiContent).all()
    assert all(r.status == "pending" for r in rows)
    burry = next(r for r in rows if r.persona_id == "burry")
    assert burry.check_status == "flag"
    dennis = next(r for r in rows if r.kind == "quant_dennis")
    assert "ref_stop" not in dennis.payload and dennis.admin_payload["ref_stop"] == 95000
    asness = next(r for r in rows if r.kind == "quant_asness")
    assert asness.code == "005930"

    # 게시 전에는 사용자에게 안 보임
    assert client.get("/stocks/005930/opinions").json()["criteria_known"] == 0
    ah = admin(client, "rv@x.kr")  # 검수자도 승인 가능
    pend = client.get("/admin/reviews", headers=ah).json()
    assert pend["items"][0]["check_status"] == "flag"  # 걸린 건이 위로
    r = client.post("/admin/reviews/approve", json={"batch_key": "handoff/weekly/2026-11-21"}, headers=ah).json()
    assert r["approved"] == len([x for x in rows if x.batch_key.endswith("2026-11-21") and x.check_status == "pass"])
    assert db.get(models.AiContent, burry.id).status == "pending"  # 걸린 건은 일괄 승인에서 빠짐
    client.post(f"/admin/reviews/{burry.id}/reject", json={"note": "매수 권유·목표가"}, headers=ah)

    # 로그인하지 않으면 게시분도 내용이 나가지 않는다
    anon = client.get("/stocks/005930/opinions").json()
    assert anon["login_required"] and anon["criteria_known"] == 0
    assert all(c["card"] is None and c["quant"] is None for c in anon["cards"])
    ap = client.get("/personas/buffett").json()
    assert ap["login_required"] and ap["faq"] == []
    assert client.get("/stocks/005930/opinions", headers={"Authorization": "Bearer x"}).status_code == 401
    op = client.get("/stocks/005930/opinions", headers=uh).json()
    assert op["login_required"] is False
    assert op["criteria_met"] == 3 and op["criteria_known"] == 3  # 버핏 카드, 데니스 규칙, 애스니스 75점
    txt = str(op)
    assert "ref_stop" not in txt and "score_lgbm" not in txt and "목표가" not in txt
    pd = client.get("/personas/buffett", headers=uh).json()
    assert pd["faq"][0]["content"]["question"] == "왜 오래 보유하나요?"
    assert client.get("/debates").status_code == 401  # 논쟁은 로그인해야 본다
    assert client.get("/debates", headers=uh).json()[0]["content"]["title"].startswith("반도체")

    # 동기화: 게시분만, 내리면 removed 로
    assert client.get("/sync").status_code == 404  # 기본은 꺼짐
    from app.routers import content
    monkeypatch.setattr(content, "SYNC_ENABLED", True)
    s1 = client.get("/sync").json()
    assert len(s1["ai_content"]) == r["approved"] and len(s1["personas"]) == 6
    client.post(f"/admin/reviews/{dennis.id}/hide", json={"note": "재검토"}, headers=ah)
    s2 = client.get("/sync", params={"since": s1["server_time"].rstrip("Z")}).json()
    assert dennis.id in s2["removed_ai_ids"]


def test_briefing_fallback(client, db):
    from app.timeutil import kst_today
    today = kst_today()
    for d, st in [(today - timedelta(days=1), "published"), (today, "pending")]:
        db.add(models.AiContent(kind="briefing", persona_id="buffett", as_of=d, batch_key=f"handoff/daily/{d}",
                                payload={"text": f"{d} 브리핑", "sources": [{"title": "s"}]}, status=st))
    db.commit()
    b = client.get("/briefings/today").json()["items"][0]
    assert b["is_today"] is False and b["briefing"]["as_of"] == (today - timedelta(days=1)).isoformat()


def test_admin_content_and_roles(client):
    op, rv = admin(client), admin(client, "rv@x.kr")
    body = {"category": "concept", "title": "PER 읽기", "body_md": "# PER", "is_published": True}
    assert client.post("/admin/lessons", json=body, headers=rv).status_code == 403  # 검수자는 콘텐츠 수정 불가
    l = client.post("/admin/lessons", json=body, headers=op).json()
    q = client.post("/admin/quizzes", json={"lesson_id": l["id"], "question": "PER은?", "choices": ["주가/이익", "이익/주가"],
                                            "answer_idx": 0}, headers=op)
    assert q.status_code == 201
    assert client.post("/admin/quizzes", json={"lesson_id": l["id"], "question": "x", "choices": ["a", "b"],
                                               "answer_idx": 5}, headers=op).status_code == 400
    assert client.get(f"/lessons/{l['id']}").json()["quizzes"][0]["question"] == "PER은?"
    h = signup(client)
    client.put(f"/me/lessons/{l['id']}/progress", json={"status": "started"}, headers=h)
    r = client.post(f"/me/quizzes/{q.json()['id']}/attempt", json={"choice_idx": 1}, headers=h).json()
    assert r["correct"] is False
    home = client.get("/me/home", headers=h).json()
    assert home["resume"]["lesson_id"] == l["id"] and home["review"][0]["question"] == "PER은?"
    assert client.put("/admin/personas/buffett", json={"tagline": "바뀐 소개"}, headers=op).json()["tagline"] == "바뀐 소개"
    dash = client.get("/admin/dashboard", headers=rv).json()
    assert dash["users"]["total"] == 1


def test_upload_presign_requires_token(client):
    body = {"kind": "weekly", "batch": "2026-11-27", "files": ["summary.json", "_SUCCESS"]}
    assert client.post("/upload/presign", json=body).status_code == 401
    bad = {"kind": "weekly", "batch": "2026-11-27", "files": ["evil.sh", "_SUCCESS"]}
    assert client.post("/upload/presign", json=bad, headers={"X-Upload-Token": "test-upload-token"}).status_code == 400


def test_fill_catchup_uses_each_days_close(client, db):
    """EC2가 15:50에 꺼져 있던 날의 주문은 다음 날 아침 --catchup 때 원래 체결일 종가로 처리된다."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "batch"))
    from fill_orders import catchup_days

    h = signup(client)
    client.get("/me/vt/account", headers=h)
    d1, d2, d3 = date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 24)  # 금, (주말), 월, 화
    _prices(db, d1, {"005930": 100000})
    _prices(db, d2, {"005930": 110000})
    _prices(db, d3, {"005930": 120000})
    db.add(models.VtOrder(user_id=1, client_ref=str(uuid4()), code="005930", side="buy", qty=1, fill_date=d1))
    db.add(models.VtOrder(user_id=1, client_ref=str(uuid4()), code="005930", side="buy", qty=1, fill_date=date(2026, 11, 22)))
    db.commit()
    days = catchup_days(db, d3)
    assert days == [d1, d2, d3]
    for d in days:
        fill_pending(db, d)
    prices = sorted(f.price for f in db.query(models.VtFill).all())
    assert prices == [100000, 110000]  # 금요일 주문은 금요일 종가, 일요일 예정 주문은 월요일 종가
    assert catchup_days(db, d3) == []


def test_frontend_helpers(client):
    """11-30 프론트 연결용: 종목 목록 가격·코드 목록, 시장 공시 목록, 내 학습 진도 목록"""
    r = client.get("/stocks", params={"with_price": True, "size": 5})
    assert r.status_code == 200
    r = client.get("/stocks", params={"codes": "005930"})
    assert r.status_code == 200 and all(x["code"] == "005930" for x in r.json()["items"])
    r = client.get("/market/disclosures")
    assert r.status_code == 200 and "items" in r.json()
    assert client.get("/me/lessons/progress").status_code == 401


def test_google_login(client, monkeypatch):
    from app.routers import auth
    monkeypatch.setattr(auth, "GOOGLE_CLIENT_ID", "cid")
    claims = {"sub": "g-1", "email": "G@gmail.com", "email_verified": "true", "aud": "cid",
              "iss": "https://accounts.google.com", "name": "구글"}

    class R:
        status_code = 200
        def json(self): return claims
    monkeypatch.setattr(auth.httpx, "get", lambda *a, **k: R())
    assert client.get("/auth/google/config").json() == {"enabled": True, "client_id": "cid"}
    r = client.post("/auth/google", json={"credential": "x"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "consent_required"
    t = client.post("/auth/google", json={"credential": "x", "consent": True}).json()
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {t['access_token']}"}).json()
    assert me["email"] == "g@gmail.com" and me["nickname"] == "구글"
    assert client.post("/auth/login", json={"email": "g@gmail.com", "password": "!"}).status_code == 401
    # 다시 로그인하면 같은 계정, 동의 다시 안 물음
    t1 = client.post("/auth/google", json={"credential": "x"}).json()
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {t1['access_token']}"}).json()["id"] == me["id"]
    # 같은 이메일로 먼저 이메일 가입한 계정과는 자동으로 합치지 않음
    client.post("/auth/signup", json={"email": "e@x.kr", "password": "password1", "nickname": "e", "consent": True})
    claims.update(sub="g-2", email="e@x.kr")
    r = client.post("/auth/google", json={"credential": "x", "consent": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "email_exists"
    claims["aud"] = "other"
    assert client.post("/auth/google", json={"credential": "x"}).status_code == 401
    # 팝업 방식(액세스 토큰): tokeninfo의 azp/aud가 클라이언트 ID면 통과
    claims.update(sub="g-1", email="G@gmail.com", aud="cid", azp="cid")
    claims.pop("iss")
    t2 = client.post("/auth/google", json={"access_token": "y"}).json()
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {t2['access_token']}"}).json()["id"] == me["id"]
    assert client.post("/auth/google", json={}).status_code == 422


def test_note_review_due_uses_kst_date(client):
    """한국 시간 00~09시에 쓴 노트도 한국 날짜 기준 4주 뒤로 잡힌다(UTC로는 전날)."""
    h = signup(client, "kst@x.kr")
    r = client.post("/me/notes", json={"client_ref": "11111111-2222-3333-4444-555555555555", "body": "새벽 메모",
                                       "created_at": "2026-11-30T23:30:00Z"}, headers=h)
    assert r.status_code == 201
    assert r.json()["review_due"] == "2026-12-29"  # KST 12-01 08:30 + 28일


def test_journal_crud(client):
    h = signup(client, "journal@x.kr")
    body = {"client_ref": str(uuid4()), "date": "2026-11-20", "code": "005930", "side": "매수", "price": 71000,
            "qty": 3, "reason": "실적 확인", "basis": "", "plan": ""}
    r = client.post("/me/journal", json=body, headers=h)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["name"] == "삼성전자" and j["total"] == 213000
    assert client.post("/me/journal", json=body, headers=h).json()["id"] == j["id"]  # 재전송 중복 없음
    edit = {**body, "qty": 5, "previous": j["updated"]}
    r = client.put(f"/me/journal/{j['id']}", json=edit, headers=h)
    assert r.status_code == 200 and r.json()["qty"] == 5
    assert client.put(f"/me/journal/{j['id']}", json=edit, headers=h).status_code == 409  # 오래된 버전
    assert client.post("/me/journal", json={**body, "client_ref": str(uuid4()), "code": "999999"}, headers=h).status_code == 422
    other = signup(client, "other@x.kr")
    assert client.get("/me/journal", headers=other).json() == []
    assert client.delete(f"/me/journal/{j['id']}", headers=other).status_code == 404
    assert client.delete(f"/me/journal/{j['id']}", headers=h).status_code == 204
    assert client.get("/me/journal", headers=h).json() == []


def test_summary_counts_late_disclosures(client, db):
    """요약을 저장한 뒤에 들어온 공시도 건수에 바로 반영되고, 목록은 200건 넘게 받을 수 있다"""
    d = date(2031, 1, 2)
    db.add(models.MarketSummary(date=d, payload={"indices": {}, "disclosure_count": 0}))
    code = db.query(models.Stock).first().code
    for i in range(205):
        db.add(models.Disclosure(rcept_no=f"20310102{i:06d}", code=code, corp_name="t", title="t", rcept_date=d, url="u"))
    db.commit()
    try:
        assert client.get(f"/market/summary/{d}").json()["disclosure_count"] == 205
        assert len(client.get("/market/disclosures", params={"date": str(d), "limit": 3000}).json()["items"]) == 205
    finally:
        db.query(models.Disclosure).filter_by(rcept_date=d).delete()
        db.query(models.MarketSummary).filter_by(date=d).delete()
        db.commit()


def test_simultaneous_first_progress_save_merges(client):
    """같은 사람의 첫 진도 저장 두 개가 동시에 오면 409 대신 먼저 생긴 행에 합친다."""
    from app import models as m
    from app.db import SessionLocal
    from app.routers.me import _commit_twice
    from sqlalchemy import select
    h = signup(client, "race@x.kr")
    with SessionLocal() as db:
        uid = db.scalar(select(m.AppUser.id).where(m.AppUser.email == "race@x.kr"))
        if not db.scalar(select(m.Lesson.id).where(m.Lesson.course_key == "course-1")):
            db.add(m.Lesson(category="concept", course_key="course-1", title="1강", sort_order=1, is_published=True))
            db.commit()
        lid = db.scalar(select(m.Lesson.id).where(m.Lesson.course_key == "course-1"))
        db.query(m.LessonProgress).filter_by(user_id=uid).delete()
        db.commit()
    with SessionLocal() as other:  # 다른 요청이 먼저 행을 만들어 둠
        other.add(m.LessonProgress(user_id=uid, lesson_id=lid, status="started", pages=["1-1"]))
        other.commit()
    calls = []
    with SessionLocal() as db:
        def save():
            calls.append(1)
            if len(calls) == 1:  # 첫 번째는 행이 없다고 보고 새로 넣으려 함(동시에 도착한 상황)
                db.add(m.LessonProgress(user_id=uid, lesson_id=lid, status="started", pages=["1-2"]))
            else:
                p = db.get(m.LessonProgress, (uid, lid))
                p.pages = sorted({*(p.pages or []), "1-2"})
        _commit_twice(db, save)
    assert len(calls) == 2
    r = client.put("/me/courses/course-1/progress", json={"status": "started", "pages": ["1-3"]}, headers=h)
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.get(m.LessonProgress, (uid, lid)).pages == ["1-1", "1-2", "1-3"]


def test_stock_search_in_korean_reading(client, db):
    """영문 이름 종목을 한글 읽기로도 찾는다: 네이버 → NAVER, 에스케이하이닉스 → SK하이닉스"""
    from app.services import stock_search
    for code, name in (("935420", "NAVER"), ("900660", "SK하이닉스")):
        if not db.get(models.Stock, code):
            db.add(models.Stock(code=code, name=name, market="KOSPI", is_listed=True))
    db.commit()
    stock_search._cache["rows"] = []
    try:
        for q, want in (("네이버", "NAVER"), ("naver", "NAVER"), ("에스케이하이닉스", "SK하이닉스"), ("sk 하이닉스", "SK하이닉스")):
            names = [x["name"] for x in client.get("/stocks", params={"q": q}).json()["items"]]
            assert want in names, (q, names)
    finally:
        db.query(models.Stock).filter(models.Stock.code.in_(("935420", "900660"))).delete()
        db.commit()
        stock_search._cache["rows"] = []
