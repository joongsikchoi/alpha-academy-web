"""과거 시뮬레이션 계산 (요청 때 DB 일봉으로 계산, 미리 계산한 테이블 없음).

가상 매매와 같은 기준을 쓴다 (services/trading.py)
- 거래일 = 그날 지수(index_daily)가 있는 날. 고른 날짜가 휴장이면 다음 거래일 종가가 기준.
- 4주 뒤 = 기준 거래일 + 28일, 그날이 휴장이면 다음 거래일 종가.
- 수수료 VT_FEE_RATE(0.25%)를 살 때·팔 때 모두 적용, 연습 금액은 VT_INITIAL_CASH(1,000만 원) 기본.
조회는 종목 하나의 몇십 행(PK 범위 조회)뿐이라 t3.micro·프리티어 RDS에서도 가볍다. AI 연산 없음.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import VT_FEE_RATE
from ..models import DailyPrice, Disclosure, IndexDaily, Stock

CALENDAR_INDEX = "KOSPI"   # 거래일 달력 (KOSPI·KOSDAQ 휴장일은 같다)
MAX_GAP_DAYS = 10          # 고른 날짜와 기준 거래일이 이보다 멀면 "그 무렵 시세 없음"


class SimError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def trading_day_on_or_after(db: Session, d: date) -> date | None:
    return db.scalar(select(func.min(IndexDaily.date)).where(IndexDaily.index_code == CALENDAR_INDEX,
                                                             IndexDaily.date >= d))


def last_trading_day(db: Session) -> date | None:
    return db.scalar(select(func.max(IndexDaily.date)).where(IndexDaily.index_code == CALENDAR_INDEX))


def _close(db: Session, code: str, d: date) -> float | None:
    p = db.get(DailyPrice, (code, d))
    return p.close if p else None


def _idx(db: Session, ic: str, d: date) -> float | None:
    r = db.get(IndexDaily, (ic, d))
    return r.close if r else None


def pct(a: float, b: float) -> float:
    return round((b / a - 1) * 100, 2)


@dataclass
class Window:
    stock: Stock
    requested: date
    base: date
    base_close: float
    end: date
    end_close: float
    weeks: int


# 운영 DB 시세가 약 5년치라 그 이전 기준일은 1년 지표(애스니스 모멘텀 등)를 계산할 수 없다 → 2023-01-01부터만 연다(12-14)
EARLIEST = date(2023, 1, 1)


def resolve(db: Session, stock: Stock, requested: date, weeks: int, today: date) -> Window:
    """기준 거래일·4주 뒤 거래일과 종가를 정한다. 결과를 아직 볼 수 없으면 SimError."""
    if requested < EARLIEST:
        raise SimError("too_early", "2023년 1월 1일 이후 날짜만 고를 수 있습니다", earliest=EARLIEST.isoformat())
    if requested > today:
        raise SimError("future_date", "오늘 이후 날짜는 고를 수 없습니다")
    base = trading_day_on_or_after(db, requested)
    if base is None or (base - requested).days > MAX_GAP_DAYS:
        raise SimError("no_data", "그 무렵의 시세가 없습니다", last_trading_day=_iso(last_trading_day(db)))
    base_close = _close(db, stock.code, base)
    if base_close is None:
        raise SimError("no_base_price", "기준일 종가가 없습니다(상장 전·거래정지 등)", base_date=base.isoformat())
    target = base + timedelta(days=7 * weeks)
    end = trading_day_on_or_after(db, target)
    if end is None:
        last = last_trading_day(db)
        latest_ok = _latest_base(db, last, weeks) if last else None
        raise SimError("result_not_ready", f"{weeks}주 뒤 종가가 아직 없습니다", base_date=base.isoformat(),
                       last_trading_day=_iso(last), latest_selectable_date=_iso(latest_ok))
    end_close = _close(db, stock.code, end)
    if end_close is None:
        raise SimError("no_end_price", f"{weeks}주 뒤 종가가 없습니다(거래정지 등)", end_date=end.isoformat())
    return Window(stock, requested, base, base_close, end, end_close, weeks)


def _latest_base(db: Session, last: date, weeks: int) -> date | None:
    """결과까지 볼 수 있는 가장 늦은 기준 거래일 (기준일 + 28일 ≤ 마지막 거래일)."""
    return db.scalar(select(func.max(IndexDaily.date)).where(IndexDaily.index_code == CALENDAR_INDEX,
                                                             IndexDaily.date <= last - timedelta(days=7 * weeks)))


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def practice(base_close: float, end_close: float, amount: float) -> dict:
    """가상 매매와 같은 계산: 기준일 종가로 살 수 있는 만큼 사서 4주 뒤 종가로 판다고 할 때."""
    qty = int(amount // (base_close * (1 + VT_FEE_RATE)))
    buy_amt = base_close * qty
    buy_fee = round(buy_amt * VT_FEE_RATE, 2)
    sell_amt = end_close * qty
    sell_fee = round(sell_amt * VT_FEE_RATE, 2)
    pnl = round(sell_amt - sell_fee - (buy_amt + buy_fee), 2)
    cost = buy_amt + buy_fee
    return {"amount": amount, "qty": qty, "buy_amount": buy_amt, "buy_fee": buy_fee, "sell_amount": sell_amt,
            "sell_fee": sell_fee, "pnl": pnl, "pnl_pct": round(pnl / cost * 100, 2) if cost else None}


def result(db: Session, w: Window, amount: float) -> dict:
    code = w.stock.code
    ic = w.stock.market if w.stock.market in ("KOSPI", "KOSDAQ") else CALENDAR_INDEX
    prices = db.execute(select(DailyPrice.date, DailyPrice.close).where(
        DailyPrice.code == code, DailyPrice.date >= w.base, DailyPrice.date <= w.end).order_by(DailyPrice.date)).all()
    idx = dict(db.execute(select(IndexDaily.date, IndexDaily.close).where(
        IndexDaily.index_code == ic, IndexDaily.date >= w.base, IndexDaily.date <= w.end)).all())
    hi = max(prices, key=lambda r: r[1])
    lo = min(prices, key=lambda r: r[1])
    price_pct = pct(w.base_close, w.end_close)
    after_fee = round(((w.end_close * (1 - VT_FEE_RATE)) / (w.base_close * (1 + VT_FEE_RATE)) - 1) * 100, 2)
    i0, i1 = _idx(db, ic, w.base), _idx(db, ic, w.end)
    index = None
    if i0 and i1:
        ipct = pct(i0, i1)
        index = {"code": ic, "base_close": i0, "end_close": i1, "change_pct": ipct,
                 "diff_pct_point": round(price_pct - ipct, 2)}
    disc = db.scalars(select(Disclosure).where(Disclosure.code == code, Disclosure.rcept_date >= w.base,
                                               Disclosure.rcept_date <= w.end).order_by(Disclosure.rcept_date)).all()
    return {
        "end_date": w.end.isoformat(), "end_close": w.end_close,
        "price_change_pct": price_pct, "after_fee_pct": after_fee,
        "practice": practice(w.base_close, w.end_close, amount),
        "index": index,
        "high": {"date": hi[0].isoformat(), "close": hi[1]},
        "low": {"date": lo[0].isoformat(), "close": lo[1]},
        "path": {"fields": ["date", "close", "index_close"],
                 "rows": [[d.isoformat(), c, idx.get(d)] for d, c in prices]},
        "disclosures": [{"date": x.rcept_date.isoformat(), "title": x.title, "url": x.url} for x in disc],
    }
