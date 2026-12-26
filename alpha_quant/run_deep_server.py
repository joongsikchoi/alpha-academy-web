r"""딥러닝 비교 학습을 학과 서버에서 백그라운드로 돌리기 (중식님 PC).

실행:  cd $HOME\Documents\alpha_quant
       .\.venv\Scripts\python.exe run_deep_server.py
메뉴
  1 = 시작: 파일 올리고 서버에서 백그라운드 실행 (그 뒤 PC를 꺼도 서버가 계속 학습)
  2 = 상태 확인: 서버 로그 마지막 부분 보기
  3 = 결과 받기: 끝났으면 results_deep 폴더를 PC로 가져오기
서버 비밀번호는 ssh/scp 가 직접 물어봅니다. 채팅이나 파일에 적지 마세요.
"""
import os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "alpha_quant_deep")
R = "~/alpha_quant_deep"


def prepare():
    raw = os.path.join(HERE, "alpha_quant_weekly", "data", "raw")
    parts = sorted(f for f in os.listdir(raw) if f.startswith("prices.parquet.part"))
    if not os.path.exists(os.path.join(raw, "prices.parquet")) and parts:  # 주간 배치 전이면 조각을 합침
        with open(os.path.join(raw, "prices.parquet"), "wb") as out:
            for f in parts:
                with open(os.path.join(raw, f), "rb") as s_:
                    shutil.copyfileobj(s_, out)
        for f in parts:
            os.remove(os.path.join(raw, f))
    src = {
        "dennis_meta.parquet": os.path.join(HERE, "train", "dennis_meta.parquet"),
        "asness_meta.parquet": os.path.join(HERE, "train", "asness_meta.parquet"),
        "prices.parquet": os.path.join(HERE, "alpha_quant_weekly", "data", "raw", "prices.parquet"),
        "index.parquet": os.path.join(HERE, "alpha_quant_weekly", "data", "raw", "index.parquet"),
        os.path.join("lgbm_metrics", "dennis.csv"): os.path.join(HERE, "results_pc", "dennis", "metrics_by_fold.csv"),
        os.path.join("lgbm_metrics", "asness.csv"): os.path.join(HERE, "results_pc", "asness", "metrics_by_fold.csv"),
    }
    os.makedirs(os.path.join(D, "lgbm_metrics"), exist_ok=True)
    for dst, s in src.items():
        if not os.path.exists(s):
            sys.exit(f"파일이 없습니다: {s}")
        shutil.copy(s, os.path.join(D, dst))


def run(msg, cmd):
    print("\n==", msg, "==", flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"\n실패: {msg} (코드 {r.returncode}). 위 오류 메시지를 그대로 복사해 알려 주세요.")


if __name__ == "__main__":
    choice = input("1 = 시작, 2 = 상태 확인, 3 = 결과 받기 : ").strip()
    user = input("학과 서버 아이디 (그냥 Enter = YOUR_ID): ").strip() or "YOUR_ID"
    host = input("학과 서버 주소 (그냥 Enter = <GPU-SERVER>): ").strip() or "<GPU-SERVER>"
    dest = f"{user}@{host}"
    if choice == "1":
        prepare()
        run("1/2 서버로 올리는 중 (약 130MB)", ["scp", "-r", D, f"{dest}:~/"])
        run("2/2 서버에서 백그라운드 시작", ["ssh", dest,
            f"cd {R} && nohup bash run_deep.sh > run.log 2>&1 < /dev/null & sleep 20; tail -n 15 {R}/run.log"])
        print("\n시작했습니다. 이제 PC를 꺼도 서버에서 계속 학습합니다. 나중에 2번(상태)·3번(결과)으로 확인하세요.")
    elif choice == "2":
        run("서버 상태", ["ssh", dest, f"tail -n 25 {R}/run.log; echo; cat {R}/done.flag 2>/dev/null || echo '(아직 진행 중)'; nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv"])
    elif choice == "3":
        run("결과 받는 중", ["scp", "-r", f"{dest}:{R}/results_deep", f"{dest}:{R}/run.log", D])
        print("\n완료:", os.path.join(D, "results_deep"))
    else:
        print("1, 2, 3 중에서 입력하세요.")
