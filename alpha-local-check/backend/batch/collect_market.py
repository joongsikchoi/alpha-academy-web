"""Ⓐ 15:50 시장 수집 (EC2 batch, AI 아님): 지수·종목 일봉·DART 공시 목록 → RDS, 오늘 시장 요약 생성.

  python batch/collect_market.py                 # 평일 15:50 cron (최근 5거래일 덮어쓰기)
  python batch/collect_market.py --days 1300     # 처음 1회: 약 5년치 채우기 (오래 걸림, 아침에 실행)
  python batch/collect_market.py --skip-dart

장중(15:40 KST 전)에 돌리면 오늘 봉은 미완성이라 저장하지 않는다.
"""
import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select

from common import job
from naver import fetch

from app.config import DART_API_KEY
from app.models import DailyPrice, Disclosure, IndexDaily, MarketSummary, Stock
from app.services.macro import fetch_macro, fetch_flows
from app.services.market import save_summary
from app.timeutil import KST

INDICES = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ"}
WORKERS = int(os.environ.get("COLLECT_WORKERS", "6"))


def _upsert_prices(db, code, rows):
    for d, o, h, l, c, v in rows:
        p = db.get(DailyPrice, (code, d))
        if p:
            p.open, p.high, p.low, p.close, p.volume = o, h, l, c, v
        else:
            db.add(DailyPrice(code=code, date=d, open=o, high=h, low=l, close=c, volume=v))


def collect_indices(db, client, days, cut):
    n = 0
    for code, sym in INDICES.items():
        _, rows = fetch(client, sym, days + 1)
        rows = [r for r in rows if r[0] < cut]
        prev = None
        for d, o, h, l, c, v in rows:
            chg = round((c / prev - 1) * 100, 2) if prev else None
            prev = c
            r = db.get(IndexDaily, (code, d))
            if r:
                r.close, r.change_pct = c, chg if chg is not None else r.change_pct
                r.open, r.high, r.low, r.volume = o, h, l, v
            else:
                db.add(IndexDaily(index_code=code, date=d, close=c, change_pct=chg, open=o, high=h, low=l, volume=v))
            n += 1
    db.commit()
    return n


def collect_prices(db, client, days, cut):
    codes = db.scalars(select(Stock.code).where(Stock.is_listed.is_(True))).all()
    n = fails = 0

    def one(code):
        try:
            return code, fetch(client, code, days)[1]
        except RuntimeError:
            return code, None

    with ThreadPoolExecutor(WORKERS) as ex:
        for i, (code, rows) in enumerate(ex.map(one, codes), 1):
            if rows is None:
                fails += 1
                continue
            rows = [r for r in rows if r[0] < cut]
            _upsert_prices(db, code, rows)
            n += len(rows)
            if i % 200 == 0:
                db.commit()
    db.commit()
    return n, fails, len(codes)


def collect_dart(db, client, start, end):
    """OpenDART 공시 목록. 상장사(stock_code 있음)만, 우리 종목 마스터에 있는 것만."""
    if not DART_API_KEY:
        return 0
    known = set(db.scalars(select(Stock.code)).all())
    n, page = 0, 1
    while True:
        r = client.get("https://opendart.fss.or.kr/api/list.json", timeout=30, params=dict(
            crtfc_key=DART_API_KEY, bgn_de=start.strftime("%Y%m%d"), end_de=end.strftime("%Y%m%d"),
            page_no=page, page_count=100))
        j = r.json()
        if j.get("status") == "013":  # 조회 결과 없음
            break
        if j.get("status") != "000":
            raise RuntimeError(f"DART 오류 {j.get('status')}: {j.get('message')}")
        for it in j["list"]:
            code = (it.get("stock_code") or "").strip()
            if code not in known or db.get(Disclosure, it["rcept_no"]):
                continue
            db.add(Disclosure(rcept_no=it["rcept_no"], code=code, corp_name=it["corp_name"],
                              title=it["report_nm"].strip()[:300],
                              rcept_date=datetime.strptime(it["rcept_dt"], "%Y%m%d").date(),
                              url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={it['rcept_no']}"))
            n += 1
        if page >= int(j.get("total_page", 1)):
            break
        page += 1
        time.sleep(0.3)
    db.commit()
    return n


def add_macro(db, client, d):
    """12-14: 주요 경제 지표·투자자별 수급을 그날 시장 요약에 넣는다. 실패해도 수집 전체는 멈추지 않는다."""
    try:
        m = db.get(MarketSummary, d)
        macro, flows = fetch_macro(client, d), fetch_flows(client, d)
        p = dict(m.payload)
        if macro:
            p["macro"] = macro
        if flows:
            p["flows"] = flows
        m.payload = p
        db.commit()
        return f", 경제 지표 {len(macro)}개, 수급 {len(flows)}개 시장"
    except Exception as e:
        db.rollback()
        return f", 경제 지표 실패({type(e).__name__})"


def build_summary(db, d):
    """오늘 시장 요약을 계산해 저장 (계산식은 app/services/market.py)."""
    return save_summary(db, d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=5)
    ap.add_argument("--skip-dart", action="store_true")
    a = ap.parse_args()
    now = datetime.now(KST)
    today = now.date()
    # 15:40 전이면 오늘 봉 제외
    cut = today + timedelta(days=1) if now.hour * 60 + now.minute >= 15 * 60 + 40 else today
    with job("collect_market") as (db, run), httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
        ni = collect_indices(db, client, a.days, cut)
        npx, fails, total = collect_prices(db, client, a.days, cut)
        nd = 0 if a.skip_dart else collect_dart(db, client, today - timedelta(days=max(a.days, 3)), today)
        last = db.scalar(select(IndexDaily.date).order_by(IndexDaily.date.desc()).limit(1))
        summ = build_summary(db, last) if last else None
        extra = add_macro(db, client, last) if summ else ""
        run.row_count = npx
        run.message = (f"지수 {ni}행, 일봉 {npx}행({total}종목, 실패 {fails}), 공시 {nd}건, "
                       f"요약 {last if summ else '없음'}{extra}")
        print(run.message)
        if total and fails > total * 0.2:
            raise RuntimeError(f"일봉 수집 실패가 많습니다: {fails}/{total}")


if __name__ == "__main__":
    main()
