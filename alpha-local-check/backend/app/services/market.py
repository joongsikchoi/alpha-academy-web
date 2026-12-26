"""시장 요약(사실만): 지수 등락, 오른/내린 종목 수, 업종 평균 등락. 종목 추천·예측 없음.

batch(collect_market·backfill_summaries)가 market_summary 표에 저장하고,
저장된 행이 없는 날짜는 API가 요청 때 같은 식으로 계산해 돌려준다(저장하지 않음).
"""
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import DailyPrice, Disclosure, IndexDaily, MarketSummary, Stock
from ..policy import DISCLAIMER

SOURCE = "네이버 금융 일봉, OpenDART 공시 목록"


def disclosure_count(db: Session, d: date) -> int:
    return db.scalar(select(func.count()).select_from(Disclosure).where(Disclosure.rcept_date == d)) or 0


def live(db: Session, m: MarketSummary) -> dict:
    """저장된 요약 + 지금 DB의 공시 수. 15:50 수집 뒤에 접수된 공시가 나중에 들어와도 목록과 건수가 맞는다."""
    return {**m.payload, "disclosure_count": disclosure_count(db, m.date)}


def compute_summary(db: Session, d: date) -> dict | None:
    idx = {i.index_code: {"close": i.close, "change_pct": i.change_pct, "open": i.open, "high": i.high,
                          "low": i.low, "volume": i.volume}
           for i in db.scalars(select(IndexDaily).where(IndexDaily.date == d))}
    if not idx:
        return None
    prev_d = db.scalar(select(DailyPrice.date).where(DailyPrice.date < d).order_by(DailyPrice.date.desc()).limit(1))
    today = dict(db.execute(select(DailyPrice.code, DailyPrice.close).where(DailyPrice.date == d)).all())
    prev = dict(db.execute(select(DailyPrice.code, DailyPrice.close).where(DailyPrice.date == prev_d)).all()) if prev_d else {}
    info = {c: (s, m) for c, s, m in db.execute(select(Stock.code, Stock.sector, Stock.market)
                                                 .where(Stock.code.in_(list(today)))).all()} if today else {}
    up = down = flat = 0
    by_mkt = {m: {"up": 0, "down": 0, "flat": 0} for m in ("KOSPI", "KOSDAQ")}
    sec = defaultdict(list)
    for code, c in today.items():
        p = prev.get(code)
        if not p:
            continue
        ch = (c / p - 1) * 100
        up += ch > 0
        down += ch < 0
        flat += ch == 0
        sector, mkt = info.get(code, (None, None))
        if mkt in by_mkt:
            by_mkt[mkt]["up" if ch > 0 else "down" if ch < 0 else "flat"] += 1
        sec[sector or "기타"].append(ch)
    sector_moves = sorted(({"sector": s, "avg_change_pct": round(sum(v) / len(v), 2), "count": len(v)}
                           for s, v in sec.items() if len(v) >= 5), key=lambda x: -x["avg_change_pct"])
    return {"indices": idx, "breadth": {"up": up, "down": down, "flat": flat},
            "breadth_by_market": by_mkt, "sector_moves": sector_moves,
            "disclosure_count": disclosure_count(db, d), "source": SOURCE, "notice": DISCLAIMER}


def save_summary(db: Session, d: date) -> dict | None:
    payload = compute_summary(db, d)
    if payload is None:
        return None
    m = db.get(MarketSummary, d)
    if m:  # 경제 지표·수급(macro·flows)은 따로 넣은 값이라 다시 계산해도 남긴다
        payload |= {k: m.payload[k] for k in ("macro", "flows") if k in (m.payload or {})}
        m.payload = payload
    else:
        db.add(MarketSummary(date=d, payload=payload))
    db.commit()
    return payload


def summary_for(db: Session, d: date) -> dict | None:
    """저장본이 있으면 그것을, 없으면 요청 때 계산."""
    m = db.get(MarketSummary, d)
    return live(db, m) if m else compute_summary(db, d)


def latest_market_date(db: Session) -> date | None:
    """지수와 일봉이 모두 있는 가장 최근 날짜."""
    di = db.scalar(select(func.max(IndexDaily.date)))
    dp = db.scalar(select(func.max(DailyPrice.date)))
    if di is None:
        return None
    return min(di, dp) if dp else di
