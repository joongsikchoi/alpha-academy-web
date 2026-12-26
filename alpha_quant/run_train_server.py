"""학과 서버 학습 한 번에 실행 (중식님 PC). 서버에는 파이썬 가상환경과 파일만 사용(웹·DB·Docker 없음).
실행: python run_train_server.py   → 아이디·주소·포트를 묻고, 비밀번호는 ssh가 직접 물어봄(최대 3번).
"""
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
# 학과 서버 가이드(2026-2학기): 알파 팀 = GPU 서버 서버, 계정 YOUR_ID, SSH 22
user = input("학과 서버 아이디 (그냥 Enter = YOUR_ID): ").strip() or "YOUR_ID"
host = input("학과 서버 주소 (그냥 Enter = <GPU-SERVER>): ").strip() or "<GPU-SERVER>"
port = input("SSH 포트 (그냥 Enter = 22): ").strip() or "22"
dest = f"{user}@{host}"
steps = [
    ("1/3 서버로 학습 파일 올리는 중", ["scp", "-P", port, "-r", os.path.join(here, "train"), f"{dest}:~/alpha_quant_train"]),
    ("2/3 서버에서 학습 실행 중 (수 분)", ["ssh", "-p", port, dest, "nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv; cd ~/alpha_quant_train && bash run_server.sh"]),
    ("3/3 결과 내려받는 중", ["scp", "-P", port, "-r", f"{dest}:~/alpha_quant_train/results", os.path.join(here, "results")]),
]
for msg, cmd in steps:
    print("\n==", msg, "==", flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"\n실패: {msg} (코드 {r.returncode}). 위 오류 메시지를 그대로 복사해 알려 주세요.")
print("\n완료: results 폴더가 생겼습니다.", os.path.join(here, "results"))
