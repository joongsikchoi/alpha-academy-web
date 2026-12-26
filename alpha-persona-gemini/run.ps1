# 윈도우용 실행기: 인자는 src\bot.py에 그대로 넘긴다.
#   .\run.ps1                                         대화 시작
#   .\run.ps1 --investor buffett "삼성전자를 버핏 방식으로 보면?"   질문 하나만
#   .\run.ps1 --dev                                   개발 모드
# API 키는 사용자 환경 변수 GEMINI_API_KEY로 둔다(이 폴더에 키를 두지 않는다).
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
# 파이썬: PERSONA_PYTHON → (있으면) 폴더 안 .venv → PATH의 python
$Venv = Join-Path $Here ".venv\Scripts\python.exe"
$Py = if ($env:PERSONA_PYTHON) { $env:PERSONA_PYTHON } elseif (Test-Path $Venv) { $Venv } else { (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $Py) {
    Write-Error "파이썬이 없습니다. Python 3.9 이상을 설치하고 pip install -r requirements.txt 하거나 PERSONA_PYTHON을 지정하세요."
}
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
# 학내 프로젝트 결정(2026-12-08): RAG 원문 발췌·카드를 Gemini에 보내는 것을 전부 허용(공개 서비스 전 재검토)
if (-not $env:PERSONA_RAG_EXTERNAL_LLM) { $env:PERSONA_RAG_EXTERNAL_LLM = "all" }
& $Py -X utf8 (Join-Path $Here "src\bot.py") @args
exit $LASTEXITCODE
