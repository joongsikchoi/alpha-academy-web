"""달리오 경기·부채 사이클 관점의 거시 지표 정의.

열 설명
- key: 내부 이름 / src: fred|ecos / id: FRED series_id 또는 ECOS '통계코드/주기/항목1[/항목2]'
- freq: D|M|Q / lag: 기간 종료 후 처음 알 수 있는 날까지의 보수적 일수(빈티지가 없을 때 사용)
- vintage: True면 ALFRED(FRED 실시간 기간) 빈티지를 모두 받아 발표일 기준으로 씀
- role: 달리오 프레임에서의 역할 (growth | inflation | policy | curve | credit | debt | fx | liquidity)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Ind:
    key: str
    src: str
    id: str
    freq: str
    lag: int
    vintage: bool
    role: str
    name: str
    unit: str
    why: str


INDICATORS: list[Ind] = [
    # ── 미국: 성장
    Ind("us_gdp", "fred", "GDPC1", "Q", 30, True, "growth", "미국 실질 GDP", "10억 달러(2017년 연쇄)", "성장 국면의 기준. 속보치 이후 수정이 커서 빈티지 필수"),
    Ind("us_ngdp", "fred", "GDP", "Q", 30, True, "growth", "미국 명목 GDP", "10억 달러", "명목 성장률 vs 장기 금리(r-g) 비교용"),
    Ind("us_indpro", "fred", "INDPRO", "M", 17, True, "growth", "미국 산업생산지수", "2017=100", "월간 성장 방향"),
    Ind("us_payems", "fred", "PAYEMS", "M", 7, True, "growth", "미국 비농업 고용", "천 명", "월간 성장 방향(고용)"),
    Ind("us_unrate", "fred", "UNRATE", "M", 7, True, "growth", "미국 실업률", "%", "경기 둔화 신호(상승 전환)"),
    # ── 미국: 물가
    Ind("us_cpi", "fred", "CPIAUCSL", "M", 15, True, "inflation", "미국 CPI", "1982-84=100", "물가 국면(헤드라인)"),
    Ind("us_core_cpi", "fred", "CPILFESL", "M", 15, True, "inflation", "미국 근원 CPI", "1982-84=100", "물가 국면(근원)"),
    Ind("us_core_pce", "fred", "PCEPILFE", "M", 30, True, "inflation", "미국 근원 PCE 물가", "2017=100", "연준 목표 물가"),
    Ind("us_be10", "fred", "T10YIE", "D", 1, False, "inflation", "미국 10년 기대인플레이션(BEI)", "%", "시장의 물가 기대"),
    # ── 미국: 정책·금리·곡선
    Ind("us_ffr", "fred", "DFF", "D", 1, False, "policy", "미국 실효 연방기금금리", "%", "단기 부채 사이클의 핵심(긴축·완화)"),
    Ind("us_3m", "fred", "DGS3MO", "D", 1, False, "curve", "미국 국채 3개월", "%", "단기 금리"),
    Ind("us_2y", "fred", "DGS2", "D", 1, False, "curve", "미국 국채 2년", "%", "정책 기대"),
    Ind("us_10y", "fred", "DGS10", "D", 1, False, "curve", "미국 국채 10년", "%", "장기 금리(명목 성장과 비교)"),
    Ind("us_10y3m", "fred", "T10Y3M", "D", 1, False, "curve", "미국 10년-3개월 금리차", "%p", "수익률곡선 역전 = 긴축 후반 신호"),
    Ind("us_10y2y", "fred", "T10Y2Y", "D", 1, False, "curve", "미국 10년-2년 금리차", "%p", "수익률곡선"),
    # ── 미국: 신용
    Ind("us_baa_spread", "fred", "BAA10Y", "D", 1, False, "credit", "미국 Baa 회사채-10년 국채 스프레드", "%p", "신용 여건(긴 이력)"),
    Ind("us_hy_oas", "fred", "BAMLH0A0HYM2", "D", 1, False, "credit", "미국 하이일드 OAS", "%p", "위험 선호. FRED 제공 이력이 짧을 수 있음"),
    # ── 미국: 부채·유동성·달러
    Ind("us_m2", "fred", "M2SL", "M", 25, True, "liquidity", "미국 M2", "10억 달러", "화폐 공급(돈 찍기) 국면"),
    Ind("us_priv_credit_gdp", "fred", "QUSPAM770A", "Q", 170, True, "debt", "미국 민간 비금융 신용/GDP(BIS)", "% of GDP", "장기 부채 사이클"),
    Ind("us_fed_debt_gdp", "fred", "GFDEGDQ188S", "Q", 90, True, "debt", "미국 연방정부 부채/GDP", "% of GDP", "장기 부채 사이클(정부)"),
    Ind("us_dollar", "fred", "DTWEXBGS", "D", 1, False, "fx", "미국 달러 광의 지수", "2006-01=100", "기축통화·달러 유동성"),
    # ── 한국 (FRED 경유 BIS)
    Ind("kr_priv_credit_gdp", "fred", "QKRPAM770A", "Q", 170, True, "debt", "한국 민간 비금융 신용/GDP(BIS)", "% of GDP", "한국 장기 부채 사이클"),
    Ind("kr_hh_credit_gdp", "fred", "QKRHAM770A", "Q", 170, True, "debt", "한국 가계 신용/GDP(BIS)", "% of GDP", "한국 가계부채 부담"),
    # ── 한국 (ECOS, 빈티지 없음 → 최신 수정값 + 발표 지연 규칙)
    Ind("kr_base_rate", "ecos", "722Y001/D/0101000", "D", 0, False, "policy", "한국은행 기준금리", "%", "한국 단기 부채 사이클"),
    Ind("kr_cpi", "ecos", "901Y009/M/0", "M", 7, False, "inflation", "한국 소비자물가지수", "2020=100", "한국 물가 국면"),
    Ind("kr_ip", "ecos", "901Y033/M/A00/2", "M", 31, False, "growth", "한국 전산업생산지수(계절조정)", "2020=100", "한국 월간 성장"),
    Ind("kr_cli_cycle", "ecos", "901Y067/M/I16E", "M", 31, False, "growth", "한국 선행지수 순환변동치", "2020=100", "100 위 = 추세 위, 방향이 경기 전환 신호"),
    Ind("kr_unrate", "ecos", "901Y027/M/I61BC/I28B", "M", 17, False, "growth", "한국 실업률(계절조정)", "%", "고용"),
    Ind("kr_gdp_qoq", "ecos", "200Y102/Q/10111", "Q", 30, False, "growth", "한국 실질 GDP 성장률(계절조정, 전기비)", "%", "분기 성장. 수정값만 있어 속보치와 다를 수 있음"),
    Ind("kr_ktb3y", "ecos", "817Y002/D/010200000", "D", 1, False, "curve", "국고채 3년", "%", "한국 단기 시장금리"),
    Ind("kr_ktb10y", "ecos", "817Y002/D/010210000", "D", 1, False, "curve", "국고채 10년", "%", "한국 장기 금리"),
    Ind("kr_corp_aa3y", "ecos", "817Y002/D/010300000", "D", 1, False, "credit", "회사채 3년(AA-)", "%", "국고채 3년과의 차이 = 한국 신용 스프레드"),
    Ind("kr_usdkrw", "ecos", "731Y001/D/0000001", "D", 1, False, "fx", "원/달러 환율(매매기준율)", "원", "대외 자금 흐름·달러 부채 부담"),
]

BY_KEY = {i.key: i for i in INDICATORS}
