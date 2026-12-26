r"""퀀트 주간 배치 (중식님 PC에서 실행, 주 1회 장 마감 후 권장).

  1) 네이버에서 최신 주가 받기 (PC에서만 수집. 학과 서버는 수집하지 않음)
  2) (선택) KRX 이번 달 PBR·시가총액 갱신 — collect_krx_pc.py 를 그대로 실행 (아이디·비밀번호는 그 창에서 직접 입력)
  3) 학과 서버로 올리기 → 서버에서 과거 데이터 비교분석 + 이번 주 점수 계산 (약 1~2분, CPU 4개 제한) → 결과 내려받기

실행:  cd $HOME\Documents\alpha_quant
       .\.venv\Scripts\python.exe weekly_pc.py
서버 비밀번호는 ssh/scp 가 직접 3번 물어봅니다. 채팅이나 파일에 적지 마세요.
결과: alpha_quant_weekly\out\<기준일>\ (사용자 화면용 *_user.csv, 관리자용 *_admin.csv, summary.json)
"""
import os, sys, json, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(HERE, "alpha_quant_weekly")
RAW = os.path.join(W, "data", "raw")
sys.path.insert(0, os.path.join(W, "src"))
from naver import fetch  # noqa: E402

START = pd.Timestamp("2013-01-01")
RECENT = 30          # 종목마다 최근 30거래일만 받아 이어 붙임
ADJ_TOL = 0.005      # 겹치는 날 종가가 0.5% 넘게 다르면 수정주가가 바뀐 것(분할·무상증자 등) → 전체 다시 받기


def assemble_prices():
    """처음 한 번: 나눠서 보낸 prices.parquet 조각을 합친다."""
    p = os.path.join(RAW, "prices.parquet")
    parts = sorted(f for f in os.listdir(RAW) if f.startswith("prices.parquet.part"))
    if not os.path.exists(p) and parts:
        with open(p, "wb") as out:
            for f in parts:
                with open(os.path.join(RAW, f), "rb") as src:
                    shutil.copyfileobj(src, out)
        for f in parts:
            os.remove(os.path.join(RAW, f))
        print("주가 파일 조립 완료")


def update_prices():
    px = pd.read_parquet(os.path.join(RAW, "prices.parquet"))
    uni = pd.read_csv(os.path.join(RAW, "universe.csv"), dtype={"code": str})
    live = uni.loc[~uni.delisted.astype(bool), "code"].tolist()
    tail = {c: g for c, g in px[px.code.isin(live)].groupby("code")}
    now = pd.Timestamp.now(tz="Asia/Seoul")
    cut_today = now.hour < 16  # 장 마감(15:30) 전후로 오늘 봉이 미완성일 수 있으면 오늘은 빼기

    def upd(code):
        try:
            _, d = fetch(code, RECENT)
        except RuntimeError:
            return code, None, "fail"
        if d is None or d.empty:
            return code, None, "none"
        if cut_today:
            d = d[d.date < now.normalize().tz_localize(None)]
        old = tail.get(code)
        if old is not None and len(old):
            ov = d.merge(old[["date", "close"]], on="date", suffixes=("", "_old"))
            ov = ov[ov.close_old > 0]
            if len(ov) and ((ov.close / ov.close_old - 1).abs() > ADJ_TOL).any():
                _, full = fetch(code, 3700)
                full = full[(full.date >= START)]
                if cut_today:
                    full = full[full.date < now.normalize().tz_localize(None)]
                return code, full.assign(code=code), "full"
            d = d[d.date > old.date.max()]
        return code, d.assign(code=code), "new"

    new, full_codes, fails = [], [], 0
    with ThreadPoolExecutor(8) as ex:
        for k, (code, d, kind) in enumerate(ex.map(upd, live)):
            if kind == "fail":
                fails += 1
            elif d is not None and len(d):
                new.append(d)
                if kind == "full":
                    full_codes.append(code)
            if k % 500 == 0:
                print(f"  주가 {k}/{len(live)}", flush=True)
    cols = ["code", "date", "open", "high", "low", "close", "volume"]
    px = px[~px.code.isin(full_codes)]
    px = pd.concat([px] + [d[cols] for d in new], ignore_index=True)
    px = px.drop_duplicates(["code", "date"], keep="last").sort_values(["code", "date"]).reset_index(drop=True)
    px.to_parquet(os.path.join(RAW, "prices.parquet"), index=False)
    last = px.groupby("code").date.max()
    uni["last_date"] = uni.code.map(last).fillna(pd.to_datetime(uni.last_date))
    cutoff = sorted(px.date.unique())[-10]
    uni["delisted"] = pd.to_datetime(uni.last_date) < cutoff
    uni.to_csv(os.path.join(RAW, "universe.csv"), index=False)
    idx = []
    for sym in ["KOSPI", "KOSDAQ"]:
        _, d = fetch(sym, 3700)
        d = d[d.date >= START].copy()
        if cut_today:
            d = d[d.date < now.normalize().tz_localize(None)]
        d["index"] = sym
        idx.append(d)
    pd.concat(idx).to_parquet(os.path.join(RAW, "index.parquet"), index=False)
    print(f"주가 갱신: 마지막 날짜 {px.date.max().date()}, 수정주가 다시 받은 종목 {len(full_codes)}, 실패 {fails}")
    if fails > 50:
        sys.exit("주가 받기 실패가 많습니다. 네트워크를 확인하고 다시 실행하세요.")


def update_krx():
    ans = input("\nKRX 이번 달 PBR·시가총액도 갱신할까요? (월 초·월 말에 한 번 권장) [y/N]: ").strip().lower()
    if ans != "y":
        return
    r = subprocess.run([sys.executable, os.path.join(HERE, "collect_krx_pc.py")], cwd=HERE)
    if r.returncode != 0:
        print("KRX 갱신 실패 → 지난번 PBR·시가총액으로 계속합니다.")
        return
    for f in ("pbr.parquet", "marcap.parquet"):
        src = os.path.join(HERE, "krx_out", f)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(RAW, f))
    print("KRX 갱신 반영")


def run_server():
    user = input("\n학과 서버 아이디 (그냥 Enter = YOUR_ID): ").strip() or "YOUR_ID"
    host = input("학과 서버 주소 (그냥 Enter = <GPU-SERVER>): ").strip() or "<GPU-SERVER>"
    port = input("SSH 포트 (그냥 Enter = 22): ").strip() or "22"
    dest = f"{user}@{host}"
    steps = [
        ("1/3 서버로 올리는 중 (약 100MB)", ["scp", "-P", port, "-r", W, f"{dest}:~/"]),
        ("2/3 서버에서 계산 중 (1~2분)", ["ssh", "-p", port, dest, "bash ~/alpha_quant_weekly/server/run_weekly.sh"]),
        ("3/3 결과 내려받는 중", ["scp", "-P", port, "-r", f"{dest}:~/alpha_quant_weekly/out", W]),
    ]
    for msg, cmd in steps:
        print("\n==", msg, "==", flush=True)
        r = subprocess.run(cmd)
        if r.returncode != 0:
            sys.exit(f"\n실패: {msg} (코드 {r.returncode}). 위 오류 메시지를 그대로 복사해 알려 주세요.")


def show_result():
    out = os.path.join(W, "out")
    latest = sorted(os.listdir(out))[-1]
    s = json.load(open(os.path.join(out, latest, "summary.json"), encoding="utf-8"))
    d, a = s["dennis"], s["asness"]
    print(f"\n완료 ({latest})")
    print(f"  데니스: 오늘 규칙 조건 충족 {d.get('n_signals', 0)}종목 (거래 가능 조건 통과 {d.get('n_eligible', 0)})")
    print(f"  애스니스: {a.get('ym')} 점수 {a.get('n')}종목, PBR 반영 {a.get('pbr_coverage')}")
    print("  결과 폴더:", os.path.join(out, latest))


if __name__ == "__main__":
    assemble_prices()
    update_prices()
    update_krx()
    run_server()
    show_result()
