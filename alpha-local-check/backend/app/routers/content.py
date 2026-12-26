"""조회 API: 동기화, 시장, 종목, 페르소나, 브리핑, 학습 콘텐츠. 로그인 없이 읽을 수 있다(게시분만).
종목 의견·페르소나 FAQ는 로그인한 이용자에게만 내용을 보낸다(login_required로 알림). 논쟁은 로그인해야 부를 수 있다(401)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import SYNC_ENABLED
from ..db import get_db
from ..deps import current_user, member_or_none
from ..models import (AiContent, AppUser, DailyPrice, DiagnosisItem, Disclosure, GlossaryTerm, IndexDaily, Lesson,
                      MarketSummary, Persona, Quiz, Stock)
from ..policy import DISCLAIMER, PAST_PERF, PERSONA_NOTE
from ..services.market import latest_market_date, live, summary_for
from ..services.profile import market_trend, profile
from ..services.stock_search import match_codes
from ..timeutil import kst_today, utcnow
from ..views import ai_user, persona_out

router = APIRouter()
ASNESS_CRITERIA = 70.0  # 애스니스 결합 점수(백분위) 이 값 이상이면 "기준 충족"으로 센다 (순위 정보, 예측 아님)


def _since(since: datetime | None) -> datetime:
    return since or datetime(2000, 1, 1)


# ---------------- 동기화 (앱 로컬 저장용) ----------------
@router.get("/sync", tags=["동기화"])
def sync(since: datetime | None = Query(None, description="지난 동기화의 server_time (UTC). 비우면 전체"),
         db: Session = Depends(get_db)):
    """앱은 이 응답을 로컬에 저장해 서버가 꺼진 시간(18시 이후)에도 읽기 전용으로 동작한다.
    시세 일봉은 양이 많아 종목별 /stocks/{code}/candles?since= 로 받는다."""
    if not SYNC_ENABLED:
        raise HTTPException(404, "이 서버에서는 동기화를 쓰지 않습니다")
    s = _since(since)
    now = utcnow()
    first = since is None
    ai_changed = db.scalars(select(AiContent).where(AiContent.updated_at > s,
                                                    AiContent.status.in_(("published", "hidden")))).all()
    if first:
        ai_changed = [c for c in ai_changed if c.status == "published"]
    lessons = db.scalars(select(Lesson).where(Lesson.updated_at > s)).all()
    idx_from = date.today() - timedelta(days=400 if first else 14)
    return {
        "server_time": now.isoformat() + "Z",
        "full": first,
        "personas": [persona_out(p, True) for p in db.scalars(select(Persona).where(Persona.updated_at > s,
                                                                                     Persona.is_visible.is_(True))
                                                                .order_by(Persona.sort_order))],
        "lessons": [_lesson(l) for l in lessons if l.is_published],
        "removed_lesson_ids": [l.id for l in lessons if not l.is_published],
        "quizzes": [_quiz(q) for q in db.scalars(select(Quiz).where(Quiz.updated_at > s))],
        "glossary": [{"id": g.id, "term": g.term, "definition": g.definition}
                     for g in db.scalars(select(GlossaryTerm).where(GlossaryTerm.updated_at > s))],
        "diagnosis_items": [_diag(d) for d in db.scalars(select(DiagnosisItem).where(DiagnosisItem.updated_at > s)
                                                         .order_by(DiagnosisItem.sort_order))],
        "ai_content": [ai_user(c) for c in ai_changed if c.status == "published"],
        "removed_ai_ids": [c.id for c in ai_changed if c.status != "published"],
        "market_summaries": [{"date": m.date.isoformat(), **m.payload}
                             for m in db.scalars(select(MarketSummary).where(MarketSummary.updated_at > s)
                                                 .order_by(MarketSummary.date.desc()).limit(30))],
        "indices": [{"index": i.index_code, "date": i.date.isoformat(), "close": i.close, "change_pct": i.change_pct}
                    for i in db.scalars(select(IndexDaily).where(IndexDaily.date >= idx_from)
                                        .order_by(IndexDaily.date))],
        "stocks": [_stock(x) for x in db.scalars(select(Stock).where(Stock.updated_at > s))],
        "notices": {"disclaimer": DISCLAIMER, "past_performance": PAST_PERF, "persona": PERSONA_NOTE},
    }


def _lesson(l: Lesson, body=True):
    d = {"id": l.id, "category": l.category, "persona_id": l.persona_id, "title": l.title, "summary": l.summary,
         "course_key": l.course_key,
         "minutes": l.minutes, "sort_order": l.sort_order}
    if body:
        d["body_md"] = l.body_md
    return d


def _quiz(q: Quiz):
    return {"id": q.id, "lesson_id": q.lesson_id, "question": q.question, "choices": q.choices,
            "answer_idx": q.answer_idx, "explanation": q.explanation}


def _diag(d: DiagnosisItem):
    return {"id": d.id, "sort_order": d.sort_order, "question": d.question, "options": d.options}


def _stock(x: Stock):
    return {"code": x.code, "name": x.name, "market": x.market, "sector": x.sector, "is_listed": x.is_listed}


# ---------------- 시장 ----------------
@router.get("/market/today", tags=["시장"])
def market_today(db: Session = Depends(get_db)):
    """가장 최근 시장 요약. 저장본이 없으면 지수·일봉으로 요청 때 계산한다."""
    d = latest_market_date(db)
    m = db.scalar(select(MarketSummary).order_by(MarketSummary.date.desc()).limit(1))
    if m and (d is None or m.date >= d):
        return {"date": m.date.isoformat(), "is_today": m.date == kst_today(), **live(db, m)}
    p = summary_for(db, d) if d else None
    if not p:
        raise HTTPException(404, "아직 수집된 시장 요약이 없습니다")
    return {"date": d.isoformat(), "is_today": d == kst_today(), **p}


@router.get("/market/summary/{d}", tags=["시장"])
def market_summary(d: date, db: Session = Depends(get_db)):
    """그 날짜의 시장 요약(사실만). 저장본이 없으면 지수가 있는 거래일에 한해 요청 때 계산한다.
    daily_pc.py가 LLM 일일 브리핑 입력으로도 받아 간다."""
    p = summary_for(db, d)
    if not p:
        raise HTTPException(404, "그 날짜의 시장 요약이 없습니다")
    return {"date": d.isoformat(), **p}


@router.get("/market/dates", tags=["시장"])
def market_dates(days: int = Query(400, le=365 * 5), db: Session = Depends(get_db)):
    """시장 브리핑 날짜 선택용: 지수가 있는 거래일 목록(최근순)."""
    top = latest_market_date(db)
    if top is None:
        return []
    rows = db.scalars(select(IndexDaily.date).distinct().where(IndexDaily.date <= top,
                                                                  IndexDaily.date >= top - timedelta(days=days))
                      .order_by(IndexDaily.date.desc())).all()
    return [x.isoformat() for x in rows]


@router.get("/market/disclosures", tags=["시장"])
def market_disclosures(d: date | None = Query(None, alias="date", description="비우면 가장 최근 공시일"),
                       limit: int = Query(50, ge=1, le=3000), db: Session = Depends(get_db)):
    """시장 브리핑의 '오늘의 공시' 목록(뉴스 수집은 확장). 사실 목록만, 해설 없음."""
    if d is None:
        d = db.scalar(select(func.max(Disclosure.rcept_date)))
        if d is None:
            return {"date": None, "items": []}
    rows = db.execute(select(Disclosure, Stock.name).join(Stock, Stock.code == Disclosure.code, isouter=True)
                      .where(Disclosure.rcept_date == d).order_by(Disclosure.rcept_no.desc()).limit(limit)).all()
    return {"date": d.isoformat(), "items": [{"rcept_no": x.rcept_no, "code": x.code, "name": n or x.corp_name,
                                              "date": x.rcept_date.isoformat(), "title": x.title, "url": x.url}
                                             for x, n in rows]}


@router.get("/market/indices", tags=["시장"])
def indices(days: int = Query(365, le=365 * 5), db: Session = Depends(get_db)):
    f = date.today() - timedelta(days=days)
    rows = db.scalars(select(IndexDaily).where(IndexDaily.date >= f).order_by(IndexDaily.date)).all()
    return [{"index": i.index_code, "date": i.date.isoformat(), "close": i.close, "change_pct": i.change_pct,
             "open": i.open, "high": i.high, "low": i.low, "volume": i.volume}
            for i in rows]


# ---------------- 종목 ----------------
@router.get("/stocks", tags=["종목"])
def stocks(q: str | None = None, market: str | None = None, sector: str | None = None,
           page: int = 1, size: int = Query(50, le=200), with_price: bool = False,
           has_price: bool = Query(False, description="일봉이 있는 종목만(과거 시뮬레이션 종목 선택용)"),
           codes: str | None = Query(None, description="쉼표로 구분한 종목 코드(관심 종목 목록용, 최대 100개)"), db: Session = Depends(get_db)):
    st = select(Stock).where(Stock.is_listed.is_(True))
    if q:
        alt = match_codes(db, q)  # 한글 읽기('네이버' → NAVER)·공백·대소문자 무시
        st = st.where(or_(Stock.name.contains(q), Stock.code.startswith(q), *([Stock.code.in_(alt)] if alt else [])))
    if market:
        st = st.where(Stock.market == market.upper())
    if codes:
        st = st.where(Stock.code.in_([c for c in codes.split(",") if c][:100]))
    if sector:
        st = st.where(Stock.sector == sector)
    if has_price:
        st = st.where(select(DailyPrice.code).where(DailyPrice.code == Stock.code).exists())
    total = db.scalar(select(func.count()).select_from(st.subquery()))
    rows = db.scalars(st.order_by(Stock.name).offset((page - 1) * size).limit(size)).all()
    items = [_stock(x) for x in rows]
    if with_price and rows:
        last = _last_two(db, [x.code for x in rows])
        for it in items:
            it["last"] = last.get(it["code"])
    return {"total": total, "page": page, "items": items}


def _last_two(db, codes: list[str]) -> dict:
    """종목 목록 화면용 최근 종가·전일 대비(%). 최근 10일 일봉만 한 번에 읽는다."""
    top = db.scalar(select(func.max(DailyPrice.date)).where(DailyPrice.code.in_(codes)))
    if top is None:
        return {}
    rows = db.execute(select(DailyPrice.code, DailyPrice.date, DailyPrice.close)
                      .where(DailyPrice.code.in_(codes), DailyPrice.date >= top - timedelta(days=10))
                      .order_by(DailyPrice.code, DailyPrice.date.desc())).all()
    out: dict = {}
    for code, d, c in rows:
        o = out.setdefault(code, [])
        if len(o) < 2:
            o.append((d, c))
    return {k: {"date": v[0][0].isoformat(), "close": v[0][1],
                "change_pct": round((v[0][1] / v[1][1] - 1) * 100, 2) if len(v) > 1 and v[1][1] else None}
            for k, v in out.items()}


@router.get("/stocks/sectors", tags=["종목"])
def sectors(db: Session = Depends(get_db)):
    rows = db.execute(select(Stock.sector, func.count()).where(Stock.is_listed.is_(True)).group_by(Stock.sector)).all()
    return [{"sector": s or "기타", "count": n} for s, n in sorted(rows, key=lambda r: -r[1])]


def _get_stock(db, code) -> Stock:
    s = db.get(Stock, code)
    if not s:
        raise HTTPException(404, "종목을 찾을 수 없습니다")
    return s


@router.get("/stocks/{code}", tags=["종목"])
def stock_detail(code: str, db: Session = Depends(get_db)):
    s = _get_stock(db, code)
    last = db.scalars(select(DailyPrice).where(DailyPrice.code == code).order_by(DailyPrice.date.desc()).limit(2)).all()
    out = _stock(s)
    if last:
        out["last"] = {"date": last[0].date.isoformat(), "close": last[0].close,
                       "change_pct": round((last[0].close / last[1].close - 1) * 100, 2) if len(last) > 1 else None}
    return out


@router.get("/stocks/{code}/candles", tags=["종목"])
def candles(code: str, years: int = Query(1, ge=1, le=5), since: date | None = None, db: Session = Depends(get_db)):
    """1·3·5년 차트. 앱은 since로 마지막 저장일 이후만 받아 로컬에 이어 붙인다."""
    _get_stock(db, code)
    f = since or (date.today() - timedelta(days=365 * years + 7))
    rows = db.scalars(select(DailyPrice).where(DailyPrice.code == code, DailyPrice.date > f if since else
                                               DailyPrice.date >= f).order_by(DailyPrice.date)).all()
    return {"code": code, "fields": ["date", "open", "high", "low", "close", "volume"],
            "rows": [[r.date.isoformat(), r.open, r.high, r.low, r.close, r.volume] for r in rows]}


@router.get("/stocks/{code}/disclosures", tags=["종목"])
def disclosures(code: str, start: date | None = None, end: date | None = None, limit: int = Query(100, le=500),
                db: Session = Depends(get_db)):
    st = select(Disclosure).where(Disclosure.code == code)
    if start:
        st = st.where(Disclosure.rcept_date >= start)
    if end:
        st = st.where(Disclosure.rcept_date <= end)
    rows = db.scalars(st.order_by(Disclosure.rcept_date.desc()).limit(limit)).all()
    return [{"rcept_no": d.rcept_no, "date": d.rcept_date.isoformat(), "title": d.title, "url": d.url} for d in rows]


@router.get("/stocks/{code}/profile", tags=["종목"])
def stock_profile(code: str, as_of: date | None = Query(None, description="이 날까지 공개된 자료만(비우면 오늘)"),
                  db: Session = Depends(get_db)):
    """기업 개요(사실 문장)·최근 3개 사업연도 재무·월말 지표. as_of 이후 자료는 나가지 않는다."""
    return profile(db, _get_stock(db, code), min(as_of or kst_today(), kst_today()))


@router.get("/stocks/{code}/market-trend", tags=["종목"])
def stock_market_trend(code: str, as_of: date | None = None, days: int = Query(5, ge=1, le=20),
                       db: Session = Depends(get_db)):
    """as_of까지 최근 거래일의 지수·등락 종목 수·이 종목 업종 평균 등락(뉴스 대신 쓰는 사실 요약)."""
    return market_trend(db, _get_stock(db, code), min(as_of or kst_today(), kst_today()), days)


def _latest_published(db, kind, **filt):
    st = select(AiContent).where(AiContent.kind == kind, AiContent.status == "published")
    for k, v in filt.items():
        st = st.where(getattr(AiContent, k) == v)
    return db.scalar(st.order_by(AiContent.as_of.desc(), AiContent.id.desc()).limit(1))


def meets_criteria(c: AiContent | None) -> bool | None:
    if c is None:
        return None
    p = c.payload
    if c.kind == "quant_dennis":
        return bool(p.get("rule_condition_met")) and bool(p.get("data_check_ok"))
    if c.kind == "quant_asness":
        v = p.get("combo_score", p.get("mom_pct100"))
        return v is not None and float(v) >= ASNESS_CRITERIA
    return p.get("meets_criteria")


@router.get("/stocks/{code}/opinions", tags=["종목"])
def opinions(code: str, u: AppUser | None = Depends(member_or_none), db: Session = Depends(get_db)):
    """종목 상세: 6인 의견 카드 + 기준 충족 수. 게시분만, 로그인한 이용자만. 모델 점수·매매 수치는 없다."""
    _get_stock(db, code)
    cards = []
    met = known = 0
    for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True)).order_by(Persona.sort_order)):
        if u is None:
            cards.append({"persona": persona_out(p), "card": None, "quant": None, "meets_criteria": None})
            continue
        card = _latest_published(db, "opinion_card", persona_id=p.id, code=code)
        quant = None
        if p.id in ("dennis", "asness"):
            quant = _latest_published(db, f"quant_{p.id}", code=code)
        m = meets_criteria(quant) if quant else meets_criteria(card)
        if m is not None:
            known += 1
            met += bool(m)
        cards.append({"persona": persona_out(p), "card": ai_user(card) if card else None,
                      "quant": ai_user(quant) if quant else None, "meets_criteria": m})
    return {"code": code, "criteria_met": met, "criteria_known": known, "cards": cards,
            "login_required": u is None, "disclaimer": DISCLAIMER, "persona_note": PERSONA_NOTE}


# ---------------- 페르소나·브리핑·논쟁 ----------------
@router.get("/personas", tags=["페르소나"])
def personas(db: Session = Depends(get_db)):
    return [persona_out(p) for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True))
                                                .order_by(Persona.sort_order))]


@router.get("/personas/{pid}", tags=["페르소나"])
def persona_detail(pid: str, u: AppUser | None = Depends(member_or_none), db: Session = Depends(get_db)):
    p = db.get(Persona, pid)
    if not p or not p.is_visible:
        raise HTTPException(404, "페르소나를 찾을 수 없습니다")
    faq = db.scalars(select(AiContent).where(AiContent.kind == "faq", AiContent.persona_id == pid,
                                             AiContent.status == "published")
                     .order_by(AiContent.as_of.desc(), AiContent.item_key)).all()
    latest = faq[0].as_of if faq else None
    out = persona_out(p, True)
    out["login_required"] = u is None
    out["faq"] = [ai_user(f) for f in faq if f.as_of == latest] if u else []  # 챗봇 = 이 FAQ 질문 선택형
    if p.track == "quant":
        bt = _latest_published(db, "quant_backtest", persona_id=pid)
        out["backtest"] = ai_user(bt) if bt else None
        out["past_performance_notice"] = PAST_PERF
    out["persona_note"] = PERSONA_NOTE
    return out


@router.get("/briefings/today", tags=["페르소나"])
def briefings_today(db: Session = Depends(get_db)):
    """오늘의 브리핑. 오늘 것이 승인되지 않았으면 가장 최근 게시본(전날 등)을 기준일과 함께 보여 준다."""
    today = kst_today()
    out = []
    for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True), Persona.track == "fundamental")
                        .order_by(Persona.sort_order)):
        b = db.scalar(select(AiContent).where(AiContent.kind == "briefing", AiContent.persona_id == p.id,
                                              AiContent.status == "published", AiContent.as_of <= today)
                      .order_by(AiContent.as_of.desc()).limit(1))
        out.append({"persona": persona_out(p), "briefing": ai_user(b) if b else None,
                    "is_today": bool(b and b.as_of == today)})
    return {"date": today.isoformat(), "items": out, "disclaimer": DISCLAIMER}


@router.get("/debates", tags=["페르소나"])
def debates(limit: int = Query(10, le=50), _u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """주간 논쟁(게시분만). 로그인한 이용자만: 로그인하지 않으면 제목도 보내지 않는다(401)."""
    rows = db.scalars(select(AiContent).where(AiContent.kind == "debate", AiContent.status == "published")
                      .order_by(AiContent.as_of.desc(), AiContent.item_key).limit(limit)).all()
    return [ai_user(r) for r in rows]


# ---------------- 배우기 ----------------
@router.get("/lessons", tags=["배우기"])
def lessons(category: str | None = None, db: Session = Depends(get_db)):
    st = select(Lesson).where(Lesson.is_published.is_(True))
    if category:
        st = st.where(Lesson.category == category)
    return [_lesson(l, body=False) for l in db.scalars(st.order_by(Lesson.category, Lesson.sort_order))]


@router.get("/lessons/{lid}", tags=["배우기"])
def lesson(lid: int, db: Session = Depends(get_db)):
    l = db.get(Lesson, lid)
    if not l or not l.is_published:
        raise HTTPException(404, "레슨을 찾을 수 없습니다")
    qs = db.scalars(select(Quiz).where(Quiz.lesson_id == lid).order_by(Quiz.id)).all()
    return {**_lesson(l), "quizzes": [_quiz(q) for q in qs]}


@router.get("/glossary", tags=["배우기"])
def glossary(q: str | None = None, db: Session = Depends(get_db)):
    st = select(GlossaryTerm)
    if q:
        st = st.where(GlossaryTerm.term.contains(q))
    return [{"id": g.id, "term": g.term, "definition": g.definition} for g in db.scalars(st.order_by(GlossaryTerm.term))]


@router.get("/diagnosis/config", tags=["성향 진단"])
def diagnosis_config(db: Session = Depends(get_db)):
    """앱이 오프라인으로 유사도를 계산할 수 있게 문항과 페르소나 벡터를 같이 준다."""
    return {"items": [_diag(d) for d in db.scalars(select(DiagnosisItem).order_by(DiagnosisItem.sort_order))],
            "personas": {p.id: p.profile_vector for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True)))},
            "method": "사용자 벡터 = 고른 보기 vector 합, 유사도 = (코사인 + 1) / 2"}
