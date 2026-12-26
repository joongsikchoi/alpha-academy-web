"""수집 실행 진입점.

사용법 (persona_llm 폴더에서)
  python -m collector.collect                 기본 실행: 정상 원본이 이미 있으면 다운로드 생략
  python -m collector.collect --refresh       갱신 확인: 조건부 요청으로 서버 원본이 바뀌었는지 확인
  python -m collector.collect --dry-run       manifest 검증과 HEAD 요청만 (파일 저장 없음)
  python -m collector.collect --only buffett_letter_1986   특정 문서만

입력 : manifest
출력 : 원본 파일, data/metadata/documents.jsonl, data/logs/collection/{run_id}.jsonl·_summary.json

문서별 처리 결과(result)
  downloaded            새로 내려받아 저장
  skipped_existing      정상 원본이 이미 있음(파일 존재 + 해시 일치) → 네트워크 요청 없이 생략
  unchanged_not_modified  (--refresh) 서버가 304 응답 → 변경 없음, 본문 다운로드 없음
  unchanged_same_hash   (--refresh) 서버가 본문을 보냈지만 해시가 같음 → 저장하지 않음
  changed               원본이 바뀜 → 새 해시 이름으로 추가 저장, 기존 파일은 보존
  imported              (수동) inbox의 파일을 등록
  manual_pending        (수동) inbox에 파일이 아직 없음 → 사람이 저장해야 함
  failed                실패 (error에 이유)
  disabled              manifest에서 enabled=false
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

from . import SCHEMA_VERSION, USER_AGENT
from .fetch import FetchError, fetch, head, make_session, sha256_file
from .manifest import ManifestError, load_manifest, persona_paths
from .manual import import_local_file
from .store import (MANIFEST_DIR, METADATA_PATH, PARTIAL_DIR, RunLog, inbox_path, from_rel, load_metadata,
                    new_run_id, now_iso, place_raw_file, save_metadata, to_rel)

DEFAULT_MANIFEST = MANIFEST_DIR / "buffett_manifest.json"   # 하위 호환용 이름. 실행 시 manifest는 --persona로 정함


def manifest_for(args) -> Path:
    """--manifest를 주면 그 파일, 아니면 --persona의 manifest(config/personas.json)."""
    return args.manifest if args.manifest is not None else persona_paths(args.persona)["manifest"]
REQUEST_INTERVAL_SECONDS = 2.0   # 서버 부담을 줄이기 위한 요청 간격

# manifest에서 그대로 옮겨 적는 설명 필드 (manifest를 고치면 다음 실행 때 메타데이터에도 반영)
DESCRIPTIVE_FIELDS = [
    "doc_id", "persona_id", "source_type", "doc_type", "title", "author", "fiscal_year",
    "published_at", "available_at", "source_url", "source_page_url", "format", "language",
    "version_label", "collection_method", "collection_method_reason", "notes", "attribution",
    # 결정 022 (2026-12-03): 선택 필드. 없는 문서(버핏 등)는 기록 값도 None
    "original_published_at", "original_work", "republished_at", "date_status", "date_evidence", "date_note",
    "content_origin", "content_origin_note", "content_origin_blocks", "attribution_basis", "attribution_parts",
    # availability·usage_permission(+note)은 2026-12-04 C4에서 data/manifest/usage_terms.json으로 옮김(이용 조건의 원천)
    # 결정 023 (2026-12-03): 선택 필드. 버핏 manifest에는 없어서 버핏 기록은 바뀌지 않음
    "on_behalf_of", "author_role", "author_role_note", "context_basis", "dates", "use",
    # 2026-12-04: Wayback·재게시본의 원저자·원 발표·재게시 출처·원본 대조 여부(manifest.py _check_copy_provenance)
    "provenance",
]


class Throttle:
    """연속된 네트워크 요청 사이에 최소 간격을 둔다. 다운로드를 생략한 문서는 기다리지 않는다."""

    def __init__(self, interval: float):
        self.interval = interval
        self.last = None

    def wait(self) -> None:
        if self.last is not None:
            remaining = self.interval - (time.monotonic() - self.last)
            if remaining > 0:
                time.sleep(remaining)
        self.last = time.monotonic()


def existing_file_ok(rec: dict | None) -> tuple[bool, str]:
    """기존 원본이 '정상적으로 존재'하는지 판단한다.
    파일이 있기만 한 것이 아니라 해시까지 메타데이터와 일치해야 정상으로 본다.
    (중간에 끊긴 파일, 손상·수정된 파일을 정상으로 착각하지 않기 위함)
    """
    if rec is None:
        return False, "no_metadata"
    path = from_rel(rec["raw_path"])
    if not path.exists():
        return False, "file_missing"
    if path.stat().st_size != rec["bytes"]:
        return False, "size_mismatch"
    if sha256_file(path) != rec["content_hash"]:
        return False, "hash_mismatch"
    return True, "ok"


def build_record(doc: dict, res, raw_path: Path, run_id: str, previous_hash: str | None,
                 imported_from: Path | None = None) -> dict:
    """메타데이터 레코드 = manifest 설명 필드 + 이번 수집 결과.
    자동·수동 수집 모두 같은 필드를 쓰고, 해당하지 않는 값은 null로 둔다.
    - 자동: final_url, http_* 값을 기록, retrieved_at = 다운로드 시각
    - 수동: http_* 는 null, imported_from = inbox 파일 경로, retrieved_at = 사람이 파일을 저장한 시각
    """
    manual = imported_from is not None
    rec = {"schema_version": SCHEMA_VERSION}
    rec.update({k: doc.get(k) for k in DESCRIPTIVE_FIELDS})
    rec.update({
        "retrieved_at": res.saved_at if manual else now_iso(),
        "final_url": None if manual else res.final_url,
        "content_hash": res.sha256,
        "hash_algorithm": "sha256",
        "bytes": res.bytes,
        "raw_path": to_rel(raw_path),
        "imported_from": to_rel(imported_from) if manual else None,
        "http_content_type": None if manual else res.content_type,
        "http_last_modified": None if manual else res.last_modified,
        "http_etag": None if manual else res.etag,
        "collection_run_id": run_id,
        "previous_content_hash": previous_hash,
    })
    # 필드 순서를 사람이 읽기 좋게 정리 (retrieved_at을 시점 필드 옆에)
    order = ["schema_version", "doc_id", "persona_id", "source_type", "doc_type", "title", "author",
             "fiscal_year", "published_at", "available_at", "retrieved_at", "source_url",
             "source_page_url", "final_url", "format", "language", "version_label",
             "collection_method", "collection_method_reason", "content_hash",
             "hash_algorithm", "bytes", "raw_path", "imported_from", "http_content_type", "http_last_modified",
             "http_etag", "collection_run_id", "previous_content_hash", "notes", "attribution"]
    out = {k: rec.get(k) for k in order}
    # 2026-12-03: order에 없는 설명 필드(결정 022·023 선택 필드)도 첫 등록 때부터 남긴다.
    # 이전에는 첫 등록에서 빠졌다가 다음 실행의 sync_descriptive_fields에서 채워졌음(값은 같고 시점만 다름).
    # 버핏 기록은 다시 만들지 않으므로 영향 없음.
    out.update({k: rec[k] for k in rec if k not in out and rec[k] is not None})
    return out


def sync_descriptive_fields(rec: dict, doc: dict) -> bool:
    """다운로드를 생략한 경우에도 manifest의 설명 필드 변경(예: published_at 기입)은 반영한다."""
    changed = False
    for k in DESCRIPTIVE_FIELDS:
        if rec.get(k) != doc.get(k):
            rec[k] = doc.get(k)
            changed = True
    if rec.get("schema_version") != SCHEMA_VERSION:
        rec["schema_version"] = SCHEMA_VERSION
        changed = True
    return changed


def process_manual(doc, meta, log, ok, reason) -> str:
    """수동 수집 문서: 네트워크를 쓰지 않고 inbox 파일을 등록한다.
    - inbox 파일이 없고 등록된 정상 원본이 있으면 → skipped_existing
    - inbox 파일이 없고 등록된 원본도 없으면 → manual_pending (사람이 저장해야 함)
    - inbox 파일이 있으면 해시를 계산해 등록된 원본과 같으면 skipped_existing, 다르면 새로 등록
    """
    doc_id = doc["doc_id"]
    rec = meta.get(doc_id)
    src = inbox_path(doc["persona_id"], doc_id, doc["format"])
    if not src.exists():
        if ok:
            updated = sync_descriptive_fields(rec, doc)
            log.event(doc_id=doc_id, url=doc["source_url"], result="skipped_existing",
                      sha256=rec["content_hash"], metadata_updated=updated)
            return "skipped_existing"
        log.event(doc_id=doc_id, url=doc["source_url"], result="manual_pending",
                  expected_path=to_rel(src))
        print(f"  [안내] {doc_id}: 브라우저로 저장한 파일을 {to_rel(src)} 에 두세요.")
        return "manual_pending"

    # 먼저 inbox 파일의 해시만 계산해 등록된 원본과 비교한다. 같으면 복사하지 않고 생략한다.
    # (재실행할 때 파일을 쓰거나 지우는 작업이 전혀 생기지 않게 하기 위함)
    if ok and sha256_file(src) == rec["content_hash"]:
        updated = sync_descriptive_fields(rec, doc)
        log.event(doc_id=doc_id, url=doc["source_url"], result="skipped_existing",
                  sha256=rec["content_hash"], imported_from=to_rel(src), metadata_updated=updated)
        return "skipped_existing"
    res = import_local_file(src, doc["format"], PARTIAL_DIR)
    raw_path, _ = place_raw_file(res.temp_path, doc["persona_id"], doc_id, res.sha256, doc["format"])
    previous = rec["content_hash"] if rec and rec.get("content_hash") != res.sha256 else None
    result = "changed" if (ok and previous) else "imported"
    meta[doc_id] = build_record(doc, res, raw_path, log.run_id, previous, imported_from=src)
    log.event(doc_id=doc_id, url=doc["source_url"], result=result, sha256=res.sha256, bytes=res.bytes,
              raw_path=to_rel(raw_path), imported_from=to_rel(src), saved_at=res.saved_at,
              redownload_reason=None if reason in ("ok", "new") else reason, previous_sha256=previous)
    if result == "changed":
        print(f"  [주의] {doc_id}: inbox 파일이 등록된 원본과 다릅니다. 새 파일로 등록했고 기존 파일은 보존했습니다.")
    return result


def process_raw_parts(doc, meta, log) -> list[dict] | None:
    """2026-12-03 (버리 SEC 첨부 서한): 한 문서의 원본이 여러 파일일 때 나머지 파일(raw_parts)을 등록한다.
    manifest raw_parts = [{"part": 이름, "file": inbox 파일 이름, ...}] — 주 파일(doc_id.확장자)은 기존 방식 그대로.
    각 파일을 해시 이름으로 같은 문서 원본 폴더(data/raw/{persona}/{doc_id}/)에 복사하고,
    기록(documents.jsonl)의 raw_parts에 [{part, file, content_hash, bytes, raw_path, imported_from, retrieved_at}]를 남긴다.
    이미 같은 해시로 등록돼 있으면 복사하지 않는다. 기존 문서(raw_parts 없음)는 아무것도 바뀌지 않는다."""
    specs = doc.get("raw_parts")
    if not specs:
        return None
    rec = meta.get(doc["doc_id"])
    if rec is None:
        return None
    prev = {p["part"]: p for p in rec.get("raw_parts") or []}
    out = []
    for spec in specs:
        src = from_rel(f"data/inbox/{doc['persona_id']}/{spec['file']}")
        old = prev.get(spec["part"])
        if not src.exists():
            if old and from_rel(old["raw_path"]).exists() and sha256_file(from_rel(old["raw_path"])) == old["content_hash"]:
                out.append(old)
                continue
            raise FetchError(f"raw_parts 파일 없음: {to_rel(src)}")
        if old and sha256_file(src) == old["content_hash"]:
            out.append(old)
            continue
        res = import_local_file(src, doc["format"], PARTIAL_DIR)
        raw_path, _ = place_raw_file(res.temp_path, doc["persona_id"], doc["doc_id"], res.sha256, doc["format"])
        entry = {"part": spec["part"], "file": spec["file"], "content_hash": res.sha256, "bytes": res.bytes,
                 "raw_path": to_rel(raw_path), "imported_from": to_rel(src), "retrieved_at": res.saved_at}
        if old:
            entry["previous_content_hash"] = old["content_hash"]
        out.append(entry)
        log.event(doc_id=doc["doc_id"], part=spec["part"], result="part_imported", sha256=res.sha256,
                  bytes=res.bytes, raw_path=to_rel(raw_path), imported_from=to_rel(src))
    rec["raw_parts"] = out
    return out


def process_document(doc, meta, session, throttle, log, allowed, refresh) -> str:
    doc_id = doc["doc_id"]
    rec = meta.get(doc_id)
    same_url = rec is not None and rec.get("source_url") == doc["source_url"]
    ok, reason = existing_file_ok(rec) if same_url else (False, "new" if rec is None else "source_url_changed")

    if doc["collection_method"] == "manual":
        result = process_manual(doc, meta, log, ok, reason)
        if result != "manual_pending":
            process_raw_parts(doc, meta, log)
        return result

    # 1) 기본 모드: 정상 원본이 있으면 네트워크 요청 없이 생략
    if ok and not refresh:
        updated = sync_descriptive_fields(rec, doc)
        log.event(doc_id=doc_id, url=doc["source_url"], result="skipped_existing",
                  sha256=rec["content_hash"], metadata_updated=updated)
        return "skipped_existing"

    # 2) 갱신 확인 모드: 정상 원본이 있으면 조건부 요청
    conditional = {}
    if ok and refresh:
        conditional = {"if_modified_since": rec.get("http_last_modified"),
                       "if_none_match": rec.get("http_etag")}
    throttle.wait()
    t0 = time.monotonic()
    res = fetch(session, doc["source_url"], doc["format"], doc["expected_content_type"],
                PARTIAL_DIR, allowed, **conditional)
    common = dict(doc_id=doc_id, url=doc["source_url"], final_url=res.final_url,
                  http_status=res.http_status, attempts=res.attempts,
                  duration_ms=int((time.monotonic() - t0) * 1000))

    if res.not_modified:
        updated = sync_descriptive_fields(rec, doc)
        log.event(result="unchanged_not_modified", sha256=rec["content_hash"],
                  metadata_updated=updated, **common)
        return "unchanged_not_modified"

    if ok and res.sha256 == rec["content_hash"]:
        res.temp_path.unlink(missing_ok=True)
        updated = sync_descriptive_fields(rec, doc)
        log.event(result="unchanged_same_hash", sha256=res.sha256, bytes=res.bytes,
                  metadata_updated=updated, **common)
        return "unchanged_same_hash"

    raw_path, _ = place_raw_file(res.temp_path, doc["persona_id"], doc_id, res.sha256, doc["format"])
    previous = rec["content_hash"] if rec and rec.get("content_hash") != res.sha256 else None
    result = "changed" if (ok and previous) else "downloaded"
    meta[doc_id] = build_record(doc, res, raw_path, log.run_id, previous)
    log.event(result=result, sha256=res.sha256, bytes=res.bytes, raw_path=to_rel(raw_path),
              redownload_reason=None if reason in ("ok", "new") else reason,
              previous_sha256=previous, **common)
    if result == "changed":
        print(f"  [주의] {doc_id}: 서버 원본이 바뀌었습니다. 기존 파일은 보존했고 메타데이터는 새 파일을 가리킵니다.")
    return result


def dry_run(manifest: dict, docs: list[dict]) -> int:
    session = make_session()
    throttle = Throttle(REQUEST_INTERVAL_SECONDS)
    failed = 0
    for doc in docs:
        if doc["collection_method"] == "manual":
            src = inbox_path(doc["persona_id"], doc["doc_id"], doc["format"])
            print(f"  MAN {doc['doc_id']}: 수동 수집 (inbox 파일 {'있음' if src.exists() else '없음'}: {to_rel(src)})")
            continue
        throttle.wait()
        try:
            info = head(session, doc["source_url"], manifest["allowed_domains"])
            ok = info["http_status"] == 200 and (info["content_type"] or "").split(";")[0].strip() == doc["expected_content_type"]
            failed += 0 if ok else 1
            print(f"  {'OK ' if ok else 'ERR'} {doc['doc_id']}: {info}")
        except Exception as e:  # dry-run은 점검용이므로 모든 오류를 출력만 하고 계속
            failed += 1
            print(f"  ERR {doc['doc_id']}: {type(e).__name__}: {e}")
    print(f"dry-run 완료: {len(docs)}건 중 문제 {failed}건 (파일은 저장하지 않음)")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="manifest 기반 원천 자료 수집")
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8). manifest 기본값을 정함")
    ap.add_argument("--manifest", type=Path, default=None, help="생략하면 --persona의 manifest")
    ap.add_argument("--refresh", action="store_true", help="서버 원본 변경 여부 확인(조건부 요청)")
    ap.add_argument("--dry-run", action="store_true", help="manifest 검증과 HEAD 요청만")
    ap.add_argument("--only", nargs="+", metavar="DOC_ID", help="지정한 문서만 처리")
    args = ap.parse_args(argv)

    try:
        args.manifest = manifest_for(args)
        manifest = load_manifest(args.manifest)
    except (ManifestError, OSError, ValueError) as e:
        print(e)
        return 2
    all_docs = manifest["documents"]
    if args.only:
        unknown = set(args.only) - {d["doc_id"] for d in all_docs}
        if unknown:
            print(f"manifest에 없는 doc_id: {sorted(unknown)}")
            return 2
    targets = [d for d in all_docs if not args.only or d["doc_id"] in args.only]
    enabled = [d for d in targets if d["enabled"]]
    print(f"manifest 검증 통과: 문서 {len(all_docs)}건 (처리 대상 {len(enabled)}건)")

    if args.dry_run:
        return dry_run(manifest, enabled)

    mode = "refresh" if args.refresh else "default"
    log = RunLog(new_run_id("collect"))
    started = now_iso()
    meta = load_metadata()
    session = make_session()
    throttle = Throttle(REQUEST_INTERVAL_SECONDS)
    counts: dict[str, int] = {}
    failures = []

    for doc in targets:
        if not doc["enabled"]:
            log.event(doc_id=doc["doc_id"], url=doc["source_url"], result="disabled")
            counts["disabled"] = counts.get("disabled", 0) + 1
            continue
        try:
            result = process_document(doc, meta, session, throttle, log,
                                      manifest["allowed_domains"], args.refresh)
        except FetchError as e:
            result = "failed"
            failures.append({"doc_id": doc["doc_id"], "error": str(e), "http_status": e.http_status})
            log.event(doc_id=doc["doc_id"], url=doc["source_url"], result="failed",
                      http_status=e.http_status, attempts=e.attempts, error=str(e))
        except Exception as e:   # 예상하지 못한 오류도 기록하고 다음 문서로 진행
            result = "failed"
            failures.append({"doc_id": doc["doc_id"], "error": f"{type(e).__name__}: {e}", "http_status": None})
            log.event(doc_id=doc["doc_id"], url=doc["source_url"], result="failed",
                      error=f"{type(e).__name__}: {e}")
        counts[result] = counts.get(result, 0) + 1
        print(f"  {result:<24} {doc['doc_id']}")
        # 문서 하나를 처리할 때마다 저장해, 중간에 멈춰도 이미 받은 결과가 기록에 남게 한다.
        save_metadata(meta, [d["doc_id"] for d in all_docs])

    with open(args.manifest, "rb") as f:
        manifest_hash = hashlib.sha256(f.read()).hexdigest()
    log.write_summary({
        "run_id": log.run_id, "mode": mode, "started_at": started, "finished_at": now_iso(),
        "manifest_path": to_rel(args.manifest), "manifest_sha256": manifest_hash,
        "schema_version": manifest["schema_version"], "user_agent": USER_AGENT,
        "only": args.only, "targets": len(targets), "counts": counts, "failures": failures,
        "metadata_path": to_rel(METADATA_PATH),
    })
    print(f"완료 ({mode}): {counts}  로그: {to_rel(log.path)}")
    if counts.get("manual_pending"):
        print("  수동 수집 대기 문서가 있습니다. 파일을 inbox에 둔 뒤 다시 실행하세요.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
