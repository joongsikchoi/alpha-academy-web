"""종목 마스터 적재 (분기 1회, 수동). CSV 열: code,name,market,sector[,corp_code]
PC의 KRX 시장 구분·DART 업종 결과로 만든 CSV를 쓴다. 목록에 없는 기존 종목은 is_listed=False 로 바꾼다.
  python batch/load_stocks.py stocks.csv"""
import csv
import sys

from common import job
from sqlalchemy import select

from app.models import Stock


def main(path):
    with job("load_stocks") as (db, run), open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
        seen = set()
        for r in rows:
            code = r["code"].strip().zfill(6)
            seen.add(code)
            s = db.get(Stock, code) or Stock(code=code)
            s.name = r["name"].strip()
            # 시장 구분이 비어 있으면 KOSPI로 단정하지 않는다 (DART company.csv로 채운 뒤 다시 적재)
            s.market = (r.get("market") or "").strip().upper() or s.market or "UNKNOWN"
            s.sector = (r.get("sector") or "").strip() or None
            s.corp_code = (r.get("corp_code") or "").strip() or None
            s.is_listed = True
            db.add(s)
        gone = 0
        for s in db.scalars(select(Stock).where(Stock.is_listed.is_(True))):
            if s.code not in seen:
                s.is_listed = False
                gone += 1
        db.commit()
        from app.services.sectors import apply as fix_sectors  # 지주회사·분류 이름 보정(12-14)
        fx = fix_sectors(db)
        run.row_count = len(rows)
        run.message = f"종목 {len(rows)}개 적재, 목록에서 빠진 종목 {gone}개 비상장 처리, 업종 보정 {fx}"
        print(run.message)


if __name__ == "__main__":
    main(sys.argv[1])
