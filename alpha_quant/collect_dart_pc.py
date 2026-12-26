r"""OpenDART에서 CAPEX·재무 일부·업종·시장 구분 수집 (중식님 PC에서 실행).

실행:  cd $HOME\Documents\alpha_quant
       .\.venv\Scripts\python.exe collect_dart_pc.py
- 인증키는 실행할 때 직접 입력합니다(화면에 안 보임). 채팅이나 파일에 적지 마세요. 키는 어디에도 저장하지 않습니다.
- 하루 요청 한도(약 2만 건)에 걸리면 멈추고 "내일 다시 실행"이라고 알려 줍니다. 다시 실행하면 이어서 받습니다.
- 결과: dart_out\company.csv (업종·시장 구분), dart_out\fin.parquet (종목×사업연도: CAPEX·자산총계·유형자산·매출, 공시일)

받는 항목 (사업보고서, 연결 우선·없으면 별도)
- capex   : 현금흐름표 "유형자산의 취득" (양수로 저장)
- assets  : 재무상태표 "자산총계"
- ppe     : 재무상태표 "유형자산"
- revenue : 손익계산서 "매출액"(또는 영업수익)
- rcept_dt: 공시일(접수번호 앞 8자리) → 이 날 이후부터만 특징으로 씀(미래 정보 방지)
"""
import os, sys, io, json, time, zipfile, getpass
import xml.etree.ElementTree as ET
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "dart_out")
CACHE = os.path.join(OUT, "fin_cache")
UNI = os.path.join(HERE, "alpha_quant_weekly", "data", "raw", "universe.csv")
API = "https://opendart.fss.or.kr/api"
YEARS = range(2014, 2026)  # 2014 사업연도(2015년 특징용) ~ 2025
PAUSE = 0.15
S = requests.Session()


class DailyLimit(Exception):
    pass


def call(path, key, **params):
    for i in range(4):
        try:
            r = S.get(f"{API}/{path}", params=dict(crtfc_key=key, **params), timeout=30)
            time.sleep(PAUSE)
            if path.endswith(".xml"):
                return r.content
            j = r.json()
            st = j.get("status")
            if st == "020":
                raise DailyLimit()
            if st in ("010", "011", "012", "901"):
                sys.exit(f"인증키 문제(상태 {st}: {j.get('message')}). 키를 확인하고 다시 실행하세요.")
            if st == "800":
                sys.exit("DART 시스템 점검 중입니다. 나중에 다시 실행하세요.")
            return j
        except (requests.RequestException, ValueError):
            time.sleep(2 + 3 * i)
    return {"status": "net_error"}


def corp_codes(key):
    p = os.path.join(OUT, "corp_codes.csv")
    if os.path.exists(p):
        return pd.read_csv(p, dtype=str)
    z = zipfile.ZipFile(io.BytesIO(call("corpCode.xml", key)))
    root = ET.fromstring(z.read(z.namelist()[0]))
    rows = [{k: (e.findtext(k) or "").strip() for k in ("corp_code", "corp_name", "stock_code", "modify_date")} for e in root.iter("list")]
    df = pd.DataFrame(rows)
    df = df[df.stock_code != ""]
    df.to_csv(p, index=False)
    return df


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def pick(rows, sj, ids, names):
    rs = [r for r in rows if r.get("sj_div") in sj]
    for r in rs:
        if r.get("account_id") in ids:
            v = num(r.get("thstrm_amount"))
            if v is not None:
                return v
    for r in rs:
        nm = (r.get("account_nm") or "").replace(" ", "")
        if nm in names:
            v = num(r.get("thstrm_amount"))
            if v is not None:
                return v
    return None


def parse(j):
    rows = j.get("list", [])
    capex = pick(rows, ("CF",), ("ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                                 "ifrs-full_PurchaseOfPropertyPlantAndEquipment"), ("유형자산의취득", "유형자산취득"))
    return dict(
        capex=abs(capex) if capex is not None else None,
        assets=pick(rows, ("BS",), ("ifrs-full_Assets",), ("자산총계",)),
        ppe=pick(rows, ("BS",), ("ifrs-full_PropertyPlantAndEquipment",), ("유형자산",)),
        revenue=pick(rows, ("IS", "CIS"), ("ifrs-full_Revenue",), ("매출액", "영업수익", "수익(매출액)")),
        rcept_dt=(rows[0].get("rcept_no") or "")[:8] if rows else None,
    )


def main():
    os.makedirs(CACHE, exist_ok=True)
    key = getpass.getpass("OpenDART 인증키 (입력해도 화면에 안 보여요): ").strip()
    if len(key) < 20:
        sys.exit("인증키가 너무 짧습니다. 다시 확인하세요.")
    uni = pd.read_csv(UNI, dtype={"code": str})
    cc = corp_codes(key)
    m = uni.merge(cc, left_on="code", right_on="stock_code", how="left")
    print(f"종목 {len(uni)}개 중 DART 고유번호 찾음 {m.corp_code.notna().sum()}개 (상장폐지 종목 일부는 없을 수 있음)")
    m = m[m.corp_code.notna()]
    try:
        # 1) 회사 개요: 시장 구분(Y 코스피, K 코스닥), 업종 코드(KSIC)
        cp = os.path.join(OUT, "company.csv")
        done = pd.read_csv(cp, dtype=str) if os.path.exists(cp) else pd.DataFrame(columns=["code"])
        rows = done.to_dict("records")
        todo = m[~m.code.isin(set(done.code))]
        for k, r in enumerate(todo.itertuples()):
            j = call("company.json", key, corp_code=r.corp_code)
            rows.append(dict(code=r.code, corp_code=r.corp_code, corp_cls=j.get("corp_cls"), induty_code=j.get("induty_code"),
                             corp_name=j.get("corp_name")))
            if k % 200 == 0:
                pd.DataFrame(rows).to_csv(cp, index=False)
                print(f"  회사 개요 {k}/{len(todo)}", flush=True)
        pd.DataFrame(rows).to_csv(cp, index=False)
        # 2) 사업보고서 재무(상장 기간에 해당하는 연도만)
        jobs = []
        for r in m.itertuples():
            y0, y1 = int(str(r.first_date)[:4]) - 1, int(str(r.last_date)[:4])
            for y in YEARS:
                if y0 <= y <= y1 and not os.path.exists(os.path.join(CACHE, f"{r.code}_{y}.json")):
                    jobs.append((r.code, r.corp_code, y))
        print(f"재무 요청 남은 것: {len(jobs)}건 (하루 한도 약 2만 건)")
        for k, (code, corp, y) in enumerate(jobs):
            res = {"status": "013"}
            for fs in ("CFS", "OFS"):
                j = call("fnlttSinglAcntAll.json", key, corp_code=corp, bsns_year=str(y), reprt_code="11011", fs_div=fs)
                if j.get("status") == "000":
                    res = dict(status="000", fs_div=fs, **parse(j))
                    break
                if j.get("status") == "net_error":
                    res = None
                    break
            if res is not None:
                json.dump(res, open(os.path.join(CACHE, f"{code}_{y}.json"), "w"))
            if k % 500 == 0:
                print(f"  재무 {k}/{len(jobs)}", flush=True)
    except DailyLimit:
        print("\n오늘 DART 요청 한도에 도달했습니다. 내일 같은 명령으로 다시 실행하면 이어서 받습니다.")
    # 3) 모은 것 합치기
    recs = []
    for f in os.listdir(CACHE):
        code, y = f[:-5].split("_")
        d = json.load(open(os.path.join(CACHE, f)))
        if d.get("status") == "000":
            d.update(code=code, year=int(y))
            recs.append(d)
    fin = pd.DataFrame(recs)
    if len(fin):
        fin.to_parquet(os.path.join(OUT, "fin.parquet"), index=False)
    left = sum(1 for r in m.itertuples() for y in YEARS
               if int(str(r.first_date)[:4]) - 1 <= y <= int(str(r.last_date)[:4]) and not os.path.exists(os.path.join(CACHE, f"{r.code}_{y}.json")))
    print(f"\n재무 {len(fin)}건 저장 (CAPEX 있음 {int(fin.capex.notna().sum()) if len(fin) else 0}건). 남은 요청 {left}건.")
    print("완료!" if left == 0 else "남은 요청이 있습니다. 내일 다시 실행하세요.")


if __name__ == "__main__":
    main()
