#!/usr/bin/env bash
# 대가들의 논쟁 주간 자동 실행(리눅스 cron용). 결과는 draft로만 만들고, 사람이 확인 후 --approve 한다.
#   crontab -e 에 한 줄:  30 8 * * 1  bash $HOME/alpha-persona-gemini/scripts/debate/weekly.sh
#   지금 한 번 시험:        bash scripts/debate/weekly.sh            (인자는 run_debate.py에 그대로 넘김, 예: --pick-only)
# 키: cron은 ~/.bashrc를 읽지 않으므로 ~/.persona_env(권한 600)에서 읽는다. 다른 파일이면 PERSONA_ENV_FILE로 지정.
#   ~/.persona_env 예:  export GEMINI_API_KEY="..."; export NAVER_CLIENT_ID="..."; export NAVER_CLIENT_SECRET="..."
# 로그: logs/debate_<날짜>_<시각>.log (끝에 종료 코드). 0이 아니면 실패.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1
ENV_FILE="${PERSONA_ENV_FILE:-$HOME/.persona_env}"
# shellcheck disable=SC1090
[ -f "$ENV_FILE" ] && . "$ENV_FILE"
PY="${PERSONA_PYTHON:-$(command -v python3 || true)}"
mkdir -p logs
LOG="logs/debate_$(date +%Y%m%d_%H%M).log"
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
export PERSONA_RAG_EXTERNAL_LLM="${PERSONA_RAG_EXTERNAL_LLM:-all}"
{
  echo "[시작] $(date '+%F %T') $PY"
  if [ -z "$PY" ]; then echo "python3가 없습니다"; rc=1
  elif [ -z "${GEMINI_API_KEY:-}" ]; then echo "GEMINI_API_KEY가 없습니다($ENV_FILE 확인)"; rc=1
  else "$PY" -X utf8 scripts/debate/run_debate.py "$@"; rc=$?; fi
  echo "[끝] $(date '+%F %T') 종료 코드 $rc"
} >"$LOG" 2>&1
ls -1t logs/debate_*.log 2>/dev/null | tail -n +27 | xargs -r rm -f   # 로그는 최근 26개(약 반년)만
exit "${rc:-1}"
