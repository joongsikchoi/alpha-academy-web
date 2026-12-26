"""manifest 읽기와 검증.

입력 : data/manifest/{persona}_manifest.json
출력 : 검증을 통과한 manifest(dict). 문제가 있으면 ManifestError를 발생시켜
       다운로드를 시작하지 않는다.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

from . import SUPPORTED_SCHEMA_VERSIONS

REQUIRED_DOC_FIELDS = [
    "doc_id", "persona_id", "source_type", "doc_type", "title", "author",
    "source_url", "format", "expected_content_type", "language", "enabled",
    "collection_method",
]
# 값이 null이어도 되지만 키는 반드시 있어야 하는 필드 (누락과 '미확인(null)'을 구분하기 위함)
NULLABLE_DOC_FIELDS = [
    "fiscal_year", "published_at", "available_at", "source_page_url",
    "version_label", "notes", "collection_method_reason",
]
# 스키마 1.1 (결정 021): 값 목록. 2026-12-04부터 모든 manifest가 1.1(버핏 포함)
DOC_TYPES_1_1 = {"shareholder_letter", "owners_manual", "letter", "essay", "book", "transcript", "interview",
                 "report", "regulatory_filing", "research_paper"}   # research_paper: 공저 학술 논문(2026-12-05, 애스니스)
SOURCE_TYPES_1_1 = {"PUBLIC_STATEMENT", "REGULATORY_FILING"}
ATTRIBUTIONS = {"self", "other_person", "institution", "interviewer", "third_party", "unknown"}
# 결정 022 (2026-12-03): 원 출간·재게시·내용 출처·이용 조건 선택 필드(1.1 manifest에서만 검사, 없어도 됨)
CONTENT_ORIGINS = {"new", "original_excerpt", "mixed", "unknown"}
DATE_STATUSES = {"verified", "unverified"}
AVAILABILITIES = {"official_free_public", "public_record", "public_third_party", "unverified"}
USAGE_PERMISSIONS = {"permitted", "conditional", "not_permitted", "unverified"}   # usage_terms.json legacy_usage_permission 값
MOVED_TO_USAGE_TERMS = ("availability", "availability_note", "usage_permission", "usage_permission_note")
# 결정 023 (2026-12-03): 날짜별 출처 종류(dates)와 발언 주체의 기관 맥락(on_behalf_of·author_role·context_basis)
DATE_KINDS = {"original_published", "republished", "platform_posted", "filed", "signed", "written", "pdf_metadata",
              "covers_period"}            # covers_period(글이 다루는 과거 시점): 공개일 계열이 아님(C3, 2026-12-04)
# C3 (2026-12-04): dates[]가 날짜의 원천. published_at·original_published_at·republished_at은 dates[]의 값을 옮겨 적은
# 요약이며, 아래 규칙으로 dates[]와 어긋나지 않는지 검사한다(새 값은 dates[]에 먼저 기록).
PUBLIC_DATE_KINDS = {"original_published", "republished", "platform_posted", "filed"}
ORIGINAL_DATE_KINDS = {"original_published", "written"}          # original_published_at의 근거가 될 수 있는 종류
REPUBLISHED_DATE_KINDS = {"republished", "signed", "filed", "platform_posted"}
DATE_SOURCES = {"official_web", "substack", "sec", "body_text", "pdf_metadata",
                "web_archive", "third_party_web"}   # 2026-12-04: Wayback 사본 시각·재게시 사이트 표기(12/4 팀 결정: 재게시본·Wayback 자동 수집 허용)
# 2026-12-04 provenance: 공식 배포처가 아닌 사본(Wayback·재게시·제3자 녹취)의 원저자·원 발표·재게시 출처·원본 대조 여부
COPY_KINDS = {"original", "web_archive_snapshot", "third_party_republication", "third_party_transcript"}
ORIGINAL_CHECKS = {"verified_against_original", "not_verified", "original_unavailable"}
PROVENANCE_REQUIRED = ("copy_kind", "original_author", "original_outlet", "original_published", "original_check",
                       "original_check_note")
CONTENT_MATCHES = {"pending", "same", "different"}
DOC_USES = {"rag", "profile", "compare_only"}   # profile·compare_only = 인덱싱하지 않음(프로필 메타데이터 / 대조용)
PARTIAL_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")      # 'YYYY', 'YYYY-MM', 'YYYY-MM-DD' (확인된 정밀도까지만)
COLLECTION_METHODS = {"auto", "manual"}   # auto: 코드가 다운로드 / manual: 사람이 저장한 파일을 등록
FORMAT_CONTENT_TYPES = {"html": "text/html", "pdf": "application/pdf"}
DOC_ID_PATTERN = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)+$")
# 로컬 모의 서버 테스트에서만 http를 허용하는 호스트
LOCAL_TEST_HOSTS = {"127.0.0.1", "localhost"}


class ManifestError(Exception):
    """manifest가 규칙에 맞지 않을 때 발생. 메시지에 모든 문제를 모아서 보여준다."""


def host_allowed(url: str, allowed_domains: list[str]) -> bool:
    """URL의 호스트가 허용 도메인 자체이거나 그 하위 도메인인지 확인한다.
    예: allowed_domains=['berkshirehathaway.com'] 이면
        www.berkshirehathaway.com (허용), evil-berkshirehathaway.com (거부)
    """
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in allowed_domains)


def _check_date(value, field: str, doc_id: str, errors: list[str]) -> None:
    """published_at은 YYYY-MM-DD, available_at은 시간대가 있는 ISO 8601 일시(또는 날짜)."""
    if value is None:
        return
    try:
        if field == "published_at":
            date.fromisoformat(value)
        else:
            datetime.fromisoformat(value)
    except (TypeError, ValueError):
        errors.append(f"{doc_id}: {field} 형식 오류 ({value!r})")


def _check_provenance(doc: dict, doc_id: str, errors: list[str]) -> None:
    """결정 022 선택 필드 검사. 날짜는 확인된 정밀도까지만(YYYY / YYYY-MM / YYYY-MM-DD)."""
    for f in ("original_published_at", "republished_at"):
        v = doc.get(f)
        if v is not None and not (isinstance(v, str) and PARTIAL_DATE.match(v)):
            errors.append(f"{doc_id}: {f} 형식 오류 ({v!r}, YYYY·YYYY-MM·YYYY-MM-DD)")
    checks = (("content_origin", CONTENT_ORIGINS), ("date_status", DATE_STATUSES))
    for f in MOVED_TO_USAGE_TERMS:          # C4: 이용 조건·접근 가능성은 usage_terms.json 한 곳에서만 관리
        if f in doc:
            errors.append(f"{doc_id}: {f}는 data/manifest/usage_terms.json(access·legacy_usage_permission)에 기록")
    for f, allowed in checks:
        if doc.get(f) is not None and doc[f] not in allowed:
            errors.append(f"{doc_id}: {f} {doc[f]!r}은 값 목록 {sorted(allowed)}에 없음")
    if (doc.get("original_published_at") or doc.get("republished_at")) and doc.get("date_status") != "verified":
        errors.append(f"{doc_id}: 원 출간·재게시일을 채우려면 date_status=verified(확인된 날짜만 기록)")
    blocks = doc.get("content_origin_blocks")
    if blocks is not None:
        if doc.get("content_origin") != "mixed":
            errors.append(f"{doc_id}: content_origin_blocks는 content_origin=mixed일 때만")
        for b in blocks:
            if b.get("origin") not in CONTENT_ORIGINS or not {"extract_hash", "char_start", "char_end"} <= set(b):
                errors.append(f"{doc_id}: content_origin_blocks 항목 오류 {b.get('blocks')}")
    for part in doc.get("attribution_parts") or []:
        if part.get("attribution") not in ATTRIBUTIONS:
            errors.append(f"{doc_id}: attribution_parts 값 오류 {part.get('attribution')!r}")
    _check_dates_and_capacity(doc, doc_id, errors)
    _check_dates_consistency(doc, doc_id, errors)
    _check_copy_provenance(doc, doc_id, errors)


def _check_copy_provenance(doc: dict, doc_id: str, errors: list[str]) -> None:
    """provenance(선택): {copy_kind, original_author, original_outlet, original_published(YYYY[-MM[-DD]] 또는 null),
    original_check, original_check_note, republisher, republished_url, snapshot_at}. copy_kind가 original이 아니면
    republisher·republished_url도 채운다. 원본 대조를 못 했으면 original_check=not_verified(사실로 확정하지 않음)."""
    pv = doc.get("provenance")
    if pv is None:
        return
    miss = [k for k in PROVENANCE_REQUIRED if k not in pv]
    if pv.get("copy_kind") not in (None, "original"):
        miss += [k for k in ("republisher", "republished_url") if not pv.get(k)]
    if miss:
        errors.append(f"{doc_id}: provenance 누락 {miss}")
    if pv.get("copy_kind") not in COPY_KINDS:
        errors.append(f"{doc_id}: provenance.copy_kind {pv.get('copy_kind')!r}은 값 목록 {sorted(COPY_KINDS)}에 없음")
    if pv.get("original_check") not in ORIGINAL_CHECKS:
        errors.append(f"{doc_id}: provenance.original_check {pv.get('original_check')!r}은 값 목록 {sorted(ORIGINAL_CHECKS)}에 없음")
    v = pv.get("original_published")
    if v is not None and not (isinstance(v, str) and PARTIAL_DATE.match(v)):
        errors.append(f"{doc_id}: provenance.original_published 형식 오류 ({v!r})")


def _check_dates_consistency(doc: dict, doc_id: str, errors: list[str]) -> None:
    """C3: dates[]가 있는 문서는 요약 필드가 dates[] 값과 맞아야 한다(같거나, 요약이 더 낮은 정밀도의 앞부분).
    - published_at: dates[]의 공개 계열(PUBLIC_DATE_KINDS) 값 중 하나(covers_period·signed·written은 공개일이 될 수 없음)
    - original_published_at / republished_at: 확인된(verified) 해당 종류 값 중 하나와 일치(정밀도 낮춤 허용)."""
    dates = doc.get("dates")
    if not dates:
        return

    def match(v, kinds, verified_only):
        return any(d.get("value") and d.get("kind") in kinds and (d.get("status") == "verified" or not verified_only)
                   and (d["value"] == v or d["value"].startswith(v + "-")) for d in dates)
    pub = doc.get("published_at")
    if pub and not any(d.get("value") == pub and d.get("kind") in PUBLIC_DATE_KINDS for d in dates):
        errors.append(f"{doc_id}: published_at {pub}이 dates[]의 공개 계열 날짜에 없음(dates[]가 원천)")
    if doc.get("original_published_at") and not match(doc["original_published_at"], ORIGINAL_DATE_KINDS, True):
        errors.append(f"{doc_id}: original_published_at이 dates[]의 확인된 original_published·written 값과 맞지 않음")
    if doc.get("republished_at") and not match(doc["republished_at"], REPUBLISHED_DATE_KINDS, True):
        errors.append(f"{doc_id}: republished_at이 dates[]의 확인된 republished·signed·filed·platform_posted 값과 맞지 않음")


def _check_dates_and_capacity(doc: dict, doc_id: str, errors: list[str]) -> None:
    """결정 023 선택 필드 검사.
    dates: [{value, kind, source, basis, status, (of, url, content_match)}] — 값은 확인된 정밀도까지, 미확인은 value=null·status=unverified.
    on_behalf_of / author_role: 문자열 또는 null. author_role은 원문 서명란의 직함만(근거는 context_basis).
    on_behalf_of를 채우면 context_basis(원문 근거)가 있어야 함."""
    for i, d in enumerate(doc.get("dates") or []):
        where = f"{doc_id}: dates[{i}]"
        if d.get("kind") not in DATE_KINDS:
            errors.append(f"{where} kind {d.get('kind')!r}은 값 목록 {sorted(DATE_KINDS)}에 없음")
        if d.get("source") not in DATE_SOURCES:
            errors.append(f"{where} source {d.get('source')!r}은 값 목록 {sorted(DATE_SOURCES)}에 없음")
        v = d.get("value")
        if v is not None and not (isinstance(v, str) and PARTIAL_DATE.match(v)):
            errors.append(f"{where} value 형식 오류 ({v!r})")
        if d.get("status") not in DATE_STATUSES or (v is None and d.get("status") == "verified"):
            errors.append(f"{where} status는 verified/unverified이고, value가 null이면 unverified")
        if not d.get("basis"):
            errors.append(f"{where} basis(근거)가 비어 있음")
        if d.get("content_match") is not None and d["content_match"] not in CONTENT_MATCHES:
            errors.append(f"{where} content_match {d['content_match']!r}은 값 목록 {sorted(CONTENT_MATCHES)}에 없음")
    for f in ("on_behalf_of", "author_role"):
        if doc.get(f) is not None and not isinstance(doc[f], str):
            errors.append(f"{doc_id}: {f}는 문자열 또는 null")
    if doc.get("use") is not None and doc["use"] not in DOC_USES:
        errors.append(f"{doc_id}: use {doc['use']!r}은 값 목록 {sorted(DOC_USES)}에 없음")
    if doc.get("use") in ("profile", "compare_only") and doc.get("enabled"):
        errors.append(f"{doc_id}: use={doc['use']} 문서는 인덱싱 대상이 아니므로 enabled=false")
    if doc.get("on_behalf_of") and not doc.get("context_basis"):
        errors.append(f"{doc_id}: on_behalf_of를 채우려면 context_basis(원문 근거)가 필요")
    # 2026-12-03: 여러 파일로 된 원본(SEC 공시 본문 + 첨부 서한). 주 파일은 doc_id.확장자, 나머지는 raw_parts
    parts = doc.get("raw_parts")
    if parts is not None:
        names = [p.get("part") for p in parts] if isinstance(parts, list) else []
        if not names or len(set(names)) != len(names) or not all(isinstance(n, str) and n for n in names):
            errors.append(f"{doc_id}: raw_parts는 part 이름이 겹치지 않는 목록")
        for p in parts if isinstance(parts, list) else []:
            f = p.get("file") or ""
            if not (f.startswith(doc_id + "_") and f.endswith("." + doc.get("format", ""))) or "/" in f or "\\" in f:
                errors.append(f"{doc_id}: raw_parts file {f!r}은 '{doc_id}_….{doc.get('format')}' 형식의 inbox 파일 이름")


def validate_manifest(data: dict) -> None:
    errors: list[str] = []
    version = data.get("schema_version")
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"schema_version이 {SUPPORTED_SCHEMA_VERSIONS} 중 하나가 아님: {version!r}")
    allowed = data.get("allowed_domains")
    if not allowed or not isinstance(allowed, list):
        errors.append("allowed_domains가 비어 있음")
        allowed = []
    docs = data.get("documents")
    if not docs or not isinstance(docs, list):
        raise ManifestError("documents가 비어 있음")

    seen: set[str] = set()
    for i, doc in enumerate(docs):
        doc_id = doc.get("doc_id", f"<{i}번째 문서>")
        for f in REQUIRED_DOC_FIELDS:
            if doc.get(f) in (None, ""):
                errors.append(f"{doc_id}: 필수 필드 {f} 누락")
        for f in NULLABLE_DOC_FIELDS:
            if f not in doc:
                errors.append(f"{doc_id}: 필드 {f} 없음 (값을 모르면 null로 적어야 함)")
        if doc_id in seen:
            errors.append(f"{doc_id}: doc_id 중복")
        seen.add(doc_id)
        if isinstance(doc.get("doc_id"), str) and not DOC_ID_PATTERN.match(doc["doc_id"]):
            errors.append(f"{doc_id}: doc_id는 소문자·숫자·밑줄만 사용")
        if doc.get("persona_id") != data.get("persona_id"):
            errors.append(f"{doc_id}: persona_id가 manifest와 다름")

        url = doc.get("source_url") or ""
        parsed = urlparse(url)
        is_local_test = parsed.hostname in LOCAL_TEST_HOSTS
        if parsed.scheme != "https" and not is_local_test:
            errors.append(f"{doc_id}: source_url은 https여야 함")
        if not host_allowed(url, allowed):
            errors.append(f"{doc_id}: source_url 도메인이 allowed_domains에 없음 ({parsed.hostname})")

        fmt = doc.get("format")
        if fmt not in FORMAT_CONTENT_TYPES:
            errors.append(f"{doc_id}: 지원하지 않는 format {fmt!r}")
        elif doc.get("expected_content_type") != FORMAT_CONTENT_TYPES[fmt]:
            errors.append(f"{doc_id}: format과 expected_content_type 불일치")
        method = doc.get("collection_method")
        if method not in COLLECTION_METHODS:
            errors.append(f"{doc_id}: collection_method는 auto 또는 manual ({method!r})")
        if method == "manual" and not doc.get("collection_method_reason"):
            errors.append(f"{doc_id}: 수동 수집은 collection_method_reason(수동으로 바꾼 이유)이 필요함")
        if not isinstance(doc.get("enabled"), bool):
            errors.append(f"{doc_id}: enabled는 true/false")
        fy = doc.get("fiscal_year")
        if fy is not None and not (isinstance(fy, int) and 1900 <= fy <= 2100):
            errors.append(f"{doc_id}: fiscal_year 값 오류 ({fy!r})")
        if doc.get("doc_type") not in DOC_TYPES_1_1:
            errors.append(f"{doc_id}: doc_type {doc.get('doc_type')!r}은 1.1 값 목록에 없음")
        if doc.get("source_type") not in SOURCE_TYPES_1_1:
            errors.append(f"{doc_id}: source_type {doc.get('source_type')!r}은 1.1 값 목록에 없음")
        if doc.get("attribution") is not None and doc["attribution"] not in ATTRIBUTIONS:
            errors.append(f"{doc_id}: attribution {doc['attribution']!r}은 값 목록에 없음")
        _check_provenance(doc, doc_id, errors)
        _check_date(doc.get("published_at"), "published_at", doc_id, errors)
        _check_date(doc.get("available_at"), "available_at", doc_id, errors)

    if errors:
        raise ManifestError("manifest 검증 실패:\n  - " + "\n  - ".join(errors))


def persona_paths(persona_id: str) -> dict:
    """config/personas.json의 투자자 항목에서 manifest·추출 규칙 경로(persona_llm 기준 절대 경로).
    collector는 retrieval 패키지를 쓰지 않으므로 설정 파일을 직접 읽는다."""
    root = Path(__file__).resolve().parents[1]
    with open(root / "config" / "personas.json", encoding="utf-8") as f:
        personas = json.load(f)["personas"]
    if persona_id not in personas:
        raise ManifestError(f"config/personas.json에 없는 투자자: {persona_id}")
    p = personas[persona_id]
    return {"manifest": root / p["manifest"],
            "extract_rules": (root / p["extract_rules"]) if p.get("extract_rules") else None}


def load_extract_rules(persona_id: str) -> dict:
    """투자자 추출 규칙 파일(없으면 빈 dict). inbox 점검의 투자자별 값(인코딩·제목 연도·참고 단어)을 여기서 읽는다."""
    p = persona_paths(persona_id)["extract_rules"]
    if p is None or not p.exists():
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def load_manifest(path: Path) -> dict:
    """manifest 파일을 UTF-8로 읽고 검증한다. (Windows 기본 인코딩 cp949 문제를 피하려고 인코딩을 명시)"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    validate_manifest(data)
    return data
