"""로그인 사용자 API: 학습 기록, 성향 진단, 바구니, 노트, 행동 이벤트, 가상 매매.
앱이 밤에 대기시킨 쓰기는 client_ref(UUID)로 보내면 같은 요청을 두 번 받아도 한 번만 저장된다."""
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import Base, get_db
from ..deps import current_user
from ..models import (AppUser, BasketItem, JournalEntry, DailyPrice, DiagnosisItem, Disclosure, Lesson, LessonProgress, Note,
                      Persona, Quiz, QuizAttempt, Stock, UserDiagnosis, UserEvent, VtFill, VtHolding, VtOrder)
from ..policy import DISCLAIMER, PRACTICE_BADGE
from ..services import basket as basket_svc
from ..services import persona_chat, trading
from ..services.similarity import similarity
from ..timeutil import kst_today, to_kst, utcnow

router = APIRouter(prefix="/me", tags=["내 정보"])
Ref = Field(min_length=8, max_length=36, description="앱이 만든 UUID (재전송 중복 방지)")


# ---------------- 회원 탈퇴 ----------------
@router.delete("", status_code=204)
def withdraw(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """계정과 이용 기록을 모두 지운다(되돌릴 수 없음). 시뮬레이션 조회 기록은 이용자 연결만 끊어 통계로 남긴다.
    app_user를 가리키는 테이블을 모델에서 찾으므로, 테이블이 늘어도 빠지지 않는다."""
    uid = u.id
    for t in reversed(Base.metadata.sorted_tables):
        for fk in t.foreign_keys:
            if fk.column.table is AppUser.__table__:
                cond = fk.parent == uid
                db.execute(update(t).where(cond).values({fk.parent.name: None}) if fk.ondelete == "SET NULL"
                           else delete(t).where(cond))
    db.execute(delete(AppUser).where(AppUser.id == uid))
    db.commit()
    persona_chat.forget(uid)


# ---------------- 홈 ----------------
@router.get("/home")
def home(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """홈: 학습 재개(마지막으로 본 레슨) + 오늘의 복습(틀린 뒤 아직 맞히지 못한 퀴즈) + 진단 결과."""
    last = db.scalar(select(LessonProgress).where(LessonProgress.user_id == u.id)
                     .order_by(LessonProgress.updated_at.desc()).limit(1))
    resume = None
    if last:
        l = db.get(Lesson, last.lesson_id)
        resume = {"lesson_id": l.id, "title": l.title, "status": last.status}
    att = db.scalars(select(QuizAttempt).where(QuizAttempt.user_id == u.id).order_by(QuizAttempt.at)).all()
    latest = {}
    for a in att:
        latest[a.quiz_id] = a.is_correct
    wrong_ids = [q for q, ok in latest.items() if not ok][:5]
    review = [{"quiz_id": q.id, "lesson_id": q.lesson_id, "question": q.question}
              for q in db.scalars(select(Quiz).where(Quiz.id.in_(wrong_ids)))] if wrong_ids else []
    done = db.scalar(select(func.count()).where(LessonProgress.user_id == u.id, LessonProgress.status == "done"))
    d = _latest_diag(db, u.id)
    return {"nickname": u.nickname, "resume": resume, "review": review, "lessons_done": done,
            "diagnosis": _diag_out(db, d) if d else None}


@router.get("/lessons/progress")
def lesson_progress_list(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """학습실 코스 카드의 상태(학습 전·학습 중·완료)용. 기록 없는 레슨은 빠진다."""
    rows = db.scalars(select(LessonProgress).where(LessonProgress.user_id == u.id)).all()
    keys = dict(db.execute(select(Lesson.id, Lesson.course_key).where(Lesson.id.in_([p.lesson_id for p in rows]))).all())
    return [{"lesson_id": p.lesson_id, "course_key": keys.get(p.lesson_id), "status": p.status, "pages": p.pages or [],
             "last_position": p.last_position, "updated_at": p.updated_at.isoformat() + "Z",
             "completed_at": p.completed_at.isoformat() + "Z" if p.completed_at else None} for p in rows]


@router.delete("/lessons/progress", status_code=204)
def reset_progress(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """학습 기록 초기화(본인 것만)."""
    db.execute(delete(LessonProgress).where(LessonProgress.user_id == u.id))
    db.commit()


def _commit_twice(db: Session, save) -> None:
    """진도 저장. 같은 사람의 첫 저장 두 개가 동시에 오면(로그인 직후 동기화 + 페이지 저장 등) 한쪽이 기본키 충돌로
    실패한다. 그때는 되돌린 뒤 방금 생긴 행에 한 번 더 합친다(예전에는 409를 돌려줘 화면에 오류가 남았다)."""
    for attempt in (1, 2):
        save()
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if attempt == 2:
                raise HTTPException(409, "다시 시도해 주세요")


class CourseProgressIn(BaseModel):
    status: str = Field(pattern="^(started|done)$")
    pages: list[Annotated[str, Field(pattern=r"^\d{1,2}-\d{1,2}$")]] = Field(default_factory=list, max_length=50)
    last_position: str | None = Field(None, max_length=20)


@router.put("/courses/{key}/progress")
def course_progress(key: str, body: CourseProgressIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """화면 코스(course-1~11) 진도. 완료한 페이지는 합치고, 완료한 코스는 되돌리지 않는다."""
    l = db.scalar(select(Lesson).where(Lesson.course_key == key))
    if not l:
        raise HTTPException(404, "코스를 찾을 수 없습니다")
    def save():
        p = db.get(LessonProgress, (u.id, l.id))
        if not p:
            p = LessonProgress(user_id=u.id, lesson_id=l.id, status=body.status)
            db.add(p)
        p.pages = sorted({*(p.pages or []), *body.pages})
        if body.last_position:
            p.last_position = body.last_position
        if body.status == "done":
            p.status = "done"
            p.completed_at = p.completed_at or utcnow()
        p.updated_at = utcnow()
    _commit_twice(db, save)
    return {"ok": True}


class ProgressIn(BaseModel):
    status: str = Field(pattern="^(started|done)$")


@router.put("/lessons/{lid}/progress")
def lesson_progress(lid: int, body: ProgressIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(Lesson, lid):
        raise HTTPException(404, "레슨을 찾을 수 없습니다")
    def save():
        p = db.get(LessonProgress, (u.id, lid))
        if p:
            if p.status != "done":
                p.status = body.status
            p.updated_at = utcnow()
        else:
            db.add(LessonProgress(user_id=u.id, lesson_id=lid, status=body.status))
    _commit_twice(db, save)
    return {"ok": True}


class AttemptIn(BaseModel):
    choice_idx: int


@router.post("/quizzes/{qid}/attempt")
def quiz_attempt(qid: int, body: AttemptIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    q = db.get(Quiz, qid)
    if not q:
        raise HTTPException(404, "퀴즈를 찾을 수 없습니다")
    ok = body.choice_idx == q.answer_idx
    db.add(QuizAttempt(user_id=u.id, quiz_id=qid, choice_idx=body.choice_idx, is_correct=ok))
    db.commit()
    return {"correct": ok, "answer_idx": q.answer_idx, "explanation": q.explanation}


# ---------------- 성향 진단 ----------------
class DiagnosisIn(BaseModel):
    client_ref: str = Ref
    answers: list[int]


def _latest_diag(db, uid):
    return db.scalar(select(UserDiagnosis).where(UserDiagnosis.user_id == uid)
                     .order_by(UserDiagnosis.created_at.desc()).limit(1))


def _diag_out(db, d: UserDiagnosis):
    p = db.get(Persona, d.top_persona)
    ranked = sorted(d.similarity.items(), key=lambda x: -x[1])
    lessons = []
    if p and p.learning_path:
        by_id = {l.id: l for l in db.scalars(select(Lesson).where(Lesson.id.in_(p.learning_path),
                                                                   Lesson.is_published.is_(True)))}
        lessons = [{"id": i, "title": by_id[i].title} for i in p.learning_path if i in by_id]
    return {"id": d.id, "created_at": d.created_at.isoformat() + "Z", "top_persona": d.top_persona,
            "ranking": [{"persona_id": k, "similarity": v} for k, v in ranked], "learning_path": lessons,
            "note": "성향이 가까운 투자자를 보여 주는 학습용 결과이며 투자 성향 적합성 평가가 아닙니다."}


@router.post("/diagnosis", status_code=201)
def submit_diagnosis(body: DiagnosisIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """앱이 계산한 결과와 같은 식으로 서버가 다시 계산해 저장한다(단순 계산, AI 아님)."""
    dup = db.scalar(select(UserDiagnosis).where(UserDiagnosis.user_id == u.id, UserDiagnosis.client_ref == body.client_ref))
    if dup:
        return _diag_out(db, dup)
    items = [{"id": d.id, "options": d.options} for d in db.scalars(select(DiagnosisItem).order_by(DiagnosisItem.sort_order))]
    vecs = {p.id: p.profile_vector for p in db.scalars(select(Persona).where(Persona.is_visible.is_(True)))
            if p.profile_vector}
    try:
        sim = similarity(items, body.answers, vecs)
    except ValueError as e:
        raise HTTPException(400, str(e))
    top = max(sim, key=sim.get)
    d = UserDiagnosis(user_id=u.id, client_ref=body.client_ref, answers=body.answers, similarity=sim, top_persona=top)
    db.add(d)
    db.commit()
    return _diag_out(db, d)


@router.get("/diagnosis")
def get_diagnosis(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    d = _latest_diag(db, u.id)
    if not d:
        raise HTTPException(404, "진단 기록이 없습니다")
    return _diag_out(db, d)


# ---------------- 바구니 ----------------
class BasketRow(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")
    weight: float = Field(gt=0)


class BasketIn(BaseModel):
    items: list[BasketRow] = Field(max_length=50)


def _basket(db, uid):
    rows = db.execute(select(BasketItem, Stock).join(Stock, Stock.code == BasketItem.code)
                      .where(BasketItem.user_id == uid)).all()
    items = [{"code": b.code, "name": s.name, "sector": s.sector, "weight": b.weight} for b, s in rows]
    return {"items": items, "summary": basket_svc.summarize(items), "disclaimer": DISCLAIMER}


@router.get("/basket")
def get_basket(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    return _basket(db, u.id)


@router.put("/basket")
def put_basket(body: BasketIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    codes = {r.code for r in body.items}
    known = set(db.scalars(select(Stock.code).where(Stock.code.in_(codes)))) if codes else set()
    if codes - known:
        raise HTTPException(400, f"없는 종목: {sorted(codes - known)}")
    db.execute(delete(BasketItem).where(BasketItem.user_id == u.id))
    for r in body.items:
        db.add(BasketItem(user_id=u.id, code=r.code, weight=r.weight))
    db.commit()
    return _basket(db, u.id)


# ---------------- 노트 ----------------
class NoteIn(BaseModel):
    client_ref: str = Ref
    body: str = Field(min_length=1, max_length=5000)
    code: str | None = Field(None, pattern=r"^\d{6}$")
    persona_id: str | None = None
    order_id: int | None = Field(None, description="가상 매매 거래(주문 id)별 노트일 때")
    created_at: datetime | None = Field(None, description="앱에서 쓴 시각(UTC). 밤에 쓴 노트를 나중에 보낼 때")


class NoteEdit(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class ReviewIn(BaseModel):
    review_body: str = Field(min_length=1, max_length=5000)


def _note_out(db, n: Note, with_disc=False):
    d = {"id": n.id, "client_ref": n.client_ref, "code": n.code, "persona_id": n.persona_id, "order_id": n.order_id, "body": n.body,
         "created_at": n.created_at.isoformat() + "Z", "review_due": n.review_due.isoformat(),
         "review_ready": kst_today() >= n.review_due, "review_body": n.review_body,
         "reviewed_at": n.reviewed_at.isoformat() + "Z" if n.reviewed_at else None}
    if with_disc and n.code:
        rows = db.scalars(select(Disclosure).where(Disclosure.code == n.code,
                                                   Disclosure.rcept_date >= to_kst(n.created_at).date(),
                                                   Disclosure.rcept_date <= n.review_due)
                          .order_by(Disclosure.rcept_date)).all()
        d["disclosures_between"] = [{"date": x.rcept_date.isoformat(), "title": x.title, "url": x.url} for x in rows]
        p0 = db.scalar(select(DailyPrice).where(DailyPrice.code == n.code, DailyPrice.date <= to_kst(n.created_at).date())
                       .order_by(DailyPrice.date.desc()).limit(1))
        p1 = db.scalar(select(DailyPrice).where(DailyPrice.code == n.code, DailyPrice.date <= n.review_due)
                       .order_by(DailyPrice.date.desc()).limit(1))
        if p0 and p1 and p1.date > p0.date:
            d["price_between"] = {"from": [p0.date.isoformat(), p0.close], "to": [p1.date.isoformat(), p1.close]}
    return d


@router.post("/notes", status_code=201)
def create_note(body: NoteIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    dup = db.scalar(select(Note).where(Note.user_id == u.id, Note.client_ref == body.client_ref))
    if dup:
        return _note_out(db, dup)
    if body.code and not db.get(Stock, body.code):
        raise HTTPException(400, "없는 종목입니다")
    if body.order_id is not None:
        o = db.get(VtOrder, body.order_id)
        if not o or o.user_id != u.id:
            raise HTTPException(400, "거래를 찾을 수 없습니다")
        old = db.scalar(select(Note).where(Note.user_id == u.id, Note.order_id == body.order_id))
        if old:  # 거래마다 노트 하나. 다시 쓰면 내용만 바꾼다
            old.body = body.body
            db.commit()
            return _note_out(db, old)
    created = min(body.created_at.replace(tzinfo=None), utcnow()) if body.created_at else utcnow()
    n = Note(user_id=u.id, client_ref=body.client_ref, code=body.code, persona_id=body.persona_id, body=body.body,
             order_id=body.order_id,
             created_at=created, review_due=to_kst(created).date() + timedelta(days=28))  # 한국 날짜 기준 4주 뒤
    db.add(n)
    db.commit()
    return _note_out(db, n)


@router.get("/notes")
def list_notes(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    return [_note_out(db, n) for n in db.scalars(select(Note).where(Note.user_id == u.id)
                                                 .order_by(Note.created_at.desc()))]


@router.get("/notes/{nid}")
def get_note(nid: int, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Note, nid)
    if not n or n.user_id != u.id:
        raise HTTPException(404, "노트를 찾을 수 없습니다")
    return _note_out(db, n, with_disc=True)


@router.put("/notes/{nid}")
def edit_note(nid: int, body: NoteEdit, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Note, nid)
    if not n or n.user_id != u.id:
        raise HTTPException(404, "노트를 찾을 수 없습니다")
    n.body = body.body
    db.commit()
    return _note_out(db, n)


@router.put("/notes/{nid}/review")
def review_note(nid: int, body: ReviewIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Note, nid)
    if not n or n.user_id != u.id:
        raise HTTPException(404, "노트를 찾을 수 없습니다")
    n.review_body, n.reviewed_at = body.review_body, utcnow()
    db.commit()
    return _note_out(db, n, with_disc=True)


@router.delete("/notes/{nid}", status_code=204)
def delete_note(nid: int, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Note, nid)
    if not n or n.user_id != u.id:
        raise HTTPException(404, "노트를 찾을 수 없습니다")
    db.delete(n)
    db.commit()


# ---------------- 투자 노트(실제 거래 직접 입력) ----------------
class JournalIn(BaseModel):
    client_ref: str = Ref
    date: date
    code: str = Field(min_length=6, max_length=6)
    side: str = Field(pattern="^(매수|매도)$")
    price: float = Field(gt=0, le=1e12)
    qty: int = Field(gt=0, le=10**12)
    reason: str = Field("", max_length=5000)
    basis: str = Field("", max_length=5000)
    plan: str = Field("", max_length=5000)
    previous: str | None = None  # 수정할 때 마지막으로 받은 updated 값. 다르면 409


def _journal_out(db, j: JournalEntry):
    s = db.get(Stock, j.code)
    return {"id": str(j.id), "date": j.trade_date.isoformat(), "code": j.code, "name": s.name if s else j.code,
            "side": j.side, "price": j.price, "qty": j.qty, "total": j.price * j.qty,
            "reason": j.reason, "basis": j.basis, "plan": j.plan,
            "created": j.created_at.isoformat() + "Z", "updated": j.updated_at.isoformat() + "Z"}


def _journal_check(db, body: JournalIn):
    if body.date > kst_today():
        raise HTTPException(422, "미래 날짜는 기록할 수 없어요")
    if not db.get(Stock, body.code):
        raise HTTPException(422, "종목 코드를 찾을 수 없어요")


@router.get("/journal")
def list_journal(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(JournalEntry).where(JournalEntry.user_id == u.id)
                      .order_by(JournalEntry.trade_date.desc(), JournalEntry.created_at.desc()))
    return [_journal_out(db, j) for j in rows]


@router.post("/journal", status_code=201)
def create_journal(body: JournalIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    dup = db.scalar(select(JournalEntry).where(JournalEntry.user_id == u.id, JournalEntry.client_ref == body.client_ref))
    if dup:
        return _journal_out(db, dup)
    _journal_check(db, body)
    j = JournalEntry(user_id=u.id, client_ref=body.client_ref, trade_date=body.date, code=body.code, side=body.side,
                     price=body.price, qty=body.qty, reason=body.reason, basis=body.basis, plan=body.plan)
    db.add(j)
    db.commit()
    return _journal_out(db, j)


def _own_journal(db, jid: int, uid: int):
    j = db.get(JournalEntry, jid)
    if not j or j.user_id != uid:
        raise HTTPException(404, "투자 기록을 찾을 수 없어요")
    return j


@router.put("/journal/{jid}")
def edit_journal(jid: int, body: JournalIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    j = _own_journal(db, jid, u.id)
    if body.previous is not None and body.previous != j.updated_at.isoformat() + "Z":
        raise HTTPException(409, "기록이 변경되었습니다. 목록을 다시 확인해 주세요.")
    _journal_check(db, body)
    j.trade_date, j.code, j.side, j.price, j.qty = body.date, body.code, body.side, body.price, body.qty
    j.reason, j.basis, j.plan, j.updated_at = body.reason, body.basis, body.plan, utcnow()
    db.commit()
    return _journal_out(db, j)


@router.delete("/journal/{jid}", status_code=204)
def delete_journal(jid: int, previous: str | None = None, u: AppUser = Depends(current_user),
                   db: Session = Depends(get_db)):
    j = _own_journal(db, jid, u.id)
    if previous is not None and previous != j.updated_at.isoformat() + "Z":
        raise HTTPException(409, "기록이 변경되었습니다.")
    db.delete(j)
    db.commit()


@router.delete("/journal", status_code=204)
def reset_journal(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(JournalEntry).where(JournalEntry.user_id == u.id))
    db.commit()


# ---------------- 행동 이벤트 ----------------
class EventRow(BaseModel):
    client_ref: str = Ref
    type: str = Field(max_length=30)
    target: str | None = Field(None, max_length=100)
    props: dict | None = None
    at: datetime


class EventsIn(BaseModel):
    events: list[EventRow] = Field(max_length=500)


@router.post("/events")
def events(body: EventsIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    refs = [e.client_ref for e in body.events]
    seen = set(db.scalars(select(UserEvent.client_ref).where(UserEvent.user_id == u.id,
                                                             UserEvent.client_ref.in_(refs)))) if refs else set()
    n = 0
    for e in body.events:
        if e.client_ref in seen:
            continue
        seen.add(e.client_ref)
        db.add(UserEvent(user_id=u.id, client_ref=e.client_ref, type=e.type, target=e.target, props=e.props,
                         occurred_at=e.at.replace(tzinfo=None)))
        n += 1
    db.commit()
    return {"saved": n, "skipped": len(body.events) - n}


# ---------------- 가상 매매 (연습 체결) ----------------
class OrderIn(BaseModel):
    client_ref: str = Ref
    code: str = Field(pattern=r"^\d{6}$")
    side: str = Field(pattern="^(buy|sell)$")
    qty: int = Field(gt=0, le=1_000_000)
    memo: str | None = Field(None, max_length=2000)


def _order_out(o: VtOrder, f: VtFill | None = None):
    d = {"id": o.id, "client_ref": o.client_ref, "code": o.code, "side": o.side, "qty": o.qty, "status": o.status,
         "reject_reason": o.reject_reason, "memo": o.memo, "fill_date": o.fill_date.isoformat(),
         "created_at": o.created_at.isoformat() + "Z", "badge": PRACTICE_BADGE}
    if f:
        d["fill"] = {"price": f.price, "fee": f.fee, "trade_date": f.trade_date.isoformat()}
    return d


def _last_close(db, code):
    return db.scalar(select(DailyPrice).where(DailyPrice.code == code).order_by(DailyPrice.date.desc()).limit(1))


@router.get("/vt/account", tags=["가상 매매"])
def vt_account(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    acc = trading.get_account(db, u.id)
    db.commit()
    holds = []
    value = 0.0
    for h, s in db.execute(select(VtHolding, Stock).join(Stock, Stock.code == VtHolding.code)
                           .where(VtHolding.user_id == u.id)).all():
        p = _last_close(db, h.code)
        px = p.close if p else h.avg_price
        value += px * h.qty
        holds.append({"code": h.code, "name": s.name, "qty": h.qty, "avg_price": round(h.avg_price, 2),
                      "last_close": px, "close_date": p.date.isoformat() if p else None,
                      "value": round(px * h.qty), "pnl_pct": round((px / h.avg_price - 1) * 100, 2)})
    total = acc.cash + value
    history = _history(db, u.id, acc)
    pend = db.scalar(select(func.count()).where(VtOrder.user_id == u.id, VtOrder.status == "pending"))
    return {"badge": PRACTICE_BADGE, "initial_cash": acc.initial_cash, "cash": round(acc.cash), "stock_value": round(value),
            "total": round(total), "total_pnl_pct": round((total / acc.initial_cash - 1) * 100, 2),
            "pending_orders": pend, "holdings": holds, "history": history,
            "rule": "주문은 접수 시각 기준 KST 15:30 전이면 그날 종가, 이후면 다음 거래일 종가로 연습 체결됩니다.",
            "disclaimer": DISCLAIMER}


def _history(db, uid, acc):
    """자산 변화 기록: 시작 시점 + 체결마다 그날 종가로 평가한 총자산. 저장하지 않고 체결 내역으로 다시 계산한다."""
    fills = db.scalars(select(VtFill).where(VtFill.user_id == uid).order_by(VtFill.trade_date, VtFill.order_id)).all()
    cash, held = float(acc.initial_cash), {}
    out = [{"time": acc.created_at.isoformat() + "Z", "date": None, "cash": round(cash), "total": round(cash)}]
    for f in fills:
        amt = f.price * f.qty
        cash += -amt - f.fee if f.side == "buy" else amt - f.fee
        held[f.code] = held.get(f.code, 0) + (f.qty if f.side == "buy" else -f.qty)
        equity = 0.0
        for code, q in held.items():
            if q:
                p = db.scalar(select(DailyPrice.close).where(DailyPrice.code == code, DailyPrice.date <= f.trade_date)
                              .order_by(DailyPrice.date.desc()).limit(1))
                equity += (p or 0) * q
        out.append({"time": f.filled_at.isoformat() + "Z", "date": f.trade_date.isoformat(), "cash": round(cash),
                    "total": round(cash + equity)})
    return out


@router.post("/vt/reset", tags=["가상 매매"])
def reset_account(u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    """가상 투자금 초기화: 주문·체결·보유·거래별 노트를 지우고 처음 금액으로 돌린다."""
    db.execute(delete(Note).where(Note.user_id == u.id, Note.order_id.is_not(None)))
    db.execute(delete(VtFill).where(VtFill.user_id == u.id))
    db.execute(delete(VtOrder).where(VtOrder.user_id == u.id))
    db.execute(delete(VtHolding).where(VtHolding.user_id == u.id))
    acc = trading.get_account(db, u.id)
    acc.cash, acc.created_at = float(acc.initial_cash), utcnow()
    db.commit()
    return {"ok": True}


@router.post("/vt/orders", status_code=201, tags=["가상 매매"])
def place_order(body: OrderIn, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    dup = db.scalar(select(VtOrder).where(VtOrder.user_id == u.id, VtOrder.client_ref == body.client_ref))
    if dup:
        return _order_out(dup)
    s = db.get(Stock, body.code)
    if not s or not s.is_listed:
        raise HTTPException(400, "주문할 수 없는 종목입니다")
    acc = trading.get_account(db, u.id)
    if body.side == "sell":
        h = db.get(VtHolding, (u.id, body.code))
        have = (h.qty if h else 0) - trading.pending_sell_qty(db, u.id, body.code)
        if body.qty > have:
            raise HTTPException(400, f"매도 가능 수량({max(have, 0)}주)을 넘습니다")
    else:
        p = _last_close(db, body.code)
        if p and p.close * body.qty > acc.cash:
            raise HTTPException(400, "최근 종가 기준으로 가상 자산 잔고가 부족합니다")
    now = utcnow()
    o = VtOrder(user_id=u.id, client_ref=body.client_ref, code=body.code, side=body.side, qty=body.qty, memo=(body.memo or "").strip() or None,
                status="pending", fill_date=trading.target_fill_date(now), created_at=now)
    db.add(o)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _order_out(db.scalar(select(VtOrder).where(VtOrder.user_id == u.id, VtOrder.client_ref == body.client_ref)))
    return _order_out(o)


@router.get("/vt/orders", tags=["가상 매매"])
def list_orders(status: str | None = None, limit: int = Query(100, le=500), u: AppUser = Depends(current_user),
                db: Session = Depends(get_db)):
    st = select(VtOrder).where(VtOrder.user_id == u.id)
    if status:
        st = st.where(VtOrder.status == status)
    rows = db.scalars(st.order_by(VtOrder.created_at.desc()).limit(limit)).all()
    fills = {f.order_id: f for f in db.scalars(select(VtFill).where(VtFill.order_id.in_([o.id for o in rows])))} if rows else {}
    return [_order_out(o, fills.get(o.id)) for o in rows]


@router.delete("/vt/orders/{oid}", tags=["가상 매매"])
def cancel_order(oid: int, u: AppUser = Depends(current_user), db: Session = Depends(get_db)):
    o = db.get(VtOrder, oid)
    if not o or o.user_id != u.id:
        raise HTTPException(404, "주문을 찾을 수 없습니다")
    if o.status != "pending":
        raise HTTPException(400, "대기 중인 주문만 취소할 수 있습니다")
    o.status = "cancelled"
    db.commit()
    return _order_out(o)
