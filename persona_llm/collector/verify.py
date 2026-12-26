"""수집 결과 검증 진입점. 네트워크를 사용하지 않고 로컬 파일만 확인한다.

사용법 (persona_llm 폴더에서)
  python -m collector.verify [--persona buffett|dalio|...]     (--manifest를 주면 그 파일)
  python -m collector.verify --inbox [--persona ...] [--only DOC_ID ...]
      수동 수집 inbox 파일 사전 점검(등록 전). 기록 파일을 쓰지 않고 화면에만 출력.
      파일 없음은 WAIT(대기), 점검 실패가 있으면 종료 코드 1.

입력 : manifest, data/metadata/documents.jsonl, data/raw/..., 최근 수집 로그 요약
출력 : 화면 출력 + data/logs/verification/{verify_id}.json
       모든 검사를 통과하면 종료 코드 0, 하나라도 실패하면 1

검사 항목
  C1 manifest      manifest 검증 통과
  C2 metadata      enabled 문서마다 메타데이터가 정확히 한 줄, 필수 필드 존재, schema_version 일치
  C3 consistency   메타데이터의 설명 필드(source_url, published_at 등)가 manifest와 일치
  C4 file          원본 파일 존재, 크기 일치, 파일 이름이 해시 앞 12자리와 일치
  C5 hash          SHA-256 재계산 값이 content_hash와 일치
  C6 format        파일 시그니처(PDF/HTML)와 HTTP Content-Type이 manifest 기대값과 일치
                   (수동 수집은 시그니처 + 등록 원본 경로 기록 여부)
  C7 last_run      가장 최근 수집 실행 요약에 실패가 0건

--inbox 점검 항목 (manual + enabled 문서의 data/inbox/{persona}/{doc_id}.{확장자})
  I1 존재·크기   파일 존재, 0 < 크기 ≤ 상한, 10KB 미만이면 실패(오류·차단 페이지 의심)
  I2 형식        HTML 시그니처 (collector.fetch.check_signature)
  I3 인코딩      추출 규칙 defaults.html.encoding(버핏 cp1252, 규칙이 없으면 utf-8)으로 엄격 디코딩 가능
                 (추출기 extractor/html_extract.decode_html과 같은 기준), U+FFFD 대체 바이트(EF BF BD) 없음(브라우저 재인코딩 흔적)
  I4 제목 연도   <TITLE>에 manifest fiscal_year가 들어 있음 (fiscal_year가 null이거나
                 추출 규칙 defaults.inbox_checks.title_contains_fiscal_year=false면 생략)
  I5 브라우저 흔적 'saved from url' 주석 없음 ("웹페이지, 전체"가 아닌 "HTML만" 저장 확인)
  참고 출력      추출 규칙 defaults.inbox_checks.count_terms의 단어 등장 횟수 (버핏: 'Munger' — 화자 구분 필요 여부 확인용, 판정 미사용)
  투자자별 값은 2026-12-02 공통화로 추출 규칙 파일로 옮김(버핏 동작 동일).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .collect import DESCRIPTIVE_FIELDS, manifest_for
from .fetch import MAX_BYTES, check_signature, sha256_file
from .manual import MAX_MANUAL_BYTES
from .manifest import ManifestError, load_extract_rules, load_manifest
from .store import (COLLECTION_LOG_DIR, METADATA_PATH, VERIFICATION_LOG_DIR, atomic_write_text,
                    from_rel, inbox_path, load_metadata, new_run_id, now_iso, to_rel)

INBOX_MIN_BYTES = 10 * 1024     # 1977~1997 서한 HTML은 수십 KB 이상. 이보다 작으면 차단·오류 페이지로 의심
DEFAULT_HTML_ENCODING = "utf-8"  # 추출 규칙에 html.encoding이 없을 때 (버핏은 규칙 파일의 cp1252)


def inbox_rules(extract_rules: dict) -> dict:
    """추출 규칙 파일 → inbox 점검 설정. 버핏: encoding cp1252, 제목 연도 검사, 'Munger' 횟수(이전 상수와 같음)."""
    d = (extract_rules or {}).get("defaults", {})
    ic = d.get("inbox_checks", {})
    return {"encoding": d.get("html", {}).get("encoding", DEFAULT_HTML_ENCODING),
            "title_year": ic.get("title_contains_fiscal_year", False),
            "count_terms": ic.get("count_terms", [])}
_TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)


def check_inbox_file(doc: dict, rules: dict | None = None) -> tuple[str, list[str], str]:
    """inbox 파일 1건 점검 → (상태 PASS/FAIL/WAIT, 실패 항목, 참고 정보). 네트워크·파일 쓰기 없음.
    rules: inbox_rules(...) 결과. 생략하면 그 문서 투자자의 추출 규칙 파일에서 읽는다."""
    if rules is None:
        rules = inbox_rules(load_extract_rules(doc["persona_id"]))
    enc = rules["encoding"]
    src = inbox_path(doc["persona_id"], doc["doc_id"], doc["format"])
    if not src.exists():
        return "WAIT", [], f"파일 없음 → {to_rel(src)} 에 저장"
    raw = src.read_bytes()
    fails: list[str] = []
    if not (INBOX_MIN_BYTES <= len(raw) <= MAX_MANUAL_BYTES):
        fails.append(f"I1 크기 {len(raw):,} bytes")
    if not check_signature(raw[:4096], doc["format"]):
        fails.append("I2 형식 시그니처 불일치")
    info = [f"{len(raw):,} bytes"]
    if doc["format"] == "html":
        try:
            raw.decode(enc, errors="strict")
        except UnicodeDecodeError as e:
            fails.append(f"I3 {enc} 디코딩 실패(위치 {e.start})")
        if "�".encode("utf-8") in raw:
            fails.append("I3 U+FFFD 대체 문자 있음(재인코딩 의심)")
        fy = doc.get("fiscal_year")
        m = _TITLE.search(raw)
        title = m.group(1).decode(enc, errors="replace").strip() if m else None
        if rules["title_year"] and fy is not None and (title is None or str(fy) not in title):
            fails.append(f"I4 제목 연도 불일치 (title={title!r}, 기대 {fy})")
        if b"saved from url" in raw[:2048].lower():
            fails.append("I5 브라우저 'saved from url' 주석 있음 → 'HTML만'으로 다시 저장")
        info.append(f"title={title!r}")
        for term in rules["count_terms"]:
            info.append(f"{term} {len(re.findall(re.escape(term.encode(enc)), raw))}회")
    return ("FAIL" if fails else "PASS"), fails, ", ".join(info)


def verify_inbox(manifest_path: Path, only: list[str] | None) -> int:
    manifest = load_manifest(manifest_path)
    docs = [d for d in manifest["documents"] if d["collection_method"] == "manual" and d["enabled"]
            and (not only or d["doc_id"] in only)]
    counts = {"PASS": 0, "FAIL": 0, "WAIT": 0}
    rules = inbox_rules(load_extract_rules(manifest["persona_id"]))
    for doc in docs:
        status, fails, info = check_inbox_file(doc, rules)
        counts[status] += 1
        print(f"  {status}  {doc['doc_id']:<28} {info}" + (f"  ← {'; '.join(fails)}" if fails else ""))
    print(f"inbox 점검: {len(docs)}건 중 통과 {counts['PASS']} · 실패 {counts['FAIL']} · 대기(파일 없음) {counts['WAIT']}")
    return 1 if counts["FAIL"] else 0

REQUIRED_META_FIELDS = [
    "schema_version", "doc_id", "persona_id", "source_type", "doc_type", "title", "author",
    "fiscal_year", "published_at", "available_at", "retrieved_at", "source_url", "format",
    "language", "collection_method", "content_hash", "bytes", "raw_path", "collection_run_id",
]
NON_NULL_META_FIELDS = ["schema_version", "doc_id", "persona_id", "source_type", "doc_type",
                        "title", "author", "retrieved_at", "source_url", "format", "language", "collection_method",
                        "content_hash", "bytes", "raw_path", "collection_run_id"]


def latest_summary() -> dict | None:
    files = sorted(COLLECTION_LOG_DIR.glob("collect_*_summary.json"))
    if not files:
        return None
    with open(files[-1], encoding="utf-8") as f:
        return json.load(f)


def verify(manifest_path: Path) -> dict:
    checks: list[dict] = []

    def add(check: str, doc_id: str | None, ok: bool, detail: str = "") -> None:
        checks.append({"check": check, "doc_id": doc_id, "ok": ok, "detail": detail})

    # C1
    try:
        manifest = load_manifest(manifest_path)
        add("C1 manifest", None, True)
    except (ManifestError, OSError, ValueError) as e:
        add("C1 manifest", None, False, str(e))
        return {"checks": checks}

    try:
        meta = load_metadata()
    except (OSError, ValueError, KeyError) as e:
        add("C2 metadata", None, False, f"documents.jsonl 읽기 실패: {e}")
        return {"checks": checks}

    enabled = [d for d in manifest["documents"] if d["enabled"]]
    known = {d["doc_id"] for d in manifest["documents"]}
    # 다른 투자자의 기록은 이 manifest의 검사 대상이 아니다(2026-12-02 달리오·버리 등록 후 수정: 이전에는 모두 'manifest에 없음'으로 실패)
    mine = {k for k, r in meta.items() if r.get("persona_id") == manifest["persona_id"]}
    for extra in sorted(mine - known):
        add("C2 metadata", extra, False, "manifest에 없는 문서가 메타데이터에 있음")

    for doc in enabled:
        doc_id = doc["doc_id"]
        rec = meta.get(doc_id)
        # C2
        if rec is None:
            add("C2 metadata", doc_id, False, "메타데이터 없음")
            continue
        missing = [f for f in REQUIRED_META_FIELDS if f not in rec]
        nulls = [f for f in NON_NULL_META_FIELDS if rec.get(f) in (None, "")]
        bad_schema = rec.get("schema_version") != manifest["schema_version"]   # 기록 버전 = manifest 버전
        add("C2 metadata", doc_id, not (missing or nulls or bad_schema),
            "; ".join(filter(None, [missing and f"필드 없음 {missing}", nulls and f"값 없음 {nulls}",
                                    bad_schema and f"schema_version {rec.get('schema_version')}"])))
        # C3
        diff = [k for k in DESCRIPTIVE_FIELDS if rec.get(k) != doc.get(k)]
        add("C3 consistency", doc_id, not diff, f"manifest와 다른 필드 {diff}" if diff else "")
        # C4
        path = from_rel(rec["raw_path"])
        if not path.exists():
            add("C4 file", doc_id, False, f"파일 없음 {rec['raw_path']}")
            continue
        size = path.stat().st_size
        name_ok = path.stem == rec["content_hash"][:12]
        add("C4 file", doc_id, size == rec["bytes"] and name_ok,
            f"크기 {size}/{rec['bytes']}, 이름 {path.name}")
        # C5
        actual = sha256_file(path)
        add("C5 hash", doc_id, actual == rec["content_hash"],
            f"재계산 {actual[:12]}…, 기록 {rec['content_hash'][:12]}…")
        # C5 (raw_parts, 2026-12-03): 여러 파일로 된 원본의 나머지 파일도 같은 방식으로 확인
        specs = {p["part"] for p in doc.get("raw_parts") or []}
        got = {p["part"]: p for p in rec.get("raw_parts") or []}
        for part in sorted(specs):
            pr = got.get(part)
            pp = from_rel(pr["raw_path"]) if pr else None
            okp = bool(pr) and pp.exists() and pp.stem == pr["content_hash"][:12] and sha256_file(pp) == pr["content_hash"]
            add("C5 hash", f"{doc_id}#{part}", okp, f"raw_parts {pr['raw_path'] if pr else '기록 없음'}")
        # C6
        with open(path, "rb") as f:
            head = f.read(4096)
        sig_ok = check_signature(head, doc["format"])
        if doc["collection_method"] == "manual":
            # 수동 수집은 HTTP 응답이 없으므로 파일 시그니처만 확인하고, 등록 원본 경로가 남아 있는지 확인
            add("C6 format", doc_id, sig_ok and bool(rec.get("imported_from")),
                f"시그니처 {'일치' if sig_ok else '불일치'}, 수동 등록 ({rec.get('imported_from')})")
        else:
            ctype = (rec.get("http_content_type") or "").split(";")[0].strip().lower()
            add("C6 format", doc_id, sig_ok and ctype == doc["expected_content_type"],
                f"시그니처 {'일치' if sig_ok else '불일치'}, Content-Type {ctype}")

    # C7
    summary = latest_summary()
    if summary is None:
        add("C7 last_run", None, False, "수집 실행 기록 없음")
    else:
        add("C7 last_run", None, not summary.get("failures"),
            f"{summary['run_id']} ({summary['mode']}) {summary['counts']}")

    return {"checks": checks, "manifest": to_rel(manifest_path)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="수집 결과 검증")
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8). manifest 기본값을 정함")
    ap.add_argument("--manifest", type=Path, default=None, help="생략하면 --persona의 manifest")
    ap.add_argument("--inbox", action="store_true", help="수동 수집 inbox 파일 사전 점검(등록 전, 기록 파일 없음)")
    ap.add_argument("--only", nargs="+", metavar="DOC_ID", help="--inbox와 함께: 지정 문서만")
    args = ap.parse_args(argv)
    args.manifest = manifest_for(args)
    if args.inbox:
        return verify_inbox(args.manifest, args.only)

    result = verify(args.manifest)
    checks = result["checks"]
    passed = sum(c["ok"] for c in checks)
    for c in checks:
        print(f"  {'PASS' if c['ok'] else 'FAIL'}  {c['check']:<15} {c['doc_id'] or '-':<28} {c['detail']}")
    all_ok = passed == len(checks)
    print(f"검증 {'통과' if all_ok else '실패'}: {passed}/{len(checks)}")

    verify_id = new_run_id("verify")
    report = {"verify_id": verify_id, "verified_at": now_iso(), "all_passed": all_ok,
              "passed": passed, "total": len(checks), "metadata_path": to_rel(METADATA_PATH), **result}
    VERIFICATION_LOG_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_text(VERIFICATION_LOG_DIR / f"{verify_id}.json",
                      json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
