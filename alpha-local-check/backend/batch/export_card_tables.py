"""Claude로 4인 카드를 채울 때 쓰는 입력 만들기: 보통주 전체의 4인 기준 충족표를 묶음 파일로 내보낸다.

  python batch/export_card_tables.py 출력폴더 [묶음당 종목 수=60]
각 묶음 chunk_NNN.md 에 종목마다 '### 코드 이름' 아래 4명의 표(요약 줄: 'X 기준 N개 중 M개 충족')가 들어간다.
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

from card_tables import build_tables, count_met, load_prices, load_universe, pick_stocks
from make_briefing import CARDS
from sqlalchemy import select

from app.db import SessionLocal
from app.models import IndexDaily
from app.services.market import latest_market_date

PERSONAS = ["buffett", "dalio", "wood", "burry"]


def main():
    out, per = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 60
    out.mkdir(parents=True, exist_ok=True)
    cards = {p: json.loads((CARDS / f"{p}.json").read_text(encoding="utf-8")) for p in PERSONAS}
    with SessionLocal() as db:
        day = latest_market_date(db)
        mdate, items, _u, _p = load_universe(db, day, prices=False)
        kospi = {d: c for d, c in db.execute(select(IndexDaily.date, IndexDaily.close).where(IndexDaily.index_code == "KOSPI", IndexDaily.date <= day))}
        common = [x for x in items if x["code"].endswith("0")]
        blocks = []
        for i in range(0, len(common), 200):
            part = common[i:i + 200]
            prices = load_prices(db, [x["code"] for x in part], day - timedelta(days=430), day)
            for x in pick_stocks(part, prices, day, len(part), base=False):
                t = build_tables(db, x, prices[x["code"]], kospi, day, mdate)
                if not t:
                    continue
                L = [f"### {x['code']} {x['stock'].name} (업종 {x['stock'].sector or '-'})"]
                for p in PERSONAS:
                    met, tot = count_met(t[1][p])
                    who = cards[p]["name_ko"].split()[-1]
                    L.append(f"#### {p} — 요약에 쓸 문구: '{who} 기준 {tot}개 중 {met}개 충족'" if tot else f"#### {p} — 판정한 기준 없음")
                    L += [ln for ln in t[1][p].splitlines() if ln.startswith("- ")]
                blocks.append("\n".join(L))
    n = 0
    for i in range(0, len(blocks), per):
        n += 1
        (out / f"chunk_{n:03d}.md").write_text(f"기준일 {day}\n\n" + "\n\n".join(blocks[i:i + per]) + "\n", encoding="utf-8")
    print(f"기준일 {day}, {len(blocks)}종목 → {n}개 묶음")


if __name__ == "__main__":
    main()
