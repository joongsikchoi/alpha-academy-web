"""Ⓑ 16:00 가상 매매 체결 (EC2 batch): 대기 주문을 오늘(KST) 종가로 처리. 수집 직후 실행.

  python batch/fill_orders.py               # 오늘 종가로 체결 (cron 15:50 수집 직후, 16:20 안전망)
  python batch/fill_orders.py --catchup     # 아침 기동 때: 놓친 거래일을 오래된 날부터 그날 종가로 차례로 체결
  python batch/fill_orders.py --date 2026-11-25

EC2는 18시에 꺼지고 아침에 수동으로 켜므로, 15:50에 꺼져 있던 날(늦게 켠 날 등)의 주문은
다음 날 아침 --catchup 이 원래 체결일 종가로 처리한다 (다음 날 종가로 밀리지 않게).
"""
import argparse
from datetime import date

from common import job
from sqlalchemy import func, select

from app.models import IndexDaily, VtOrder
from app.services.trading import fill_pending
from app.timeutil import kst_today


def catchup_days(db, today):
    """대기 주문 중 가장 이른 체결 예정일부터 오늘까지, 지수가 있는(=장이 열린) 날들."""
    first = db.scalar(select(func.min(VtOrder.fill_date)).where(VtOrder.status == "pending"))
    if not first:
        return []
    return list(db.scalars(select(IndexDaily.date).where(IndexDaily.date >= first, IndexDaily.date <= today)
                           .distinct().order_by(IndexDaily.date)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", type=date.fromisoformat, default=None, help="체결 기준일(KST). 기본 오늘")
    ap.add_argument("--catchup", action="store_true", help="놓친 거래일을 차례로 체결")
    a = ap.parse_args()
    today = a.date or kst_today()
    with job("fill_orders") as (db, run):
        days = catchup_days(db, today) if a.catchup else [today]
        msgs, filled = [], 0
        for d in days:
            s = fill_pending(db, d)
            filled += s["filled"]
            if any(s.values()):
                msgs.append(f"{d}: 체결 {s['filled']}, 거절 {s['rejected']}, 지수 없어 대기 유지 {s['deferred']}")
        run.row_count = filled
        run.message = "; ".join(msgs) or f"{today}: 처리할 대기 주문 없음"
        print(run.message)


if __name__ == "__main__":
    main()
