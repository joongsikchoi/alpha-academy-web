from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..timeutil import utcnow

router = APIRouter(tags=["운영"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok", "server_time": utcnow().isoformat() + "Z"}
    except Exception as e:  # DB가 죽어도 API 자체는 응답 (앱은 이걸 보고 오프라인 모드 전환)
        return {"status": "degraded", "db": f"error: {type(e).__name__}"}
