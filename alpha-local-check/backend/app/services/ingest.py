"""handoff 적재: S3 handoff/{weekly,daily}/<기준일>[_접미사]/ → 자동 검사 → ai_content(검수 대기).

폴더 하나 = 배치 하나. 마지막에 올리는 _SUCCESS 파일이 있어야 적재한다(업로드 중간 상태 방지).
같은 batch_key는 한 번만 적재한다(handoff_file). 형식은 backend/DESIGN.md 5장.

weekly 폴더에 올 수 있는 파일 (있는 것만 처리)
  dennis_signals_user.csv + dennis_signals_admin.csv  → kind=quant_dennis (종목별)
  asness_scores_user.csv  + asness_scores_admin.csv   → kind=quant_asness (종목별)
  summary.json                                        → kind=quant_summary
  dennis_backtest.json, asness_backtest.json          → kind=quant_backtest (원래 규칙 vs AI 필터 과거 비교)
  llm_weekly.json  {opinion_cards[], debates[], faq[]} → opinion_card / debate / faq
  debate_api.json  대가들의 논쟁 v1.x(alpha-persona-gemini/docs/debate_api.md) → debate (화면 모양으로 바꿔 적재)
daily 폴더
  briefing.json {as_of, briefings:[{persona_id, text, sources}]} → kind=briefing
"""
import csv
import io
import json
from datetime import date
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AiContent, HandoffFile, Persona
from ..policy import check_item, split_user_admin
from ..timeutil import utcnow

QUANT_SUMMARY_USER = {"dennis": {"date", "n_signals", "kosdaq_above_ma200", "past_all", "past_same_regime"},
                      "asness": {"date", "ym", "n", "has_value"}}
DEBATE_FIELDS = ("description", "background", "keywords", "question", "prompt", "comparison", "perspectives", "turns")


DEBATE_API_REQUIRED = ("id", "week", "issue", "opinions", "matchups", "summary", "disclaimer")


def debate_from_api(d: dict) -> dict:
    """대가들의 논쟁 debate_api.json(v1.x) → 화면(debate.ts) 모양 payload.

    1라운드 의견은 perspectives(text=한 줄, reasons=[본문]), 2라운드 맞대결은 발언한 사람의 target·ask와 상대의 다음 답(reply).
    summary·disclaimer·입장(stance)은 그대로 싣는다. disclaimer는 화면마다 그대로 보인다.
    """
    miss = [k for k in DEBATE_API_REQUIRED if k not in d]
    if miss:
        raise ValueError(f"debate_api.json: 빠진 필드 {miss}")
    issue = d.get("issue") or {}
    persp = []
    for o in d.get("opinions", []):
        persp.append({"persona_id": o["persona_id"], "criterion": " · ".join(x for x in (o.get("style"), o.get("stance_label")) if x),
                      "text": o.get("headline", ""), "reasons": [o["body"]] if o.get("body") else [],
                      "stance": o.get("stance"), "stance_label": o.get("stance_label"), "style": o.get("style")})
    by_id = {p["persona_id"]: p for p in persp}
    for m in d.get("matchups", []):
        turns = m.get("turns") or []
        for i, t in enumerate(turns):
            p = by_id.get(t.get("from"))
            if not p or p.get("ask"):
                continue
            reply = next((u.get("body") for u in turns[i + 1:] if u.get("from") == t.get("to")), None)
            p.update(target=t.get("to"), ask=t.get("body", ""), reply=reply or "")
    comparison = []
    if persp:
        comparison = [["입장"] + [p.get("stance_label") or "" for p in persp], ["투자 스타일"] + [p.get("style") or "" for p in persp]]
    summary = d.get("summary") or {}
    return {"title": issue.get("title", ""), "topic": issue.get("summary", ""), "description": issue.get("summary", ""),
            "background": issue.get("summary", ""), "question": issue.get("question", ""),
            "prompt": summary.get("headline", ""), "keywords": [s["name"] for s in issue.get("related_stocks", []) if s.get("name")],
            "comparison": comparison, "perspectives": persp,
            "sources": [{"title": f"{a.get('title', '')} ({a.get('date', '')})".strip(), "url": a.get("url")}
                        for a in issue.get("articles", [])],
            "summary": {k: summary.get(k) for k in ("headline", "agree", "disagree", "settle") if k in summary},
            "disclaimer": d.get("disclaimer", ""), "week": d.get("week"), "data_as_of": d.get("data_as_of"),
            "format": "debate_api", "schema_version": d.get("schema_version")}


class DictSource:
    """메모리에 있는 파일 묶음(업로드 API로 받은 debate_api.json 등)을 Source처럼 쓴다."""
    def __init__(self, batch_key: str, files: dict[str, bytes]):
        self.key, self.f = batch_key, files

    def batches(self):
        return [self.key]

    def files(self, batch_key):
        return list(self.f)

    def read(self, batch_key, name):
        return self.f[name]


class Source(Protocol):
    def batches(self) -> list[str]: ...          # _SUCCESS 가 있는 batch_key 목록
    def files(self, batch_key: str) -> list[str]: ...
    def read(self, batch_key: str, name: str) -> bytes: ...


def _num(v: str):
    if v is None or v == "":
        return None
    low = v.strip().lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in v else f
    except ValueError:
        return v


def _csv(b: bytes) -> list[dict]:
    txt = b.decode("utf-8-sig")
    rows = []
    for r in csv.DictReader(io.StringIO(txt)):
        d = {k: _num(v) for k, v in r.items()}
        if "code" in d and d["code"] is not None:
            d["code"] = str(r["code"]).zfill(6)
        rows.append(d)
    return rows


def parse_as_of(batch_key: str) -> date:
    return date.fromisoformat(batch_key.rstrip("/").split("/")[-1][:10])


class Loader:
    def __init__(self, db: Session, batch_key: str):
        self.db, self.key, self.as_of = db, batch_key, parse_as_of(batch_key)
        self.n = self.flagged = 0
        self.personas = set(db.scalars(select(Persona.id)).all())

    def put(self, kind: str, payload: dict, admin: dict | None = None, persona_id=None, code=None, item_key=""):
        if persona_id is not None and persona_id not in self.personas:
            raise ValueError(f"알 수 없는 persona_id: {persona_id}")
        chk = check_item(kind, payload)
        row = self.db.scalar(select(AiContent).where(
            AiContent.kind == kind, AiContent.persona_id.is_(None) if persona_id is None else AiContent.persona_id == persona_id,
            AiContent.code.is_(None) if code is None else AiContent.code == code,
            AiContent.item_key == item_key, AiContent.as_of == self.as_of))
        if row and row.status == "published":
            return  # 이미 게시된 건은 덮어쓰지 않는다 (다시 올리려면 관리자가 먼저 내림)
        if not row:
            row = AiContent(kind=kind, persona_id=persona_id, code=code, item_key=item_key, as_of=self.as_of)
            self.db.add(row)
        row.batch_key, row.payload, row.admin_payload = self.key, payload, admin or None
        row.check_status, row.check_result = chk["status"], chk
        row.status, row.reviewed_by, row.reviewed_at, row.review_note = "pending", None, None, None
        self.n += 1
        self.flagged += chk["status"] == "flag"


def _quant_rows(ld: Loader, kind: str, persona: str, user_b: bytes, admin_b: bytes | None):
    admin_by_code = {r["code"]: r for r in _csv(admin_b)} if admin_b else {}
    for r in _csv(user_b):
        merged = {**admin_by_code.get(r["code"], {}), **r}
        user, admin = split_user_admin(kind, merged)
        ld.put(kind, user, admin, persona_id=persona, code=r["code"])


def load_batch(db: Session, src: Source, batch_key: str) -> HandoffFile:
    kind = "daily" if "/daily/" in f"/{batch_key}/" else "weekly"
    ld = Loader(db, batch_key)
    names = set(src.files(batch_key))
    try:
        if kind == "weekly":
            if "dennis_signals_user.csv" in names:
                _quant_rows(ld, "quant_dennis", "dennis", src.read(batch_key, "dennis_signals_user.csv"),
                            src.read(batch_key, "dennis_signals_admin.csv") if "dennis_signals_admin.csv" in names else None)
            if "asness_scores_user.csv" in names:
                _quant_rows(ld, "quant_asness", "asness", src.read(batch_key, "asness_scores_user.csv"),
                            src.read(batch_key, "asness_scores_admin.csv") if "asness_scores_admin.csv" in names else None)
            if "summary.json" in names:
                s = json.loads(src.read(batch_key, "summary.json"))
                user = {p: {k: v for k, v in (s.get(p) or {}).items() if k in keys} for p, keys in QUANT_SUMMARY_USER.items()}
                ld.put("quant_summary", user, s)
            for p in ("dennis", "asness"):
                f = f"{p}_backtest.json"
                if f in names:
                    ld.put("quant_backtest", json.loads(src.read(batch_key, f)), None, persona_id=p)
            if "debate_api.json" in names:
                d = json.loads(src.read(batch_key, "debate_api.json"))
                ld.put("debate", debate_from_api(d), item_key=str(d["id"]))
            if "llm_weekly.json" in names:
                j = json.loads(src.read(batch_key, "llm_weekly.json"))
                for c in j.get("opinion_cards", []):
                    ld.put("opinion_card", {"text": c["text"], "points": c.get("points", []),
                                            "meets_criteria": c.get("meets_criteria"), "sources": c.get("sources", [])},
                           persona_id=c["persona_id"], code=str(c["code"]).zfill(6))
                for i, d in enumerate(j.get("debates", [])):
                    if not d.get("perspectives") and not d.get("turns"):
                        raise ValueError(f"debate {d.get('id', i)}: perspectives(또는 예전 turns)가 없습니다")
                    payload = {"title": d["title"], "topic": d.get("topic", ""), "code": d.get("code"),
                               "sources": d.get("sources", [])}
                    # 화면 형식(perspectives·keywords·comparison·question…)은 그대로 싣고, 예전 turns도 받는다
                    payload |= {k: d[k] for k in DEBATE_FIELDS if k in d}
                    ld.put("debate", payload, item_key=str(d.get("id", i)))
                for i, q in enumerate(j.get("faq", [])):
                    ld.put("faq", {"question": q["question"], "answer": q["answer"], "sources": q.get("sources", [])},
                           persona_id=q["persona_id"], item_key=str(q.get("id", i)))
        else:
            j = json.loads(src.read(batch_key, "briefing.json"))
            for b in j.get("briefings", []):
                ld.put("briefing", {"text": b["text"], "sources": b.get("sources", []), "market_date": j.get("as_of")},
                       persona_id=b["persona_id"])
        rec = HandoffFile(batch_key=batch_key, kind=kind, as_of=ld.as_of, status="loaded", row_count=ld.n,
                          flagged=ld.flagged, message=None, loaded_at=utcnow())
        db.merge(rec)
        db.commit()
        return rec
    except Exception as e:  # 한 배치가 깨져도 기록만 남기고 다음 배치는 계속
        db.rollback()
        rec = HandoffFile(batch_key=batch_key, kind=kind, as_of=ld.as_of, status="failed", row_count=0, flagged=0,
                          message=f"{type(e).__name__}: {e}"[:2000], loaded_at=utcnow())
        db.merge(rec)
        db.commit()
        return rec


def load_new(db: Session, src: Source) -> list[HandoffFile]:
    done = set(db.scalars(select(HandoffFile.batch_key).where(HandoffFile.status == "loaded")).all())
    return [load_batch(db, src, k) for k in sorted(src.batches()) if k not in done]
