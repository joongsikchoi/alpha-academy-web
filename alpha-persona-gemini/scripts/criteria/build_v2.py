# -*- coding: utf-8 -*-
"""팀 기준 JSON v1(origin/ai-data:ai/train/criteria/{inv}.json) → 공통 v2 스키마 변환·보강.

사용: python build_v2.py            (여섯 명 모두 다시 만들어 이 폴더에 {inv}.json으로 씀). python build_v2.py asness dennis 처럼 골라서도 됨
- 팀 원본 v1 파일은 읽기만 한다. v2는 이 폴더의 별도 파일이다.
- 기준선 숫자·판정 규칙은 v1 값을 그대로 옮긴다(바꾸면 회귀 비교에서 드러남).
- 보강: 원칙·기준마다 근거(evidence)를 붙인다. 원문 인용(quote)은 로컬 원문 파일에서 글자 그대로 확인한 것만 넣는다.
  로컬에 원문이 없는 출처는 evidence_status = "not_in_local_sources"로 남기고 인용을 만들지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from paths import CRITERIA_DIR  # noqa: E402
import criteria_tool as C  # noqa: E402

SCHEMA = "persona-criteria/v2"
VERSION = "v2.0"
AS_OF = "2026-12-04"

# ---------------------------------------------------------------- 로컬 원문 경로(저장소 루트 기준)
BL = "buffett_research/raw/shareholder_letters/www.berkshirehathaway.com__letters__{}"
AW = "dalio_research/raw/bridgewater_research/spec_pages/www.bridgewater.com__resources__all-weather-story.pdf"
BDC = "dalio_research/raw/bridgewater_research/spec_pages/www.bridgewater.com__big-debt-crises__principles-for-navigating-big-debt-crises-by-ray-dalio.pdf"
EMW = "dalio_research/raw/official_articles/economicprinciples/pdf_direct/ray_dalio__how_the_economic_machine_works__leveragings_and_deleveragings.pdf"
SUB_INV = "dalio_research/raw/official_articles/substack/posts_api/investment-principles-what-should.json"
SUB_BROKE = "dalio_research/raw/official_articles/substack/posts_api/how-countries-go-broke-the-dynamic.json"
X_WOOD = "old_캐시우드_데이터.xlsx"
X_BURRY = "old_마이클버리_데이터.xlsx"
X_DALIO = "old_레이달리오_데이터.xlsx"
SECW = "old_캐시우드/data/wood_13f_sector_weights.csv"
RPT = "AI팀_성능모델_v1/3_보고서/{}"


def q(quote: str, doc: str, path: str) -> dict:
    """원문 인용 근거. validate_v2.py가 path 파일에서 quote가 글자 그대로 있는지 다시 확인한다."""
    return {"kind": "quote", "quote": quote, "doc": doc, "path": path}


def d(claim: str, path: str, check: dict | None = None) -> dict:
    """데이터 근거(13F 엑셀·팀 보고서). check가 있으면 validate_v2.py가 값을 다시 대조한다."""
    e = {"kind": "data", "claim": claim, "path": path}
    if check:
        e["check"] = check
    return e


def nl(src: str, why: str) -> dict:
    """로컬에 원문이 없는 출처. 인용을 만들지 않고 표시만 한다."""
    return {"kind": "not_in_local_sources", "doc": src, "note": why}


# ---------------------------------------------------------------- 버핏
BUF_EVID = {
    "BUF-P01": [q("The primary test of managerial economic performance is the achievement of a high earnings rate on equity capital "
                  "employed (without undue leverage, accounting gimmickry, etc.) and not the achievement of consistent gains in earnings per share.",
                  "Berkshire Hathaway Shareholder Letter 1979", BL.format("1979.html"))],
    "BUF-P02": [q('A truly great business must have an enduring "moat" that protects excellent returns on invested capital.',
                  "Berkshire Hathaway Shareholder Letter 2007", BL.format("2007ltr.pdf"))],
    "BUF-P03": [q('demonstrated consistent earning power (future projections are of little interest to us, nor are "turnaround" situations)',
                  "Berkshire Hathaway Shareholder Letter 1989 (Acquisition Criteria)", BL.format("1989.html"))],
    "BUF-P04": [q("This table offers the strongest argument I can muster against ever using borrowed money to own stocks.",
                  "Berkshire Hathaway Shareholder Letter 2017", BL.format("2017ltr.pdf")),
                q("businesses earning good returns on equity while employing little or no debt",
                  "Berkshire Hathaway Shareholder Letter 1989 (Acquisition Criteria)", BL.format("1989.html")),
                nl("Berkshire Owner's Manual", "버크셔 오너스 매뉴얼 원문이 로컬 buffett_research/raw에 없어 인용하지 않음")],
    "BUF-P05": [q("It's far better to buy a wonderful company at a fair price than a fair company at a wonderful price.",
                  "Berkshire Hathaway Shareholder Letter 1989", BL.format("1989.html"))],
    "BUF-P06": [q("The size of that circle is not very important; knowing its boundaries, however, is vital.",
                  "Berkshire Hathaway Shareholder Letter 1996", BL.format("1996.html"))],
    "BUF-P07": [q("Growth is always a component in the calculation of value",
                  "Berkshire Hathaway Shareholder Letter 1992", BL.format("1992.html")),
                q("Growth benefits investors only when the business in point can invest at incremental returns that are enticing",
                  "Berkshire Hathaway Shareholder Letter 1992", BL.format("1992.html"))],
    "BUF-P08": [q('"Price is what you pay; value is what you get."', "Berkshire Hathaway Shareholder Letter 2008", BL.format("2008ltr.pdf"))],
    "BUF-P09": [q('we can gain some insights about what may be called "owner earnings."', "Berkshire Hathaway Shareholder Letter 1986",
                  BL.format("1986.html")),
                q("less ( c ) the average annual amount of capitalized expenditures for plant and equipment",
                  "Berkshire Hathaway Shareholder Letter 1986", BL.format("1986.html"))],
    "BUF-P10": [q("simple businesses (if there's lots of technology, we won't understand it)",
                  "Berkshire Hathaway Shareholder Letter 1989 (Acquisition Criteria)", BL.format("1989.html"))],
}
BUF_NEW_PRINCIPLES = [
    {"id": "BUF-P09", "title": "오너 어닝", "text": "가치 평가에 쓸 이익은 회계 이익이 아니라, 보고 이익에 감가상각 등을 더하고 사업 유지에 필요한 평균 설비투자를 뺀 '오너 어닝'이다.",
     "source": "Berkshire Hathaway Shareholder Letter 1986", "added_in": "v2"},
    {"id": "BUF-P10", "title": "단순한 사업", "text": "인수 기준에 '단순한 사업(기술이 많이 들어가면 이해하지 못한다)'을 둔다.",
     "source": "Berkshire Hathaway Shareholder Letter 1989 (Acquisition Criteria)", "added_in": "v2"},
]
BUF_TITLES = {"BUF-P01": "자기자본이익률", "BUF-P02": "해자", "BUF-P03": "입증된 수익력", "BUF-P04": "낮은 부채", "BUF-P05": "적정 가격",
              "BUF-P06": "능력 범위", "BUF-P07": "성장과 가치", "BUF-P08": "가격과 가치"}
BUF_CRIT = {
    # id: (metric spec, rule spec, extra)
    "roe_latest": dict(metric={"key": "roe_approx", "unit": "%", "decimals": 1}, principles=["BUF-P01"],
                       on_missing=[{"reason": "PER이 0 이하이거나 없음(적자·산출 불가)", "if": {"not": {"metric": "per", "op": ">", "value": 0}}}]),
    "roe_consistency": dict(metric={"key": "year_end_count_roe_ge", "params": {"min_roe": 10, "years": 5}, "unit": "회", "decimals": 0,
                                    "period": "year_end"}, principles=["BUF-P02"],
                            on_missing=[{"reason": "연말 지표가 {n_year_end}개뿐(5개 필요)"}]),
    "no_loss_years": dict(metric={"key": "year_end_loss_count", "params": {"years": 5}, "unit": "회", "decimals": 0, "period": "year_end"},
                          principles=["BUF-P03"], on_missing=[{"reason": "연말 지표가 {n_year_end}개뿐(5개 필요)"}]),
    "leverage": dict(metric={"key": "assets_to_book_equity", "unit": "배", "decimals": 2}, principles=["BUF-P04"],
                     not_applicable={"if": {"sector_in": ["금융"]}, "keep_value": False}),
    "earnings_yield": dict(metric={"key": "per_positive", "unit": "배", "decimals": 2}, principles=["BUF-P05", "BUF-P08"],
                           on_missing=[{"reason": "PER이 0 이하이거나 없음(적자·산출 불가)"}]),
    "roic": dict(principles=["BUF-P07"], manual={"reason": "팀 데이터에 순차입금·세율이 없어 이 정의로는 계산하지 않음({data_status})",
                                                  "reference": {"tool": "kr_financials", "field": "ROIC 5년 평균(%)",
                                                                "note": "정의·기간이 달라 판정에 쓰지 않는 참고값"}}),
    "fcf_margin": dict(principles=["BUF-P09"], manual={"reason": "영업현금흐름 미수집({data_status})",
                                                        "reference": {"tool": "kr_financials", "field": "FCF 마진 5년 평균(%)",
                                                                      "note": "기간이 달라 판정에 쓰지 않는 참고값"}}),
    "understandable": dict(principles=["BUF-P06", "BUF-P10"], manual={"reason": "정성 질문(사용자·사업보고서로 확인)"}),
}

# ---------------------------------------------------------------- 달리오
DAL_EVID = {
    "DAL-P01": [q('my "holy grail of investing" is to *strive to have 15 good uncorrelated investments that are risk balanced',
                  "Ray Dalio, Investment Principles (Substack)", SUB_INV),
                nl("Ray Dalio, Principles: Life and Work (2017)", "책 원문이 로컬에 없음. '15~20개', '약 80%' 수치는 로컬 원문으로 확인하지 못함")],
    "DAL-P02": [q("It is as simple as holding four different portfolios each with the same risk, each of which does well in a particular "
                  "environment: when (1) inflation rises, (2) inflation falls, (3) growth rises, and (4) growth falls relative to expectations.",
                  "Bridgewater Associates, The All Weather Story (2012)", AW)],
    "DAL-P03": [q("The typical institutional portfolio had (and still has) roughly 60% of its dollars invested in equities and as a result almost all of its risk.",
                  "Bridgewater Associates, The All Weather Story (2012)", AW)],
    "DAL-P04": [q("a bunch of them generally add up to a long-term debt cycle", "Ray Dalio, Principles for Navigating Big Debt Crises (2018)", BDC),
                nl("Ray Dalio, How the Economic Machine Works (2013, 영상·글)",
                   "영상 원고가 로컬에 없음. '세 힘'과 '한 사람의 지출은 다른 사람의 소득' 문장은 로컬 원문으로 확인하지 못함")],
    "DAL-P05": [q("since debts can't rise faster than money and income forever, there are limits to debt growth",
                  "Ray Dalio, How the Economic Machine Works: Leveragings and Deleveragings", EMW),
                nl("Ray Dalio, How the Economic Machine Works (2013, 영상)", "세 가지 경험칙 문장(영상 마지막 부분)은 로컬 원문으로 확인하지 못함")],
    "DAL-P06": [q("There are four types of levers that policy makers can pull to bring debt and debt service levels down relative to the income "
                  "and cash flow levels that are required to service them", "Ray Dalio, Principles for Navigating Big Debt Crises (2018)", BDC),
                q('The key to creating a "beautiful deleveraging"', "Ray Dalio, Principles for Navigating Big Debt Crises (2018)", BDC)],
    "DAL-P07": [q("Markets move based on shifts in conditions relative to the conditions that are priced in. This is the definition of a surprise.",
                  "Bridgewater Associates, The All Weather Story (2012)", AW)],
    "DAL-P08": [nl("Ray Dalio, Principles: Life and Work (2017)", "책 원문이 로컬에 없음")],
    "DAL-P09": [nl("Ray Dalio, Principles: Life and Work (2017)", "책 원문이 로컬에 없음")],
    "DAL-P10": [nl("Ray Dalio, Principles for Dealing with the Changing World Order (2021)",
                   "로컬 economicprinciples.org 페이지는 목록·구독 안내뿐이고 본문이 없음")],
    "DAL-P11": [q("debt service will build up like plaque that squeezes out other spending", "Ray Dalio, How Countries Go Broke (Substack)", SUB_BROKE),
                q("a central government has a central bank that can print money (which devalues it)", "Ray Dalio, How Countries Go Broke (Substack)",
                  SUB_BROKE)],
    "DAL-P12": [nl("Ray Dalio, Principles: Life and Work (2017)", "책 원문이 로컬에 없음")],
    "DAL-P13": [d("브리지워터 13F 2026-Q2 보유 종목 997개(미국 상장 주식·ETF 롱)", X_DALIO,
                  {"sheet": "분기지표", "where": {"투자자": "달리오", "분기": "2026-Q2"}, "column": "종목 수", "equals": 997})],
}
DAL_TITLES = {"DAL-P01": "성배(무상관 분산)", "DAL-P02": "올웨더 4국면", "DAL-P03": "리스크 패리티", "DAL-P04": "경제 기계", "DAL-P05": "부채와 소득",
              "DAL-P06": "디레버리징 수단", "DAL-P07": "기대와 놀라움", "DAL-P08": "고통+반성=발전", "DAL-P09": "1982년의 실수",
              "DAL-P10": "변화하는 세계 질서", "DAL-P11": "국가 부채 사이클", "DAL-P12": "아이디어 성과주의", "DAL-P13": "13F 해석 한계"}
DAL_CRIT = {
    "D1": dict(key="corr_kospi", metric={"key": "corr_kospi", "unit": "", "decimals": 2}),
    "D2": dict(key="beta_kospi", metric={"key": "beta_kospi", "unit": "", "decimals": 2}),
    "D3": dict(key="vol_ratio", metric={"key": "vol_ratio", "unit": "배", "decimals": 2}),
    "D4": dict(key="mdd_1y", metric={"key": "mdd_1y", "unit": "%", "decimals": 1}),
    "D5": dict(key="assets_to_equity_mcap", metric={"key": "assets_to_equity_mcap", "unit": "배", "decimals": 2},
               not_applicable={"if": {"all": [{"sector_in": ["금융"]}, {"metric": "self", "op": ">=", "value": 8}]}, "keep_value": True}),
    "D6": dict(key="profit_roe", metric={"key": "roe_approx", "unit": "%", "decimals": 1, "compare": "raw"},
               rule={"type": "bands", "pass": {"op": ">=", "value": 8}, "else": "부분"},
               on_missing=[{"if": {"metric": "per", "op": ">", "value": 0}, "status": "부분", "reason": None},
                           {"if": {"present": "pbr"}, "status": "미충족", "reason": "PER 미산출(적자이거나 자료 없음)"},
                           {"reason": "PER 미산출(적자이거나 자료 없음)"}]),
    "D7": dict(key="regime_sensitivity", manual={"reason": "업종 → 국면 분류표가 팀 기준에 없어 판정하지 않음(설명용 항목)", "value_from": "sector",
                                                  "threshold_text_from": "pass"}),
}

# ---------------------------------------------------------------- 우드
WOOD_EVID = {
    **{p: [nl(src, "ARK 원문(웹·PDF)이 로컬에 저장돼 있지 않음. 문장은 팀 요약")] for p, src in [
        ("WOOD-P1", "ARK Invest, Big Ideas 2026"), ("WOOD-P2", "ARK Invest, Big Ideas 2026"), ("WOOD-P3", "ARK Investment Process"),
        ("WOOD-P4", "ARK Investment Process"), ("WOOD-P5", "ARK 고객센터 How does ARK value companies"),
        ("WOOD-P6", "ARK 고객센터 How long should I invest in the ARK ETFs"), ("WOOD-P7", "ARK Investment Process")]},
    "WOOD-P8": [d("직전 분기 수익률 하위 20%: 늘림 41% / 줄임 13%, 상위 20%: 늘림 19% / 줄임 46%", RPT.format("팀원모델_한국주식_적용점검.md"),
                  {"contains": ["| 하위 20% | 41% / 13% |", "| 상위 20% | 19% / 46% |"]})],
    "WOOD-P9": [d("2026-Q2 13F 190종목", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2026-Q2"}, "column": "종목 수", "equals": 190}),
                d("2026-Q2 상위 10종목 비중 39%", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2026-Q2"}, "column": "상위10 비중",
                                                    "round": 2, "equals": 0.39}),
                d("2026-Q2 업종 비중 IT 46.2%·헬스케어 16.8%·경기소비재 10.0%·금융 9.7%·산업재 9.3%", SECW,
                  {"csv_where": {"quarter": "2026-Q2"}, "key": "sector", "column": "weight", "round": 3,
                   "equals_map": {"IT": 0.462, "헬스케어": 0.168, "경기소비재": 0.100, "금융": 0.097, "산업재": 0.093}})],
    "WOOD-P10": [d("매출 규모·매출 성장·우드 업종 비중 3특징으로 미국 분기 AUC 0.773", RPT.format("우드_신규편입모델_실험.md"),
                   {"contains": ["**규모 + 성장 + 우드 업종 비중 (추천)** | **0.773**"]})],
    "WOOD-P11": [d("13F 주식 평가액 2021-Q2 537억 달러", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2021-Q2"},
                                                         "column": "주식 평가액 합(USD)", "scale": 1e-8, "round": 0, "equals": 537}),
                 d("13F 주식 평가액 2022-Q4 115억 달러", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2022-Q4"},
                                                         "column": "주식 평가액 합(USD)", "scale": 1e-8, "round": 0, "equals": 115}),
                 d("2022-Q3 전량 매도 113종목", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2022-Q3"}, "column": "전량 매도 수",
                                                    "equals": 113}),
                 d("종목 수 2022-Q2 339개 → 2022-Q3 235개", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2022-Q2"},
                                                               "column": "종목 수", "equals": 339}),
                 d("2022-Q3 종목 수 235개", X_WOOD, {"sheet": "분기지표", "where": {"투자자": "우드", "분기": "2022-Q3"}, "column": "종목 수",
                                                 "equals": 235})],
}
WOOD_TITLES = {"WOOD-P1": "5대 혁신 플랫폼", "WOOD-P2": "융합", "WOOD-P3": "파괴적 혁신의 정의", "WOOD-P4": "비용 하락 곡선", "WOOD-P5": "3~5년 관점",
               "WOOD-P6": "7년 이상 장기 관점", "WOOD-P7": "종목 점검 6항목", "WOOD-P8": "하락 종목 늘림(13F)", "WOOD-P9": "업종 비중(13F)",
               "WOOD-P10": "신규 편입 패턴(13F)", "WOOD-P11": "2021~2022 축소(13F)"}
WOOD_CRIT = {
    "W-C1": dict(key="rev_growth_1y", metric={"key": "rev_growth_1y", "unit": "%", "decimals": 1, "compare": "raw", "period": "fin_span:1",
                                              "outputs": ["industry", "industry_percentile"]},
                 rule={"type": "any_of", "rules": [{"op": ">=", "value": 25}, {"metric": "rev_growth_industry_pct", "op": ">=", "value": 80}]}),
    "W-C2": dict(key="rev_cagr_3y", metric={"key": "rev_cagr_3y", "unit": "%", "decimals": 1, "period": "fin_span:3"},
                 rule={"type": "threshold", "op": ">=", "value": 15}),
    "W-C3": dict(key="theme_level", manual={"reason": "팀 판단(사업보고서 기반) 표가 팀 데이터에 없어 판정하지 않음"}),
    "W-C4": dict(key="capex_to_revenue", metric={"key": "capex_to_revenue", "unit": "%", "decimals": 1},
                 rule={"type": "threshold", "op": ">=", "value": 5}),
    "W-C5": dict(key="wood_sector_weight", metric={"key": "sector_weight", "params": {"table": "sector_weights_2026Q2", "scale": 100},
                                                   "unit": "%", "decimals": 1, "outputs": ["sector"]},
                 rule={"type": "threshold", "op": ">=", "value": 10},
                 on_missing=[{"if": {"all": [{"present": "sector"}, {"present": "table:sector_weights_2026Q2"}]}, "status": "미충족",
                              "value": 0.0, "reason": "2026-Q2 13F에 이 업종 비중이 없음"},
                             {"reason": "업종 정보 없음"}]),
}

# ---------------------------------------------------------------- 버리
BUR_EVID = {
    "BUR-P01": [d("규모 통제 후 최근 1년 시총이 많이 빠진 3분위 편입률 0.26% vs 덜 빠진 3분위 0.18%", RPT.format("버리_신규편입모델_실험.md"),
                  {"contains": ["| 최근 1년 시총 변화 | **0.26%** / 0.21% / 0.18%"]}),
                nl("guide/LLM페르소나_작업_가이드라인.docx 2장", "가이드 문서가 연결된 로컬 폴더에 없음")],
    "BUR-P02": [d("B/M 상위 3분위 편입률 0.26% vs 하위 0.20%", RPT.format("버리_신규편입모델_실험.md"), {"contains": ["| 저PBR (B/M) | 0.20% / 0.19% / **0.26%** |"]}),
                nl("knowledge/claude/05-detail-4-education.md 2-4", "교육 상세 문서가 연결된 로컬 폴더에 없음")],
    "BUR-P03": [d("이익수익률 상위 3분위 0.31% vs 하위 0.14%", RPT.format("버리_신규편입모델_실험.md"), {"contains": ["| 이익수익률 (E/P) | 0.14% / 0.19% / **0.31%** |"]}),
                nl("knowledge/claude/05-detail-4-education.md 2-4", "교육 상세 문서가 연결된 로컬 폴더에 없음")],
    "BUR-P04": [nl("Michael Lewis, The Big Short (2010)", "책 원문이 로컬에 없음")],
    "BUR-P05": [nl("Market Folly 2019-08; SEC SC 13D 2020; GuruFocus 2019", "웹 원문이 로컬에 저장돼 있지 않음")],
    "BUR-P06": [d("2021-Q2 PUT: TSLA·ARKK", X_BURRY, {"sheet": "버리_보유", "where": {"분기": "2021-Q2", "옵션(PUT/CALL)": "PUT"}, "column": "티커",
                                                  "contains_all": ["TSLA", "ARKK"]}),
                d("2023-Q2 PUT: SPY·QQQ", X_BURRY, {"sheet": "버리_보유", "where": {"분기": "2023-Q2", "옵션(PUT/CALL)": "PUT"}, "column": "티커",
                                                 "contains_all": ["SPY", "QQQ"]}),
                d("2025-Q3 PUT: PLTR·NVDA", X_BURRY, {"sheet": "버리_보유", "where": {"분기": "2025-Q3", "옵션(PUT/CALL)": "PUT"}, "column": "티커",
                                                   "contains_all": ["PLTR", "NVDA"]})],
    "BUR-P07": [nl("knowledge/claude/05-detail-4-education.md 2-4", "교육 상세 문서가 연결된 로컬 폴더에 없음")],
}
BUR_CRIT_LINK = {"C1": ["BUR-P01"], "C2": ["BUR-P02"], "C3": ["BUR-P03"], "F1": [], "S1": ["BUR-P02"], "S2": ["BUR-P01"], "S3": ["BUR-P04"],
                 "S4": ["BUR-P03"], "W1": ["BUR-P06"], "W2": ["BUR-P06"], "Q1": ["BUR-P07"]}
BUR_METRIC = {"drawdown_52w": ("drawdown_52w", "%", 1, None), "pbr": ("pbr", "배", 2, None), "profitable": ("per", "배", 2, None),
              "marcap_pct": ("marcap_pct", "%", 1, None), "roe": ("roe_approx", "%", 1, None),
              "revenue_growth": ("rev_change_2y", "%", 1, "fin_span:2"), "debt_ratio": ("debt_ratio_book", "%", 1, None),
              "pbr_high": ("pbr", "배", 2, None), "pos_52w": ("pos_52w", "%", 1, None)}

OP_KO = {">=": "이상", "<=": "이하", ">": "초과", "<": "미만"}
OP_SYM = {"≤": "<=", "≥": ">=", "<": "<", ">": ">"}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def split_source(src: str | None) -> tuple[list[str], list[str]]:
    """v1 source 문자열을 문헌 출처와 데이터 경로로 나눈다(달리오 v1은 둘이 섞여 있음)."""
    lit, data = [], []
    for part in [s.strip() for s in (src or "").split(";") if s.strip()]:
        if "팀 설정 기준" in part:
            continue
        if part.startswith(("quant/", "ai-status/", "models/", "backend/", "data/", "knowledge/", "guide/", "ai/")) or ".parquet" in part:
            (data if (".parquet" in part or part.startswith(("quant/", "models/", "backend/", "data/"))) else lit).append(part)
        else:
            lit.append(part)
    return lit, data


def parse_band(txt: str):
    """'≤ 0.5' / '0.5 ~ 0.8' / '> 4.0배' / '≥ -30%' → v2 조건."""
    import re
    t = txt.replace("%", "").replace("배", "").strip()
    m = re.match(r"^(≤|≥|<|>)\s*(-?[\d.]+)$", t)
    if m:
        return {"op": OP_SYM[m.group(1)], "value": float(m.group(2))}
    m = re.match(r"^(-?[\d.]+)\s*~\s*(-?[\d.]+)$", t)
    if m:
        a, b = sorted([float(m.group(1)), float(m.group(2))])
        return {"between": [a, b]}
    return None


def criterion(base: dict, **kw) -> dict:
    out = {k: v for k, v in base.items() if v is not None}
    out.update({k: v for k, v in kw.items() if v is not None})
    return out


def principles_v2(v1_list: list[dict], titles: dict, evid: dict, extra: list[dict] | None = None) -> list[dict]:
    out = []
    for p in v1_list + (extra or []):
        pid = p.get("id") or p.get("doc_id")
        ev = evid.get(pid, [])
        kinds = {e["kind"] for e in ev}
        status = ("verified" if kinds <= {"quote", "data"} else "partial") if kinds & {"quote", "data"} else "not_in_local_sources"
        out.append(criterion({"id": pid, "title": p.get("title") or titles.get(pid), "text": p.get("text") or p.get("summary"),
                              "source": p.get("source"), "evidence_status": status, "evidence": ev, "added_in": p.get("added_in")}))
    return out


def build_buffett(v1: dict) -> dict:
    crit = []
    for c in v1["criteria"]:
        spec = BUF_CRIT[c["key"]]
        lit, data = split_source(c.get("source"))
        base = {"id": c["key"], "key": c["key"], "label": c["label"], "role": "core", "metric_desc": c["metric"]}
        if "manual" in spec:
            m = dict(spec["manual"])
            m["reason"] = m["reason"].format(data_status=c.get("data_status"))
            rule = {"type": "manual", **m}
            if c.get("question"):
                rule["question"] = c["question"]
            thr = f"{c['threshold']}% {OP_KO[c['rule']]}" if c.get("threshold") is not None and c["rule"] in OP_KO else None
            crit.append(criterion(base, rule=rule, threshold_text=thr, why=c.get("why"), principles=spec["principles"],
                                  source=lit, data={"source": c.get("data"), "status": c.get("data_status")}))
            continue
        unit = spec["metric"]["unit"]
        rule = {"type": "threshold", "op": c["rule"], "value": c["threshold"]}
        crit.append(criterion(base, metric=spec["metric"], rule=rule, threshold_text=f"{c['threshold']}{unit} {OP_KO[c['rule']]}",
                              on_missing=spec.get("on_missing"), not_applicable=(
                                  {**spec["not_applicable"], "reason": c.get("na_when")} if spec.get("not_applicable") else None),
                              why=c.get("why"), principles=spec["principles"], source=lit,
                              data={"source": c.get("data"), "status": c.get("data_status")}, na_when_v1=c.get("na_when")))
    return {
        "summary": {"count_roles": ["core"], "template": "버핏 기준 {n}개 중 {pass}개 충족", "unknown_suffix": ", 확인 필요·자료 없음 {unknown}개"},
        "criteria": crit,
        "principles": principles_v2(v1["principles"], BUF_TITLES, BUF_EVID, BUF_NEW_PRINCIPLES),
        "output_rule": v1.get("output_rule"), "reference": {},
    }


def build_dalio(v1: dict) -> dict:
    crit = []
    for c in v1["criteria"]:
        spec = DAL_CRIT[c["id"]]
        lit, data = split_source(c.get("source"))
        base = {"id": c["id"], "key": spec["key"], "label": c["name"], "role": "core", "metric_desc": c["metric"]}
        thr = f"충족 {c['pass']} / 부분 {c['neutral']} / 미충족 {c['fail']}"
        common = dict(why=c.get("why"), principles=c.get("principle"), source=lit,
                      data={"source": "; ".join(data) or None, "status": "보유"}, bands_v1={"pass": c["pass"], "neutral": c["neutral"], "fail": c["fail"]})
        if "manual" in spec:
            m = {k: v for k, v in spec["manual"].items() if k != "threshold_text_from"}
            crit.append(criterion(base, rule={"type": "manual", **m}, threshold_text=c["pass"], **common))
            continue
        rule = spec.get("rule") or {"type": "bands", "pass": parse_band(c["pass"]), "fail": parse_band(c["fail"]), "else": "부분"}
        na = spec.get("not_applicable")
        crit.append(criterion(base, metric=spec["metric"], rule=rule, threshold_text=thr, on_missing=spec.get("on_missing"),
                              not_applicable=({**na, "reason": c.get("exception")} if na else None), **common))
    return {
        "summary": {"count_roles": ["core"], "template": "달리오 기준 {n}개 중 충족 {pass}개, 부분 {partial}개",
                    "unknown_suffix": ", 확인 필요·자료 없음 {unknown}개"},
        "criteria": crit,
        "principles": principles_v2(v1["principles"], DAL_TITLES, DAL_EVID),
        "output_rule": "충족·부분·미충족과 근거 문장만 보여 주고 점수는 내지 않는다.",
        "reference": {"benchmark": v1.get("benchmark"), "portfolio_checks": v1.get("portfolio_checks"), "asof_data_v1": v1.get("asof_data")},
        "limits": v1.get("limits"),
    }


def build_wood(v1: dict) -> dict:
    crit = []
    for c in v1["criteria"]:
        spec = WOOD_CRIT[c["id"]]
        lit, data = split_source(c.get("source"))
        base = {"id": c["id"], "key": spec["key"], "label": c["name"], "role": "core", "metric_desc": c["metric"]}
        common = dict(threshold_text=c["rule"], why=c.get("why"), principles=c.get("principle"), source=lit,
                      data={"source": c.get("data"), "status": "정성" if "manual" in spec else "보유"})
        if "manual" in spec:
            crit.append(criterion(base, rule={"type": "manual", **spec["manual"]}, **common))
            continue
        crit.append(criterion(base, metric=spec["metric"], rule=spec["rule"], on_missing=spec.get("on_missing"), **common))
    j = v1.get("judgement")
    return {
        "summary": {"count_roles": ["core"], "template": "우드 기준 {n}개 중 {pass}개 충족", "unknown_suffix": ", 확인 필요·자료 없음 {unknown}개",
                    "bands": [{"min_pass": 4, "text": "우드 기준과 많이 겹침"}, {"min_pass": 2, "text": "일부 겹침"}, {"min_pass": 0, "text": "겹치는 점이 적음"}]},
        "criteria": crit,
        "principles": principles_v2(v1["principles"], WOOD_TITLES, WOOD_EVID),
        "output_rule": j,
        "reference": {"sector_weights_2026Q2": v1.get("sector_weights_2026Q2"), "reference_metrics": v1.get("reference_metrics"),
                      "not_important": v1.get("not_important"), "source_keys": v1.get("sources"), "as_of_v1": v1.get("as_of")},
    }


def build_burry(v1: dict) -> dict:
    crit = []
    for c in v1["criteria"]:
        lit, data = split_source(c.get("source"))
        base = {"id": c["id"], "key": c["key"], "label": c["label"], "role": c["role"], "metric_desc": c["metric"]}
        common = dict(why=c.get("why"), principles=BUR_CRIT_LINK[c["id"]], source=lit, data={"source": c.get("data"), "status": c.get("data_status")},
                      na_when_v1=c.get("na_when"))
        if c.get("data_status") in ("미보유", "질문", "정성") or c.get("rule") == "question":
            reason = "영업현금흐름 미수집" if c.get("data_status") == "미보유" else "정성 질문(사용자 확인)"
            thr = f"{c['threshold']}% {OP_KO[c['rule']]}" if c.get("threshold") is not None and c["rule"] in OP_KO else None
            crit.append(criterion(base, rule={"type": "manual", "reason": reason}, threshold_text=thr, **common))
            continue
        mkey, unit, nd, period = BUR_METRIC[c["key"]]
        metric = {"key": mkey, "unit": unit, "decimals": nd}
        if period:
            metric["period"] = period
        on_missing = None
        thr = f"{c['threshold']}{unit} {OP_KO[c['rule']]}"
        if c["key"] == "profitable":
            on_missing = [{"if": {"present": "pbr"}, "status": "미충족", "reason": "PER 없음(적자 또는 미산출)"}, {"reason": None}]
            thr = "0배 초과"
        crit.append(criterion(base, metric=metric, rule={"type": "threshold", "op": c["rule"], "value": c["threshold"]}, threshold_text=thr,
                              on_missing=on_missing, **common))
    return {
        "summary": {"count_roles": ["core"], "template": "버리 핵심 기준 {n}개 중 {pass}개 충족", "unknown_suffix": ", 확인 필요·자료 없음 {unknown}개",
                    "all_pass_suffix": " (버리의 과거 공시 행동 패턴과 닮은 편)"},
        "role_status": {"warning": {"충족": "경고 해당", "미충족": "경고 아님"}},
        "criteria": crit,
        "principles": principles_v2(v1["principles"], {}, BUR_EVID),
        "output_rule": v1.get("output_rule"), "reference": {},
    }


NAMES = {"buffett": "워런 버핏", "dalio": "레이 달리오", "wood": "캐시 우드", "burry": "마이클 버리",
         "asness": "클리프 애스니스", "dennis": "리처드 데니스"}
import build_quant_v2 as Q  # noqa: E402  퀀트 페르소나(애스니스·데니스, 2026-12-07 추가)
BUILD = {"buffett": build_buffett, "dalio": build_dalio, "wood": build_wood, "burry": build_burry,
         "asness": Q.build_asness, "dennis": Q.build_dennis}


def build(inv: str) -> dict:
    p = C.team_file(f"ai/train/criteria/{inv}.json")
    v1 = json.loads(p.read_text(encoding="utf-8"))
    body = BUILD[inv](v1)
    doc = {
        "schema": SCHEMA, "persona": inv, "display_name": NAMES[inv], "version": VERSION, "as_of": AS_OF,
        "derived_from": {"file": f"ai/train/criteria/{inv}.json", "ref": C.TEAM_BRANCH, "version": v1.get("version"), "sha256": sha256(p)},
        "note": v1.get("note"),
        "team_note": C.TEAM_NOTE,
        **body,
    }
    return {k: v for k, v in doc.items() if v not in (None, {}, [])} | {"criteria": doc["criteria"], "principles": doc["principles"]}


if __name__ == "__main__":
    for inv in sys.argv[1:] or list(BUILD):
        doc = build(inv)
        (CRITERIA_DIR / f"{inv}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(inv, len(doc["criteria"]), "criteria,", len(doc["principles"]), "principles")
