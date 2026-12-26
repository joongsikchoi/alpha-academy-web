"""OpenDART 재무 확장: 응답 파싱, 적재 규칙(공시일·연결/별도·단위), 칼럼 추가, ROE·배당수익률 계산과 미래 정보 차단."""
import json
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app import models
from app.policy import find_issues

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "batch"))
import load_dart_financials as L  # noqa: E402


def _acc(code, fs, name, amt, sj="IS", rcept="20250311000123", dt="2024.01.01 ~ 2024.12.31", cur="KRW"):
    return {"stock_code": code, "fs_div": fs, "account_nm": name, "thstrm_amount": amt, "sj_div": sj,
            "rcept_no": rcept, "thstrm_dt": dt, "currency": cur}


MULTI = [
    _acc("005930", "CFS", "매출액", "300,000,000,000,000"),
    _acc("005930", "CFS", "영업이익", "32,000,000,000,000"),
    _acc("005930", "CFS", "당기순이익(손실)", "34,000,000,000,000"),
    _acc("005930", "CFS", "자산총계", "514,000,000,000,000", sj="BS", dt="2024.12.31 현재"),
    _acc("005930", "CFS", "부채총계", "112,000,000,000,000", sj="BS", dt="2024.12.31 현재"),
    _acc("005930", "CFS", "자본총계", "402,000,000,000,000", sj="BS", dt="2024.12.31 현재"),
    _acc("005930", "OFS", "당기순이익", "23,000,000,000,000"),
    _acc("000660", "OFS", "당기순이익", "(1,500,000,000)", rcept="20250320000999"),
    _acc("000660", "OFS", "자산총계", "90,000,000,000,000", sj="BS", dt="2024.12.31 현재", rcept="20250320000999"),
    _acc("000660", "OFS", "자본총계", "-", sj="BS", dt="2024.12.31 현재", rcept="20250320000999"),
    _acc("035720", "CFS", "자산총계", "1,000", sj="BS", cur="USD"),
]


def test_parsers():
    assert L.amount("1,234") == 1234 and L.amount("-") is None and L.amount("(12)") == -12 and L.amount("") is None
    assert L.last_date("2024.01.01 ~ 2024.12.31") == date(2024, 12, 31)
    assert L.last_date("2025-03-31") == date(2025, 3, 31) and L.last_date(None) is None
    p = L.parse_multi(MULTI)
    s = p["005930"]["CFS"]
    assert s["net_income"] == 34e12 and s["equity"] == 402e12 and s["rcept_date"] == date(2025, 3, 11)
    assert s["fy_end"] == date(2024, 12, 31) and p["005930"]["OFS"]["net_income"] == 23e12
    assert p["000660"]["OFS"]["net_income"] == -1.5e9 and p["000660"]["OFS"]["equity"] is None
    assert "035720" not in p  # 원화가 아닌 값은 버린다
    assert L.div_years(2020, 2025) == [2025, 2022] and L.div_years(2024, 2025) == [2025]
    e = L.estimate(2612, 2020, 2025, "all")
    assert e == {"corp_code": 1, "fin": 27 * 6, "div": 2612 * 2, "total": 1 + 162 + 5224}


def test_parse_dividend():
    items = [{"se": "주당 현금배당금(원)", "stock_knd": "보통주", "thstrm": "1,446", "frmtrm": "1,444", "lwfr": "-",
              "stlm_dt": "2024-12-31"},
             {"se": "주당 현금배당금(원)", "stock_knd": "우선주", "thstrm": "1,447", "frmtrm": "1,445", "lwfr": "1,578"},
             {"se": "현금배당수익률(%)", "stock_knd": "보통주", "thstrm": "2.7"}]
    d = L.parse_dividend(items, 2024)
    assert d[2024] == {"dps": 1446, "fy_end": date(2024, 12, 31)}
    assert d[2023]["dps"] == 1444 and d[2023]["fy_end"] == date(2023, 12, 31)
    assert d[2022]["dps"] == 0  # '-' = 배당 없음


def test_apply_keeps_disclosure_date_and_standard(db):
    db.add(models.StockFinancial(code="005930", year=2024, rcept_date=date(2025, 3, 10), fs_div="OFS", revenue=1.0,
                                 assets=None))
    db.commit()
    p = L.parse_multi(MULTI)
    assert L.apply_fin(db, "005930", 2024, p["005930"])  # 기존 행: 별도(OFS) 기준 유지, 공시일 유지
    f = db.get(models.StockFinancial, ("005930", 2024))
    assert f.fs_div == "OFS" and f.rcept_date == date(2025, 3, 10) and f.net_income == 23e12 and f.revenue == 1.0
    assert L.apply_fin(db, "000660", 2024, p["000660"])  # 새 행: 접수번호의 접수일
    g = db.get(models.StockFinancial, ("000660", 2024))
    assert g.rcept_date == date(2025, 3, 20) and g.net_income == -1.5e9 and g.equity is None
    small = {"CFS": {"assets": 5e8, "rcept_date": date(2025, 3, 1)}}
    assert not L.apply_fin(db, "035720", 2024, small)  # 자산 10억 원 미만 = 단위 의심, 넣지 않음
    n = L.apply_dividend(db, "005930", {2024: {"dps": 1446.0, "fy_end": date(2024, 12, 31)},
                                        2023: {"dps": 1444.0, "fy_end": date(2023, 12, 31)}})
    assert n == 1 and f.dps == 1446 and f.fy_end == date(2024, 12, 31)  # 2023 행이 없으면 붙이지 않는다


def test_ensure_columns_adds_missing(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE stock_financial (code VARCHAR(6), year INTEGER, rcept_date DATE, fs_div VARCHAR(3),"
                       " revenue FLOAT, assets FLOAT, capex FLOAT, ppe FLOAT, PRIMARY KEY (code, year))"))
    assert L.ensure_columns(eng) == list(L.NEW_COLS)
    assert L.ensure_columns(eng) == []
    assert set(L.NEW_COLS) <= {c["name"] for c in inspect(eng).get_columns("stock_financial")}


def test_profile_roe_and_dividend_yield(client, db):
    for d, close in ((date(2024, 12, 27), 53000.0), (date(2025, 1, 2), 54000.0)):
        db.add(models.DailyPrice(code="005930", date=d, open=1, high=1, low=1, close=close, volume=1))
    db.add(models.StockFinancial(code="005930", year=2024, rcept_date=date(2025, 3, 11), fs_div="CFS", revenue=3e14,
                                 assets=5.14e14, net_income=3.4e13, equity=4.0e14, liabilities=1.14e14,
                                 operating_income=3.2e13, dps=1446.0, fy_end=date(2024, 12, 31)))
    db.add(models.StockFinancial(code="005930", year=2023, rcept_date=date(2024, 3, 12), fs_div="CFS", revenue=2.6e14,
                                 assets=4.5e14, net_income=-1e12, equity=0.0, dps=None))
    db.commit()
    j = client.get("/stocks/005930/profile", params={"as_of": "2025-03-10"}).json()
    assert [f["year"] for f in j["financials"]] == [2023]  # 2024 사업보고서는 공시 전
    f = j["financials"][0]
    assert f["roe"] is None and f["dividend_yield"] is None and f["net_income"] == -1e12  # 자본 0·배당 미수집
    j = client.get("/stocks/005930/profile", params={"as_of": "2025-03-11"}).json()
    f = j["financials"][0]
    assert f["year"] == 2024 and f["roe"] == 8.5 and f["operating_income"] == 3.2e13
    assert f["base_close"] == {"date": "2024-12-27", "close": 53000.0}  # 결산일 직전 거래일 종가
    assert f["dividend_yield"] == round(1446 / 53000 * 100, 2)
    assert "자본총계" in j["formulas"]["roe"] and "종가" in j["formulas"]["dividend_yield"]
    assert find_issues(json.dumps(j, ensure_ascii=False)) == []


def test_dividend_yield_over_100_hidden(client, db):
    """주당배당금 > 기준 종가(100% 초과)는 숨기고 원자료(dps)는 그대로, 50~100%는 보인다."""
    db.add(models.DailyPrice(code="005930", date=date(2024, 12, 30), open=1, high=1, low=1, close=6000.0, volume=1))
    db.add(models.DailyPrice(code="005930", date=date(2023, 12, 28), open=1, high=1, low=1, close=6000.0, volume=1))
    db.add(models.StockFinancial(code="005930", year=2024, rcept_date=date(2025, 3, 11), fs_div="CFS",
                                 dps=1_809_965_900.0, fy_end=date(2024, 12, 31)))
    db.add(models.StockFinancial(code="005930", year=2023, rcept_date=date(2024, 3, 11), fs_div="CFS",
                                 dps=4500.0, fy_end=date(2023, 12, 31)))
    db.commit()
    fs = client.get("/stocks/005930/profile", params={"as_of": "2025-06-01"}).json()["financials"]
    assert fs[0]["year"] == 2024 and fs[0]["dps"] is None and fs[0]["dividend_yield"] is None and fs[0]["dividend_hidden"]
    assert db.get(models.StockFinancial, ("005930", 2024)).dps == 1_809_965_900.0  # 원자료는 그대로
    assert fs[1]["year"] == 2023 and fs[1]["dividend_yield"] == 75.0 and fs[1]["dps"] == 4500 and not fs[1]["dividend_hidden"]
