import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import EMAIL_SIGNUP, GOOGLE_CLIENT_ID
from ..db import get_db
from ..deps import current_user
from ..models import AdminUser, AppUser
from ..security import check_pw, decode, hash_pw, token_pair
from ..timeutil import utcnow

router = APIRouter(tags=["인증"])


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    nickname: str = Field(min_length=1, max_length=50)
    consent: bool  # 고지(투자 권유 아님 등)와 이용 약관 동의


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: int
    email: str
    nickname: str
    model_config = {"from_attributes": True}


@router.post("/auth/signup", status_code=201)
def signup(body: SignupIn, db: Session = Depends(get_db)):
    if not EMAIL_SIGNUP:
        raise HTTPException(404, "이메일 가입은 받지 않습니다. Google 계정으로 시작해 주세요")
    if not body.consent:
        raise HTTPException(400, "이용 동의가 필요합니다")
    if db.scalar(select(AppUser).where(AppUser.email == body.email.lower())):
        raise HTTPException(409, "이미 가입된 이메일입니다")
    u = AppUser(email=body.email.lower(), password_hash=hash_pw(body.password), nickname=body.nickname,
                consent_at=utcnow())
    db.add(u)
    db.commit()
    return token_pair(u.id, "user")


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(AppUser).where(AppUser.email == body.email.lower()))
    if not u or not u.is_active or not check_pw(body.password, u.password_hash):
        raise HTTPException(401, "이메일 또는 비밀번호가 올바르지 않습니다")
    return token_pair(u.id, "user")


class GoogleIn(BaseModel):
    credential: str | None = None  # Google 로그인 버튼(GIS)이 준 ID 토큰
    access_token: str | None = None  # 또는 팝업(토큰 클라이언트)이 준 액세스 토큰 — 팀원 화면의 자체 버튼용
    consent: bool = False  # 처음 가입할 때만 필요
    nickname: str | None = Field(default=None, max_length=50)


GOOGLE_ISS = {"accounts.google.com", "https://accounts.google.com"}


def verify_google(credential: str | None = None, access_token: str | None = None) -> dict:
    """Google ID 토큰 확인. tokeninfo 엔드포인트가 서명·만료를 검사하고, 여기서 대상(aud)·발급자·이메일 인증을 본다.
    (추가 암호 라이브러리 없이 동작. 사용량이 많아지면 JWKS 로컬 검증으로 바꾼다)"""
    try:
        params = {"id_token": credential} if credential else {"access_token": access_token}
        r = httpx.get("https://oauth2.googleapis.com/tokeninfo", params=params, timeout=10)
    except httpx.HTTPError:
        raise HTTPException(503, "Google 확인 서버에 연결하지 못했습니다")
    if r.status_code != 200:
        raise HTTPException(401, "Google 로그인 정보를 확인하지 못했습니다")
    c = r.json()
    if credential and (c.get("aud") != GOOGLE_CLIENT_ID or c.get("iss") not in GOOGLE_ISS):
        raise HTTPException(401, "이 서비스용 Google 로그인이 아닙니다")
    if not credential and GOOGLE_CLIENT_ID not in (c.get("aud"), c.get("azp")):
        raise HTTPException(401, "이 서비스용 Google 로그인이 아닙니다")
    if str(c.get("email_verified")).lower() != "true" or not c.get("email"):
        raise HTTPException(401, "Google 계정의 이메일 인증이 필요합니다")
    return c


@router.get("/auth/google/config")
def google_config():
    """프론트가 Google 버튼을 띄울지 정한다. 클라이언트 ID는 공개 값"""
    return {"enabled": bool(GOOGLE_CLIENT_ID), "client_id": GOOGLE_CLIENT_ID or None}


@router.post("/auth/google")
def google_login(body: GoogleIn, db: Session = Depends(get_db)):
    """Google로 로그인. Google 계정 고유 id(sub)로 찾고, 처음이면 가입(동의 필요).
    이메일 가입은 주소 소유를 확인하지 않으므로, 같은 이메일의 기존 계정과 자동으로 합치지 않는다(남이 먼저 가입한 계정 공유 방지)."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(404, "Google 로그인이 설정되지 않았습니다")
    if not body.credential and not body.access_token:
        raise HTTPException(422, "Google 토큰이 없습니다")
    c = verify_google(body.credential, body.access_token)
    sub, email = str(c["sub"]), c["email"].lower()
    u = db.scalar(select(AppUser).where(AppUser.google_sub == sub))
    if not u:
        u = db.scalar(select(AppUser).where(AppUser.email == email))
        if u:
            raise HTTPException(409, {"code": "email_exists", "message": "이미 이메일로 가입된 주소입니다. 이메일과 비밀번호로 로그인해 주세요"})
        else:
            if not body.consent:
                raise HTTPException(409, {"code": "consent_required", "message": "처음 가입이라 이용 동의가 필요합니다",
                                          "email": email})
            nick = (body.nickname or c.get("name") or email.split("@")[0])[:50]
            u = AppUser(email=email, password_hash="!", nickname=nick, google_sub=sub, consent_at=utcnow(), is_active=True)
            db.add(u)
    if not u.is_active:
        raise HTTPException(401, "사용할 수 없는 계정입니다")
    db.commit()
    return token_pair(u.id, "user")


@router.post("/auth/refresh")
def refresh(body: RefreshIn):
    try:
        c = decode(body.refresh_token)
    except Exception:
        raise HTTPException(401, "다시 로그인해 주세요")
    if c.get("typ") != "refresh":
        raise HTTPException(401, "리프레시 토큰이 아닙니다")
    return token_pair(int(c["sub"]), c["role"])


@router.get("/auth/me", response_model=UserOut)
def me(u: AppUser = Depends(current_user)):
    return u


@router.post("/admin/auth/login", tags=["관리자"])
def admin_login(body: LoginIn, db: Session = Depends(get_db)):
    a = db.scalar(select(AdminUser).where(AdminUser.email == body.email.lower()))
    if not a or not check_pw(body.password, a.password_hash):
        raise HTTPException(401, "이메일 또는 비밀번호가 올바르지 않습니다")
    return {**token_pair(a.id, a.role), "role": a.role, "name": a.name}
