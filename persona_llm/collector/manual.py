"""수동 수집 파일 등록.

자동 요청이 막힌 자료는 사람이 브라우저로 저장해 data/inbox/{persona}/{doc_id}.{확장자}에 둔다.
이 모듈은 그 파일을 자동 수집과 같은 방식으로 검사·해시 계산한 뒤 임시 파일로 복사한다.
(이후 저장 위치 결정과 메타데이터 기록은 자동 수집과 같은 코드(store.py, collect.py)를 쓴다.)

입력 : inbox 파일 경로, 기대 형식(html/pdf)
출력 : ImportResult (임시 복사본 경로, SHA-256, 크기, 원본 파일 수정 시각)
       또는 FetchError (빈 파일, 크기 초과, 형식 불일치)
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .fetch import CHUNK_SIZE, MAX_BYTES, FetchError, check_signature

# 사람이 저장한 파일의 상한(2026-12-02). 자동 다운로드 상한(MAX_BYTES 50MB)은 '끝없이 받는 응답'을 막는 장치라
# 이미 디스크에 있는 수동 저장 파일에는 따로 둔다. 달리오 Big Debt Crises 전체 PDF(약 72MB, 480쪽) 때문에 추가.
MAX_MANUAL_BYTES = 200 * 1024 * 1024


@dataclass
class ImportResult:
    temp_path: Path
    sha256: str
    bytes: int
    saved_at: str      # 사람이 파일을 저장한 시각(파일 수정 시각) → retrieved_at으로 사용


def import_local_file(src: Path, fmt: str, temp_dir: Path) -> ImportResult:
    size = src.stat().st_size
    if size == 0:
        raise FetchError(f"빈 파일: {src.name}")
    if size > MAX_MANUAL_BYTES:
        raise FetchError(f"파일 크기가 상한({MAX_MANUAL_BYTES} bytes)을 넘음: {src.name}")
    with open(src, "rb") as f:
        head = f.read(4096)
    if not check_signature(head, fmt):
        raise FetchError(f"파일 내용이 {fmt} 형식이 아님: {src.name}")

    saved_at = datetime.fromtimestamp(src.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    temp_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".import-", suffix=".part", dir=temp_dir)
    tmp_path = Path(tmp_name)
    h = hashlib.sha256()
    try:
        # 원본(inbox 파일)은 옮기지 않고 복사한다. 사람이 저장한 파일을 그대로 남겨 두기 위함.
        with open(src, "rb") as fin, os.fdopen(fd, "wb") as fout:
            for block in iter(lambda: fin.read(CHUNK_SIZE), b""):
                h.update(block)
                fout.write(block)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return ImportResult(temp_path=tmp_path, sha256=h.hexdigest(), bytes=size, saved_at=saved_at)
