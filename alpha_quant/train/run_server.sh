#!/usr/bin/env bash
# 학과 서버(GPU 서버) 학습 실행. 학과 가이드 준수:
#  - 가상환경 사용 금지 → 서버에 설치된 파이썬 패키지 그대로 사용 (없으면 서버관리 학생에게 설치 요청)
#  - 할당 GPU 0번 (LightGBM·로지스틱은 CPU 모델이라 GPU는 쓰지 않음)
#  - CPU 부담을 줄이려고 스레드 4개 + nice 로 짧게 실행 (3개 학습 합계 수 분), 끝나면 프로세스 자동 종료
#  - 웹·DB·Docker 사용 없음
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=4
PY=${PY:-python3}
$PY - <<'PYEOF'
import importlib, sys
missing = []
for m in ("pandas", "numpy", "pyarrow", "sklearn", "lightgbm"):
    try:
        mod = importlib.import_module(m); print(f"  {m} {getattr(mod, '__version__', '')}")
    except ImportError:
        missing.append(m)
if missing:
    sys.exit("서버에 없는 패키지: " + ", ".join(missing) + " → 서버관리 학생에게 설치 요청 후 다시 실행하세요.")
PYEOF
nice -n 10 $PY train_meta.py --threads 4 --task dennis --data dennis_meta.parquet --out results/dennis --label y
nice -n 10 $PY train_meta.py --threads 4 --task dennis --data dennis_meta.parquet --out results/dennis_cost2x --label y_2x
nice -n 10 $PY train_meta.py --threads 4 --task asness --data asness_meta.parquet --out results/asness --label y
echo "완료: results/ 폴더"
