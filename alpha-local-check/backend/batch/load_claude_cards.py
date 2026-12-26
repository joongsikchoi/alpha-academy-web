"""Claude가 쓴 4인 의견 카드를 넣는다(첫 채우기용). 그 뒤 갱신은 make_cards.py 가 Gemini로 매일 돌아가며 한다.

  python batch/load_claude_cards.py 폴더(*.jsonl) [--dry-run]
한 줄: {"code": "005930", "pid": "buffett", "summary": "...", "infer": ["[추론 · BUF-P02] ..."], "questions": ["...", "..."]}
- 표는 이 DB로 다시 계산한다. 사실 줄은 표에서 그대로 옮기고, Claude 글은 make_cards 와 같은 자동 검사
  (금지 표현·표에 없는 수치·충족 개수·줄머리)를 통과한 것만 넣는다. 걸린 종목은 규칙 카드가 그대로 보인다.
- 최근 7일 안에 AI 카드(Gemini·Claude)가 이미 있는 종목·인물은 건너뛴다.
- CARDS_AUTO_PUBLISH=1 이면 통과분을 바로 게시한다.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from card_tables import build_tables, load_prices, load_universe, pick_stocks
from common import job
from make_cards import CARDS, PERSONAS, ai_payload, check_card, clean, stock_block
from sqlalchemy import select
from weekly import publish

from app.models import AiContent, IndexDaily
from app.services.ingest import Loader
from app.services.market import latest_market_date

FACTS = 3  # 표에서 옮길 사실 줄 수


def read(folder: Path) -> dict[str, dict[str, dict]]:
    got: dict[str, dict[str, dict]] = defaultdict(dict)
    for f in sorted(folder.glob("*.jsonl")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                got[str(r["code"]).zfill(6)][r["pid"]] = r
            except (ValueError, KeyError, TypeError):
                continue
    return got


def card(r: dict, table: str) -> dict:
    facts = [f"[사실 · 기준 충족표] {ln[2:].strip()}" for ln in table.splitlines() if ln.startswith("- ") and "→" in ln][:FACTS]
    infer = [x for x in (r.get("infer") or []) if isinstance(x, str)][:2]
    return clean({"summary": str(r.get("summary") or ""), "points": facts + infer,
                  "check_questions": [q for q in (r.get("questions") or []) if isinstance(q, str)][:2],
                  "used_principles": [], "writer": "claude"})


def main():
    folder, dry, show = Path(sys.argv[1]), "--dry-run" in sys.argv, "--why" in sys.argv
    got = read(folder)
    auto = os.environ.get("CARDS_AUTO_PUBLISH") == "1"
    cards = {p: json.loads((CARDS / f"{p}.json").read_text(encoding="utf-8")) for p in PERSONAS}
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.db import SessionLocal
    ctx = nullcontext((SessionLocal(), SimpleNamespace())) if dry else job("load_claude_cards")
    with ctx as (db, run):
        day = latest_market_date(db)
        recent = {tuple(r) for r in db.execute(select(AiContent.persona_id, AiContent.code).where(
            AiContent.kind == "opinion_card", AiContent.persona_id.in_(PERSONAS), AiContent.item_key == "",
            AiContent.as_of > day - timedelta(days=7)))}
        mdate, items, _u, _p = load_universe(db, day, prices=False)
        kospi = {d: c for d, c in db.execute(select(IndexDaily.date, IndexDaily.close).where(IndexDaily.index_code == "KOSPI", IndexDaily.date <= day))}
        todo = [x for x in items if x["code"] in got]
        ld, ok, bad, skip = Loader(db, f"handoff/claude/{day}_auto"), 0, defaultdict(int), 0
        for i in range(0, len(todo), 200):
            part = todo[i:i + 200]
            prices = load_prices(db, [x["code"] for x in part], day - timedelta(days=430), day)
            for x in pick_stocks(part, prices, day, len(part), base=False):
                t = build_tables(db, x, prices[x["code"]], kospi, day, mdate)
                if not t:
                    continue
                for pid, r in got[x["code"]].items():
                    if pid not in cards:
                        continue
                    if (pid, x["code"]) in recent:
                        skip += 1
                        continue
                    raw = card(r, t[1][pid])
                    why = check_card(raw, stock_block(x["stock"].name, x["code"], day, t[1][pid]), cards[pid])
                    if why:
                        bad[why.split("(")[0].split(" [")[0][:30]] += 1
                        if show:
                            print(f"걸림 {x['code']} {pid}: {why}")
                        continue
                    ok += 1
                    if dry:
                        continue
                    ld.put("opinion_card", ai_payload(raw, cards[pid], t[1][pid], t[0], day), persona_id=pid, code=x["code"])
                    db.flush()
                    if auto:
                        publish(db.scalar(select(AiContent).where(AiContent.kind == "opinion_card", AiContent.persona_id == pid,
                                                                  AiContent.code == x["code"], AiContent.as_of == day, AiContent.item_key == "")))
            if not dry:
                db.commit()
        run.row_count = 0 if dry else ok
        run.message = f"{day} Claude 카드 {'검사 통과' if dry else '넣음'} {ok}건, 이미 AI 카드 있음 {skip}건, 걸림 {dict(bad)}"
        print(run.message)
        if dry:
            db.rollback()


if __name__ == "__main__":
    main()
