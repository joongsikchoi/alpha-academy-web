"""주 1회 작업(의견 카드·논쟁) 공통: 어느 주의 자료로 만들지, 검사 통과분 자동 게시."""
from datetime import date, timedelta

import common  # noqa: F401  (backend 폴더를 import 경로에 넣는다)
from sqlalchemy import func, select

from app.models import DailyPrice, IndexDaily
from app.services.market import latest_market_date
from app.timeutil import kst_today, utcnow


def target_day(db, today: date | None = None) -> date | None:
    """끝난 주 가운데 가장 최근 주의 마지막 거래일.
    금요일 장이 끝나 수집되면 그 금요일, 아니면 지난주 마지막 거래일(금요일이 휴일이면 목요일 등)."""
    today, last = today or kst_today(), latest_market_date(db)
    if last is None:
        return None
    if last.weekday() == 4 or today > last + timedelta(days=4 - last.weekday()):
        return last
    monday = last - timedelta(days=last.weekday())
    return min((d for d in (db.scalar(select(func.max(m.date)).where(m.date < monday)) for m in (IndexDaily, DailyPrice)) if d),
               default=None)


def week_id(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def publish(row) -> bool:
    """자동 검사를 통과한 건만 게시한다. 걸린 건은 검수 대기로 남는다."""
    if row is None or row.status != "pending" or row.check_status != "pass":
        return False
    row.status, row.published_at, row.reviewed_at = "published", utcnow(), utcnow()
    row.review_note = "자동 게시(자동 검사 통과, 사람 검수 없음)"
    return True
