"""가상 매매 (종가 연습 체결). 실시간 시세 없음.

규칙
- 주문 접수는 언제나 가능(앱이 밤에 대기시켰다가 아침에 보내도 됨). 서버 접수 시각 기준으로
  KST 15:30 전이면 그날 종가, 이후면 다음 평일 종가로 체결 예정(fill_date).
- 16:00 batch(fill_pending)가 fill_date ≤ 오늘인 대기 주문을 처리:
  · 그날 지수가 없으면(휴장 또는 수집 전) 대기로 둠 → 다음 거래일 종가로 체결
  · 종목 종가 없음(거래정지 등) → 거절
  · 매도 먼저, 매수 나중 (같은 날 판 돈으로 살 수 있게)
  · 매수: 현금 < 수량×종가×(1+수수료) → 거절 / 매도: 보유 수량 부족 → 거절
- 수수료는 매수·매도 모두 VT_FEE_RATE.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import CLOSE_CUTOFF, VT_FEE_RATE, VT_INITIAL_CASH
from ..models import DailyPrice, IndexDaily, VtAccount, VtFill, VtHolding, VtOrder
from ..timeutil import KST, kst_cutoff_utc


def next_weekday(d: date) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def target_fill_date(received_utc: datetime) -> date:
    k = received_utc.replace(tzinfo=timezone.utc).astimezone(KST)
    d = k.date()
    if d.weekday() >= 5:
        return next_weekday(d)
    if received_utc < kst_cutoff_utc(d, CLOSE_CUTOFF):
        return d
    return next_weekday(d)


def get_account(db: Session, user_id: int) -> VtAccount:
    acc = db.get(VtAccount, user_id)
    if not acc:
        acc = VtAccount(user_id=user_id, initial_cash=VT_INITIAL_CASH, cash=float(VT_INITIAL_CASH))
        db.add(acc)
        db.flush()
    return acc


def pending_sell_qty(db: Session, user_id: int, code: str) -> int:
    rows = db.scalars(select(VtOrder.qty).where(VtOrder.user_id == user_id, VtOrder.code == code,
                                                VtOrder.side == "sell", VtOrder.status == "pending")).all()
    return sum(rows)


def _close(db: Session, code: str, d: date) -> float | None:
    p = db.get(DailyPrice, (code, d))
    return p.close if p else None


def market_open(db: Session, d: date) -> bool:
    return db.scalar(select(IndexDaily.date).where(IndexDaily.date == d).limit(1)) is not None


def fill_pending(db: Session, today: date) -> dict:
    """today(KST) 종가로 대기 주문 처리. 반환: 건수 요약."""
    stats = {"filled": 0, "rejected": 0, "deferred": 0}
    orders = db.scalars(select(VtOrder).where(VtOrder.status == "pending", VtOrder.fill_date <= today)
                        .order_by(VtOrder.user_id, VtOrder.side.desc(), VtOrder.created_at)).all()  # sell > buy
    if not orders:
        return stats
    if not market_open(db, today):
        # 휴장일이거나 아직 수집 전. 주문은 대기로 두고, 다음에 지수가 있는 날 그날 종가로 체결된다.
        # (수집 실패 날은 collect_market 을 다시 돌린 뒤 fill_orders 를 다시 실행하면 된다)
        stats["deferred"] = len(orders)
        return stats
    for o in orders:
        price = _close(db, o.code, today)
        if price is None:
            _reject(o, "체결일 종가가 없습니다(거래정지 등)")
            stats["rejected"] += 1
            continue
        acc = get_account(db, o.user_id)
        amt = price * o.qty
        fee = round(amt * VT_FEE_RATE, 2)
        h = db.get(VtHolding, (o.user_id, o.code))
        if o.side == "buy":
            if acc.cash < amt + fee:
                _reject(o, "가상 자산 잔고가 부족합니다")
                stats["rejected"] += 1
                continue
            acc.cash -= amt + fee
            if h:
                h.avg_price = (h.avg_price * h.qty + amt) / (h.qty + o.qty)
                h.qty += o.qty
            else:
                db.add(VtHolding(user_id=o.user_id, code=o.code, qty=o.qty, avg_price=price))
        else:
            if not h or h.qty < o.qty:
                _reject(o, "보유 수량이 부족합니다")
                stats["rejected"] += 1
                continue
            acc.cash += amt - fee
            h.qty -= o.qty
            if h.qty == 0:
                db.delete(h)
        o.status = "filled"
        db.add(VtFill(order_id=o.id, user_id=o.user_id, code=o.code, side=o.side, qty=o.qty, price=price, fee=fee,
                      trade_date=today))
        stats["filled"] += 1
        db.flush()
    db.commit()
    return stats


def _reject(o: VtOrder, why: str):
    o.status = "rejected"
    o.reject_reason = why
