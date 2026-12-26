"""HTTP 다운로드.

입력 : URL, 기대 형식(html/pdf), 저장할 임시 폴더, (갱신 확인 시) 이전 Last-Modified/ETag
처리 : GET 요청 → 재시도(네트워크 오류·5xx·429) → 응답을 임시 파일에 나눠 쓰면서 SHA-256 계산
       → 상태 코드·Content-Type·크기·파일 시그니처 검사
출력 : FetchResult (임시 파일 경로, 해시, 크기, 응답 헤더 정보)
       또는 FetchError (실패 이유가 담긴 예외)

이 모듈은 '받아서 검사'까지만 하고, 최종 저장 위치 결정은 store.py가 한다.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

import requests

from . import USER_AGENT
from .manifest import host_allowed

TIMEOUT_SECONDS = 30            # 연결·응답 대기 시간
MAX_RETRIES = 3                 # 첫 시도 이후 재시도 횟수 (총 4회까지 시도)
BACKOFF_SECONDS = (2, 4, 8)     # 재시도 전 대기 시간 (점점 늘림)
MAX_BYTES = 50 * 1024 * 1024    # 50MB 초과 파일은 비정상으로 간주
CHUNK_SIZE = 64 * 1024
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
REDIRECT_STATUS = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 5


class FetchError(Exception):
    def __init__(self, message: str, http_status: Optional[int] = None, attempts: int = 0):
        super().__init__(message)
        self.http_status = http_status
        self.attempts = attempts


@dataclass
class FetchResult:
    not_modified: bool              # True면 서버가 304(변경 없음)를 돌려줌 → 파일 없음
    temp_path: Optional[Path]
    sha256: Optional[str]
    bytes: Optional[int]
    final_url: str
    http_status: int
    content_type: Optional[str]
    last_modified: Optional[str]
    etag: Optional[str]
    attempts: int


def make_session() -> requests.Session:
    """모든 요청에 같은 User-Agent를 쓰는 세션. 개인 정보는 넣지 않는다."""
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT})
    return s


def sha256_file(path: Path) -> str:
    """파일을 조금씩 읽어 SHA-256을 계산한다(큰 파일도 메모리를 적게 씀)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(block)
    return h.hexdigest()


def check_signature(head: bytes, fmt: str) -> bool:
    """파일 앞부분으로 실제 형식을 확인한다.
    PDF는 '%PDF-'로 시작해야 하고, HTML은 앞부분에 html/pre/doctype 태그가 있어야 한다.
    (Content-Type 헤더만 믿으면 오류 페이지를 정상 파일로 착각할 수 있기 때문)
    """
    if fmt == "pdf":
        return head.lstrip().startswith(b"%PDF-")
    if fmt == "html":
        low = head[:4096].lower()
        return any(tag in low for tag in (b"<html", b"<!doctype html", b"<pre", b"<body"))
    return False


def _request_with_retry(session, method, url, headers) -> tuple[requests.Response, int]:
    """요청을 보내고, 일시적 오류면 대기 후 재시도한다.
    - 재시도 대상: 연결 오류, 타임아웃, 429, 5xx
    - 재시도하지 않음: 404 같은 4xx (다시 보내도 결과가 같으므로)
    반환: (응답, 시도 횟수)
    """
    last_error = None
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            resp = session.request(method, url, headers=headers, timeout=TIMEOUT_SECONDS,
                                   stream=True, allow_redirects=False)
            if resp.status_code in RETRYABLE_STATUS and attempt <= MAX_RETRIES:
                resp.close()
                last_error = f"HTTP {resp.status_code}"
                time.sleep(BACKOFF_SECONDS[attempt - 1])
                continue
            return resp, attempt
        except (requests.ConnectionError, requests.Timeout) as e:
            last_error = f"{type(e).__name__}: {e}"
            if attempt <= MAX_RETRIES:
                time.sleep(BACKOFF_SECONDS[attempt - 1])
                continue
    raise FetchError(f"재시도 후에도 실패 ({last_error})", attempts=MAX_RETRIES + 1)


def _request_safe(session, method, url, headers, allowed_domains) -> tuple[requests.Response, int]:
    """리다이렉트를 직접 따라가면서, 이동할 주소가 허용 도메인 안에 있는지 '요청 전에' 확인한다.
    (requests의 자동 리다이렉트를 쓰면 허용되지 않은 도메인에도 일단 요청이 나간 뒤에야 알 수 있음)
    반환: (최종 응답, 총 시도 횟수)
    """
    total_attempts = 0
    for _ in range(MAX_REDIRECTS + 1):
        resp, attempts = _request_with_retry(session, method, url, headers)
        total_attempts += attempts
        if resp.status_code not in REDIRECT_STATUS:
            return resp, total_attempts
        location = resp.headers.get("Location")
        resp.close()
        if not location:
            raise FetchError("리다이렉트 응답에 Location 없음", resp.status_code, total_attempts)
        url = urljoin(url, location)
        if not host_allowed(url, allowed_domains):
            raise FetchError(f"허용되지 않은 도메인으로 리다이렉트됨(요청하지 않음): {url}",
                             resp.status_code, total_attempts)
    raise FetchError(f"리다이렉트가 {MAX_REDIRECTS}회를 넘음", None, total_attempts)


def head(session, url: str, allowed_domains: list[str]) -> dict:
    """dry-run용 HEAD 요청. 파일 본문은 받지 않는다."""
    resp, _ = _request_safe(session, "HEAD", url, {}, allowed_domains)
    resp.close()
    return {
        "http_status": resp.status_code,
        "final_url": resp.url,
        "content_type": resp.headers.get("Content-Type"),
        "content_length": resp.headers.get("Content-Length"),
        "last_modified": resp.headers.get("Last-Modified"),
    }


def fetch(session, url: str, fmt: str, expected_content_type: str, temp_dir: Path,
          allowed_domains: list[str], if_modified_since: Optional[str] = None,
          if_none_match: Optional[str] = None) -> FetchResult:
    """URL을 내려받아 임시 파일로 저장하고 검사한다.

    if_modified_since / if_none_match를 주면 '조건부 요청'이 된다.
    서버는 파일이 그 뒤로 바뀌지 않았으면 본문 없이 304를 돌려주므로,
    갱신 확인(--refresh) 때 같은 파일을 다시 받지 않아도 된다.
    """
    headers = {}
    if if_modified_since:
        headers["If-Modified-Since"] = if_modified_since
    if if_none_match:
        headers["If-None-Match"] = if_none_match

    resp, attempts = _request_safe(session, "GET", url, headers, allowed_domains)
    try:
        info = dict(
            final_url=resp.url, http_status=resp.status_code,
            content_type=resp.headers.get("Content-Type"),
            last_modified=resp.headers.get("Last-Modified"),
            etag=resp.headers.get("ETag"), attempts=attempts,
        )
        if resp.status_code == 304:
            return FetchResult(not_modified=True, temp_path=None, sha256=None, bytes=None, **info)
        if resp.status_code != 200:
            raise FetchError(f"HTTP {resp.status_code}", http_status=resp.status_code, attempts=attempts)

        ctype = (info["content_type"] or "").split(";")[0].strip().lower()
        if ctype != expected_content_type:
            raise FetchError(f"Content-Type 불일치: 기대 {expected_content_type}, 실제 {ctype or '없음'}",
                             http_status=200, attempts=attempts)

        # 같은 폴더에 임시 파일을 만들어야 나중에 os.replace로 한 번에(원자적으로) 옮길 수 있다.
        temp_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".download-", suffix=".part", dir=temp_dir)
        tmp_path = Path(tmp_name)
        h = hashlib.sha256()
        size = 0
        head_bytes = b""
        try:
            with os.fdopen(fd, "wb") as out:
                for block in resp.iter_content(CHUNK_SIZE):
                    if not block:
                        continue
                    size += len(block)
                    if size > MAX_BYTES:
                        raise FetchError(f"파일 크기가 상한({MAX_BYTES} bytes)을 넘음", 200, attempts)
                    if len(head_bytes) < 4096:
                        head_bytes += block[: 4096 - len(head_bytes)]
                    h.update(block)
                    out.write(block)
            if size == 0:
                raise FetchError("빈 파일", 200, attempts)
            if not check_signature(head_bytes, fmt):
                raise FetchError(f"파일 내용이 {fmt} 형식이 아님", 200, attempts)
        except BaseException:
            tmp_path.unlink(missing_ok=True)   # 실패하면 반쯤 받은 파일을 남기지 않는다
            raise
        return FetchResult(not_modified=False, temp_path=tmp_path, sha256=h.hexdigest(), bytes=size, **info)
    finally:
        resp.close()
