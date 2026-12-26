"""비밀번호 해시(bcrypt)와 JWT. 앱 사용자와 관리자를 role 클레임으로 구분한다."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import ACCESS_MIN, JWT_SECRET, REFRESH_DAYS


def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_pw(pw: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), h.encode())
    except ValueError:
        return False


def make_token(sub: int, role: str, typ: str = "access") -> str:
    now = datetime.now(timezone.utc)
    exp = now + (timedelta(minutes=ACCESS_MIN) if typ == "access" else timedelta(days=REFRESH_DAYS))
    return jwt.encode({"sub": str(sub), "role": role, "typ": typ, "iat": now, "exp": exp}, JWT_SECRET, algorithm="HS256")


def decode(token: str) -> dict:
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])


def token_pair(sub: int, role: str) -> dict:
    return {"access_token": make_token(sub, role), "refresh_token": make_token(sub, role, "refresh"),
            "token_type": "bearer", "expires_in": ACCESS_MIN * 60}
