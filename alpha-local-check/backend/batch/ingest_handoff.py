"""Ⓔ·⑥ handoff 적재 (EC2 batch, 5분마다 08:30~18:00): S3 handoff/ 새 배치 → 자동 검사 → 검수 대기.
로컬 시험: HANDOFF_LOCAL_DIR=./sample python batch/ingest_handoff.py"""
from common import job

from app.services.ingest import load_new
from app.services.storage import source_from_env


def main():
    with job("ingest_handoff") as (db, run):
        recs = load_new(db, source_from_env())
        run.row_count = sum(r.row_count for r in recs)
        run.message = "; ".join(f"{r.batch_key} {r.status} {r.row_count}건(걸림 {r.flagged})"
                                + (f" {r.message}" if r.message else "") for r in recs) or "새 배치 없음"
        print(run.message)
        if any(r.status == "failed" for r in recs):
            raise RuntimeError(run.message)


if __name__ == "__main__":
    main()
