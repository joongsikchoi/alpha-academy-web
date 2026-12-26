r"""KRX(pykrx) 보강 수집 — 중식님 PC에서 실행 (클라우드에서는 KRX 로그인이 필요하고 계정 정보를 저장할 수 없어서).

받는 것 (월말 기준, 2014-12 ~ 현재)
- PBR·PER·BPS (애스니스 가치 신호)          → krx_out/pbr.parquet (code,date,PBR,PER,BPS)
- 시가총액·상장주식수                        → krx_out/marcap.parquet (code,date,marcap,shares)
- 시장 구분(KOSPI/KOSDAQ) 월말 스냅샷        → krx_out/market_snapshot.parquet (code,date,market)
월말 스냅샷은 그날 상장돼 있던 종목 전부이므로 상장폐지 종목도 당시 시점에는 포함된다(생존 편향 점검용).

실행 (Windows PowerShell, 이 파일이 있는 폴더에서) — 다른 패키지를 건드리지 않게 가상환경 사용
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install "pykrx==1.2.9" "pandas>=2.2,<3" pyarrow
    .\.venv\Scripts\python.exe collect_krx_pc.py
pykrx 1.2.3 미만(로그인 기능 없음)이면 KRX가 데이터를 주지 않는다. pandas 3이 깔린 환경에서 그냥 pip install 하면
옛 pykrx(1.0.x)가 깔리므로 반드시 위처럼 버전을 지정한다.
실행하면 KRX 아이디와 비밀번호를 묻는다. 비밀번호는 화면에 보이지 않고, 파일·코드·채팅 어디에도 저장되지 않는다.
결과는 이 폴더의 krx_out 폴더에 저장된다. 중간에 끊겨도 다시 실행하면 받은 달은 건너뛴다.
"""
import os, sys, time, getpass
import pandas as pd

if not (os.getenv("KRX_ID") and os.getenv("KRX_PW")):
    os.environ["KRX_ID"] = input("KRX 아이디: ").strip()
    os.environ["KRX_PW"] = getpass.getpass("KRX 비밀번호(입력해도 화면에 안 보임): ")
try:
    import pykrx  # noqa: E402
    from pykrx import stock  # noqa: E402  (계정 입력 후 import, import 때 로그인함)
except Exception as ex:  # KRX가 로그인 응답 대신 차단/점검 페이지를 줄 때
    sys.exit(f"KRX 로그인 응답이 비정상입니다({type(ex).__name__}). 짧은 시간에 요청이 많아 일시 차단된 것으로 보입니다. "
             "30분~1시간 뒤 같은 명령으로 다시 실행하세요. 받은 달은 건너뜁니다.")

_v = tuple(int(x) for x in pykrx.__version__.split(".")[:3] if x.isdigit())
if _v < (1, 2, 3):
    sys.exit(f"pykrx {pykrx.__version__} 은 KRX 로그인을 지원하지 않습니다. 파일 맨 위 설명대로 가상환경에 pykrx 1.2.9를 설치하세요.")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "krx_out")
PAUSE = 6.0          # 요청 사이 대기(초). KRX IP 차단을 피하려고 느리게 받음 (한 달에 약 15초)
WITH_MARKET = False  # 시장 구분 스냅샷은 선택(요청 수를 줄이려고 기본 끔)
START, END = "2014-12-01", pd.Timestamp.today().strftime("%Y-%m-%d")


def month_ends():
    days = pd.bdate_range(START, END)
    for ym, g in pd.Series(days).groupby(days.to_period("M")):
        yield g.iloc[-1]


def last_trading_day(d):
    for k in range(7):
        s = (d - pd.Timedelta(days=k)).strftime("%Y%m%d")
        try:
            df = stock.get_market_cap(s, market="ALL")
        except Exception:
            df = None
        if df is not None and len(df) and df.iloc[:, 0].sum() > 0:
            return s, df
    return None, None


def main():
    from pykrx.website.comm.auth import get_auth_session
    if get_auth_session() is None:
        sys.exit("KRX 로그인에 실패했습니다. 아이디·비밀번호를 확인하고 다시 실행하세요.")
    os.makedirs(os.path.join(OUT, "monthly"), exist_ok=True)
    pbr, cap, mk = [], [], []
    for d in month_ends():
        done = os.path.join(OUT, "monthly", d.strftime("%Y%m") + ".pkl")
        if os.path.exists(done) and d.to_period("M") != pd.Timestamp.today().to_period("M"):  # 이번 달은 매번 새로 받음
            a, b, c2 = pd.read_pickle(done)
            cap.append(a); pbr.append(b); mk.extend(c2)
            continue
        s, c = None, None
        for attempt in range(4):
            s, c = last_trading_day(d)
            if s is not None:
                break
            wait = 15 * (attempt + 1)
            print(d.strftime("%Y-%m"), f"응답 없음 → {wait}초 후 재시도 (KRX 세션 재로그인)", flush=True)
            time.sleep(wait)
            import pykrx.website.comm.auth as _a
            _a._auth_session = None  # 다음 요청 때 다시 로그인
        if s is None:
            print("KRX가 계속 응답하지 않아 여기서 멈춥니다. 몇 분 뒤 같은 명령으로 다시 실행하면 이 달부터 이어서 받습니다.")
            break
        c = c.reset_index().rename(columns={"티커": "code", "시가총액": "marcap", "상장주식수": "shares"})
        cap.append(c[["code", "marcap", "shares"]].assign(date=s))
        time.sleep(PAUSE)
        f = stock.get_market_fundamental(s, market="ALL").reset_index().rename(columns={"티커": "code"})
        pbr.append(f[["code", "PBR", "PER", "BPS"]].assign(date=s))
        if WITH_MARKET:
            for m in ("KOSPI", "KOSDAQ"):
                mk.append(pd.DataFrame({"code": stock.get_market_ticker_list(s, market=m), "market": m, "date": s}))
                time.sleep(PAUSE)
        m_mk = mk[-2:] if WITH_MARKET else []
        pd.to_pickle((cap[-1], pbr[-1], m_mk), done)
        print(s, "종목", len(c), flush=True)
        time.sleep(PAUSE)
    if not cap:
        sys.exit("받은 데이터가 없습니다. KRX 로그인 정보를 확인하세요.")
    for name, fr in (("pbr", pbr), ("marcap", cap), ("market_snapshot", mk)):
        if not fr:
            continue
        df = pd.concat(fr, ignore_index=True)
        df["date"] = pd.to_datetime(df.date)
        df.to_parquet(os.path.join(OUT, f"{name}.parquet"), index=False)
        print(name, len(df))
    print("완료:", OUT)


if __name__ == "__main__":
    main()
