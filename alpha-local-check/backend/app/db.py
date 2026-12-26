from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DB_URL

_args = {"connect_timeout": 5} if DB_URL.startswith(("postgresql", "mysql")) else {}
if DB_URL.startswith("sqlite"):
    _args = {"check_same_thread": False}
engine = create_engine(DB_URL, pool_pre_ping=True, pool_recycle=1800, pool_size=5 if not DB_URL.startswith("sqlite") else 5,
                       connect_args=_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
