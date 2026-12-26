"""추출 결과(text.txt, blocks.jsonl, extraction.json)와 문서 메타데이터를 읽는 공통 함수.

Chunking, 정답 근거 작성, 평가가 모두 '같은 추출 결과'를 기준으로 삼도록 한 곳에서 읽는다.
문서마다 현재 추출 결과는 data/metadata/extractions.jsonl의 마지막 기록(같은 doc_id 중 가장 최근)으로 정한다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    """파일 sha256(1MB씩 읽음). retrieval 패키지의 파일 해시는 모두 이 함수(C8, 2026-12-04)."""
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    with p.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(p: Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


@dataclass
class ExtractedDoc:
    doc_id: str
    output_id: str
    extract_hash: str
    blocks_hash: str
    text: str
    blocks: list[dict]
    meta: dict                      # extraction.json
    doc_meta: dict = field(default_factory=dict)  # documents.jsonl

    @property
    def title(self) -> str:
        return self.doc_meta.get("title") or self.doc_id


def current_extractions(persona_id: str = "buffett") -> dict[str, dict]:
    """doc_id -> 가장 최근 추출 기록 (extractions.jsonl 기준)."""
    rows = read_jsonl(DATA / "metadata" / "extractions.jsonl")
    cur: dict[str, dict] = {}
    for r in rows:
        if r.get("persona_id") != persona_id:
            continue
        prev = cur.get(r["doc_id"])
        if prev is None or r.get("extracted_at", "") >= prev.get("extracted_at", ""):
            cur[r["doc_id"]] = r
    return cur


def document_meta() -> dict[str, dict]:
    p = DATA / "metadata" / "documents.jsonl"
    out: dict[str, dict] = {}
    for r in read_jsonl(p):
        out[r["doc_id"]] = r  # 같은 doc_id가 여러 번이면 마지막 기록
    return out


def load_doc(rec: dict, doc_meta: dict | None = None, verify: bool = True) -> ExtractedDoc:
    text_p = ROOT / rec["text_path"]
    blocks_p = ROOT / rec["blocks_path"]
    if verify:
        if sha256_file(text_p) != rec["extract_hash"]:
            raise ValueError(f"{rec['doc_id']}: text.txt 해시가 extract_hash와 다름")
        if sha256_file(blocks_p) != rec["blocks_hash"]:
            raise ValueError(f"{rec['doc_id']}: blocks.jsonl 해시가 blocks_hash와 다름")
    text = text_p.read_bytes().decode("utf-8")
    return ExtractedDoc(
        doc_id=rec["doc_id"], output_id=rec["output_id"], extract_hash=rec["extract_hash"],
        blocks_hash=rec["blocks_hash"], text=text, blocks=read_jsonl(blocks_p), meta=rec,
        doc_meta=doc_meta or {},
    )


def load_all(persona_id: str = "buffett") -> list[ExtractedDoc]:
    metas = document_meta()
    recs = current_extractions(persona_id)
    return [load_doc(recs[d], metas.get(d)) for d in sorted(recs)]
