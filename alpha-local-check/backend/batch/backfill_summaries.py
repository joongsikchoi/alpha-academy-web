"""시장 요약(market_summary)을 지수가 있는 모든 날짜(또는 기간)에 대해 만든다. 여러 번 실행해도 안전.

  python batch/backfill_summaries.py                    # 전체 기간
  python batch/backfill_summaries.py --since 2026-01-01

load_history.py로 과거 일봉을 한 번에 넣은 뒤 1회 실행한다. 이후에는 collect_market.py가 매일 만든다.
저장하지 않아도 API가 요청 때 계산하지만, 저장해 두면 날짜를 바꿔 볼 때 빠르다.
"""
import argparse
from datetime import date

from sqlalchemy import select

from common import job

from app.models import IndexDaily
from app.services.market import save_summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=date.fromisoformat)
    a = ap.parse_args()
    with job("backfill_summaries") as (db, run):
        st = select(IndexDaily.date).distinct().order_by(IndexDaily.date)
        if a.since:
            st = st.where(IndexDaily.date >= a.since)
        days = db.scalars(st).all()
        n = sum(1 for d in days if save_summary(db, d) is not None)
        run.row_count, run.message = n, f"시장 요약 {n}일"
        print(run.message)


if __name__ == "__main__":
    main()
