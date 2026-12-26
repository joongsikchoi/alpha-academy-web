"""지식 카드 인덱스와 카드 검색 (결정 027·028).

  python -m knowledge.index --persona buffett|dalio|burry|wood|all [--activate]

구조
- 카드 1장 = 벡터 1개. 원문 인덱스와 같은 bge-m3 고정 revision으로 임베딩해, 질문 벡터 하나로 원문·카드를 함께 검색한다.
- 저장: data/index/{persona}/knowledge/cards_{시각}/ (embeddings.npy · rows.jsonl · index_run.json) — 원문 인덱스와 별도 폴더.
- 서비스가 쓰는 카드 인덱스는 config/active_versions.json의 "knowledge" 블록에 적힌 폴더뿐(--activate로 기록).
  불러올 때 벡터·행 해시와 '현재 카드 파일 sha256'을 다시 확인한다 → 카드 명세를 고치고 인덱스를 다시 만들지 않으면 오류.
- 2026-12-07(결정 033): 카드 파일(data/knowledge/{persona}.jsonl)에는 Claude AI 검수(2026-12-05 팀 위임)를 통과한 카드·주장만
  있고 검수 기록은 없다 — 파일에 있는 카드·주장은 모두 노출 대상이다. 결과의 review_type은 모두 ai_claude(사람 검수 없음).
  요약(summary_ko)은 as_of로 빠진 주장이 없을 때만 내보낸다(요약이 빠진 주장 내용을 담을 수 있으므로).
- 카드 결과에는 주장별 근거 성격(claim_basis·basis_label)·확인 상태와, 노출 주장의 원문 구간(linked_primary: 문서·구간·quote와
  그 구간과 겹치는 활성 원문 인덱스 Chunk id)을 담는다. 원문 연결은 검색이 아니라 카드에 적힌 참조를 그대로 따라간다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.schema import KNOWLEDGE_DIR, read_cards  # noqa: E402

PERSONAS = ("buffett", "dalio", "burry", "wood", "dennis", "asness")
# 카드 검수 표시: 모든 카드가 Claude AI 검수(2026-12-05, 팀 위임) 통과분 — 사람 검수 카드는 없다(2026-12-07 결정 033)
REVIEW_TYPE = "ai_claude"
# 학습자가 '누구의 무엇'인지 구분하도록 붙이는 근거 성격 표시(답변에서 투자자 본인 말로 소개할지 판단하는 값)
BASIS_LABELS = {
    "investor_statement": "투자자 직접 발언",
    "institutional_view": "투자자가 이끄는 기관의 공식 자료",
    "coauthored_research": "투자자가 공저한 논문 내용(단독 발언 아님·백테스트는 실제 성과 아님)",
    "observed_action": "공시·기록으로 확인된 행동(동기 미포함)",
    "external_interpretation": "다른 인물·언론·제3자 자료(투자자 발언 아님)",   # 2026-12-05: 터틀 참가자 정리처럼 언론이 아닌 인물 자료도 포함
    "popular_characterization": "널리 알려진 통념(여러 출처)",
    "team_summary": "팀 요약(같은 카드 주장 묶음)",
    "team_inference": "팀·AI 종합 해석(투자자 발언 아님)",
    "unverified_fact": "미확인 사실",
}
INDEX_ROOT = ROOT / "data" / "index"


def cards_path(persona_id: str) -> Path:
    return KNOWLEDGE_DIR / f"{persona_id}.jsonl"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def card_text(card: dict) -> str:
    """임베딩·재정렬에 쓰는 카드 텍스트: 제목(한·영) · 별칭 · 태그 · 요약 · 주장 전부(확인 상태와 무관하게 같은 텍스트)."""
    parts = [card["title_ko"]]
    if card.get("title_en"):
        parts.append(card["title_en"])
    if card.get("aliases"):
        parts.append(" · ".join(card["aliases"]))
    if card.get("tags"):
        parts.append(" · ".join(card["tags"]))
    if card.get("summary_ko"):
        parts.append(card["summary_ko"])
    parts += [c["text_ko"] for c in card["claims"]]
    return "\n".join(parts)


_REGISTRY: dict | None = None


def _registry() -> dict:
    """2차 자료 등록부(data/manifest/secondary_sources.json)의 sources — 카드 주장의 출처 표시·as-of 판단용(한 번만 읽음)."""
    global _REGISTRY
    if _REGISTRY is None:
        p = ROOT / "data" / "manifest" / "secondary_sources.json"
        _REGISTRY = json.loads(p.read_text(encoding="utf-8")).get("sources", {}) if p.exists() else {}
    return _REGISTRY


_DOC_KNOWN = None


def doc_known_from_info(doc_id: str) -> tuple[str | None, str]:
    """원문 문서가 공개될 수 있었던 가장 이른 날짜(as-of용)와 그 종류 — 원문 근거(retrieval.service)와 카드 주장이 같은 규칙을 쓴다.
    2026-12-07 RAG 담당 결정(연도만 있는 날짜 규칙 변경, 결정 035):
      ① 확인된(verified) 공개 계열 날짜가 있으면 각 날짜를 기간의 끝으로 바꾼 뒤(연도만 → 12-31) 가장 이른 값 → 'verified'
         (이전에는 문자열로 먼저 정렬해 '2026'이 '2026-05-18'보다 앞서 2026-12-31이 되었다)
      ② 없고 회계연도(fiscal_year)만 있으면 그해 말                                              → 'fiscal_year_end'
      ③ ①·②의 날짜가 수집일(retrieved_at)보다 늦으면 수집일 — 수집한 날에는 이미 공개돼 있었다      → 'retrieved_at'
         (연도만 있는 올해 자료가 12-31로 밀려 오늘 질문에서 빠지던 문제)
      ④ 날짜가 없으면 data/manifest/known_from_estimates.json(결정 035 보완, 2026-12-08)의 값 —
         수시 개정 문서는 수집일('retrieved_at'), 고정 문서는 본문 연도 단서·일치하는 게시 정보로 추정('estimated')
      ⑤ 그것도 없으면 (None, 'date_unverified')
    추정값(②)은 확인된 날짜 필드(date_info·published_at)에 섞지 않고 known_from·known_from_kind로만 내보낸다.
    (이전 규칙: ①과 그해 말 중 늦은 쪽 — 연중 공개 글도 그해 말로 밀렸다.)"""
    global _DOC_KNOWN
    if _DOC_KNOWN is None:
        from retrieval.evidence_types import AVAILABLE_DATE_KINDS
        _DOC_KNOWN = {}
        ep = ROOT / "data" / "manifest" / "known_from_estimates.json"
        est = json.loads(ep.read_text(encoding="utf-8"))["documents"] if ep.exists() else {}
        p = ROOT / "data" / "metadata" / "documents.jsonl"
        for line in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []):
            if not line.strip():
                continue
            d = json.loads(line)
            av = sorted(_period_end(x["value"][:10]) for x in d.get("dates") or []   # 기간의 끝으로 바꾼 뒤 비교('2026' < '2026-05-18' 오류 방지)
                        if x.get("status") == "verified" and x.get("kind") in AVAILABLE_DATE_KINDS and x.get("value")
                        and not (x.get("of") and x.get("content_match") != "same"))
            if av:
                kf = (av[0], "verified")
            elif d.get("fiscal_year"):
                kf = (f"{int(d['fiscal_year'])}-12-31", "fiscal_year_end")
            elif d["doc_id"] in est:                  # ④ 확인된 날짜가 전혀 없는 문서만(확인된 날짜 필드에는 섞지 않음)
                kf = (est[d["doc_id"]]["known_from"], est[d["doc_id"]]["kind"])
            else:
                kf = (None, "date_unverified")
            got = (d.get("retrieved_at") or "")[:10] or None
            if kf[0] and got and got < kf[0]:          # 연도·월까지만 있는 날짜의 끝이 수집일보다 늦으면 수집일
                kf = (got, "retrieved_at")
            _DOC_KNOWN[d["doc_id"]] = kf
    return _DOC_KNOWN.get(doc_id, (None, "date_unverified"))


def _doc_known_from(doc_id: str) -> str | None:
    return doc_known_from_info(doc_id)[0]


def _period_end(s: str | None) -> str | None:
    """'2021' → '2021-12-31', '2021-03' → '2021-03-31'(월말), '2021-03-31' 그대로. 비교용 ISO 날짜 문자열."""
    if not s:
        return None
    if len(s) == 4:
        return f"{s}-12-31"
    if len(s) == 7:
        import calendar
        y, m = int(s[:4]), int(s[5:7])
        return f"{s}-{calendar.monthrange(y, m)[1]:02d}"
    return s[:10]


def claim_sources(card: dict, claim: dict) -> list[dict]:
    """노출 주장의 출처 추적 정보(2026-12-05): 원문 = 문서·구간, 등록 자료 = 제목·주소·공개 시점·공시 정보·위치 설명.
    원문 발췌(quote)는 linked_primary에만 있고 여기에는 넣지 않는다."""
    refs = {s["sid"]: s["ref"] for s in card["sources"]}
    reg = _registry()
    out = []
    for ev in claim["evidence"]:
        r = refs.get(ev["sid"])
        if not r:
            continue
        if r["kind"] == "primary":
            out.append({"kind": "primary", "doc_id": r["doc_id"], "char_start": r["char_start"], "char_end": r["char_end"]})
        elif r["kind"] == "secondary":
            e = reg.get(r["source_id"], {})
            out.append({"kind": "secondary", "source_id": r["source_id"], "title": e.get("title"), "url": e.get("url"),
                        "content_kind": e.get("content_kind"), "available_from": e.get("available_from"),
                        "filing": e.get("filing"), "locator": ev.get("locator")})
    return out


def claim_known_from(card: dict, claim: dict) -> tuple[str | None, str]:
    """이 주장의 내용이 공개될 수 있었던 가장 이른 날짜(as-of 판단용)와 근거.
    ① 다루는 기간(applies_period)의 끝 — 그 기간이 끝나기 전에는 그 기간에 대한 기록이 공개될 수 없다
    ② 근거 중 공시·기록 자료(content_kind regulatory_filing·data_record)의 공개 시점(filing.filed 또는 available_from).
    ③ 원문 근거 문서의 공개 시점(확인된 공개일 또는 회계연도 끝 — 과거 사건을 나중 글에서 말한 경우).
    모두 없으면 (None, 'date_unverified')."""
    dates = []
    ap = claim.get("applies_period") or {}
    end = _period_end(ap.get("to") or ap.get("from"))
    if end:
        dates.append((end, "applies_period"))
    refs = {s["sid"]: s["ref"] for s in card["sources"]}
    reg = _registry()
    for ev in claim["evidence"]:
        r = refs.get(ev["sid"])
        if r and r["kind"] == "primary":                     # ③ 원문 근거 문서의 공개 시점(2026-12-05 보완: 과거 사건을 나중 글에서 말한 경우)
            d = _doc_known_from(r["doc_id"])
            if d:
                dates.append((d, "primary"))
        if r and r["kind"] == "secondary":
            e = reg.get(r["source_id"], {})
            if e.get("content_kind") in ("regulatory_filing", "data_record"):
                d = (e.get("filing") or {}).get("filed") or e.get("available_from")
                if d:
                    dates.append((_period_end(d), "filing" if e.get("filing") else "record"))
    if not dates:
        return None, "date_unverified"
    return max(dates)


def eligible(card: dict, include_draft: bool = False) -> bool:
    """카드 파일의 카드는 모두 노출 대상(결정 033). include_draft는 예전 호출 호환용으로만 받는다(효과 없음)."""
    return bool(card["claims"])


# ---------------------------------------------------------------- 만들기
def build(persona_id: str, embedder, out_root: Path | None = None) -> tuple[Path, dict]:
    from retrieval.store import NumpyVectorStore
    from retrieval.sources import write_json
    src = cards_path(persona_id)
    cards = read_cards(persona_id, src)
    if not cards:
        raise ValueError(f"카드 없음: {src}")
    t0 = time.perf_counter()
    texts = [card_text(c) for c in cards]
    vecs = embedder.encode_passages(texts, show_progress=False)
    rows = [{"chunk_id": c["card_id"], "card_id": c["card_id"], "persona_id": c["persona_id"],
             "card_type": c["card_type"], "text": t}
            for c, t in zip(cards, texts)]
    store = NumpyVectorStore(vecs, rows)
    run_id = "cards_" + datetime.now().strftime("%Y%m%dT%H%M%S")
    out = (out_root or INDEX_ROOT) / persona_id / "knowledge" / run_id
    meta = store.save(out)
    run = {"knowledge_index_run_id": run_id, "persona_id": persona_id,
           "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "cards_file": src.relative_to(ROOT).as_posix(), "cards_file_sha256": _sha256(src), "n_cards": len(cards),
           "text_fields": "title_ko, title_en, aliases, tags, summary_ko(있을 때), claims[].text_ko",
           "embedder": embedder.describe(), "store": meta, "store_type": "numpy_exact_cosine",
           "seconds": round(time.perf_counter() - t0, 2)}
    write_json(out / "index_run.json", run)
    return out, run


def activate(persona_id: str, out: Path, run: dict, active_path: Path | None = None) -> None:
    """config/active_versions.json의 knowledge 블록에 이 카드 인덱스를 기록(원문 personas 블록은 건드리지 않음)."""
    from retrieval.active import ACTIVE_PATH
    p = Path(active_path or ACTIVE_PATH)
    a = json.loads(p.read_text(encoding="utf-8"))
    k = a.setdefault("knowledge", {})
    k[persona_id] = {"index_run": run["knowledge_index_run_id"], "cards_file_sha256": run["cards_file_sha256"],
                     "embeddings_npy_sha256": _sha256(out / "embeddings.npy"),
                     "rows_jsonl_sha256": _sha256(out / "rows.jsonl"), "n_cards": run["n_cards"]}
    p.write_bytes((json.dumps(a, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))     # LF 유지(Windows 변환 방지)


# ---------------------------------------------------------------- 불러오기·검색
class CardIndex:
    def __init__(self, persona_id: str, d: Path, cards: list[dict], store, run: dict, *, active: dict | None = None,
                 index_root: Path | None = None):
        self.persona_id, self.dir, self.store, self.run = persona_id, d, store, run
        self.active, self.index_root = active, index_root          # 원문 인덱스(linked_primary의 Chunk id 찾기)
        self.cards = {c["card_id"]: c for c in cards}
        self._chunk_rows = None

    @classmethod
    def load_active(cls, persona_id: str, active: dict | None = None, index_root: Path | None = None) -> "CardIndex":
        from retrieval.active import load_active
        from retrieval.errors import ActiveVersionError
        from retrieval.store import NumpyVectorStore
        a = active if active is not None else load_active()
        e = (a.get("knowledge") or {}).get(persona_id)
        if not e:
            raise ActiveVersionError(f"활성 카드 인덱스 없음: {persona_id}", code="ACTIVE_VERSION_MISSING",
                                     persona_id=persona_id)
        d = (index_root or INDEX_ROOT) / persona_id / "knowledge" / e["index_run"]
        if not d.is_dir():
            raise ActiveVersionError(f"카드 인덱스 폴더 없음: {e['index_run']}", code="INDEX_NOT_FOUND",
                                     persona_id=persona_id)
        for name, key in (("embeddings.npy", "embeddings_npy_sha256"), ("rows.jsonl", "rows_jsonl_sha256")):
            if _sha256(d / name) != e[key]:
                raise ActiveVersionError(f"카드 인덱스 {name} 해시가 활성 설정과 다름", code="INDEX_MISMATCH",
                                         persona_id=persona_id)
        if _sha256(cards_path(persona_id)) != e["cards_file_sha256"]:
            raise ActiveVersionError("카드 파일이 인덱스를 만든 뒤 바뀜 — python -m knowledge.index --activate 로 다시 만드세요",
                                     code="INDEX_MISMATCH", persona_id=persona_id)
        run = json.loads((d / "index_run.json").read_text(encoding="utf-8"))
        return cls(persona_id, d, read_cards(persona_id), NumpyVectorStore.load(d), run, active=a,
                   index_root=index_root)

    def search(self, qvec: np.ndarray, k: int = 2, include_draft: bool = False, n_candidates: int | None = None,
               query: str | None = None, reranker=None, min_score: float | None = None,
               as_of: str | None = None) -> list[dict]:
        """qvec: 정규화된 질문 벡터 1개. 반환: 카드 결과 dict 목록(evidence_kind=knowledge_card).

        min_score: 재정렬했을 때만 — Reranker 점수가 이 값보다 낮은 카드는 빼서 관련 카드가 없는 질문에는 빈 슬롯
        (결정 027 mix v1: Dense 점수로는 카드 없는 질문을 가를 수 없었고 Reranker 0.1이 구분됨).
        as_of(YYYY-MM-DD, 2026-12-05): 그 날짜에 아직 공개될 수 없었던 주장(claim_known_from > as_of)을 빼고, 남는 주장이 없는 카드는
        결과에서 뺀다. 날짜를 모르는 주장은 남기되 as_of_status='date_unverified'로 표시."""
        mask = np.array([eligible(self.cards[r["card_id"]], include_draft) for r in self.store.rows])
        n = max(k, n_candidates or k)
        hits = self.store.search(qvec, k=n, masks=[mask])[0]
        out = [{"card_id": h.row["card_id"], "dense_rank": h.rank, "dense_score": h.score, "rerank_score": None}
               for h in hits]
        if reranker is not None and out:
            scores = reranker.score(query, [self.store.rows[self._row_i(o["card_id"])]["text"] for o in out])
            for o, s in zip(out, scores):
                o["rerank_score"] = float(s)
            out.sort(key=lambda o: -o["rerank_score"])
            if min_score is not None:
                out = [o for o in out if o["rerank_score"] >= min_score]
        res = []
        for o in out:
            ev = self.evidence(o, len(res) + 1, include_draft, as_of=as_of)
            if ev["claims"]:
                res.append(ev)
            if len(res) == k:
                break
        return res

    def cards_citing(self, chunk_ids, include_draft: bool = False, as_of: str | None = None) -> list[dict]:
        """원문 근거 Chunk를 직접 인용하는 카드(2026-12-05): 노출 주장의 linked_primary가 이 Chunk와 겹치는 카드.
        검색·순위와 무관한 참조 정보 — 카드 재정렬 점수가 낮아 cards 슬롯에 오르지 못한 카드도 근거 문단에서 찾아갈 수 있게 한다.
        반환: [{card_id, title_ko, review_type, claim_ids, basis_labels}] (카드 id 순)."""
        want = set(chunk_ids or [])
        if not want:
            return []
        out = []
        for cid in sorted(self.cards):
            card = self.cards[cid]
            if not eligible(card, include_draft):
                continue
            ev = self.evidence({"card_id": cid, "dense_rank": None, "dense_score": None, "rerank_score": None}, 0,
                               include_draft, as_of=as_of)
            ids = sorted({x for lp in ev["linked_primary"] if want & set(lp["chunk_ids"]) for x in lp["claim_ids"]})
            if ids:
                labels = {c["claim_id"]: c["basis_label"] for c in ev["claims"]}
                out.append({"card_id": cid, "title_ko": card["title_ko"], "review_type": REVIEW_TYPE,
                            "claim_ids": ids, "basis_labels": sorted({labels[i] for i in ids if i in labels})})
        return out

    def _row_i(self, card_id: str) -> int:
        if not hasattr(self, "_ri"):
            self._ri = {r["card_id"]: i for i, r in enumerate(self.store.rows)}
        return self._ri[card_id]

    # ---- 카드 → 근거 dict
    def _overlapping_chunks(self, doc_id: str, a: int, b: int) -> list[str]:
        if self._chunk_rows is None:
            from retrieval.active import active_index_dir
            from retrieval.errors import ActiveVersionError
            from retrieval.sources import read_jsonl
            try:
                rows = read_jsonl(active_index_dir(self.persona_id, self.active, verify=False,
                                                   index_root=self.index_root) / "rows.jsonl")
            except (ActiveVersionError, FileNotFoundError):
                rows = []                                    # 원문 인덱스가 없는 투자자(예: 우드)
            self._chunk_rows = {}
            for r in rows:
                self._chunk_rows.setdefault(r["doc_id"], []).append(r)
        return [r["chunk_id"] for r in self._chunk_rows.get(doc_id, [])
                if r["char_start"] < b and a < r["char_end"]]

    def evidence(self, hit: dict, rank: int, include_draft: bool = False, as_of: str | None = None) -> dict:
        card = self.cards[hit["card_id"]]
        refs = {s["sid"]: s["ref"] for s in card["sources"]}
        claims = list(card["claims"])
        known = {c["claim_id"]: claim_known_from(card, c) for c in card["claims"]}
        if as_of:
            claims = [c for c in claims if known[c["claim_id"]][0] is None or known[c["claim_id"]][0] <= as_of]
        summary = card.get("summary_ko") if len(claims) == len(card["claims"]) else None
        linked: dict[tuple, dict] = {}
        for c in claims:
            for ev in c["evidence"]:
                r = refs.get(ev["sid"])
                if not r or r["kind"] != "primary":
                    continue
                key = (r["doc_id"], r["char_start"], r["char_end"])
                if key not in linked:
                    linked[key] = {"doc_id": r["doc_id"], "char_start": r["char_start"], "char_end": r["char_end"],
                                   "quote": r["quote"], "claim_ids": [],
                                   "chunk_ids": self._overlapping_chunks(*key)}
                linked[key]["claim_ids"].append(c["claim_id"])
        return {
            "evidence_kind": "knowledge_card", "rank": rank, "card_id": card["card_id"], "persona_id": card["persona_id"],
            "card_type": card["card_type"], "title_ko": card["title_ko"], "review_type": REVIEW_TYPE,
            "summary_ko": summary,
            "claims": [{**{k: c[k] for k in ("claim_id", "text_ko", "claim_basis", "support_status")},
                        "basis_label": BASIS_LABELS.get(c["claim_basis"], c["claim_basis"]),
                        "sources": claim_sources(card, c),
                        "known_from": known[c["claim_id"]][0],
                        **({"as_of_status": "ok" if known[c["claim_id"]][0] else "date_unverified"} if as_of else {})}
                       for c in claims],
            "linked_primary": list(linked.values()),
            "dense_rank": hit["dense_rank"], "dense_score": hit["dense_score"], "rerank_score": hit["rerank_score"],
        }


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--persona", required=True, choices=(*PERSONAS, "all"))
    ap.add_argument("--activate", action="store_true", help="config/active_versions.json knowledge 블록에 기록")
    a = ap.parse_args(argv)
    from retrieval.active import model_spec
    from retrieval.embed import Embedder
    spec = model_spec("embedding")
    emb = Embedder(spec["name"], batch_size=16, max_seq_length=1024, revision=spec["revision"],
                   local_files_only=spec["local_files_only"])
    for p in (PERSONAS if a.persona == "all" else (a.persona,)):
        out, run = build(p, emb)
        if a.activate:
            activate(p, out, run)
        print(json.dumps({"persona": p, "index": run["knowledge_index_run_id"], "n_cards": run["n_cards"],
                          "seconds": run["seconds"], "activated": a.activate}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
