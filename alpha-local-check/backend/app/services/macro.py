"""주요 경제 지표·투자자별 수급(12-14). 평일 15:50 collect_market 이 네이버 금융에서 받아 그날 시장 요약(market_summary.payload)에
macro·flows 로 넣는다. 해설·전망 없이 숫자만 보여 준다."""
from datetime import date

# (키, 이름, 경로, 단위, 묶음)
MACRO = [
    ("USDKRW", "원/달러 환율", "marketindex/exchange/FX_USDKRW/prices", "원", "환율"),
    ("JPYKRW", "원/100엔 환율", "marketindex/exchange/FX_JPYKRW/prices", "원", "환율"),
    ("EURKRW", "원/유로 환율", "marketindex/exchange/FX_EURKRW/prices", "원", "환율"),
    ("CNYKRW", "원/위안 환율", "marketindex/exchange/FX_CNYKRW/prices", "원", "환율"),
    ("KR3Y", "국고채 3년", "marketindex/bond/KR3YT=RR/prices", "%", "금리"),
    ("KR10Y", "국고채 10년", "marketindex/bond/KR10YT=RR/prices", "%", "금리"),
    ("US10Y", "미국채 10년", "marketindex/bond/US10YT=RR/prices", "%", "금리"),
    ("SPX", "S&P 500", "index/.INX/price", "pt", "해외 증시"),
    ("IXIC", "나스닥 종합", "index/.IXIC/price", "pt", "해외 증시"),
    ("DJI", "다우존스", "index/.DJI/price", "pt", "해외 증시"),
    ("WTI", "WTI 원유", "marketindex/energy/CLcv1/prices", "달러/배럴", "원자재"),
    ("GOLD", "국내 금", "marketindex/metals/M04020000/prices", "원/g", "원자재"),
]
BASE = "https://api.stock.naver.com/"


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").replace("+", ""))
    except (TypeError, ValueError):
        return None


def _ok(at: str, d: date) -> bool:
    """해외(미국 시간대 -05:00 등) 값은 한국 장 마감 때 아직 그날 장이 열리지 않았으므로 d 전날까지만 쓴다"""
    return at[:10] < d.isoformat() if at[19:20] == "-" else at[:10] <= d.isoformat()


def fetch_macro(client, d: date) -> list[dict]:
    """d 이전(같은 날 포함) 가장 최근 값. 해외 지표는 현지 날짜 기준이라 한국 장 마감 때 본 직전 거래일 값이 된다."""
    out = []
    for key, name, path, unit, group in MACRO:
        try:
            rows = client.get(BASE + path, params={"page": 1, "pageSize": 10}, timeout=15).json()
            r = next(x for x in rows if _ok(str(x.get("localTradedAt", "")), d))
        except Exception:
            continue
        chg = r.get("fluctuations", r.get("compareToPreviousClosePrice"))
        out.append({"key": key, "name": name, "group": group, "unit": unit, "as_of": str(r["localTradedAt"])[:10],
                    "value": _num(r.get("closePrice")), "change": _num(chg), "change_pct": _num(r.get("fluctuationsRatio"))})
    return [x for x in out if x["value"] is not None]


def fetch_flows(client, d: date) -> dict:
    """코스피·코스닥 투자자별 순매수(억 원). 네이버는 그날 값만 주므로 d 와 날짜가 같을 때만 쓴다."""
    out = {}
    for m in ("KOSPI", "KOSDAQ"):
        try:
            r = client.get(f"https://m.stock.naver.com/api/index/{m}/trend", timeout=15).json()
        except Exception:
            continue
        if r.get("bizdate") != d.strftime("%Y%m%d"):
            continue
        v = {k: _num(r.get(f)) for k, f in (("개인", "personalValue"), ("외국인", "foreignValue"), ("기관", "institutionalValue"))}
        if all(x is not None for x in v.values()):
            out[m] = v
    return out
