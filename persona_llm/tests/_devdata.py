"""개발 자료가 있어야 하는 테스트 표시 (2026-12-04, GitHub 공유본 준비).

공유본에는 원문·추출본·카드 명세·평가셋·manifest가 없으므로(README '별도 자료'), 그 파일을 읽는 테스트는
해당 경로가 없을 때 건너뛴다. 개발 폴더에서는 모두 있으므로 전부 실행된다."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def needs(*rel_paths: str):
    missing = [p for p in rel_paths if not (ROOT / p).exists()]
    return unittest.skipIf(bool(missing), "개발 자료 없음(공유본에서는 건너뜀): " + ", ".join(missing))
