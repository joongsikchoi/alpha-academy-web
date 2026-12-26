r"""과거 공시 목록 채우기(OpenDART, 1회). 정기공시(A)·주요사항보고(B)만 받아 요청 수를 줄인다. AI 아님.

  .venv\Scripts\python batch\backfill_disclosures.py                     # 2021-05-01 ~ 오늘
  .venv\Scripts\python batch\backfill_disclosures.py --since 2025-01-01
인증키는 실행할 때 직접 입력한다(화면에 안 보이고 어디에도 저장하지 않음). 환경변수 DART_API_KEY가 있으면 그것을 쓴다.
한 달 단위로 저장하므로 한도에 걸려 멈추면 --since 를 바꿔 이어서 실행한다. 이미 있는 공시는 건너뛴다.
"""
import argparse
import getpass
import time
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select

from common import job

from app.config import DART_API_KEY
from app.models import Disclosure, Stock

URL = "https://opendart.fss.or.kr/api/list.json"


def call(client, params):
    for i in range(4):
        try:
            j = client.get(URL, params=params, timeout=30).json()
            time.sleep(0.15)
            return j
        except (httpx.HTTPError, ValueError):  # 예외 글에는 인증키가 든 주소가 있을 수 있어 그대로 내보내지 않는다
            time.sleep(2 + 3 * i)
    raise RuntimeError("DART 연결 실패")


def month(db, client, key, known, start, end):
    n = 0
    for ty in ("A", "B"):
        page = 1
        while True:
            j = call(client, dict(crtfc_key=key, bgn_de=f"{start:%Y%m%d}", end_de=f"{end:%Y%m%d}", pblntf_ty=ty,
                                  page_no=page, page_count=100))
            if j.get("status") == "013":  # 조회 결과 없음
                break
            if j.get("status") != "000":
                raise RuntimeError(f"DART 오류 {j.get('status')}: {j.get('message')} (--since {start} 로 다시 실행)")
            have = set(db.scalars(select(Disclosure.rcept_no).where(
                Disclosure.rcept_no.in_([x["rcept_no"] for x in j["list"]]))))
            for it in j["list"]:
                code = (it.get("stock_code") or "").strip()
                if code not in known or it["rcept_no"] in have:
                    continue
                have.add(it["rcept_no"])
                db.add(Disclosure(rcept_no=it["rcept_no"], code=code, corp_name=it["corp_name"],
                                  title=it["report_nm"].strip()[:300],
                                  rcept_date=datetime.strptime(it["rcept_dt"], "%Y%m%d").date(),
                                  url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={it['rcept_no']}"))
                n += 1
            db.flush()
            if page >= int(j.get("total_page", 1)):
                break
            page += 1
    db.commit()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=date.fromisoformat, default=date(2021, 5, 1))
    a = ap.parse_args()
    key = DART_API_KEY or getpass.getpass("OpenDART 인증키 (입력해도 화면에 안 보여요): ").strip()
    with job("backfill_disclosures") as (db, run), httpx.Client() as client:
        known = set(db.scalars(select(Stock.code)).all())
        s, total = a.since, 0
        while s <= date.today():
            e = min((s.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1), date.today())
            n = month(db, client, key, known, s, e)
            total += n
            print(f"  {s} ~ {e}: {n:,}건", flush=True)
            s = e + timedelta(days=1)
        run.row_count, run.message = total, f"과거 공시 {total:,}건 적재"
        print(run.message)


if __name__ == "__main__":
    main()
