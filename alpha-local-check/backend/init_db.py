"""테이블 생성 + 기본 데이터. 여러 번 실행해도 안전(있는 행은 그대로).
관리자 계정 만들기:  python init_db.py --admin you@example.com 이름 operator   (비밀번호는 입력 창에서)"""
import getpass
import sys

from sqlalchemy import select

from app import models
from app.db import Base, SessionLocal, engine
from app.security import hash_pw
from app.seed import COURSES, DIAGNOSIS, OLD_CONCEPT_LESSONS, PERSONAS


def seed(db):
    for p in PERSONAS:
        if not db.get(models.Persona, p["id"]):
            db.add(models.Persona(**p))
    db.flush()  # 레슨이 페르소나를 참조하므로 먼저 넣는다
    if not db.scalar(select(models.DiagnosisItem).limit(1)):
        for d in DIAGNOSIS:
            db.add(models.DiagnosisItem(**d))
    for i, (key, title) in enumerate(COURSES, 1):  # 화면 11강
        if not db.scalar(select(models.Lesson).where(models.Lesson.course_key == key)):
            db.add(models.Lesson(category="concept", course_key=key, title=title, sort_order=i, is_published=True))
    if not db.scalar(select(models.Lesson).where(models.Lesson.category == "person").limit(1)):
        for p in PERSONAS:
            db.add(models.Lesson(category="person", persona_id=p["id"], title=f"{p['name']}의 투자 방식",
                                 sort_order=p["sort_order"]))
    db.commit()


def upgrade():
    """create_all은 이미 있는 테이블에 칸을 더하지 않으므로, 나중에 추가한 칸을 여기서 채운다."""
    from sqlalchemy import inspect, text
    cols = {c["name"] for c in inspect(engine).get_columns("app_user")}
    if "google_sub" not in cols:  # 11-30 Google 로그인
        with engine.begin() as c:
            c.execute(text("ALTER TABLE app_user ADD COLUMN google_sub VARCHAR(64)"))
            c.execute(text("CREATE UNIQUE INDEX ux_app_user_google_sub ON app_user (google_sub)"))
    if "memo" not in {c["name"] for c in inspect(engine).get_columns("vt_order")}:  # 11-30 주문 메모
        with engine.begin() as c:
            c.execute(text("ALTER TABLE vt_order ADD COLUMN memo TEXT"))
    if "order_id" not in {c["name"] for c in inspect(engine).get_columns("note")}:  # 11-30 거래별 노트
        with engine.begin() as c:
            c.execute(text("ALTER TABLE note ADD COLUMN order_id BIGINT"))
            c.execute(text("CREATE INDEX ix_note_order_id ON note (order_id)"))
    if "course_key" not in {c["name"] for c in inspect(engine).get_columns("lesson")}:  # 12-01 화면 11강 기준
        with engine.begin() as c:
            c.execute(text("ALTER TABLE lesson ADD COLUMN course_key VARCHAR(30)"))
            c.execute(text("CREATE UNIQUE INDEX ux_lesson_course_key ON lesson (course_key)"))
            for t in OLD_CONCEPT_LESSONS:  # 예전 개념 강의는 지우지 않고 공개만 끈다(이 열을 더할 때 한 번만)
                c.execute(text("UPDATE lesson SET is_published = :no WHERE category = 'concept' AND title = :t"),
                          {"no": False, "t": t})
    cols = {c["name"] for c in inspect(engine).get_columns("lesson_progress")}
    for name, kind in (("pages", "JSON"), ("last_position", "VARCHAR(20)"),
                       ("completed_at", "DATETIME(6)" if engine.dialect.name == "mysql" else "DATETIME")):
        if name not in cols:  # 12-01 코스 진도
            with engine.begin() as c:
                c.execute(text(f"ALTER TABLE lesson_progress ADD COLUMN {name} {kind}"))


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    upgrade()
    with SessionLocal() as db:
        seed(db)
        if len(sys.argv) >= 5 and sys.argv[1] == "--admin":
            email, name, role = sys.argv[2].lower(), sys.argv[3], sys.argv[4]
            pw = getpass.getpass("관리자 비밀번호: ")
            a = db.scalar(select(models.AdminUser).where(models.AdminUser.email == email))
            if a:
                a.password_hash, a.role, a.name = hash_pw(pw), role, name
            else:
                db.add(models.AdminUser(email=email, name=name, role=role, password_hash=hash_pw(pw)))
            db.commit()
            print("관리자 저장:", email, role)
        print("테이블", len(Base.metadata.tables), "개:", ", ".join(sorted(Base.metadata.tables)))
