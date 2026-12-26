#!/usr/bin/env bash
# 학과 서버(GPU 서버) 딥러닝 비교 학습. 백그라운드(nohup)로 실행되어 PC를 꺼도 계속 돈다.
# 가이드 준수: 가상환경 없음(서버의 torch 2.8 사용), 할당 GPU 0번, CPU 스레드 4개 + nice, 끝나면 프로세스 자동 종료.
set -uo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
# 서버 torch(lib64)가 nvidia 라이브러리(lib 쪽에 설치됨)를 못 찾는 문제 → 경로만 알려 줌 (설치·가상환경 없음)
for d in /usr/local/lib/python3*/site-packages/nvidia/*/lib /usr/local/lib64/python3*/site-packages/nvidia/*/lib; do
  [ -d "$d" ] && LD_LIBRARY_PATH="$d:${LD_LIBRARY_PATH:-}"
done
export LD_LIBRARY_PATH
echo "시작: $(date '+%F %T')"
nvidia-smi --query-gpu=index,name,utilization.gpu,memory.used,memory.total --format=csv || true
python3 -c "import torch, sklearn, pandas, pyarrow; print('torch', torch.__version__, 'GPU 사용 가능:', torch.cuda.is_available())" || { echo "패키지 없음"; echo FAIL > done.flag; exit 1; }
rm -f done.flag results_deep/*/seq_cache.npz
for t in dennis asness; do
  echo "== $t =="
  nice -n 10 python3 train_deep.py --task $t --threads 4 || { echo FAIL > done.flag; exit 1; }
done
echo "끝: $(date '+%F %T')"
echo DONE > done.flag
