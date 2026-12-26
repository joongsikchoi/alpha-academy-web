"""관리자 웹 API (대시보드, AI 결과 검수, 콘텐츠·페르소나 관리) + PC 업로드용 presigned URL."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import BRIEFING_DEADLINE
from ..db import get_db
from ..deps import current_admin, operator_only, upload_token
from ..models import (AdminUser, AiContent, AppUser, AuditLog, BatchRun, DiagnosisItem, GlossaryTerm, HandoffFile,
                      Lesson, Persona, Quiz, SimLog, Stock, UserEvent, VtOrder)
from ..policy import check_item
from ..services.storage import ALLOWED_FILES, presign_put
from ..timeutil import kst_today, to_kst, utcnow

router = APIRouter(prefix="/admin", tags=["관리자"])


def audit(db, a: AdminUser | None, action: str, target: str, detail: dict | None = None):
    db.add(AuditLog(admin_id=a.id if a else None, action=action, target=target, detail=detail))


def _ai_admin(c: AiContent) -> dict:
    return {"id": c.id, "kind": c.kind, "persona_id": c.persona_id, "code": c.code, "item_key": c.item_key,
            "as_of": c.as_of.isoformat(), "batch_key": c.batch_key, "status": c.status,
            "check_status": c.check_status, "check_result": c.check_result, "payload": c.payload,
            "admin_payload": c.admin_payload, "review_note": c.review_note, "reviewed_by": c.reviewed_by,
            "reviewed_at": c.reviewed_at.isoformat() + "Z" if c.reviewed_at else None}


# ---------------- 대시보드 ----------------
@router.get("/dashboard")
def dashboard(a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    today = kst_today()
    jobs = {}
    for r in db.scalars(select(BatchRun).order_by(BatchRun.started_at.desc()).limit(200)):
        jobs.setdefault(r.job, {"job": r.job, "status": r.status, "started_at_kst": to_kst(r.started_at).isoformat(),
                                "row_count": r.row_count, "message": r.message})
    pending = db.execute(select(AiContent.kind, AiContent.check_status, func.count())
                         .where(AiContent.status == "pending").group_by(AiContent.kind, AiContent.check_status)).all()
    pend = {}
    for k, cs, n in pending:
        pend.setdefault(k, {"pass": 0, "flag": 0})[cs] = n
    br = db.execute(select(AiContent.status, func.count()).where(AiContent.kind == "briefing", AiContent.as_of == today)
                    .group_by(AiContent.status)).all()
    week_ago = utcnow() - timedelta(days=7)
    return {
        "today": today.isoformat(),
        "batches": list(jobs.values()),
        "handoffs": [{"batch_key": h.batch_key, "status": h.status, "rows": h.row_count, "flagged": h.flagged,
                      "loaded_at_kst": to_kst(h.loaded_at).isoformat(), "message": h.message}
                     for h in db.scalars(select(HandoffFile).order_by(HandoffFile.loaded_at.desc()).limit(10))],
        "pending": pend,
        "today_briefing": {"deadline_kst": BRIEFING_DEADLINE, **{s: n for s, n in br}},
        "users": {"total": db.scalar(select(func.count()).select_from(AppUser)),
                  "new_7d": db.scalar(select(func.count()).where(AppUser.created_at >= week_ago)),
                  "active_7d": db.scalar(select(func.count(func.distinct(UserEvent.user_id)))
                                         .where(UserEvent.received_at >= week_ago))},
        "vt_pending_orders": db.scalar(select(func.count()).where(VtOrder.status == "pending")),
    }


@router.get("/stats/events")
def event_stats(days: int = Query(7, le=90), a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=days)
    rows = db.execute(select(UserEvent.type, UserEvent.target, func.count()).where(UserEvent.received_at >= since)
                      .group_by(UserEvent.type, UserEvent.target).order_by(func.count().desc()).limit(100)).all()
    return [{"type": t, "target": g, "count": n} for t, g, n in rows]


@router.get("/stats/sim")
def sim_stats(days: int = Query(7, le=90), a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    """과거 시뮬레이션 이용 통계: 건수(결과 보기 전/후, 오류), 사용자 수, 많이 고른 종목·기준 연월."""
    since = utcnow() - timedelta(days=days)
    base = select(SimLog).where(SimLog.created_at >= since).subquery()
    by_stage = {f"{st}_{ss}": n for st, ss, n in db.execute(
        select(base.c.stage, base.c.status, func.count()).group_by(base.c.stage, base.c.status)).all()}
    users = db.scalar(select(func.count(func.distinct(base.c.user_id))))
    top = db.execute(select(base.c.code, Stock.name, func.count()).join(Stock, Stock.code == base.c.code, isouter=True)
                     .where(base.c.status == "ok").group_by(base.c.code, Stock.name)
                     .order_by(func.count().desc()).limit(20)).all()
    dates = db.execute(select(base.c.trade_date).where(base.c.status == "ok")).scalars().all()
    months: dict[str, int] = {}
    for d in dates:
        months[d.strftime("%Y-%m")] = months.get(d.strftime("%Y-%m"), 0) + 1
    return {"days": days, "counts": by_stage, "total": sum(by_stage.values()), "logged_in_users": users,
            "top_stocks": [{"code": c, "name": nm, "count": n} for c, nm, n in top],
            "base_months": [{"month": m, "count": n} for m, n in sorted(months.items())]}


# ---------------- AI 결과 검수 ----------------
@router.get("/reviews")
def reviews(status: str = "pending", kind: str | None = None, as_of: date | None = None,
            check_status: str | None = None, page: int = 1, size: int = Query(50, le=500),
            a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    st = select(AiContent).where(AiContent.status == status)
    for col, v in (("kind", kind), ("as_of", as_of), ("check_status", check_status)):
        if v is not None:
            st = st.where(getattr(AiContent, col) == v)
    total = db.scalar(select(func.count()).select_from(st.subquery()))
    rows = db.scalars(st.order_by((AiContent.check_status == "pass"), AiContent.as_of.desc(), AiContent.kind,
                                  AiContent.persona_id, AiContent.code).offset((page - 1) * size).limit(size)).all()
    return {"total": total, "items": [_ai_admin(c) for c in rows]}


class ApproveIn(BaseModel):
    ids: list[int] | None = None
    batch_key: str | None = None
    kind: str | None = None
    only_passed: bool = True  # 일괄 승인은 자동 검사 통과분만 (걸린 건은 하나씩 보고 승인)


@router.post("/reviews/approve")
def approve(body: ApproveIn, a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    """간소 검수: 목록 확인 후 일괄 승인. ids를 주면 그 건만, batch_key/kind를 주면 그 묶음 전체."""
    if not body.ids and not body.batch_key and not body.kind:
        raise HTTPException(400, "ids, batch_key, kind 중 하나는 필요합니다")
    st = select(AiContent).where(AiContent.status == "pending")
    if body.ids:
        st = st.where(AiContent.id.in_(body.ids))
    if body.batch_key:
        st = st.where(AiContent.batch_key == body.batch_key)
    if body.kind:
        st = st.where(AiContent.kind == body.kind)
    if body.only_passed:
        st = st.where(AiContent.check_status == "pass")
    rows = db.scalars(st).all()
    now = utcnow()
    for c in rows:
        c.status, c.reviewed_by, c.reviewed_at, c.published_at = "published", a.id, now, now
    audit(db, a, "approve", body.batch_key or body.kind or "ids", {"count": len(rows), "ids": [c.id for c in rows][:200]})
    db.commit()
    return {"approved": len(rows)}


class RejectIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)


@router.post("/reviews/{cid}/reject")
def reject(cid: int, body: RejectIn, a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    c = db.get(AiContent, cid) or _404()
    c.status, c.review_note, c.reviewed_by, c.reviewed_at = "rejected", body.note, a.id, utcnow()
    audit(db, a, "reject", f"ai_content:{cid}", {"note": body.note})
    db.commit()
    return _ai_admin(c)


@router.post("/reviews/{cid}/hide")
def hide(cid: int, body: RejectIn, a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    """게시 후 내리기. 앱은 다음 동기화 때 removed_ai_ids로 받아 지운다."""
    c = db.get(AiContent, cid) or _404()
    if c.status != "published":
        raise HTTPException(400, "게시된 건만 내릴 수 있습니다")
    c.status, c.review_note = "hidden", body.note
    audit(db, a, "hide", f"ai_content:{cid}", {"note": body.note})
    db.commit()
    return _ai_admin(c)


class EditIn(BaseModel):
    payload: dict


@router.put("/reviews/{cid}")
def edit(cid: int, body: EditIn, a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    """문장 수정 후 다시 자동 검사. 승인은 따로."""
    c = db.get(AiContent, cid) or _404()
    if c.status == "published":
        raise HTTPException(400, "게시된 건은 먼저 내린 뒤 수정하세요")
    chk = check_item(c.kind, body.payload)
    c.payload, c.check_status, c.check_result, c.status = body.payload, chk["status"], chk, "pending"
    audit(db, a, "edit", f"ai_content:{cid}")
    db.commit()
    return _ai_admin(c)


def _404():
    raise HTTPException(404, "항목을 찾을 수 없습니다")


# ---------------- 배치·handoff ----------------
@router.get("/batches")
def batches(job: str | None = None, limit: int = Query(50, le=500), a: AdminUser = Depends(current_admin),
            db: Session = Depends(get_db)):
    st = select(BatchRun)
    if job:
        st = st.where(BatchRun.job == job)
    return [{"id": r.id, "job": r.job, "status": r.status, "started_at_kst": to_kst(r.started_at).isoformat(),
             "ended_at_kst": to_kst(r.ended_at).isoformat() if r.ended_at else None, "row_count": r.row_count,
             "message": r.message} for r in db.scalars(st.order_by(BatchRun.started_at.desc()).limit(limit))]


class PresignIn(BaseModel):
    kind: str = Field(pattern="^(weekly|daily)$")
    batch: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}(_[a-z0-9]{1,20})?$", description="기준일, 예: 2026-11-27 또는 2026-11-27_llm")
    files: list[str] = Field(min_length=1, max_length=20)


def presign(body: PresignIn) -> dict:
    bad = [f for f in body.files if f not in ALLOWED_FILES]
    if bad:
        raise HTTPException(400, f"허용되지 않은 파일: {bad}")
    if "_SUCCESS" not in body.files:
        raise HTTPException(400, "_SUCCESS 를 마지막에 올려야 적재됩니다. 목록에 넣어 주세요")
    prefix = f"handoff/{body.kind}/{body.batch}"
    return {"prefix": prefix, "expires_in": 900,
            "urls": {f: presign_put(f"{prefix}/{f}") for f in body.files},
            "note": "_SUCCESS 는 다른 파일을 모두 올린 뒤 마지막에 PUT 하세요."}


@router.post("/handoff/presign")
def presign_admin(body: PresignIn, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
    audit(db, a, "presign", f"{body.kind}/{body.batch}")
    db.commit()
    return presign(body)


upload_router = APIRouter(prefix="/upload", tags=["PC 업로드"])


@upload_router.post("/presign", dependencies=[Depends(upload_token)])
def presign_pc(body: PresignIn, db: Session = Depends(get_db)):
    """weekly_pc.py·daily_pc.py 전용 (X-Upload-Token 헤더)."""
    audit(db, None, "presign_pc", f"{body.kind}/{body.batch}")
    db.commit()
    return presign(body)


def _import_debate(db, d: dict) -> dict:
    import json as _json
    import re as _re
    from ..services.ingest import DictSource, debate_from_api, load_batch
    try:
        debate_from_api(d)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, f"debate_api.json 형식이 아닙니다: {e}")
    day = str(d.get("generated_at") or "")[:10]
    if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        day = kst_today().isoformat()
    tag = _re.sub(r"[^a-z0-9]", "", str(d.get("week", "")).lower())[:20] or "debate"
    key = f"handoff/weekly/{day}_debate{tag}"
    db.query(HandoffFile).filter(HandoffFile.batch_key == key).delete()
    rec = load_batch(db, DictSource(key, {"debate_api.json": _json.dumps(d, ensure_ascii=False).encode()}), key)
    if rec.status != "loaded":
        raise HTTPException(422, rec.message or "적재하지 못했습니다")
    return {"batch_key": key, "status": rec.status, "rows": rec.row_count, "flagged": rec.flagged,
            "note": "검수 대기(pending)로 들어갔습니다. 관리자 검수 화면에서 승인해야 사용자 화면에 나옵니다."}


@router.post("/debates/import")
def import_debate_admin(d: dict, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
    """대가들의 논쟁 debate_api.json(본문 그대로)을 받아 검수 대기로 적재한다."""
    out = _import_debate(db, d)
    audit(db, a, "debate_import", out["batch_key"])
    db.commit()
    return out


@upload_router.post("/debate", dependencies=[Depends(upload_token)])
def import_debate_pc(d: dict, db: Session = Depends(get_db)):
    """AI팀 스크립트용(X-Upload-Token 헤더). 본문은 debate_api.json 그대로."""
    out = _import_debate(db, d)
    audit(db, None, "debate_import_pc", out["batch_key"])
    db.commit()
    return out


# ---------------- 콘텐츠 관리 (레슨·퀴즈·용어·진단 문항·페르소나) ----------------
class LessonIn(BaseModel):
    category: str = Field(pattern="^(concept|person)$")
    persona_id: str | None = None
    title: str
    summary: str = ""
    body_md: str = ""
    minutes: int = 5
    sort_order: int = 0
    is_published: bool = False


class QuizIn(BaseModel):
    lesson_id: int
    question: str
    choices: list[str] = Field(min_length=2, max_length=6)
    answer_idx: int
    explanation: str = ""


class TermIn(BaseModel):
    term: str
    definition: str


class DiagIn(BaseModel):
    sort_order: int
    question: str
    options: list[dict] = Field(min_length=2)


class PersonaIn(BaseModel):
    name: str | None = None
    tagline: str | None = None
    bio: str | None = None
    philosophy: str | None = None
    data_note: str | None = None
    image_key: str | None = None
    card_image_key: str | None = None
    profile_vector: list[float] | None = None
    learning_path: list[int] | None = None
    sort_order: int | None = None
    is_visible: bool | None = None


CRUD = {"lessons": (Lesson, LessonIn), "quizzes": (Quiz, QuizIn), "glossary": (GlossaryTerm, TermIn),
        "diagnosis-items": (DiagnosisItem, DiagIn)}


def _row(obj) -> dict:
    return {c.name: (v.isoformat() if isinstance(v := getattr(obj, c.name), (date, datetime)) else v)
            for c in obj.__table__.columns}


def _validate(name, data: dict, db):
    if name == "quizzes":
        if not 0 <= data["answer_idx"] < len(data["choices"]):
            raise HTTPException(400, "answer_idx 가 보기 범위 밖입니다")
        if not db.get(Lesson, data["lesson_id"]):
            raise HTTPException(400, "없는 레슨입니다")
    if name == "diagnosis-items":
        dims = {len(o.get("vector", [])) for o in data["options"]}
        if len(dims) != 1 or 0 in dims or any("label" not in o for o in data["options"]):
            raise HTTPException(400, "보기마다 label 과 같은 길이의 vector 가 필요합니다")


def _make_crud(name: str, model, schema):
    @router.get(f"/{name}", name=f"list_{name}")
    def _list(a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
        return [_row(r) for r in db.scalars(select(model).order_by(model.id))]

    @router.post(f"/{name}", status_code=201, name=f"create_{name}")
    def _create(body: schema, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
        data = body.model_dump()
        _validate(name, data, db)
        r = model(**data)
        db.add(r)
        db.flush()
        audit(db, a, "create", f"{name}:{r.id}")
        db.commit()
        return _row(r)

    @router.put(f"/{name}/{{rid}}", name=f"update_{name}")
    def _update(rid: int, body: schema, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
        r = db.get(model, rid) or _404()
        data = body.model_dump()
        _validate(name, data, db)
        for k, v in data.items():
            setattr(r, k, v)
        audit(db, a, "update", f"{name}:{rid}")
        db.commit()
        return _row(r)

    @router.delete(f"/{name}/{{rid}}", status_code=204, name=f"delete_{name}")
    def _delete(rid: int, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
        r = db.get(model, rid) or _404()
        db.delete(r)
        audit(db, a, "delete", f"{name}:{rid}")
        db.commit()


for _n, (_m, _s) in CRUD.items():
    _make_crud(_n, _m, _s)


@router.get("/personas")
def admin_personas(a: AdminUser = Depends(current_admin), db: Session = Depends(get_db)):
    return [_row(p) for p in db.scalars(select(Persona).order_by(Persona.sort_order))]


@router.put("/personas/{pid}")
def admin_persona_update(pid: str, body: PersonaIn, a: AdminUser = Depends(operator_only), db: Session = Depends(get_db)):
    p = db.get(Persona, pid) or _404()
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    audit(db, a, "update", f"persona:{pid}")
    db.commit()
    return _row(p)
