"""배치 공통: 실행 이력(batch_run) 기록. EC2 #2(batch)에서 cron으로 돈다. AI 연산 없음."""
import sys
import traceback
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import SessionLocal  # noqa: E402
from app.models import BatchRun  # noqa: E402
from app.timeutil import utcnow  # noqa: E402


@contextmanager
def job(name: str):
    """with job("collect_market") as (db, run): ... run.row_count = n"""
    db = SessionLocal()
    run = BatchRun(job=name, status="running", started_at=utcnow())
    db.add(run)
    db.commit()
    try:
        yield db, run
        run.status = "success"
    except Exception as e:
        db.rollback()
        run.status, run.message = "failed", (f"{type(e).__name__}: {e}\n" + traceback.format_exc())[-3000:]
        print(run.message, file=sys.stderr)
    finally:
        run.ended_at = utcnow()
        db.merge(run)
        db.commit()
        db.close()
    if run.status == "failed":
        sys.exit(1)
