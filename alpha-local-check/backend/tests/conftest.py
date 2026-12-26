import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DB_URL"] = os.environ.get("TEST_DB_URL") or "sqlite:///" + str(ROOT / "tests" / "_test.db")
os.environ["UPLOAD_TOKEN"] = "test-upload-token"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import hash_pw  # noqa: E402
from init_db import seed  # noqa: E402


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = SessionLocal()
    seed(s)
    s.add(models.AdminUser(email="op@x.kr", name="운영자", role="operator", password_hash=hash_pw("adminpass1")))
    s.add(models.AdminUser(email="rv@x.kr", name="검수자", role="reviewer", password_hash=hash_pw("adminpass1")))
    for code, name, mk, sec in [("005930", "삼성전자", "KOSPI", "정보기술"), ("000660", "SK하이닉스", "KOSPI", "정보기술"),
                                ("035720", "카카오", "KOSPI", "커뮤니케이션"), ("091990", "셀트리온헬스케어", "KOSDAQ", "헬스케어")]:
        s.add(models.Stock(code=code, name=name, market=mk, sector=sec))
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    return TestClient(app)


def signup(client, email="u@x.kr"):
    r = client.post("/auth/signup", json={"email": email, "password": "password1", "nickname": "학생", "consent": True})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def admin(client, email="op@x.kr"):
    r = client.post("/admin/auth/login", json={"email": email, "password": "adminpass1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
