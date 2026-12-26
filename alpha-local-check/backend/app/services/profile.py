"""종목의 '그 시점' 정보: 기업 개요(사실 문장), 공개된 재무, 월말 지표, 직전 거래일 시장 동향.

미래 정보 차단: 재무는 공시일 ≤ 기준일, 지표는 기준일 이전 마지막 월말, 시장 동향은 기준일 이전 거래일만 쓴다.
해설·추천·예측 없음. 기업 소개 글은 지어내지 않고 시장·업종 사실만 쓴다.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DailyPrice, IndexDaily, Stock, StockFinancial, StockMetric
from .market import summary_for

MARKETS = {"KOSPI": "코스피", "KOSDAQ": "코스닥", "KONEX": "코넥스"}
METRIC_MAX_AGE_DAYS = 62  # 이보다 오래된 월말 지표는 '그 시점 자료 없음'


def profile(db: Session, s: Stock, as_of: date) -> dict:
    fins = db.scalars(select(StockFinancial).where(StockFinancial.code == s.code, StockFinancial.rcept_date <= as_of)
                      .order_by(StockFinancial.year.desc()).limit(3)).all()
    m = db.scalar(select(StockMetric).where(StockMetric.code == s.code, StockMetric.date <= as_of,
                                            StockMetric.date >= as_of - timedelta(days=METRIC_MAX_AGE_DAYS))
                  .order_by(StockMetric.date.desc()).limit(1))
    mk = MARKETS.get(s.market)
    if mk and s.sector:
        overview = f"{mk} 시장의 '{s.sector}' 업종으로 분류된 종목이에요."
    elif mk:
        overview = f"{mk} 시장 종목이에요. 업종 자료는 없어요."
    else:
        overview = "등록된 시장·업종 자료가 없어요."
    return {
        "code": s.code, "name": s.name, "market": s.market, "sector": s.sector, "as_of": as_of.isoformat(),
        "overview": overview, "classification_note": "시장·업종은 현재 분류 기준이에요.",
        "financials": [_financial(db, s.code, f) for f in fins],
        "metric": {"date": m.date.isoformat(), "marcap": m.marcap, "shares": m.shares, "per": m.per, "pbr": m.pbr,
                   "bps": m.bps} if m else None,
        "source": {"financials": "OpenDART 사업보고서", "metric": "KRX 월말 시가총액·PER·PBR"},
        "formulas": FORMULAS,
    }


FORMULAS = {"roe": "ROE = 당기순이익 ÷ 자본총계(기말) × 100",
            "dividend_yield": "배당수익률 = 보통주 주당 현금배당금 ÷ 결산기준일 종가 × 100 (주당 배당금이 종가보다 큰 값은 자료 오류 가능성이 있어 배당금·배당수익률 모두 표시 안 함)"}
BASE_CLOSE_MAX_GAP_DAYS = 10  # 결산기준일 직전 거래일 종가가 이보다 멀면 '자료 없음'
MAX_DIVIDEND_YIELD = 100.0  # 12-02 결정: 100% 초과만 숨김, 50~100%는 그대로


def _pct(a, b):
    return round(a / b * 100, 2) if a is not None and b and b > 0 else None


def _dividend_yield(dps, close):
    """주당배당금이 기준 종가보다 크면(100% 초과) 원자료 단위 오류 가능성이 커서 숨긴다. 원자료 행은 그대로 둔다."""
    v = _pct(dps, close)
    return None if v is not None and v > MAX_DIVIDEND_YIELD else v


def base_close(db: Session, code: str, d: date) -> tuple[date, float] | None:
    """결산기준일(d) 또는 그 직전 거래일의 종가."""
    p = db.scalar(select(DailyPrice).where(DailyPrice.code == code, DailyPrice.date <= d,
                                           DailyPrice.date >= d - timedelta(days=BASE_CLOSE_MAX_GAP_DAYS))
                  .order_by(DailyPrice.date.desc()).limit(1))
    return (p.date, p.close) if p else None


def _financial(db: Session, code: str, f: StockFinancial) -> dict:
    """사업연도 한 해 재무. ROE·배당수익률은 같은 사업보고서 값으로만 계산한다(평균·추정 없음)."""
    fy_end = f.fy_end or date(f.year, 12, 31)
    bc = base_close(db, code, fy_end) if f.dps is not None else None
    suspect = bool(bc) and _pct(f.dps, bc[1]) is not None and _pct(f.dps, bc[1]) > MAX_DIVIDEND_YIELD
    return {"year": f.year, "disclosed": f.rcept_date.isoformat(), "standard": "연결" if f.fs_div == "CFS" else "별도",
            "revenue": f.revenue, "assets": f.assets, "capex": f.capex, "ppe": f.ppe,
            "operating_income": f.operating_income, "net_income": f.net_income, "liabilities": f.liabilities,
            "equity": f.equity, "dps": None if suspect else f.dps, "fy_end": fy_end.isoformat(),
            "dividend_hidden": suspect,  # 주당배당금 > 기준 종가: 자료 오류 가능성(원자료 행은 그대로)
            "roe": _pct(f.net_income, f.equity),
            "dividend_yield": _dividend_yield(f.dps, bc[1]) if bc else None,
            "base_close": {"date": bc[0].isoformat(), "close": bc[1]} if bc else None}


def market_trend(db: Session, s: Stock, as_of: date, days: int) -> dict:
    dates = db.scalars(select(IndexDaily.date).distinct().where(IndexDaily.date <= as_of)
                       .order_by(IndexDaily.date.desc()).limit(days)).all()
    items = []
    for d in dates:
        p = summary_for(db, d)
        if not p:
            continue
        sec = next((x for x in p.get("sector_moves", []) if x["sector"] == s.sector), None) if s.sector else None
        # 공시 건수는 과거 공시를 모두 모으지 않아 0으로 보일 수 있으므로 넣지 않는다
        items.append({"date": d.isoformat(), "indices": p["indices"], "breadth": p["breadth"], "sector": sec})
    return {"code": s.code, "sector": s.sector, "as_of": as_of.isoformat(), "items": items,
            "source": "지수·종목 일봉 집계", "note": "현재 상장 종목과 현재 업종 분류로 집계한 사실 요약이에요."}
