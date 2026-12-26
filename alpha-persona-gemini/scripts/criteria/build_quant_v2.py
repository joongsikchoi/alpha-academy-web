# -*- coding: utf-8 -*-
"""퀀트 페르소나(애스니스·데니스) v1 → v2 변환·보강. build_v2.py가 BUILD에 등록해 쓴다.

- 팀 v1(ai/train/criteria/asness.json, dennis.json)의 기준 id·기준선은 그대로 두고, 2026-12-07 심층 리서치
  (프로젝트 research/reports/애스니스 데니스 체크리스트 근거.md)의 권고를 보조·경고·참고 줄로 더한다.
- 판정 계산은 quant_metrics.py(이름만 JSON에 씀). 애스니스는 기준일 유니버스 안 순위, 데니스는 기준일의 규칙 상태.
- 원칙 근거는 모두 웹·책 출처라 로컬 원문이 없으므로 evidence는 not_in_local_sources로 남긴다(인용문을 만들지 않음).
  출처마다 '1차/2차/우리 재현'을 note에 적는다.
"""
from __future__ import annotations

AMP = "Asness, Moskowitz & Pedersen (2013) Value and Momentum Everywhere, Journal of Finance 68(3) 929-985"
AMP_URL = "https://w4.stern.nyu.edu/facdir/lpederse/papers/ValMomEverywhere.pdf"
SIREN = "Asness (2016) The Siren Song of Factor Timing, Journal of Portfolio Management"
CFT = "Asness, Chandra, Ilmanen & Israel (2017) Contrarian Factor Timing is Deceptively Difficult, Journal of Portfolio Management"
DEAD = "Asness (2020-05) Is (Systematic) Value Investing Dead?, AQR Perspective"
AFIM_V = "Asness, Frazzini, Israel & Moskowitz (2015) Fact, Fiction, and Value Investing, Journal of Portfolio Management"
AFIM_M = "Asness, Frazzini, Israel & Moskowitz (2014) Fact, Fiction and Momentum Investing, Journal of Portfolio Management"
QMJ = "Asness, Frazzini & Pedersen (2019) Quality Minus Junk, Review of Accounting Studies 24(1)"
BAB = "Frazzini & Pedersen (2014) Betting Against Beta, Journal of Financial Economics 111(1)"
FKP = "Frazzini, Kabiller & Pedersen (2018) Buffett's Alpha, Financial Analysts Journal 74(4)"
LEMH = "Asness (2024-09) The Less-Efficient Market Hypothesis, AQR Perspective"
SIMKIM = "Sim & Kim (2021) 한국 유가증권시장 모멘텀 분해, Journal of Derivatives and Quantitative Studies"
RYU = "Ryu (2021) 52주 최고가 전략과 한국 주식시장(초록 확인)"
KIMPARK = "Kim & Park (2019) Idiosyncratic volatility in KOSPI and KOSDAQ, Sustainability 11(13)"
QREP = "quant/reports/quant-backtest-report.md (한국 재현 계산 백테스트)"
RESEARCH = "research/reports/애스니스 데니스 체크리스트 근거.md (2026-12-07 심층 리서치)"

FAITH = "Curtis Faith (2003) The Original Turtle Trading Rules (OriginalTurtles.org)"
GARNER = "Anthony Garner (2010-02) Turtle strategy revised, Active Trader pp.34-38 (Faith 2003 인용, 2차)"
COVEL_BET = "Michael Covel, turtletrader.com/thebet (터틀 실험 배경)"
COVEL_RULES = "Michael Covel, turtletrader.com/rules (데니스·에크하르트 발언 정리)"
SCHWAGER = "Jack Schwager (1989) Market Wizards, 'Richard Dennis: A Legend Retires'"
TIME88 = "TIME (1988-10-17) Richard Dennis 펀드 손실·정계 전환 보도"
NYT90 = "New York Times (1990-11-02) Dennis 투자자 합의 보도(위키백과 경유 확인)"
WC = "Wilcox & Crittenden (2005) Does Trend Following Work on Stocks?"
HOP = "Hurst, Ooi & Pedersen (2017) A Century of Evidence on Trend-Following Investing, Journal of Portfolio Management"
MOP = "Moskowitz, Ooi & Pedersen (2012) Time Series Momentum, Journal of Financial Economics 104(2)"
DREP = "quant/reports/quant-backtest-report.md v1.1 2장 (한국 재현 계산 백테스트)"


def _nl(doc: str, note: str) -> dict:
    return {"kind": "not_in_local_sources", "doc": doc, "note": note}


def _p(pid, title, text, sources: list[tuple[str, str]], v1_id=None, added_in=None) -> dict:
    out = {"id": pid, "title": title, "text": text, "source": "; ".join(s for s, _ in sources),
           "evidence_status": "not_in_local_sources", "evidence": [_nl(s, n) for s, n in sources]}
    if v1_id:
        out["v1_id"] = v1_id
    if added_in:
        out["added_in"] = added_in
    return out


def _crit(cid, key, label, role, metric_desc, metric, rule, threshold_text, why, principles, source, **kw) -> dict:
    out = {"id": cid, "key": key, "label": label, "role": role, "metric_desc": metric_desc}
    if metric:
        out["metric"] = metric
    out["rule"] = rule
    if threshold_text is not None:
        out["threshold_text"] = threshold_text
    out.update({"why": why, "principles": principles, "source": source})
    out.update({k: v for k, v in kw.items() if v is not None})
    return out


INFO = {"type": "info"}
NOT_UNIVERSE = {"if": {"metric": "asness_in_universe", "op": "<", "value": 1}, "status": "해당 없음",
                "reason": "비교 대상(시총 누적 90%) 밖이라 순위를 매기지 않음(AMP 2013 유니버스 규칙)"}
NO_SNAPSHOT = {"reason": "기준일 직전 월말 지표에 이 종목이 없음(코넥스·신규 상장 등)"}
FIN_NA = {"if": {"metric": "asness_is_fin", "op": ">=", "value": 1}, "status": "해당 없음",
          "reason": "은행·보험·증권형 금융업은 AMP 원전 표본에서 제외(PBR 비교 의미가 다름)"}


# ---------------------------------------------------------------- 애스니스
def build_asness(v1: dict) -> dict:
    v1c = {c["id"]: c for c in v1["criteria"]}
    P = "ASN-P"
    crit = [
        _crit("C1", "C1", v1c["C1"]["label"], "filter", "기준일 직전 월말 KOSPI+KOSDAQ 시가총액 큰 순 누적 비중에서 이 종목까지의 비중(%)",
              {"key": "asness_universe_cum_pct", "unit": "%", "decimals": 1}, {"type": "threshold", "op": "<=", "value": 90},
              "누적 90% 안", v1c["C1"]["why"] + ". AMP 원전은 시장별 90%, 여기서는 KOSPI+KOSDAQ 합산(우리 변형)",
              [P + "01"], [AMP, QREP], on_missing=[NO_SNAPSHOT], v1_rule=v1c["C1"]["rule_text"]),
        _crit("A-U", "universe_info", "비교 대상(유니버스)", "filter", "순위를 매긴 기준일·종목 수",
              {"key": "asness_universe_info"}, INFO, None, "순위는 같은 날 이 종목들 사이의 상대 위치라서 기준일과 종목 수를 함께 적는다",
              [P + "03"], [AMP]),
        _crit("C2", "C2", v1c["C2"]["label"], "filter", "KRX PBR (배, 기준일 직전 월말)",
              {"key": "asness_pbr", "unit": "배", "decimals": 2}, {"type": "threshold", "op": ">", "value": 0},
              "PBR > 0", v1c["C2"]["why"], [P + "01"], [QREP], on_missing=[NO_SNAPSHOT]),
        _crit("C3", "C3", v1c["C3"]["label"], "core",
              "가치 백분위 = 유니버스(금융업 제외) 안 1/PBR 순위(0~100, 클수록 장부가 대비 쌈). 장부가는 KRX 월말 PBR의 BPS, 주가는 최신(AMP와 같은 방향)",
              {"key": "asness_value_pct", "unit": "", "decimals": 1}, {"type": "threshold", "op": ">=", "value": 66.7},
              "66.7 이상(상위 1/3)", v1c["C3"]["why"], [P + "01", P + "06"], [AMP + " p.936·938"],
              on_missing=[NOT_UNIVERSE, FIN_NA,
                          {"if": {"not": {"metric": "asness_pbr", "op": ">", "value": 0}}, "status": "해당 없음", "reason": "PBR 0 이하·없음(가치 계산 불가)"},
                          NO_SNAPSHOT]),
        _crit("C4", "C4", v1c["C4"]["label"], "filter", "MOM2-12 계산에 쓸 수 있는 월말 종가 이력(개월)",
              {"key": "asness_mom_months", "unit": "개월", "decimals": 0}, {"type": "threshold", "op": ">=", "value": 12},
              "12개월 이상", v1c["C4"]["why"], [P + "01"], [AMP + " p.936-937"], on_missing=[NO_SNAPSHOT]),
        _crit("C5", "C5", v1c["C5"]["label"], "core",
              "모멘텀 백분위 = 유니버스 안 MOM2-12(최근 1개월을 뺀 과거 12개월 수익률) 순위(0~100)",
              {"key": "asness_mom_pct", "unit": "", "decimals": 1}, {"type": "threshold", "op": ">=", "value": 66.7},
              "66.7 이상(상위 1/3)", v1c["C5"]["why"] + ". 한국에서는 12-1 모멘텀이 약하다는 연구가 있어 A-S1·A-S2·A-W1을 함께 본다",
              [P + "01", P + "08", P + "12"], [AMP + " p.936-938"],
              on_missing=[NOT_UNIVERSE, {"reason": "월말 가격 이력 12개월 미만이거나, 창 안에 하루 ±30%를 넘는 가격 단절(병합·거래 재개)이 있음"}]),
        _crit("C6", "C6", v1c["C6"]["label"], "core", "결합 점수 = (가치 백분위 + 모멘텀 백분위)/2의 유니버스 안 순위(0~100)",
              {"key": "asness_combo_pct", "unit": "", "decimals": 1}, {"type": "threshold", "op": ">=", "value": 66.7},
              "66.7 이상(상위 1/3)", v1c["C6"]["why"], [P + "02", P + "07"], [AMP + " p.939", QREP],
              on_missing=[NOT_UNIVERSE, FIN_NA, {"reason": "가치 또는 모멘텀 백분위가 없음(PBR 0 이하·가격 이력 부족·가격 단절)"}]),
        _crit("C7", "C7", v1c["C7"]["label"], "filter", "KRX 업종이 금융·보험이고 자산/자본 8배 이상(은행·보험·증권형)인가",
              {"key": "asness_fin_label"}, INFO, None,
              v1c["C7"]["why"] + ". v1의 '주의 표시'를 v2에서는 가치 순위 제외(해당 없음)로 바꿈(AMP 원전과 한국 연구 모두 금융업 제외). 지주회사는 금융업으로 보지 않음",
              [P + "01"], [AMP + " p.934"], v1_rule=v1c["C7"]["rule_text"]),
        _crit("A-S1", "mom_7_12", "중기 모멘텀(12~7개월 전) 백분위", "supplementary", "유니버스 안 MOM7-12(t−12~t−7 수익률) 순위(0~100)",
              {"key": "asness_mom7_pct", "unit": "", "decimals": 1}, INFO, "참고(판정 안 함)",
              "한국 유가증권시장에서는 표준 12-1 모멘텀은 수익이 없고 12~7개월 전 구간만 유의했다는 연구가 있어 함께 보여 준다(애스니스 본인 기준 아님)",
              [P + "12"], [SIMKIM], on_missing=[NOT_UNIVERSE, {"reason": "가격 이력 부족 또는 가격 단절"}]),
        _crit("A-S2", "high52", "52주 고점 근접도", "supplementary", "기준일 종가 ÷ 최근 252거래일 최고 종가 × 100(%)",
              {"key": "asness_high52_prox", "unit": "%", "decimals": 1}, INFO, "참고(판정 안 함)",
              "한국에서 52주 고점 근접도 전략이 표준 모멘텀보다 나았다는 연구가 있어 함께 보여 준다(애스니스 본인 기준 아님)",
              [P + "12"], [RYU], on_missing=[{"reason": "최근 1년 가격 이력 부족 또는 가격 단절"}]),
        _crit("A-S3", "value_composite", "가치 복합(B/P·E/P·S/P) 백분위", "supplementary",
              "유니버스(금융업 제외) 안 B/P·E/P(흑자만)·S/P 백분위의 평균을 다시 순위(0~100). CF/P·D/P는 자료가 없어 뺌",
              {"key": "asness_value_comp_pct", "unit": "", "decimals": 1}, INFO, "참고(판정 안 함)",
              "가치를 한 지표로만 보면 흔들림이 크다. 여러 가치 지표를 섞으면 변동성이 약 20% 줄었다(AFIM 2015)",
              [P + "06"], [AFIM_V], on_missing=[NOT_UNIVERSE, FIN_NA, {"reason": "가치 지표 2개 이상을 계산할 수 없음"}]),
        _crit("A-S4", "quality", "간이 품질(QMJ식) 백분위", "supplementary",
              "수익성(ROE·ROA·영업이익/자산) + 성장(ROE·ROA 5년 변화) + 안전성(−부채/자산, −5년 ROE 표준편차, −베타) 각 백분위 평균의 순위(0~100). 매출총이익·현금흐름이 없어 QMJ 원전의 간이판",
              {"key": "asness_quality_pct", "unit": "", "decimals": 1}, INFO, "참고(판정 안 함)",
              "AQR의 세 번째 축. 싼 주식이 싼 이유(낮은 질)를 가려내는 데 쓴다. 한국은 QMJ 원전 표본(선진 24개국)에 없다",
              [P + "09"], [QMJ], on_missing=[NOT_UNIVERSE, FIN_NA, {"reason": "재무 자료 부족"}]),
        _crit("A-S5", "bab_beta", "BAB식 베타(KOSPI 대비)", "supplementary",
              "β = 상관(3일 겹침 로그수익률, 최대 5년·최소 750거래일) × 변동성 비(1년 일별), 0.6·β + 0.4로 1 쪽으로 줄임",
              {"key": "asness_bab_beta", "unit": "", "decimals": 2}, INFO, "참고(판정 안 함)",
              "저베타 주식이 위험 대비 더 나았다는 AQR 연구(BAB)의 정의. 한국은 원전 표본에 없고, 한국 저변동성 효과는 KOSDAQ에 몰려 있다",
              [P + "10"], [BAB, KIMPARK], on_missing=[{"reason": "가격 이력이 750거래일 미만이거나 비교 대상 밖"}]),
        _crit("A-S6", "liquidity", "20일 평균 거래대금", "supplementary", "최근 20거래일 종가 × 거래량 평균(억 원)",
              {"key": "asness_tv20_eok", "unit": "억 원", "decimals": 1}, INFO, "참고(판정 안 함)",
              "한국 이상현상 대부분은 소형·저유동 종목에 몰려 있어, 결과가 소형주 효과일 수 있는지 함께 본다",
              [P + "07"], [RESEARCH], on_missing=[{"reason": "일봉 없음"}]),
        _crit("A-W1", "short_reversal", "단기 반전 주의(최근 1개월 급등)", "warning", "유니버스 안 최근 1개월 수익률 백분위",
              {"key": "asness_ret1m_pct", "unit": "", "decimals": 1}, {"type": "threshold", "op": ">=", "value": 90},
              "90 이상이면 경고(팀 제안 기준선)",
              "AMP가 최근 1개월을 빼는 이유는 단기 반전 때문이고, 한국은 1개월 반전이 특히 강했다(Sim & Kim 2021)",
              [P + "08", P + "12"], [AMP, SIMKIM], on_missing=[NOT_UNIVERSE, {"reason": "가격 이력 부족 또는 가격 단절"}]),
        _crit("A-W2", "value_trap", "가치 함정 가능(싸지만 품질 하위)", "warning",
              "가치 상위 1/3인 종목의 간이 품질 백분위(가치 상위 1/3이 아니면 해당 안 됨)",
              {"key": "asness_value_trap", "unit": "", "decimals": 1}, {"type": "threshold", "op": "<=", "value": 33.3},
              "가치 상위 1/3인데 품질 33.3 이하면 경고(팀 제안 기준선)",
              "AQR은 가치를 품질·모멘텀과 짝지어 쓰라고 한다. 싸면서 질이 낮은 종목은 '싼 데 이유가 있는' 경우일 수 있다",
              [P + "06", P + "09"], [AFIM_V, QMJ],
              on_missing=[{"if": {"not": {"metric": "asness_value_pct", "op": ">=", "value": 66.7}}, "status": "경고 아님",
                           "reason": "가치 상위 1/3이 아님"}, {"reason": "품질을 계산할 수 없음"}]),
        _crit("A-W3", "high_beta", "고베타 주의", "warning", "유니버스 안 BAB식 베타 백분위",
              {"key": "asness_beta_pct", "unit": "", "decimals": 1}, {"type": "threshold", "op": ">=", "value": 70},
              "70 이상이면 경고(팀 제안 기준선)", "BAB 관점에서 시장 민감도가 높은 종목은 위험 대비 성과가 낮았다(원전은 선진국 표본)",
              [P + "10"], [BAB], on_missing=[NOT_UNIVERSE, {"reason": "베타를 계산할 수 없음"}]),
    ]
    pr = [
        _p(P + "01", "가치와 모멘텀은 어디서나", "가치와 모멘텀은 여러 나라 주식과 여러 자산군에서 관찰되며, 같은 시장 안에서 서로 강한 음의 상관을 가진다. 다만 한국은 이 논문의 표본에 없다.",
           [(AMP, "1차. 유니버스 시장별 시총 상위 90%, 가치 BE/ME(장부가 6개월 지연·최신 주가), MOM2-12, 3분위. 아시아 개별주는 일본뿐 " + AMP_URL)], "P1"),
        _p(P + "02", "50/50 결합", "가치와 모멘텀은 음의 상관이라 반반 섞으면 각각보다 위험 대비 성과가 좋아진다(미국 주식 샤프: 가치 0.26, 모멘텀 0.45, 결합 0.86).",
           [(AMP + " Table I", "1차. PDF 추출값이라 표 숫자는 원문 대조 권장")], "P2"),
        _p(P + "03", "상대 순위일 뿐 예측이 아님", "팩터 점수는 같은 날 종목 사이의 상대 순위이며 한 종목의 앞날을 맞히는 예측이 아니다. 효과는 넓게 분산한 묶음의 평균으로만 관찰된다.",
           [(AMP, "1차(분산 포트폴리오 결과)"), ("design/quant-ai-integrated-design.md 7-2", "팀 설계 문서")], "P3"),
        _p(P + "04", "팩터 타이밍을 하지 않음", "가치 스프레드 등으로 팩터 비중을 시기별로 크게 바꾸는 타이밍은 근거가 약하며, 여러 팩터를 꾸준히 분산해 유지하는 편이 낫다.",
           [(SIREN, "1차"), (CFT, "1차")], "P4"),
        _p(P + "05", "가치의 긴 부진", "가치는 몇 년씩 부진할 수 있다. 2018~2020년 부진은 싼 주식의 펀더멘털 악화보다 싼 주식이 더 싸진(가격 차이 확대) 데서 왔다는 것이 2020년 시점 분석이다.",
           [(DEAD, "1차. 2020년 3월 자료 기준 분석")], "P5"),
        _p(P + "06", "가치는 여러 지표·다른 팩터와 함께", "가치 신호는 기업의 질을 판단하지 않는다. 여러 가치 지표를 섞고 모멘텀·수익성과 함께 쓸 때 의미가 커진다(1963~2014 미국: 가치 단독 샤프 0.46, 가치·모멘텀·수익성 1/3씩 0.84).",
           [(AFIM_V, "1차")], "P6"),
        _p(P + "07", "한국 재현(우리 백테스트)", "AQR 방법론을 한국 주식에 옮긴 재현 계산(2015-02~2026-10, 비용 차감): 가치·모멘텀 상관 −0.65, 결합 샤프 0.30 > 가치 0.11·모멘텀 0.14. 구조는 논문과 같지만 수익 수준은 낮았다. AQR이 한국에서 보인 결과가 아니다.",
           [(QREP + " 3장 3-1·3-2", "팀 내부 결과. 재현 데이터(2015~)는 챗봇 데이터(월말 PBR 2021-09~)보다 길다")], "P7"),
        _p(P + "08", "모멘텀은 상대 순위", "모멘텀은 다른 종목과 비교한 상대 순위이며 추세추종(한 종목의 자기 과거와 비교)과 다르다. 대형주에서도 작동하고 실제 거래비용을 견디지만, 약세장 뒤 반등기에 급락할 수 있어 가치와 섞는다.",
           [(AFIM_M, "1차")], added_in="v2.0"),
        _p(P + "09", "품질(QMJ)", "수익성·성장·안전성이 높은 '좋은' 주식은 위험 대비 더 나았다. 좋은 주식에 더 높은 가격을 매기지만 충분히 더 매기지는 않는다는 관찰이다.",
           [(QMJ, "1차. 출판본은 수익성·성장·안전성 3축(배당 축은 작업논문판). 표본 선진 24개국, 한국 없음")], added_in="v2.0"),
        _p(P + "10", "저베타(BAB)", "시장 민감도(베타)가 낮은 주식이 위험 대비 더 나았다. 버크셔의 성과도 저베타·고품질 노출과 약 1.7배 레버리지로 상당 부분 설명된다는 AQR 계열 연구가 있다.",
           [(BAB, "1차. 국제 표본 19개 선진국, 한국 없음"), (FKP, "1차")], added_in="v2.0"),
        _p(P + "11", "규율과 인내", "좋은 전략이 고장 나지 않았다면 긴 부진에도 버틴다. 2024년 글에서는 시장의 상대 가격 효율이 떨어져 반대편에 서는 투자자의 기대수익과 고통이 모두 커졌다고 봤다.",
           [(DEAD, "1차"), (LEMH, "1차")], added_in="v2.0"),
        _p(P + "12", "한국 시장 증거(애스니스 본인 주장 아님)", "한국 연구에서는 가치가 가장 견고했고, 표준 12-1 모멘텀은 수익이 없었으며 12~7개월 전 구간만 유의하고 1개월 반전이 강했다. 52주 고점 근접도 전략은 표준 모멘텀보다 나았다는 보고가 있다.",
           [(SIMKIM, "한국 학술. 1999-01~2021-02 유가증권시장"), (RYU, "한국 학술(초록만 확인)"), (RESEARCH, "종합")], added_in="v2.0"),
    ]
    return {
        "summary": {"count_roles": ["core"],
                    "template": "애스니스 핵심 기준(가치·모멘텀·결합 상위 1/3) {n}개 중 {pass}개 충족",
                    "unknown_suffix": ", 확인 필요·자료 없음 {unknown}개",
                    "all_pass_suffix": " (가치·모멘텀이 함께 상위 1/3: AQR식 결합 묶음에 들어갈 성향)"},
        "role_status": {"warning": {"충족": "경고 해당", "미충족": "경고 아님"}},
        "criteria": crit,
        "principles": pr,
        "output_rule": ("백분위는 기준일 유니버스 안 상대 위치이며 수익 예측이 아니다. 'AQR이 한국에서 확인했다'고 쓰지 않는다(한국 수치는 우리 재현·한국 연구). "
                        "점수·순위로 종목을 추천하지 않고, 충족 개수와 근거만 보여 준다. 보조 지표(A-S)·경고(A-W)는 판정 개수에 넣지 않는다."),
        "reference": {"backtest_reference_v1": v1.get("backtest_reference"), "rebalance_v1": v1.get("rebalance"), "cost_v1": v1.get("cost"),
                      "rule_engine_v1": v1.get("rule_engine"), "track": v1.get("track"),
                      "research": RESEARCH},
        "limits": ["AQR 핵심 논문(AMP·QMJ·BAB)에 한국 개별 주식 표본은 없다. 한국 적용은 모두 우리 변형·재현이다.",
                   "유니버스는 KOSPI+KOSDAQ 합산 시총 90%(원전은 시장별). 관리종목·거래정지 플래그가 없어 제외하지 못한다.",
                   "KRX 월말 PBR의 BPS가 어느 결산 기준인지 확인되지 않았다(장부가 6개월 지연 규칙을 그대로 지켰다고 단정하지 않음).",
                   "품질은 연간 재무 간이판이다(매출총이익·영업현금흐름·발생액 없음). 한국 연구는 분기 이익 기반이 더 강했다고 보고한다."],
    }


# ---------------------------------------------------------------- 데니스
def build_dennis(v1: dict) -> dict:
    v1c = {c["id"]: c for c in v1["criteria"]}
    P = "DEN-P"
    NOT_HOLD = [{"reason": "규칙상 보유 중(가상)이 아니어서 기준선이 없음"}]
    crit = [
        _crit("D-S1", "turtle_state", "기준일의 규칙 상태(시스템 1)", "core",
              "직전 이력 전체로 시스템 1을 돌려 본 기준일 상태: 조건 없음 / 오늘 시작 조건 충족 / 규칙상 보유 중(가상) / 오늘 종료 조건 충족 / 위험 관리 기준선 도달",
              {"key": "dennis_state"}, INFO, None,
              "데니스 방식은 '좋은 회사인가'를 묻지 않고 '지금 규칙상 어떤 상태인가'만 말한다(상태 기계)",
              [P + "02", P + "03", P + "05"], [FAITH, GARNER, "quant/src/dennis.py"],
              on_missing=[{"reason": "일봉이 60거래일 미만"}]),
        _crit("D-C1", "turtle_n", v1c["D-C1"]["name"], "supplementary", v1c["D-C1"]["metric"],
              {"key": "dennis_n", "unit": "원", "decimals": 0}, INFO, v1c["D-C1"]["threshold"],
              "변동성 한 단위. 위험 관리 기준선(2N)과 원래 규칙의 단위 크기가 모두 N으로 정해진다",
              [P + "03"], [FAITH, GARNER, v1c["D-C1"]["source"]], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-C1p", "turtle_n_pct", "N ÷ 종가", "supplementary", "N을 기준일 종가로 나눈 값(%). 하루 평균 진폭이 가격의 몇 %인가",
              {"key": "dennis_n_pct", "unit": "%", "decimals": 2}, INFO, "참고(판정 안 함)",
              "2N 기준선이 시작가에서 몇 % 아래에 놓이는지 가늠하게 해 준다", [P + "03"], [FAITH], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-C2", "breakout20", v1c["D-C2"]["name"], "core",
              "기준일 종가 ÷ 직전 20거래일(당일 제외) 최고가 − 1 (%). 0보다 크면 시작 조건 충족",
              {"key": "dennis_gap20", "unit": "%", "decimals": 2}, {"type": "threshold", "op": ">", "value": 0},
              "0% 초과(종가가 20일 고가 위)",
              "추세추종은 가격을 예측하지 않고 이미 생긴 움직임(20일 고가 돌파)을 확인한 뒤 따라간다. 원래는 장중 돌파 순간 진입, 여기서는 종가 기준(우리 변형)",
              [P + "02"], [FAITH, GARNER, v1c["D-C2"]["source"]], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-C4", "risk_line", v1c["D-C4"]["name"], "supplementary",
              "가상 시작가 − 2N 대비 기준일 종가의 위치(%). 규칙상 보유 중일 때만 계산",
              {"key": "dennis_stop_gap", "unit": "%", "decimals": 1}, INFO, v1c["D-C4"]["threshold"],
              "손실 한도는 종목 변동성에 맞춰 시작 전에 정한다. 한국은 ±30% 갭으로 기준선 아래에서 체결될 수 있다",
              [P + "03"], [FAITH, GARNER, v1c["D-C4"]["source"]], on_missing=[{"status": "해당 없음", **NOT_HOLD[0]}]),
        _crit("D-C5", "exit10", v1c["D-C5"]["name"], "warning",
              "기준일 종가 ÷ 직전 10거래일(당일 제외) 최저가 − 1 (%). 0보다 작으면 종료 조건",
              {"key": "dennis_gap_exit10", "unit": "%", "decimals": 2}, {"type": "threshold", "op": "<", "value": 0},
              "0% 미만이면 종료 조건(다음 거래일 시가)",
              "추세가 꺾이면(10일 저가 이탈) 빠져나온다. 원래 규칙도 이 청산이 미실현 이익을 크게 돌려준다고 인정한다",
              [P + "02", P + "04"], [FAITH, v1c["D-C5"]["source"]], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-C7", "exclusion", v1c["D-C7"]["name"], "filter", v1c["D-C7"]["metric"] + ", 상·하한가 잠김일(고가=저가, ±30%)",
              {"key": "dennis_excluded_text"}, INFO, v1c["D-C7"]["threshold"],
              "원래 터틀도 체결이 어려운 시장(곡물·육류 등)은 뺐다. 1,000원·1억 원은 팀이 정한 값",
              [P + "02"], [v1c["D-C7"]["source"], FAITH], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-S2", "breakout55", "55일 고가 돌파(시스템 2)", "supplementary",
              "기준일 종가 ÷ 직전 55거래일 최고가 − 1 (%). 원래 시스템 2의 시작 조건",
              {"key": "dennis_gap55", "unit": "%", "decimals": 2}, {"type": "threshold", "op": ">", "value": 0},
              "0% 초과(참고)", "원래 터틀은 20일(시스템 1)과 55일(시스템 2) 두 가지를 썼다. 한국은 단기 반전이 강해 느린 신호를 함께 본다",
              [P + "02", P + "10"], [FAITH, GARNER, RESEARCH], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-S3", "exit20", "20일 저가 대비(시스템 2 종료선)", "supplementary",
              "기준일 종가 ÷ 직전 20거래일 최저가 − 1 (%)", {"key": "dennis_gap_exit20", "unit": "%", "decimals": 2}, INFO, "참고(판정 안 함)",
              "시스템 2는 20일 저가 이탈에서 종료한다", [P + "02"], [FAITH, GARNER], on_missing=[{"reason": "일봉 부족"}]),
        _crit("D-S4", "last_trade", "직전 가상 거래와 시스템 1 건너뛰기 규칙", "supplementary",
              "같은 규칙으로 돌린 직전 가상 거래의 시작·종료(비용 전). 직전 돌파가 이익이었으면 원래 시스템 1은 다음 20일 돌파를 건너뜀",
              {"key": "dennis_last_trade"}, INFO, None,
              "원래 시스템 1의 필터. 지는 돌파의 정확한 정의(2N 역행)는 Faith 원문 대조가 남아 있어 '이익/손실 종료'로 단순화",
              [P + "02", P + "04"], [FAITH, GARNER], on_missing=[{"status": "해당 없음", "reason": "기간 안에 가상 거래가 없음"}]),
        _crit("D-S5", "market_trend", "시장 국면(지수의 20일 돌파·10일 이탈)", "supplementary",
              "종목이 속한 시장(KOSPI·KOSDAQ) 지수의 20일 고점 돌파·10일 저점 이탈 상태",
              {"key": "dennis_market_trend"}, INFO, None,
              "한국 주식 재현 계산에서 연도별 성과와 KOSDAQ 수익률 상관이 0.93이었고, 규칙 결과를 다시 분석해 보아도 시장 국면이 개별 종목보다 중요했다",
              [P + "06", P + "07"], [DREP], on_missing=[{"reason": "지수 자료 부족"}]),
        _crit("D-S6", "high52", "52주 고점 근접도", "supplementary", "기준일 종가 ÷ 최근 252거래일 최고 종가 × 100(%)",
              {"key": "dennis_high52", "unit": "%", "decimals": 1}, INFO, "참고(판정 안 함)",
              "개별 주식 추세추종 연구(사상·52주 최고가 기준)와 한국 52주 고점 연구를 참고해 보여 준다(데니스 원래 규칙 아님)",
              [P + "10"], [WC, RYU], on_missing=[{"reason": "일봉 부족"}]),
    ]
    pr = [
        _p(P + "01", "트레이딩은 가르칠 수 있다", "데니스는 성공적인 트레이딩을 가르칠 수 있다고 봤고, 동업자 윌리엄 에크하르트와의 논쟁을 확인하려고 1983·1984년 12월 두 기수 23명을 약 2주 교육했다(터틀 실험). 흔히 말하는 '100만 달러 내기'는 각색이다.",
           [(COVEL_BET, "2차(실험 당사자 취재 기반)"), (SCHWAGER, "1차 인터뷰(쪽수 미확인)")], "D-P1"),
        _p(P + "02", "확인하고 따라간다", "추세추종은 가격을 예측하지 않고, 이미 생긴 움직임(20일 또는 55일 고가 돌파)을 확인한 뒤 따라가며, 추세가 꺾이면(10일 또는 20일 저가 이탈) 빠져나온다.",
           [(FAITH, "1차 규칙 문서(이번에 원문 직접 대조 못 함)"), (GARNER, "2차, Faith 2003 인용으로 숫자 교차 확인")], "D-P2"),
        _p(P + "03", "변동성으로 크기와 손실 한도를 정한다", "포지션 크기와 손실 한도는 확신이 아니라 종목 변동성(N)으로 시작 전에 정한다. 원래 규칙은 1단위 = 계좌 1% ÷ N, 초기 손절 = 시작가 − 2N이다.",
           [(FAITH, "1차(원문 대조 필요)"), (GARNER, "2차, pp.35-36")], "D-P3"),
        _p(P + "04", "낮은 승률, 큰 손익비", "추세추종은 승률이 낮고 손익비가 큰 구조라 긴 연패를 예상해야 하고, 이익은 소수의 큰 추세에서 나온다. 한국 재현에서도 승률 23.9%, 손익비 2.77, 이익의 86%가 상위 10% 거래에서 나왔다(비용 후 손익계수 0.87로 기대값은 음수).",
           [(DREP, "팀 내부 결과(2015-01~2026-11, 78,319건)"), (WC, "미국 개별 주식 추세추종(가상 결과)")], "D-P4"),
        _p(P + "05", "규칙을 기계적으로 지킨다", "규칙을 따르는 일은 인간 본성을 거스르는 일이라 어렵고, 시스템의 우위는 기계적 준수를 전제로 한다.",
           [(COVEL_RULES, "2차(데니스 발언 전달)")], added_in="v2.0"),
        _p(P + "06", "매수 전용판의 한계", "원래 규칙은 선물 롱·숏이다. 한국 주식 매수 전용판은 하락장에서 이익을 낼 수단이 없고, 한국 재현에서 연도별 거래당 순수익과 KOSDAQ 연수익률 상관은 0.93이었다.",
           [(DREP + " 2-2", "팀 내부 결과")], "D-P6"),
        _p(P + "07", "시장 국면이 더 중요했다", "규칙 결과를 다시 분석해 보니 개별 종목 특성보다 시장 국면(KOSPI 20일 변동성·60일 수익률, KOSDAQ 20일 변동성)이 더 중요하게 나왔다.",
           [(DREP + " 2-5; quant/results/dennis/feature_importance.csv", "팀 내부 결과")], "D-P7"),
        _p(P + "08", "거장도 규칙을 어기면 흔들린다", "1987년 폭락 뒤와 1988년 곡물 시장에서 데니스의 공모 펀드들은 약 5천만 달러, 가치의 절반 가까이를 잃었고 그는 1988년 가을 정계 활동으로 돌아서겠다고 밝혔다. 1990년에는 '자신의 규칙을 따르지 않았다'는 투자자 민원에 위법 인정 없이 합의했다(판결 아님).",
           [(TIME88, "1차 언론"), (NYT90, "2차 경유")], "D-P8"),
        _p(P + "09", "분산된 추세추종의 장기 근거", "여러 자산군 선물에 분산한 추세추종은 1880~2016년 모든 10년 구간에서 수익이 양수였고 주식·채권 큰 하락기에 대체로 이익을 냈다. 이 근거는 분산·숏 포함 조건이라 한국 개별 주식 매수 전용에는 그대로 옮겨지지 않는다.",
           [(HOP, "1차"), (MOP, "1차")], added_in="v2.0"),
        _p(P + "10", "한국 시장 증거(데니스 본인 주장 아님)", "한국 주식은 1~2개월 반전이 강하고 52주 고점 근접 종목의 성과가 나았다는 연구가 있다. 한국 개별 주식에 터틀 규칙을 검증한 학술 연구는 찾지 못했다.",
           [(SIMKIM, "한국 학술"), (RYU, "한국 학술(초록만 확인)"), (RESEARCH, "종합")], added_in="v2.0"),
    ]
    rules = [{"id": k, "name": v1c[k]["name"], "metric": v1c[k]["metric"], "threshold": v1c[k]["threshold"], "source": v1c[k]["source"]}
             for k in ("D-C3", "D-C6", "D-C8")]
    return {
        "summary": {"count_roles": ["core"],
                    "template": "데니스 규칙 상태(터틀 시스템 1, 종가 기준·매수 전용 변형): {v[D-S1]}"},
        "role_status": {"warning": {"충족": "경고 해당", "미충족": "경고 아님"}},
        "criteria": crit,
        "principles": pr,
        "output_rule": v1.get("display_rules") + ". 규칙 상태는 매수·매도 신호가 아니라 '규칙 조건 충족'으로만 말한다. 원래 규칙의 단위 크기(계좌 1% ÷ N)·비중은 숫자로 제시하지 않는다.",
        "reference": {"backtest_rules_v1": rules, "reference_stats_v1": v1.get("reference_stats"), "label_v1": v1.get("label"),
                      "track": v1.get("track"), "research": RESEARCH,
                      "original_rules_not_used": "피라미딩(½N마다 최대 4단위), 시장 간 단위 한도(4·6·10·12), 낙폭 시 계좌 기준 축소(10%마다 20%)는 단일 종목·1단위 변형이라 판정에 쓰지 않음"},
        "limits": ["원래 규칙 문서(Faith 2003) 원문을 직접 대조하지 못했다. 숫자는 Garner 2010 등 2차 문서 두 곳에서 일치한 값이다.",
                   "종가 기준·다음 거래일 시가 시작·매수 전용·1단위는 팀 변형이다(원래는 장중 돌파·롱숏·피라미딩).",
                   "팀 일봉은 액면분할은 수정돼 있으나 병합·거래 재개 단절은 남아 있어, 하루 ±30%를 넘는 변화가 있으면 그 뒤 120거래일은 판정을 보류한다.",
                   "관리종목·정리매매 플래그가 없어 제외하지 못한다. 위키백과만 근거였던 v1 D-P5(1986년 이후 성과 하락)는 원 출처를 확인하지 못해 원칙에서 뺐다."],
    }
