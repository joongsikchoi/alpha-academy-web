"""저장 구조 관리.

data/
├── manifest/{persona}_manifest.json        (사람이 작성, 코드는 읽기만 함)
├── inbox/{persona}/{doc_id}.{html|pdf}      (수동 수집: 사람이 저장한 파일, 등록 후에도 그대로 둠)
├── raw/{persona}/{doc_id}/{sha256 앞 12자리}.{html|pdf}
├── metadata/documents.jsonl                (문서별 현재 원본 정보, 한 줄에 문서 하나)
└── logs/
    ├── collection/{run_id}.jsonl           (요청·판단 단위 이벤트 로그)
    ├── collection/{run_id}_summary.json    (실행 요약)
    └── verification/{verify_id}.json       (검증 결과)

원본 파일 이름을 해시로 짓기 때문에 사이트의 파일이 바뀌어도 기존 파일을 덮어쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]      # persona_llm 폴더
DATA_DIR = ROOT / "data"
MANIFEST_DIR = DATA_DIR / "manifest"
RAW_DIR = DATA_DIR / "raw"
PARTIAL_DIR = RAW_DIR / ".partial"          # 다운로드 중인 임시 파일 위치 (정상 종료 시 비어 있음)
INBOX_DIR = DATA_DIR / "inbox"              # 수동 수집: 사람이 브라우저로 저장한 파일을 두는 곳
METADATA_PATH = DATA_DIR / "metadata" / "documents.jsonl"
COLLECTION_LOG_DIR = DATA_DIR / "logs" / "collection"
VERIFICATION_LOG_DIR = DATA_DIR / "logs" / "verification"

FILE_EXT = {"html": "html", "pdf": "pdf"}


def now_iso() -> str:
    """현재 시각을 시간대가 포함된 ISO 8601 문자열로 (예: 2026-12-01T16:30:05+09:00)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_run_id(prefix: str) -> str:
    """실행 ID. 같은 초에 두 번 실행해도 겹치지 않도록 밀리초까지 넣는다. (예: collect_20261201T162530123)"""
    now = datetime.now()
    return f"{prefix}_{now.strftime('%Y%m%dT%H%M%S')}{now.microsecond // 1000:03d}"


def to_rel(path: Path) -> str:
    """메타데이터에는 persona_llm 기준 상대 경로를 '/' 구분자로 저장한다(Windows·Linux 공통)."""
    return path.resolve().relative_to(ROOT).as_posix()


def from_rel(rel: str) -> Path:
    return ROOT / Path(rel)


def inbox_path(persona_id: str, doc_id: str, fmt: str) -> Path:
    """수동 수집 파일 위치 규칙: data/inbox/{persona}/{doc_id}.{확장자}"""
    return INBOX_DIR / persona_id / f"{doc_id}.{FILE_EXT[fmt]}"


def doc_raw_dir(persona_id: str, doc_id: str) -> Path:
    return RAW_DIR / persona_id / doc_id


def place_raw_file(temp_path: Path, persona_id: str, doc_id: str, sha256: str, fmt: str) -> tuple[Path, bool]:
    """임시 파일을 최종 위치로 옮긴다.
    반환: (최종 경로, 새로 저장했는지 여부)
    같은 해시 이름의 파일이 이미 있고 실제 해시도 같으면 임시 파일만 지운다.
    이름은 같은데 내용이 손상된 파일이면 새로 받은 파일로 교체한다.
    """
    from .fetch import sha256_file   # 순환 import를 피하려고 함수 안에서 불러옴
    dest = doc_raw_dir(persona_id, doc_id) / f"{sha256[:12]}.{FILE_EXT[fmt]}"
    if dest.exists() and sha256_file(dest) == sha256:
        temp_path.unlink(missing_ok=True)
        return dest, False
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.replace(temp_path, dest)          # 같은 디스크 안 이동이라 중간 상태 없이 한 번에 바뀜
    try:
        os.chmod(dest, 0o644)            # 임시 파일 기본 권한(0600)을 일반 파일 권한으로 (Linux 서버 대비)
    except OSError:
        pass
    return dest, True


def atomic_write_text(path: Path, text: str) -> None:
    """임시 파일에 다 쓴 뒤 교체한다. 쓰는 도중 오류가 나도 기존 파일이 깨지지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_metadata(path: Path = METADATA_PATH) -> dict[str, dict]:
    """documents.jsonl을 doc_id → 레코드 사전으로 읽는다. 파일이 없으면 빈 사전."""
    records: dict[str, dict] = {}
    if not path.exists():
        return records
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec["doc_id"] in records:
                raise ValueError(f"{path}: {line_no}번째 줄 doc_id 중복 ({rec['doc_id']})")
            records[rec["doc_id"]] = rec
    return records


def save_metadata(records: dict[str, dict], order: list[str], path: Path = METADATA_PATH) -> None:
    """manifest 순서대로 정렬해 JSONL로 저장한다(manifest에 없는 doc_id는 뒤에 붙여 보존).

    다른 투자자의 기록이 섞여 있으면(2026-12-02 공통화: 달리오 등 수집) 기존 줄 순서를 그대로 두고 새 문서만 끝에 붙인다
    — 다른 투자자의 manifest로 실행해도 기존 투자자 기록의 순서가 바뀌지 않게 함. 한 투자자만 있을 때는 이전과 같다."""
    foreign = [k for k in records if k not in order]
    personas = {r.get("persona_id") for r in records.values()}
    if foreign and len(personas) > 1:
        keys = list(records)          # load_metadata는 파일 순서를 유지하고, 새 문서는 dict 끝에 추가됨
    else:
        keys = [k for k in order if k in records] + sorted(foreign)
    text = "".join(json.dumps(records[k], ensure_ascii=False) + "\n" for k in keys)
    atomic_write_text(path, text)


class RunLog:
    """수집 실행 한 번의 이벤트 로그(JSONL)와 요약(JSON)을 기록한다."""

    def __init__(self, run_id: str, log_dir: Path = COLLECTION_LOG_DIR):
        log_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.path = log_dir / f"{run_id}.jsonl"
        self.summary_path = log_dir / f"{run_id}_summary.json"
        self.events: list[dict] = []

    def event(self, **fields) -> dict:
        rec = {"timestamp": now_iso(), "run_id": self.run_id, **fields}
        self.events.append(rec)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def write_summary(self, summary: dict) -> None:
        atomic_write_text(self.summary_path, json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
