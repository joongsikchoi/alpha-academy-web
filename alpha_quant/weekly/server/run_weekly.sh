#!/usr/bin/env bash
# 학과 서버(GPU 서버) 주간 배치: 과거 데이터 비교분석 + 이번 주 점수 계산.
# 학과 가이드 준수: 가상환경 없음(설치된 pandas·numpy·pyarrow만 사용, lightgbm 불필요),
# CPU 4개 이내 + nice, 웹·DB·Docker 없음, 끝나면 프로세스 자동 종료.
set -euo pipefail
cd "$(dirname "$0")/.."
export QUANT_WORKERS=4 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4
export CUDA_VISIBLE_DEVICES=""   # 데니스 딥러닝 추론은 CPU로 충분(GPU 안 씀)
# 학과 서버 torch 는 nvidia 라이브러리 경로가 있어야 읽힌다
for d in /usr/local/lib/python3*/site-packages/nvidia/*/lib /usr/local/lib64/python3*/site-packages/nvidia/*/lib; do [ -d "$d" ] && LD_LIBRARY_PATH="$d:${LD_LIBRARY_PATH:-}"; done; export LD_LIBRARY_PATH
PY=${PY:-python3}
$PY -c "import pandas, numpy, pyarrow; print('패키지 확인 ok')"
mkdir -p data/processed reports
T0=$(date +%s)
echo "[1/4] 데니스 규칙 백테스트 + 라벨 생성"; nice -n 10 $PY src/build_dennis.py
echo "[2/4] 데니스 성과 요약";              nice -n 10 $PY src/dennis_report.py
echo "[3/4] 애스니스 팩터 백테스트 + 이번 달 특징"; nice -n 10 $PY src/asness.py
echo "[4/4] 이번 주 점수 계산";              nice -n 10 $PY server/weekly_score.py
echo "완료: $(( $(date +%s) - T0 ))초"
