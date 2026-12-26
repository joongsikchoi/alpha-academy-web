#!/usr/bin/env bash
# 공유 서버용 실행기: 누구나 이 파일 하나로 챗봇을 띄운다. 인자는 src/bot.py에 그대로 넘긴다.
#   ./run.sh                                         대화 시작
#   ./run.sh --investor buffett "삼성전자를 버핏 방식으로 보면?"   질문 하나만
#   ./run.sh --dev                                   개발 모드(도구 호출·검사·시간 표시)
# API 키는 각자 본인 것을 환경 변수 GEMINI_API_KEY로 넣는다(이 폴더에 키를 두지 않는다).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 파이썬: PERSONA_PYTHON → (있으면) 폴더 안 .venv → 시스템 python3. 학과 서버는 가상환경 없이 시스템 python3(3.9)로 돈다.
if [ -n "${PERSONA_PYTHON:-}" ]; then PY="$PERSONA_PYTHON"
elif [ -x "$HERE/.venv/bin/python" ]; then PY="$HERE/.venv/bin/python"
else PY="$(command -v python3 || true)"; fi
if [ -z "$PY" ] || ! "$PY" -c "import sys, pandas, numpy, requests; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
  echo "파이썬(${PY:-python3})이 없거나 3.9 미만이거나 pandas·numpy·requests가 없습니다. README.md의 '설치(관리자, 한 번)'를 보세요." >&2
  exit 1
fi
if [ -z "${GEMINI_API_KEY:-}" ]; then
  echo "GEMINI_API_KEY가 없습니다. 본인 키를 넣고 다시 실행하세요:  export GEMINI_API_KEY=\"<키>\"" >&2
  exit 1
fi
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1   # 한글 입출력, 공유 폴더에 __pycache__ 안 만들기
# 학내 프로젝트 결정(2026-12-08): RAG 원문 발췌·카드를 Gemini에 보내는 것을 전부 허용(공개 서비스 전 재검토). 이미 지정했으면 그 값
export PERSONA_RAG_EXTERNAL_LLM="${PERSONA_RAG_EXTERNAL_LLM:-all}"
exec "$PY" -X utf8 "$HERE/src/bot.py" "$@"
