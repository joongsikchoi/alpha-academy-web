"""텍스트 추출 실행 진입점.

사용법 (persona_llm 폴더에서)
  python -m extractor.extract                 # 규칙 파일의 대상 문서 전체
  python -m extractor.extract --doc buffett_letter_2014

입력 : data/metadata/documents.jsonl (원본 경로·해시), data/raw/..., data/manifest/{persona}_extract_rules.json
출력 : data/extracted/{persona}/{doc_id}/{output_id}/text.txt, blocks.jsonl, extraction.json
       data/metadata/extractions.jsonl (추출 결과마다 1줄, 추가만 함)
       data/logs/extraction/{run_id}.jsonl, {run_id}_summary.json

버전 관리
  extract_hash = text.txt의 SHA-256 (정답 근거가 가리키는 값, 결정 003)
  blocks_hash  = blocks.jsonl의 SHA-256
  output_id    = SHA-256(extract_hash + blocks_hash) 앞 12자리 → 폴더 이름
  text.txt가 같아도 blocks.jsonl이 바뀌면 output_id가 달라져 새 폴더에 저장된다.
  같은 output_id 폴더가 이미 있으면 파일 해시를 확인하고 다시 쓰지 않는다(덮어쓰기 없음).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

from collector.fetch import sha256_file
from collector.store import (DATA_DIR, MANIFEST_DIR, RunLog, atomic_write_text, from_rel, load_metadata,
                             new_run_id, now_iso, to_rel)

from . import EXTRACTOR_VERSION, SCHEMA_VERSION
from .blocks import assemble, attach_table_context, merge_adjacent_tables
from .html_extract import extract_html
from .normalize import CharLog, hyphen_joins

EXTRACTED_DIR = DATA_DIR / "extracted"
EXTRACTIONS_PATH = DATA_DIR / "metadata" / "extractions.jsonl"
EXTRACTION_LOG_DIR = DATA_DIR / "logs" / "extraction"

LONG_BLOCK = 3000
SHORT_BLOCK = 10


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_rules(persona_id: str) -> dict:
    with open(MANIFEST_DIR / f"{persona_id}_extract_rules.json", encoding="utf-8") as f:
        return json.load(f)


def doc_rules_for(rules: dict, doc_id: str, fmt: str) -> dict:
    d = dict(rules["documents"].get(doc_id, {}))
    defaults = rules["defaults"]
    if fmt == "html":
        d.setdefault("encoding", defaults["html"]["encoding"])
    else:
        d["pdf"] = {**defaults["pdf"], **d.get("pdf", {})}
    return d


def library_versions() -> dict:
    v = {"python": platform.python_version()}
    try:
        import pdfminer
        import pdfplumber
        v["pdfplumber"] = pdfplumber.__version__
        v["pdfminer.six"] = pdfminer.__version__
    except ImportError:
        pass
    return v


def warnings_for(text_blocks: list[tuple[dict, str, list[str]]]) -> dict:
    """사람 확인용 경고 (실패가 아님)."""
    long_, short_, no_end, hyph = [], [], [], []
    for rec, text, lines in text_blocks:
        if rec["type"] in ("paragraph", "list_item"):
            if len(text) > LONG_BLOCK:
                long_.append({"block_id": rec["block_id"], "chars": len(text)})
            if len(text) < SHORT_BLOCK:
                short_.append({"block_id": rec["block_id"], "text": text})
            if text and text[-1] not in '.!?:;”"’)]':
                no_end.append({"block_id": rec["block_id"], "end": text[-40:]})
            hyph.extend(hyphen_joins(lines))
    return {"long_blocks": long_, "short_blocks": short_, "no_terminal_punct": no_end,
            "hyphen_joins": sorted(set(hyph))}


PART_RULE_KEYS = ("parts", "primary_extract")


def _extract_html_parts(rec: dict, dr: dict, sig_names: list[str], log: CharLog):
    """1.6 (2026-12-03): 원본이 여러 파일인 문서(SEC 공시 본문 + 첨부 서한). 규칙 parts = [{"part": 이름, ...그 파일 규칙}]
    순서대로 각 파일을 추출해 블록을 잇는다. 파일 규칙 = 문서 규칙(parts 제외) 위에 part 규칙을 덮어쓴 것.
    primary_extract=false면 주 파일(공시 서식 본문)은 해시만 확인하고 추출하지 않는다(저장만).
    각 파일 해시는 collector 기록(raw_parts)과 맞아야 한다. 규칙에 parts가 없는 문서는 이 함수를 쓰지 않는다."""
    base = {k: v for k, v in dr.items() if k not in PART_RULE_KEYS}
    got = {p["part"]: p for p in rec.get("raw_parts") or []}
    blocks, used = [], []
    if dr.get("primary_extract", True):
        blocks.extend(extract_html(from_rel(rec["raw_path"]).read_bytes(), base, sig_names, log))
    for spec in dr["parts"]:
        pr = got.get(spec["part"])
        if pr is None:
            raise ValueError(f"{rec['doc_id']}: 추출 규칙의 part {spec['part']!r}가 수집 기록(raw_parts)에 없음")
        p = from_rel(pr["raw_path"])
        if sha256_file(p) != pr["content_hash"]:
            raise ValueError(f"{rec['doc_id']}#{spec['part']}: 원본 해시 불일치")
        rules_p = {**base, **{k: v for k, v in spec.items() if k != "part"}}
        blocks.extend(extract_html(p.read_bytes(), rules_p, sig_names, log))
        used.append({"part": spec["part"], "content_hash": pr["content_hash"], "raw_path": pr["raw_path"]})
    config = {"encoding": dr["encoding"], "primary_extract": dr.get("primary_extract", True), "parts": used}
    return attach_table_context(merge_adjacent_tables(blocks)), config


def run_extraction(rec: dict, rules: dict) -> dict:
    """한 문서를 메모리에서 추출한다(저장하지 않음). check.py의 결정성 검사도 이 함수를 쓴다."""
    doc_id, fmt = rec["doc_id"], rec["format"]
    raw_path = from_rel(rec["raw_path"])
    actual = sha256_file(raw_path)
    if actual != rec["content_hash"]:
        raise ValueError(f"{doc_id}: 원본 해시 불일치 ({actual[:12]} != {rec['content_hash'][:12]})")
    dr = doc_rules_for(rules, doc_id, fmt)
    sig_names = rules["defaults"]["signature_names"]
    log = CharLog()
    meta: dict = {}
    if fmt == "html" and dr.get("parts"):
        blocks, config = _extract_html_parts(rec, dr, sig_names, log)
    elif fmt == "html":
        blocks = attach_table_context(merge_adjacent_tables(extract_html(raw_path.read_bytes(), dr, sig_names, log)))
        config = {"encoding": dr["encoding"]}
    else:
        from .pdf_extract import extract_pdf      # pdfplumber는 PDF 처리 때만 필요
        blocks, meta = extract_pdf(raw_path, dr, sig_names, log)
        dr["_printed_pages"] = meta["printed_pages"]
        config = meta["config"]
    text, records = assemble(doc_id, blocks, dr, rules["defaults"]["default_speaker"])
    text += "\n"                                   # 파일 끝 줄바꿈
    blocks_jsonl = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    extract_hash = sha256_text(text)
    blocks_hash = sha256_text(blocks_jsonl)
    output_id = sha256_text(extract_hash + blocks_hash)[:12]
    rendered = [(r, b.text, b.lines) for r, b in zip(records, [b for b in blocks if b.text])]
    return {
        "doc_id": doc_id, "format": fmt, "text": text, "records": records, "blocks_jsonl": blocks_jsonl,
        "blocks": [b for b in blocks if b.text], "extract_hash": extract_hash, "blocks_hash": blocks_hash,
        "output_id": output_id, "config": config, "char_log": log.as_dict(), "meta": meta,
        "warnings": warnings_for(rendered),
    }


def output_dir(persona_id: str, doc_id: str, output_id: str) -> Path:
    return EXTRACTED_DIR / persona_id / doc_id / output_id


def load_extractions(path: Path = EXTRACTIONS_PATH) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def current_extraction(doc_id: str, records: list[dict] | None = None) -> dict | None:
    """문서의 현재 추출 결과 = extractions.jsonl에서 그 문서의 마지막 줄."""
    recs = [r for r in (records if records is not None else load_extractions()) if r["doc_id"] == doc_id]
    return recs[-1] if recs else None


def save(result: dict, rec: dict, run_id: str) -> tuple[dict, str]:
    """결과를 output_id 폴더에 저장한다. 이미 있으면 해시만 확인하고 다시 쓰지 않는다."""
    d = output_dir(rec["persona_id"], rec["doc_id"], result["output_id"])
    text_p, blocks_p, info_p = d / "text.txt", d / "blocks.jsonl", d / "extraction.json"
    status = "created"
    if d.exists():
        ok = (text_p.exists() and blocks_p.exists()
              and sha256_file(text_p) == result["extract_hash"]
              and sha256_file(blocks_p) == result["blocks_hash"])
        if not ok:
            raise RuntimeError(f"{d}: 같은 output_id 폴더가 있으나 내용이 다름. 덮어쓰지 않고 중단합니다.")
        status = "skipped_existing"
    record = {
        "schema_version": SCHEMA_VERSION,
        "doc_id": rec["doc_id"],
        "persona_id": rec["persona_id"],
        "content_hash": rec["content_hash"],
        "raw_path": rec["raw_path"],
        "format": rec["format"],
        "extractor_version": EXTRACTOR_VERSION,
        "library_versions": library_versions(),
        "config": result["config"],
        "output_id": result["output_id"],
        "extract_hash": result["extract_hash"],
        "blocks_hash": result["blocks_hash"],
        "text_path": to_rel(text_p),
        "blocks_path": to_rel(blocks_p),
        "n_chars": len(result["text"]),
        "n_blocks": len(result["records"]),
        "n_pages": result["meta"].get("n_pages"),
        "block_types": _count(r["type"] for r in result["records"]),
        "speakers": _count(r["speaker"] for r in result["records"]),
        "char_log": result["char_log"],
        "geometry": result["meta"].get("geometry"),
        "warning_counts": {k: len(v) for k, v in result["warnings"].items()},
        "extract_run_id": run_id,
        "extracted_at": now_iso(),
    }
    if status == "created":
        d.mkdir(parents=True, exist_ok=True)
        atomic_write_text(text_p, result["text"])
        atomic_write_text(blocks_p, result["blocks_jsonl"])
        atomic_write_text(info_p, json.dumps({**record, "warnings": result["warnings"]},
                                             ensure_ascii=False, indent=2) + "\n")
    existing = load_extractions()
    if not any(e["doc_id"] == rec["doc_id"] and e["output_id"] == result["output_id"] for e in existing):
        EXTRACTIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(EXTRACTIONS_PATH, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    elif current_extraction(rec["doc_id"], existing)["output_id"] != result["output_id"]:
        # 예전 결과로 되돌아간 경우: 현재 결과가 무엇인지 분명히 하려고 다시 한 줄 추가
        with open(EXTRACTIONS_PATH, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record, status


def _count(it) -> dict:
    out: dict = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return out


def targets(rules: dict, meta: dict, only: list[str] | None) -> list[dict]:
    out = []
    for doc_id, rec in meta.items():
        if rec.get("persona_id") != rules["persona_id"]:
            continue
        if only and doc_id not in only:
            continue
        if rules["documents"].get(doc_id, {}).get("extract", True) is False:
            continue
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="텍스트 추출")
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--doc", action="append", help="특정 doc_id만 (여러 번 지정 가능)")
    args = ap.parse_args(argv)

    rules = load_rules(args.persona)
    meta = load_metadata()
    run_id = new_run_id("extract")
    log = RunLog(run_id, EXTRACTION_LOG_DIR)
    counts: dict = {}
    failures = []
    for rec in targets(rules, meta, args.doc):
        try:
            result = run_extraction(rec, rules)
            record, status = save(result, rec, run_id)
            counts[status] = counts.get(status, 0) + 1
            log.event(doc_id=rec["doc_id"], status=status, output_id=result["output_id"],
                      extract_hash=result["extract_hash"], n_blocks=record["n_blocks"],
                      warning_counts=record["warning_counts"])
            print(f"  {status:<17} {rec['doc_id']:<28} {result['output_id']}  "
                  f"블록 {record['n_blocks']:>4}  글자 {record['n_chars']:>7}")
        except Exception as e:                       # 문서 하나 실패해도 나머지는 계속
            failures.append({"doc_id": rec["doc_id"], "error": f"{type(e).__name__}: {e}"})
            counts["failed"] = counts.get("failed", 0) + 1
            log.event(doc_id=rec["doc_id"], status="failed", error=str(e))
            print(f"  failed            {rec['doc_id']:<28} {e}")
    log.write_summary({"run_id": run_id, "persona_id": args.persona, "extractor_version": EXTRACTOR_VERSION,
                       "finished_at": now_iso(), "counts": counts, "failures": failures,
                       "library_versions": library_versions()})
    print(f"추출 {'완료' if not failures else '일부 실패'}: {counts}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
