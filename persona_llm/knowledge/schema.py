"""지식 카드 형식과 검증 (결정 028 → 2026-12-07 결정 033 간결화). 투자자별 분기 없음 — 6인 모두 같은 규칙.

카드 파일 data/knowledge/{투자자}.jsonl 에는 Claude AI 검수(2026-12-05, 팀 위임)를 통과한 카드와 주장만 있다.
노출이 어려운 카드·주장은 지웠고(이력은 Git), 카드 안에는 검수 기록을 두지 않는다. 파일에 있으면 노출 대상이다.

카드 1장
  card_id, persona_id, card_type, title_ko, title_en(있을 때), summary_ko(없으면 null),
  claims[], sources[], aliases[], tags[], related[]
주장 1개 — '누구의 무엇을 근거로 한 말인가'(claim_basis)와 '근거가 얼마나 뒷받침하는가'(support_status)
  claim_id, text_ko, claim_basis, support_status(supported·partial), applies_period(있을 때), evidence[{sid, locator?}]
출처 1개 — 읽는 사람용 표시(title·speakers·date·url, 코드가 메타데이터에서 계산해 맞는지 검증)와 위치 참조(ref)
  primary   ref: {kind: primary, doc_id, char_start, char_end, quote} — 원문 추출본 구간. quote = text[start:end]
            speakers: 그 구간을 말한 사람(활성 원문 인덱스 화자) — 예: 데니스 본인(dennis) / 터틀 참가자 커티스 페이스(curtis_faith)
  secondary ref: {kind: secondary, source_id, locator?} — data/manifest/secondary_sources.json 등록 자료(팀 조사 문서 포함)

재검수 안전장치: tests/fixtures/card_fingerprints.json(검수 통과 당시 카드 내용 지문). 카드 내용을 고치면 테스트가 실패한다 →
다시 검수한 뒤 `python -m knowledge.validate --persona all --record-review`로 지문을 갱신한다.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"
REGISTRY_PATH = ROOT / "data" / "manifest" / "secondary_sources.json"
FINGERPRINTS_PATH = ROOT / "tests" / "fixtures" / "card_fingerprints.json"

CARD_TYPES = ("philosophy", "criterion", "rule", "factor", "process", "case", "failure")

# 주장의 근거 성격. evidence_types.INFO_TYPES(원문 근거의 info_type)와 맞춘 값 + 카드 전용 값
CLAIM_BASES = (
    "investor_statement",        # 투자자 본인 발언·글
    "observed_action",           # 공시·거래 기록 등으로 확인되는 행동(동기는 포함하지 않음)
    "institutional_view",        # 투자자가 이끄는 기관 명의의 자료
    "coauthored_research",       # 투자자가 공저한 학술 논문의 내용(단독 발언 아님, 백테스트는 실제 운용 성과 아님)
    "external_interpretation",   # 다른 인물·기자·백과·학자 등 제3자의 정리·해석(투자자 발언 아님)
    "popular_characterization",  # 널리 퍼진 통념·별칭 (서로 독립된 2개 이상 출처 필요)
    "team_summary",              # 같은 카드의 다른 주장을 팀이 묶어 요약
    "team_inference",            # 팀(조사자)의 해석·추론 — supported가 될 수 없음
)
SUPPORT_STATUSES = ("supported", "partial")

# 등록부(secondary_sources.json) 값
SOURCE_TYPES = ("team_research", "news", "encyclopedia", "official_web", "interview_transcript", "speech_transcript",
                "regulatory_filing", "data_record", "book", "social_post", "video", "republished_letter", "analysis",
                "other")
CONTENT_KINDS = ("investor_own_words", "institution_publication", "regulatory_filing", "reporting", "reference_work",
                 "analysis", "data_record", "team_research")

# 근거 성격별로 'supported'를 줄 수 있는 근거
#  primary: 원문 구간의 info_type(evidence_types.info_type) / secondary: 확인된(content_checked_at 있음) 등록 자료의 content_kind
BASIS_SUPPORT = {
    "investor_statement": ({"investor_statement"}, {"investor_own_words"}),
    "institutional_view": ({"institutional_view", "investor_statement"}, {"institution_publication", "investor_own_words"}),
    "observed_action": ({"regulatory_filing", "investor_statement", "institutional_view"},
                        {"regulatory_filing", "data_record", "reporting", "institution_publication", "investor_own_words"}),
    "coauthored_research": ({"coauthored_research"}, set()),
    "external_interpretation": ({"other_person_statement", "third_party_material"}, {"reporting", "reference_work", "analysis"}),
    "popular_characterization": (set(), {"reporting", "reference_work", "analysis"}),
}
NEVER_SUPPORTED = {"team_inference"}

CARD_KEYS = ("card_id", "persona_id", "card_type", "title_ko", "title_en", "summary_ko", "claims", "sources",
             "aliases", "tags", "related")
CARD_REQUIRED = set(CARD_KEYS) - {"title_en"}
CLAIM_KEYS = ("claim_id", "text_ko", "claim_basis", "support_status", "applies_period", "evidence")
CLAIM_REQUIRED = set(CLAIM_KEYS) - {"applies_period"}
EVIDENCE_KEYS = {"sid", "locator"}
SOURCE_KEYS = ("sid", "title", "speakers", "date", "url", "ref")
DISPLAY_KEYS = ("title", "speakers", "date", "url")
PRIMARY_REF_KEYS = {"kind", "doc_id", "char_start", "char_end", "quote"}
SECONDARY_REF_KEYS = {"kind", "source_id", "locator"}

CARD_ID = re.compile(r"^(?P<p>[a-z]+)\.(?P<t>[a-z]+)\.[a-z0-9_]+$")
CLAIM_ID = re.compile(r"^c\d+$")
SID = re.compile(r"^S\d+$")
DATEISH = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


# ---------------------------------------------------------------- 로딩
def read_cards(persona_id: str, path: Path | None = None) -> list[dict]:
    p = Path(path or KNOWLEDGE_DIR / f"{persona_id}.jsonl")
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_cards(persona_id: str, cards: list[dict], path: Path | None = None) -> Path:
    p = Path(path or KNOWLEDGE_DIR / f"{persona_id}.jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cards).encode("utf-8"))
    return p


@lru_cache(maxsize=4)
def _registry(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def registry(path: Path | None = None) -> dict:
    p = Path(path or REGISTRY_PATH)
    if not p.exists():
        return {"sources": {}}
    return _registry(str(p), p.stat().st_mtime)


class PrimaryResolver:
    """원문 참조 확인: 현재 추출본(retrieval.sources) + 활성 인덱스 행(구간의 화자·문서 형식) + 문서 메타데이터."""

    def __init__(self):
        self._docs: dict[str, dict] = {}
        self._rows: dict[str, list[dict]] = {}
        self._meta: dict | None = None

    def _persona_of(self, doc_id: str) -> str:
        return doc_id.split("_", 1)[0]

    def doc(self, doc_id: str):
        p = self._persona_of(doc_id)
        if p not in self._docs:
            from retrieval.sources import load_all
            try:
                self._docs[p] = {d.doc_id: d for d in load_all(p)}
            except Exception:                                   # 추출본 없는 투자자
                self._docs[p] = {}
        return self._docs[p].get(doc_id)

    def meta(self, doc_id: str) -> dict:
        if self._meta is None:
            from retrieval.sources import document_meta
            try:
                self._meta = document_meta()
            except FileNotFoundError:
                self._meta = {}
        return self._meta.get(doc_id) or {}

    def rows(self, doc_id: str) -> list[dict]:
        p = self._persona_of(doc_id)
        if p not in self._rows:
            from retrieval.active import active_index_dir
            from retrieval.sources import read_jsonl
            try:
                self._rows[p] = read_jsonl(active_index_dir(p) / "rows.jsonl")
            except Exception:
                self._rows[p] = []
        return [r for r in self._rows[p] if r.get("doc_id") == doc_id]

    def span_speakers(self, doc_id: str, start: int, end: int) -> list[str]:
        """구간과 겹치는 활성 인덱스 행들의 화자(정렬)."""
        return sorted({r.get("speaker") for r in self.rows(doc_id)
                       if r.get("char_start", 0) < end and r.get("char_end", 0) > start and r.get("speaker")})

    def span_info_types(self, doc_id: str, start: int, end: int) -> set[str]:
        """구간과 겹치는 활성 인덱스 행들의 info_type 집합(행이 없으면 빈 집합)."""
        from retrieval import evidence_types as ET
        from retrieval.personas import derive_attribution, persona
        d = self.doc(doc_id)
        dm = d.doc_meta if d else {}
        out = set()
        for r in self.rows(doc_id):
            if r.get("char_start", 0) < end and r.get("char_end", 0) > start:
                attr = r.get("attribution") or derive_attribution(r.get("speaker"), persona(self._persona_of(doc_id)),
                                                                  dm.get("attribution"))
                it = ET.info_type(attr, r.get("doc_type") or dm.get("doc_type"))
                out.add(it)
                if it == "regulatory_filing" and attr == "self":
                    out.add("investor_statement")     # 공시에 첨부된 본인 서한(예: 13D 첨부 주주서한)은 본인 발언으로도 인정
        return out


# ---------------------------------------------------------------- 표시 필드·지문
def source_display(ref: dict, reg: dict, resolver: PrimaryResolver) -> dict:
    """출처 표시(읽는 사람용): 원문 = 문서 제목·인용 구간 화자·공개일(없으면 회계연도), 등록 자료 = 제목·공개 시점·주소."""
    if ref.get("kind") == "primary":
        m = resolver.meta(ref["doc_id"])
        date = (m.get("published_at") or "")[:10] or (str(m["fiscal_year"]) if m.get("fiscal_year") else None)
        out = {"title": m.get("title"), "speakers": resolver.span_speakers(ref["doc_id"], ref["char_start"], ref["char_end"]),
               "date": date}
    else:
        e = (reg.get("sources") or {}).get(ref.get("source_id")) or {}
        out = {"title": e.get("title"), "date": (e.get("filing") or {}).get("filed") or e.get("available_from"),
               "url": e.get("url")}
    return {k: v for k, v in out.items() if v not in (None, [], "")}


def with_display(source: dict, reg: dict, resolver: PrimaryResolver) -> dict:
    """sources 항목을 표시 필드를 다시 계산해 정해진 순서(sid · 표시 · ref)로."""
    d = source_display(source["ref"], reg, resolver)
    return {"sid": source["sid"], **{k: d[k] for k in DISPLAY_KEYS if k in d}, "ref": source["ref"]}


def card_fingerprint(card: dict) -> str:
    """검수 대상 내용의 지문: 표시 필드(메타데이터에서 계산)를 뺀 카드 전체. 제목·요약·주장·근거·별칭·태그·연관 카드가 바뀌면 달라진다."""
    body = {k: v for k, v in card.items() if k != "sources"}
    body["sources"] = [{"sid": s["sid"], "ref": s["ref"]} for s in card.get("sources", [])]
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def read_fingerprints(path: Path | None = None) -> dict:
    p = Path(path or FINGERPRINTS_PATH)
    return json.loads(p.read_text(encoding="utf-8")).get("cards", {}) if p.exists() else {}


# ---------------------------------------------------------------- 검증
def _ref_key(ref: dict):
    if ref.get("kind") == "primary":
        return ("primary", ref.get("doc_id"), ref.get("char_start"), ref.get("char_end"))
    return ("secondary", ref.get("source_id"))


def _independent_roots(source_ids: list[str], reg: dict) -> set:
    """derived_from을 따라가 뿌리 출처 집합. 같은 뿌리를 공유하는 자료는 하나로 센다."""
    srcs = reg.get("sources", {})
    roots = set()
    for sid in source_ids:
        seen, stack, leaf = set(), [sid], []
        while stack:
            s = stack.pop()
            if s in seen:
                continue
            seen.add(s)
            parents = (srcs.get(s) or {}).get("derived_from") or []
            if parents:
                stack.extend(parents)
            else:
                leaf.append(s)
        roots.add(tuple(sorted(leaf)))
    return roots


@lru_cache(maxsize=1)
def investor_name_prefix() -> re.Pattern:
    """config/personas.json의 6인 이름(한·영 별칭)으로 시작하는지 보는 정규식 (결정 039, 카드 제목에 적용)."""
    ps = json.loads((ROOT / "config" / "personas.json").read_text(encoding="utf-8"))["personas"]
    names = sorted({a for v in ps.values() for k in ("name_aliases_ko", "name_aliases_en") for a in v.get(k, [])},
                   key=len, reverse=True)
    return re.compile(r"^\s*(?:%s)" % "|".join(map(re.escape, names)), re.IGNORECASE)


def validate_card(card: dict, *, persona_id: str, reg: dict, resolver: PrimaryResolver | None,
                  all_card_ids: set[str] | None = None) -> list[dict]:
    out: list[dict] = []
    cid = card.get("card_id", "?")

    def add(level, rule, msg, claim="-"):
        out.append({"card_id": cid, "claim_id": claim, "level": level, "rule": rule, "msg": msg})

    extra = set(card) - set(CARD_KEYS)
    if extra:
        add("error", "unknown_key", f"정의되지 않은 필드 {sorted(extra)} (카드 필드: {', '.join(CARD_KEYS)})")
    missing = CARD_REQUIRED - set(card)
    if missing:
        add("error", "missing_key", f"필수 필드 없음 {sorted(missing)}")
        return out
    m = CARD_ID.match(cid)
    if not m:
        add("error", "card_id", "card_id 형식: {persona}.{card_type}.{slug}")
    else:
        if m["p"] != persona_id or card["persona_id"] != persona_id:
            add("error", "persona", f"card_id·persona_id가 파일 투자자 {persona_id}와 다름")
        if m["t"] != card["card_type"]:
            add("error", "card_type_id", "card_id 가운데 부분이 card_type과 다름")
    if card["card_type"] not in CARD_TYPES:
        add("error", "card_type", f"card_type {card['card_type']!r}")
    if not (isinstance(card["title_ko"], str) and card["title_ko"].strip()):
        add("error", "title_ko", "title_ko 비어 있음")
    if card["summary_ko"] is not None and not (isinstance(card["summary_ko"], str) and card["summary_ko"].strip()):
        add("error", "summary_ko", "summary_ko는 문장 또는 null")
    for f in ("title_ko", "title_en"):   # 결정 039: 제목이 투자자 이름으로 시작하면 그 투자자 질문 전부에 가깝게 잡힘(요약은 시험 결과 규칙에서 뺌)
        if isinstance(card.get(f), str) and investor_name_prefix().match(card[f]):
            add("error", "name_prefix", f"{f}(제목)가 투자자 이름으로 시작함 — 이름을 빼고 내용으로 시작")
    for f in ("aliases", "tags", "related"):
        if not isinstance(card[f], list) or not all(isinstance(x, str) for x in card[f]):
            add("error", f, f"{f}는 문자열 목록")
    if not card["claims"]:
        add("error", "no_claims", "주장이 없는 카드는 두지 않음")

    # sources
    srcs = reg.get("sources") or {}
    sid_ref: dict[str, dict] = {}
    seen_refs: dict = {}
    for s in card["sources"]:
        sid, ref = s.get("sid"), s.get("ref") or {}
        if set(s) - set(SOURCE_KEYS) or not isinstance(sid, str) or not SID.match(sid) or not ref:
            add("error", "source_entry", f"sources 항목 형식 {{sid: S1…, title, speakers?, date?, url?, ref}}: {s}")
            continue
        if sid in sid_ref:
            add("error", "sid_dup", f"sid {sid} 중복")
        sid_ref[sid] = ref
        k = _ref_key(ref)
        if k in seen_refs:
            add("error", "ref_dup", f"같은 출처가 {seen_refs[k]}·{sid} 두 번 (카드당 한 번)")
        seen_refs[k] = sid
        kind = ref.get("kind")
        if kind == "primary":
            if set(ref) != PRIMARY_REF_KEYS:
                add("error", "primary_ref", f"{sid}: primary ref 필드 = {sorted(PRIMARY_REF_KEYS)}")
                continue
            if resolver is not None:
                d = resolver.doc(ref["doc_id"])
                a, b = ref["char_start"], ref["char_end"]
                if d is None:
                    add("error", "doc_missing", f"{sid}: 추출본에 없는 문서 {ref['doc_id']}")
                elif not (isinstance(a, int) and isinstance(b, int) and 0 <= a < b <= len(d.text)):
                    add("error", "span", f"{sid}: 구간 {a}~{b} 범위 오류")
                elif d.text[a:b] != ref["quote"]:
                    at = d.text.find(ref["quote"])
                    add("error", "quote", f"{sid}: quote가 원문 구간과 다름" + (f"(원문 위치 {at}~{at + len(ref['quote'])})" if at >= 0 else ""))
        elif kind == "secondary":
            if set(ref) - SECONDARY_REF_KEYS or "source_id" not in ref:
                add("error", "secondary_ref", f"{sid}: secondary ref 필드 = {sorted(SECONDARY_REF_KEYS)}")
                continue
            entry = srcs.get(ref["source_id"])
            if entry is None:
                add("error", "source_missing", f"{sid}: 등록부에 없는 자료 {ref['source_id']}")
            elif persona_id not in (entry.get("persona_ids") or []):
                add("warn", "source_persona", f"{sid}: 등록부 persona_ids에 {persona_id} 없음")
        else:
            add("error", "ref_kind", f"{sid}: ref.kind는 primary 또는 secondary")
            continue
        if resolver is not None and kind in ("primary", "secondary") and \
                {k: s[k] for k in DISPLAY_KEYS if k in s} != source_display(ref, reg, resolver):
            add("error", "display", f"{sid}: 표시 필드(title·speakers·date·url)가 메타데이터와 다름 — "
                                    "python -m knowledge.validate --fix-display")

    # claims
    claim_ids, used_sids = [], set()
    for c in card["claims"]:
        clid = c.get("claim_id", "?")
        extra = set(c) - set(CLAIM_KEYS)
        if extra:
            add("error", "unknown_key", f"정의되지 않은 필드 {sorted(extra)} (주장 필드: {', '.join(CLAIM_KEYS)})", clid)
        if CLAIM_REQUIRED - set(c):
            add("error", "missing_key", f"필수 필드 없음 {sorted(CLAIM_REQUIRED - set(c))}", clid)
            continue
        if not CLAIM_ID.match(clid) or clid in claim_ids:
            add("error", "claim_id", "claim_id 형식 c1, c2 … 이고 카드 안에서 유일", clid)
        claim_ids.append(clid)
        if not c["text_ko"].strip():
            add("error", "text_ko", "text_ko 비어 있음", clid)
        basis, status = c["claim_basis"], c["support_status"]
        if basis not in CLAIM_BASES:
            add("error", "claim_basis", f"claim_basis {basis!r}", clid)
        if status not in SUPPORT_STATUSES:
            add("error", "support_status", f"support_status ∈ {SUPPORT_STATUSES} (그 밖의 주장은 카드에 두지 않음)", clid)
        ap = c.get("applies_period")
        if ap is not None and (not isinstance(ap, dict) or set(ap) - {"from", "to"}
                               or any(v is not None and not DATEISH.match(str(v)) for v in ap.values())):
            add("error", "applies_period", "applies_period = {from, to} (YYYY·YYYY-MM·YYYY-MM-DD 또는 null)", clid)
        ev = c["evidence"]
        if not ev:
            add("error", "no_evidence", "근거 없음(추론도 팀 조사 문서 위치를 근거로 단다)", clid)
        non_team = []
        for e in ev:
            if set(e) - EVIDENCE_KEYS or e.get("sid") not in sid_ref:
                add("error", "evidence", f"evidence {e}: sid가 카드 sources에 없거나 필드 오류(sid, locator)", clid)
                continue
            used_sids.add(e["sid"])
            ref = sid_ref[e["sid"]]
            if ref.get("kind") == "secondary" and (srcs.get(ref.get("source_id")) or {}).get("source_type") == "team_research":
                continue
            non_team.append(ref)
        if basis in NEVER_SUPPORTED and status == "supported":
            add("error", "inference_supported", "team_inference는 supported가 될 수 없음", clid)
        if basis != "team_summary" and not non_team:
            add("error", "team_only_support", "팀 조사 문서만으로는 supported·partial이 될 수 없음", clid)
        if status == "supported" and basis in BASIS_SUPPORT and resolver is not None:
            ok_primary, ok_kinds = BASIS_SUPPORT[basis]
            good = []
            for ref in non_team:
                if ref.get("kind") == "primary":
                    if ok_primary & resolver.span_info_types(ref["doc_id"], ref["char_start"], ref["char_end"]):
                        good.append(ref)
                else:
                    ent = srcs.get(ref.get("source_id")) or {}
                    if ent.get("content_checked_at") and ent.get("content_kind") in ok_kinds:
                        good.append(ref)
            need = 2 if basis == "popular_characterization" else 1
            n = len(_independent_roots([r["source_id"] for r in good], reg)) if basis == "popular_characterization" \
                else len(good)
            if n < need:
                add("error", "basis_support",
                    f"{basis} supported에 맞는 근거 부족(필요 {need}, 있음 {n}): 원문 구간 화자·문서 형식 또는 "
                    "확인된 등록 자료의 content_kind 확인", clid)
    for sid in set(sid_ref) - used_sids:
        add("error", "unused_source", f"{sid}를 쓰는 주장이 없음(쓰지 않는 출처는 지움)")
    if all_card_ids is not None:
        for r in card["related"]:
            if r not in all_card_ids:
                add("error", "related", f"related {r} 카드 없음")
    return out


def validate_registry(reg: dict) -> list[dict]:
    out = []
    for sid, e in (reg.get("sources") or {}).items():
        def add(level, rule, msg):
            out.append({"card_id": f"registry:{sid}", "claim_id": "-", "level": level, "rule": rule, "msg": msg})
        if e.get("source_type") not in SOURCE_TYPES:
            add("error", "source_type", f"source_type {e.get('source_type')!r}")
        if e.get("content_kind") not in CONTENT_KINDS:
            add("error", "content_kind", f"content_kind {e.get('content_kind')!r}")
        if (e.get("source_type") == "team_research") != (e.get("content_kind") == "team_research"):
            add("error", "team_research", "source_type·content_kind team_research는 함께")
        if not isinstance(e.get("persona_ids"), list) or not e["persona_ids"]:
            add("error", "persona_ids", "persona_ids 목록 필요")
        for p in e.get("derived_from") or []:
            if p not in reg["sources"]:
                add("error", "derived_from", f"derived_from {p} 없음")
        if e.get("original_verified") not in (True, False, None):
            add("error", "original_verified", "original_verified는 true·false·null")
        for f in ("original_date", "available_from", "content_checked_at"):
            v = e.get(f)
            if v is not None and not DATEISH.match(str(v)):
                add("error", f, f"{f} 형식 YYYY[-MM[-DD]]")
    return out


def validate_persona(persona_id: str, *, cards: list[dict] | None = None, reg: dict | None = None,
                     resolver: PrimaryResolver | None = None, all_card_ids: set[str] | None = None) -> list[dict]:
    cards = read_cards(persona_id) if cards is None else cards
    reg = registry() if reg is None else reg
    resolver = PrimaryResolver() if resolver is None else resolver
    ids = [c.get("card_id") for c in cards]
    out = []
    for dup in {i for i in ids if ids.count(i) > 1}:
        out.append({"card_id": dup, "claim_id": "-", "level": "error", "rule": "card_dup", "msg": "card_id 중복"})
    known = set(ids) | (all_card_ids or set())
    for c in cards:
        out.extend(validate_card(c, persona_id=persona_id, reg=reg, resolver=resolver, all_card_ids=known))
    return out
