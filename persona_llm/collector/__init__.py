"""원천 자료 수집 패키지.

manifest(수집 대상 목록)에 적힌 문서만 순차적으로 내려받고,
원본 파일·메타데이터·수집 로그를 저장한 뒤 검증한다.

모듈 구성
- manifest.py : manifest 읽기와 검증
- fetch.py    : HTTP 요청(재시도, 조건부 요청), 스트리밍 저장과 SHA-256 계산
- store.py    : 저장 경로, 메타데이터(JSONL), 수집 로그
- collect.py  : 실행 진입점. 위 모듈을 순서대로 호출
- verify.py   : 수집 결과 검증 진입점
"""

SCHEMA_VERSION = "1.1"          # 새로 만드는 manifest의 버전 (2026-12-02 스키마 1.1, 결정 021)
SUPPORTED_SCHEMA_VERSIONS = ("1.1",)   # 2026-12-04 C5: 버핏 manifest·기록도 1.1로 올림(1.0 호환 분기 제거, 인덱스·Chunk는 그대로)
USER_AGENT = "persona-llm-research-collector/0.1 (non-commercial educational research)"
