import hmac

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import UPLOAD_TOKEN
from .db import get_db
from .models import AdminUser, AppUser
from .security import decode

bearer = HTTPBearer(auto_error=False)


def _claims(cred: HTTPAuthorizationCredentials | None) -> dict:
    if not cred:
        raise HTTPException(401, "로그인이 필요합니다")
    try:
        c = decode(cred.credentials)
    except Exception:
        raise HTTPException(401, "토큰이 만료되었거나 올바르지 않습니다")
    if c.get("typ") != "access":
        raise HTTPException(401, "액세스 토큰이 아닙니다")
    return c


def current_user(cred=Depends(bearer), db: Session = Depends(get_db)) -> AppUser:
    c = _claims(cred)
    if c.get("role") != "user":
        raise HTTPException(403, "사용자 토큰이 필요합니다")
    u = db.get(AppUser, int(c["sub"]))
    if not u or not u.is_active:
        raise HTTPException(401, "사용자를 찾을 수 없습니다")
    return u


def current_admin(cred=Depends(bearer), db: Session = Depends(get_db)) -> AdminUser:
    c = _claims(cred)
    if c.get("role") not in ("operator", "reviewer"):
        raise HTTPException(403, "관리자 권한이 필요합니다")
    a = db.get(AdminUser, int(c["sub"]))
    if not a:
        raise HTTPException(401, "관리자를 찾을 수 없습니다")
    return a


def operator_only(a: AdminUser = Depends(current_admin)) -> AdminUser:
    if a.role != "operator":
        raise HTTPException(403, "운영자만 할 수 있습니다")
    return a


def upload_token(x_upload_token: str = Header(default="")):
    """PC 스크립트(weekly_pc.py·daily_pc.py)용 고정 토큰."""
    if not UPLOAD_TOKEN or not hmac.compare_digest(x_upload_token, UPLOAD_TOKEN):
        raise HTTPException(401, "업로드 토큰이 올바르지 않습니다")


def member_or_none(cred=Depends(bearer), db: Session = Depends(get_db)) -> AppUser | None:
    """로그인한 이용자에게만 AI 해설을 보여 주는 조회 API용. 토큰이 없으면 None,
    만료된 토큰이면 401(화면이 토큰을 갱신해 다시 부르도록)."""
    return current_user(cred, db) if cred else None


def optional_user(cred=Depends(bearer), db: Session = Depends(get_db)) -> AppUser | None:
    """로그인하지 않아도 되는 API에서 토큰이 있으면 사용자를 알아낸다(통계용). 토큰이 틀려도 막지 않는다."""
    if not cred:
        return None
    try:
        c = decode(cred.credentials)
    except Exception:
        return None
    if c.get("typ") != "access" or c.get("role") != "user":
        return None
    u = db.get(AppUser, int(c["sub"]))
    return u if u and u.is_active else None
