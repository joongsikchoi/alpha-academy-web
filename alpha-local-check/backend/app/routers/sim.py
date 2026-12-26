"""과거 시뮬레이션: 종목·날짜를 고르면 그 시점 정보(페르소나 해설·퀀트 조건)와 4주 뒤 결과를 보여 준다.

- 로그인 없이 쓸 수 있다(둘러보기). 페르소나 해설·조건 결과는 로그인한 이용자에게만 보낸다(login_required).
  토큰이 있으면 기록에 사용자를 남긴다.
- 숫자는 요청 때 daily_price·index_daily로 계산하고, 가상 매매와 같은 체결 기준을 쓴다(services/sim.py).
- 해설은 기준 거래일 이전에 게시된 주간 결과만 쓴다(미래 정보 섞임 방지). 없으면 빈 값.
- 매수·매도 라벨이나 추천은 내보내지 않는다. LLM 4인 = 철학 해설, 퀀트 2인 = 조건 충족/미충족.
"""
import random
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import VT_FEE_RATE, VT_INITIAL_CASH
from ..db import get_db
from ..deps import member_or_none
from ..models import AiContent, AppUser, DailyPrice, Persona, SimLog, Stock
from ..policy import DISCLAIMER, PAST_PERF, PERSONA_NOTE
from ..services import sim as svc
from ..timeutil import kst_today
from ..views import clean_tags, persona_out
from .content import meets_criteria

router = APIRouter(tags=["과거 시뮬레이션"])
CONTENT_MAX_AGE_DAYS = 14  # 기준일보다 이만큼 넘게 오래된 주간 결과는 "그 시점 결과 없음"으로 본다
QUANT_RULES = {
    "dennis": "추세 돌파 규칙의 조건과 데이터 점검을 모두 통과했는지",
    "asness": "모멘텀·가치 결합 순위가 상위 30%(백분위 70 이상)에 드는지",
}


def _at(db: Session, kind: str, code: str, persona_id: str, base: date) -> AiContent | None:
    return db.scalar(select(AiContent).where(
        AiContent.kind == kind, AiContent.code == code, AiContent.persona_id == persona_id,
        AiContent.status == "published", AiContent.as_of <= base,
        AiContent.as_of >= base - timedelta(days=CONTENT_MAX_AGE_DAYS))
        .order_by(AiContent.as_of.desc(), AiContent.id.desc()).limit(1))


def _rule_views(db: Session, code: str, base: date) -> dict:
    """그 시점에 게시된 해설이 없을 때: 기준일까지의 자료로 4인 기준 충족표를 계산한 규칙 카드(AI 없음, 미래 정보 없음)."""
    try:
        import sys
        from pathlib import Path
        bdir = str(Path(__file__).resolve().parents[2] / "batch")
        if bdir not in sys.path:
            sys.path.insert(0, bdir)
        import json
        from card_tables import asness, asness_outside, build_tables, dennis, load_prices, load_universe
        from make_cards import CARDS, PERSONAS, rule_card
        from ..models import IndexDaily
        mdate, items, uni, prices = load_universe(db, base, prices=True)
        x = next((i for i in items if i["code"] == code), None)
        if not x:
            return {}
        rows = prices.get(code) or load_prices(db, [code], base - timedelta(days=430), base).get(code) or []
        out = {}
        try:
            d = dennis(x["stock"].name, code, rows, base)
            if d:
                out["dennis"] = {"met": bool(d[0]["rule_condition_met"] and d[0]["data_check_ok"]), **d[1]}
        except Exception:
            pass
        try:
            a = (asness(items, uni, prices, base, mdate) if code in uni
                 else asness_outside(items, uni, prices, {code: rows}, base, mdate)).get(code)
            if True:  # noqa: SIM108
                if a:
                    out["asness"] = {"met": bool(a[1].get("meets_criteria", a[0]["combo_score"] >= 70)), **a[1]}
        except Exception:
            pass
        kospi = {d: c for d, c in db.execute(select(IndexDaily.date, IndexDaily.close).where(
            IndexDaily.index_code == "KOSPI", IndexDaily.date > base - timedelta(days=430), IndexDaily.date <= base))}
        t = build_tables(db, x, rows, kospi, base, mdate) if len(rows) >= 20 else None
        if not t:
            return out
        for pid in PERSONAS:
            c = rule_card(json.loads((CARDS / f"{pid}.json").read_text(encoding="utf-8")), t[1][pid], t[0], base)
            c["text"] = c["text"].split(" 기준 충족표를 그대로")[0] + " 그 시점까지의 자료로 계산한 기준 충족표예요."
            out[pid] = c
        return out
    except Exception:
        return {}


def persona_views(db: Session, code: str, base: date, member: bool = True) -> list[dict]:
    out = []
    rules = None
    for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True)).order_by(Persona.sort_order)):
        item = {"persona": persona_out(p), "track": p.track}
        if p.track == "quant":
            q = _at(db, f"quant_{p.id}", code, p.id, base) if member else None
            m = meets_criteria(q) if q else None
            if member and q is None:  # 그 주 결과가 저장돼 있지 않으면 기준일까지의 시세로 계산
                if rules is None:
                    rules = _rule_views(db, code, base)
                if p.id in rules:
                    m = rules[p.id]["met"]
            item |= {"type": "condition", "rule": QUANT_RULES.get(p.id, ""),
                     "as_of": q.as_of.isoformat() if q else (base.isoformat() if m is not None else None),
                     "condition_met": m,
                     "label": "조건 충족" if m else ("조건 미충족" if m is False else "그 시점 결과 없음")}
        else:
            c = _at(db, "opinion_card", code, p.id, base) if member else None
            pay, asof = (c.payload, c.as_of.isoformat()) if c else (None, None)
            if member and not c:
                if rules is None:
                    rules = _rule_views(db, code, base)
                pay, asof = rules.get(p.id), (base.isoformat() if rules.get(p.id) else None)
            item |= {"type": "commentary", "as_of": asof,
                     "commentary": clean_tags({"text": pay.get("text", ""), "points": pay.get("points", []),
                                               "sources": pay.get("sources", [])}) if pay else None}
        out.append(item)
    return out


def _log(db, u, code, requested, trade_date, weeks, stage, status):
    db.add(SimLog(user_id=u.id if u else None, code=code, base_date=requested, trade_date=trade_date, weeks=weeks,
                  stage=stage, status=status))
    db.commit()


@router.get("/sim")
def simulate(code: str = Query(..., min_length=6, max_length=6, description="6자리 종목 코드"),
             date_: date = Query(..., alias="date", description="기준일(YYYY-MM-DD). 휴장일이면 다음 거래일"),
             weeks: int = Query(4, ge=1, le=12, description="몇 주 뒤와 비교할지 (기본 4주)"),
             reveal: bool = Query(True, description="false면 결과 없이 그 시점 정보만 (사용자가 먼저 판단하는 단계)"),
             amount: float = Query(VT_INITIAL_CASH, ge=10_000, le=1_000_000_000, description="연습 금액(원)"),
             u: AppUser | None = Depends(member_or_none), db: Session = Depends(get_db)):
    stage = "result" if reveal else "before"
    stock = db.get(Stock, code)
    if not stock:
        raise HTTPException(404, "종목을 찾을 수 없습니다")
    try:
        w = svc.resolve(db, stock, date_, weeks, kst_today())
    except svc.SimError as e:
        _log(db, u, code, date_, None, weeks, stage, "error")
        raise HTTPException(422, {"error": e.code, "message": e.message, **e.extra})
    _log(db, u, code, date_, w.base, weeks, stage, "ok")
    return {
        "code": code, "name": stock.name, "market": stock.market, "stage": stage,
        "requested_date": date_.isoformat(), "base_date": w.base.isoformat(),
        "base_date_note": None if w.base == date_ else "휴장일이라 다음 거래일 종가를 기준으로 했습니다",
        "base_close": w.base_close,
        "rule": {"price": "기준일 종가(휴장이면 다음 거래일), 가상 매매와 같은 기준", "weeks": weeks,
                 "fee_rate": VT_FEE_RATE},
        "personas": persona_views(db, code, w.base, member=u is not None), "login_required": u is None,
        "result": svc.result(db, w, amount) if reveal else None,
        "notices": {"disclaimer": DISCLAIMER, "past_performance": PAST_PERF, "persona": PERSONA_NOTE},
    }


@router.get("/sim/random")
def random_case(weeks: int = Query(4, ge=1, le=12), db: Session = Depends(get_db)):
    """랜덤 시작: 일봉이 있는 종목과, {weeks}주 뒤 종가까지 있는 기준 거래일을 서버가 고른다.
    고른 값은 GET /sim 으로 그대로 조회할 수 있다(결과는 여기서 보내지 않는다)."""
    today = kst_today()
    last = svc.last_trading_day(db)
    latest = svc._latest_base(db, last, weeks) if last else None
    if latest is None:
        raise HTTPException(404, "고를 수 있는 날짜가 없습니다(시세 자료 부족)")
    codes = db.scalars(select(DailyPrice.code).distinct()).all()
    rnd = random.SystemRandom()
    for _ in range(20):
        if not codes:
            break
        stock = db.get(Stock, rnd.choice(codes))
        if not stock or not stock.is_listed:
            continue
        dates = db.scalars(select(DailyPrice.date).where(DailyPrice.code == stock.code, DailyPrice.date <= latest, DailyPrice.date >= svc.EARLIEST)).all()
        if not dates:
            continue
        d = rnd.choice(dates)
        try:
            w = svc.resolve(db, stock, d, weeks, today)
        except svc.SimError:
            continue
        return {"code": stock.code, "name": stock.name, "market": stock.market, "date": w.base.isoformat(),
                "weeks": weeks}
    raise HTTPException(404, "고를 수 있는 종목·날짜를 찾지 못했습니다. 다시 시도해 주세요")
