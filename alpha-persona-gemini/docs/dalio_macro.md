# 레이 달리오 페르소나 정량 근거 (`dalio_macro/`) v0.1

> 위치(2026-12-08 정리 후): 계산 코드 `src/macro_regime.py`·`src/macro_indicators.py`·`src/dalio_allocation.py`·`src/dalio_common.py`, 거시 지표 `data/macro/`, 13F 배분표 `data/13f/dalio_13f_*`, 보유 기업 통계 `data/13f/dalio_model_results/`, 수집·재생성 스크립트 `scripts/data/`, 모델 프로토콜 `docs/dalio_model_protocol.md`. 아래 본문의 `dalio_macro/…` 경로는 예전 위치입니다.

작성: 2026-12-01 · 범위: Bridgewater 13F 요약, 미국·한국 거시 수집기, LLM 근거 도구 2개, 13F 신규 편입 모델 실험

> **서비스 규칙:** 모든 출력은 "과거 공시 행동 사실·서술 통계"입니다. 점수·순위는 내부용이고, 매수·매도·목표가 표현은 쓰지 않습니다.

## 0. 결론 요약

| 항목 | 결과 |
|---|---|
| 13F 성격 | 2013~2019년에는 주식 평가액의 **83%가 ETF**(S&P 500·신흥국)였습니다. 2020년 이후에는 개별 종목 위주(ETF 28%)지만 **500~1,000개로 넓게 분산**돼 있습니다. 개별 종목의 84%가 0.1% 미만이고, 청산된 포지션의 63%는 2분기 안에 나갔습니다. 따라서 개별 종목 판단 신호는 약하다고 봐야 합니다. |
| 신규 편입 모델 | 사전 등록 기준상 **규모+업종 기준선(B2)을 넘지 못했습니다.** 재무 특징을 더하면 전체 후보에서 AUC +0.002, AP +0.007로 CI가 0보다 컸지만, 과거 8분기 미보유 후보에서는 CI가 0을 포함했습니다. 과거 보유 이력을 통제한 모델(MH)도 B3와 차이가 없었습니다. |
| 가장 강한 신호 | 규모(업종 안)와 **과거 보유 이력**(재편입)입니다. B3−B2 AP +0.045 (CI +0.036~+0.055). 달리오의 철학보다는 Bridgewater의 운용 습관에 가깝습니다. |
| 제안 | 종목 점수 대신 **① 13F 자산군·업종 배분 변화, ② 거시 국면 요약, ③ 업종·규모 통제 서술 통계**(보유 기업의 ROE·마진·이익수익률이 높은 편)를 LLM 근거로 씁니다(6장). |

## 1. 폴더 구성

```
dalio_macro/
├── common.py                 # 경로, 13F 읽기, ETF 자산군 분류표, API 키 읽기(환경 변수)
├── build_13f_tables.py       # 13F → 분기별 배분표·요약 (data/dalio_13f_*.csv|json)
├── tool_13f_allocation.py    # 근거 도구 (a) dalio_13f_allocation
├── macro_indicators.py       # 거시 지표 정의 33개(FRED 22 + ECOS 11), 역할·발표 지연일
├── collect_macro.py          # 거시 수집기 (FRED/ALFRED 빈티지 + ECOS)
├── tool_macro_regime.py      # 근거 도구 (b) macro_regime
├── tools.py                  # OpenAI 호환 tools 목록 + call_tool()
├── model/
│   ├── protocol.md           # 사전 등록 (SHA-256: de2e5381…bfdf, 결과 파일에 기록)
│   ├── dalio_m1.py           # 신규 편입 모델 실험
│   └── results/              # summary.json, per_quarter.csv, paired.csv, describe_held_vs_not.csv, coef_M_last.csv
├── data/                     # 13F 파생표(커밋), macro/ 와 _cache/ 는 .gitignore
└── sample_output/            # 도구 JSON 예시
```

**실행 (Python 3.12, `pip install pandas numpy openpyxl scikit-learn requests pyarrow`)**

```bash
python scripts/data/build_dalio_13f_tables.py                 # 13F 파생표 (엑셀 갱신 시)
python scripts/data/collect_macro.py                    # 거시 수집 (키 필요, 아래 3장)
python src/dalio_allocation.py --as-of 2026-12-01
python src/macro_regime.py --as-of 2026-12-01 --country both
python scripts/data/dalio_m1.py                   # 모델 실험 (버핏 브랜치 D4를 git show로 캐시에 꺼냄)
```

## 2. Bridgewater 13F 데이터 요약

원천: `old_레이달리오_데이터.xlsx`(SEC 13F-HR, CIK 0001350694), 2013-Q4~2026-Q2, 51개 분기. 옵션 행은 없습니다. 수치 출처는 `data/dalio_13f_summary.json`, `data/dalio_13f_quarterly.csv`입니다.

| 항목 | 값 |
|---|---|
| 보유 행 / 고유 CUSIP / 개별주식 CUSIP | 27,536 / 2,325 / 2,294 |
| 분기당 포지션 수 | 최소 236, 중앙 460, 최대 1,040 (2026-Q2 997, 그중 개별주식 984) |
| 증권 유형 | 보통주 22,434행, ADR 1,231, REIT 825, ETF 709 (티커 미매핑 2,328행은 대부분 외국 법인 보통주) |
| 업종 매핑 | 우드 패키지 `us_cusip_sector.csv`로 개별주식 평가액의 93.6% 연결 |

**자산군 배분 (주식 평가액 대비)**

| 기간 | ETF 비중 | 주요 ETF | 50%를 채우는 포지션 수 |
|---|---|---|---|
| 2013~2019 평균 | **83%** | 신흥국(VWO·EEM·IEMG) 30~65%, S&P 500(SPY·IVV) 17~30% | 2~6개 |
| 2020-Q1~Q2 | 81~84% | 금 ETF(GLD·IAU)가 15~20%, 채권 ETF(TLT·TIP·LQD·EMB) 2~14% | 3~5개 |
| 2020-Q3 이후 평균 | **24%** | S&P 500 ETF 5~27%, 신흥국 ETF 2~19% | 9~36개 |
| 2026-Q2 | 31% | SPY 16.3%, IVV 9.2%, 한국 EWY 1.15% | 25개 |

- 13F에는 채권·통화·원자재 선물, 공매도, 해외 직접 보유가 없습니다. **올웨더·퓨어알파 전체 배분이 아닙니다.** 금·채권 ETF 구간(2017~2020)은 그 일부만 보여 줍니다.
- 한국 ETF(EWY)는 34개 분기에 보유가 공시됐습니다.

**회전과 분산: 개별 종목 신호가 약하다는 근거**

| 지표 | 값 |
|---|---|
| 분기 회전율 평균 | 18% (2013~2019 14%, 2020 이후 22%) |
| 분기당 신규 편입 수 (중앙값) | 118개, 신규 포지션 비중 중앙값 **0.0097%** |
| 개별주식 중 비중 0.1% 미만 비율 | 평균 83%, 2026-Q2 84% |
| 전량 매도 시점 보유 분기 수 | 중앙값 2분기, 2분기 이하 63% (6,192건) |
| 개별주식 안 HHI (2021 이후) | 0.009~0.018 (동일가중 100종목 = 0.01 수준) |

→ 신규 편입 하나는 대부분 0.01%짜리 포지션입니다. 지수·팩터형 바스켓의 구성 변화일 가능성이 커서 "달리오가 이 종목을 골랐다"고 해석하면 안 됩니다. 또 달리오는 2022년 경영권을 넘겼으므로 13F는 회사 전체 판단입니다.

## 3. 거시 수집기 (`collect_macro.py`)

**API 키 (값은 채팅·코드·파일에 남기지 않음)**

1. FRED: https://fredaccount.stlouisfed.org/apikeys → 무료 발급
2. ECOS: https://ecos.bok.or.kr/api/ → 인증키 신청
3. PowerShell에서 사용자 환경 변수로 저장:
   ```powershell
   [Environment]::SetEnvironmentVariable('FRED_API_KEY', (Read-Host 'FRED 키'), 'User')
   [Environment]::SetEnvironmentVariable('ECOS_API_KEY', (Read-Host 'ECOS 키'), 'User')
   ```
   수집기는 프로세스 환경 변수, 없으면 Windows 사용자 환경 변수(HKCU\Environment)를 읽습니다. 오류 메시지에서도 키를 가립니다.

**지표 선택 (달리오 프레임 기준, 정의는 `macro_indicators.py`)**

| 역할 | 미국 (FRED) | 한국 (ECOS, BIS는 FRED 경유) |
|---|---|---|
| 성장 | 실질·명목 GDP, 산업생산, 비농업 고용, 실업률 | 전산업생산(계절조정), 선행지수 순환변동치, 실업률(계절조정), 실질 GDP 전기비 |
| 물가 | CPI, 근원 CPI, 근원 PCE, 10년 BEI | 소비자물가지수 |
| 정책·곡선 (단기 부채 사이클) | 실효 연방기금금리, 국채 3개월·2년·10년, 10Y-3M, 10Y-2Y | 기준금리, 국고채 3년·10년 |
| 신용 | Baa-10년 스프레드, 하이일드 OAS | 회사채 AA- 3년(− 국고채 3년) |
| 부채 (장기 부채 사이클) | 민간 비금융 신용/GDP(BIS), 연방부채/GDP | 민간 비금융 신용/GDP, 가계 신용/GDP (BIS) |
| 유동성·통화 | M2, 달러 광의 지수 | 원/달러 |

**발표 시점(PIT) 처리**

| 종류 | 방법 | `method` |
|---|---|---|
| FRED 수정 지표(GDP·고용·CPI·PCE·M2·BIS·부채) | ALFRED 실시간 기간을 모두 받아 `available_from = realtime_start` | `alfred_vintage` |
| ALFRED 보관 전 관측치 | 첫 보관 판 값을 "기간 종료 + 지연일"부터 알았다고 근사 | `alfred_vintage_approx_first` |
| FRED 시장 지표(금리·스프레드·BEI·달러) | 수정 없음. 관측일 + 1일 | `lag_rule_latest` |
| ECOS 전체 | 빈티지 없음. 기간 종료일 + 보수적 지연일(CPI 7, 고용 17, 생산·선행 31, GDP 30) | `lag_rule_latest` |

- ECOS GDP·생산 지표는 **현재 수정치**라 당시 속보치와 다를 수 있습니다. 도구 출력의 caveats에 적었습니다.
- ECOS 통계코드는 2026-12-01에 견본 키로 확인했습니다. **수집 현황(2026-12-01):** FRED 23개 지표는 수집을 마쳤고(관측 1995~2026-11), ECOS 11개는 키 설정 후 `python scripts/data/collect_macro.py --only ecos`로 수집합니다.

## 4. 근거 도구 (OpenAI 호환 tools, `tools.py`)

| 도구 | 입력 | 내용 |
|---|---|---|
| `dalio_13f_allocation` | `as_of` 또는 `quarter` | 공시일 ≤ as_of인 최신 13F의 자산군·업종(개별주식 안)·ETF 세부 비중, 직전 분기·1년 전 대비 변화, 집중도·회전·신규/청산 수, 상위 5 포지션, 한국 ETF 이력, `facts_ko`, `caveats` |
| `macro_regime` | `as_of`, `country`(us/kr/both) | 성장·물가 방향(최근 6개월 전년비 변화의 z 평균) → 사분면, 정책금리·실질금리·수익률곡선·신용 스프레드(2000년 이후 백분위), 부채/GDP 5년 변화, 10년 금리 − 명목 성장률. 지표마다 관측 기간·`available_from`·`method`·출처·표본 수 |

```python
from dalio_macro.tools import TOOLS, call_tool   # TOOLS를 chat.completions의 tools에 넣고
call_tool("dalio_13f_allocation", '{"as_of": "2026-12-01"}')   # → JSON 문자열
```

**(a) 출력 예시** (`sample_output/dalio_13f_allocation_asof_2026-12-01.json`에서 발췌)

```json
{
 "tool": "dalio_13f_allocation",
 "source": "SEC EDGAR Form 13F-HR, Bridgewater Associates (CIK 0001350694), 팀 공유 정리본 old_레이달리오_데이터.xlsx",
 "pit_rule": "as_of 이전에 공시된(공시일 ≤ as_of) 최신 분기만 사용",
 "quarter": "2026-Q2", "period_end": "2026-06-30", "filed": "2026-08-14",
 "sample": {"n_positions": 997, "n_individual_stocks": 984, "n_etf": 13, "total_equity_usd": 24376086530},
 "asset_class": [
  {"bucket": "개별주식_미국", "weight": 0.6633, "n_positions": 940, "chg_vs_prev_q": -0.0429, "chg_vs_4q_ago": -0.105},
  {"bucket": "주식ETF_미국지수", "weight": 0.2681, "n_positions": 3, "chg_vs_prev_q": 0.0591, "chg_vs_4q_ago": 0.1452}
 ],
 "sector_within_individual_stocks": [
  {"bucket": "IT", "weight": 0.3032, "n_positions": 161, "chg_vs_prev_q": -0.1181, "chg_vs_4q_ago": -0.1153},
  {"bucket": "에너지", "weight": 0.0679, "n_positions": 42, "chg_vs_prev_q": 0.0511, "chg_vs_4q_ago": 0.0419}
 ],
 "facts_ko": [
  "주식 평가액 중 ETF 비중은 31%이고, 개별 종목의 84%가 포트폴리오의 0.1% 미만이다.",
  "한국 ETF(EWY) 비중은 1.15%이며, 지금까지 34개 분기에 보유가 공시됐다."
 ],
 "caveats": ["13F는 미국 상장 주식·ETF의 분기말 롱 포지션만 담는다. …"],
 "usage_rule": "과거 공시 사실로만 인용. 매수·매도·목표가 표현 금지."
}
```

**(b) 출력 예시** (`sample_output/macro_regime_asof_2026-12-01.json`, 2026-12-01 FRED 실제 수집값에서 발췌. 한국 성장·물가는 ECOS 키 설정 전이라 BIS 부채 지표만 있음)

```json
{
 "tool": "macro_regime", "as_of": "2026-12-01",
 "pit_rule": "각 값은 as_of에 공개돼 있던 판(빈티지)만 사용. available_from = 그 값을 처음 알 수 있었던 날",
 "us": {
  "growth_inflation_quadrant": {
   "growth_direction": "보합(약한 신호)", "growth_score": 0.17, "inflation_direction": "보합(약한 신호)", "inflation_score": 0.2,
   "quadrant": "경계 국면(성장 보합(약한 신호), 물가 보합(약한 신호))",
   "growth_inputs": [{"series_id": "INDPRO", "obs_period": "2026-10-01", "available_from": "2026-11-24", "method": "alfred_vintage",
                      "measure": "전년비 %", "value": 1.659, "change_6m": 0.833, "z_6m_change": 0.2, "n_hist_changes": 322}],
   "inflation_inputs": [{"series_id": "CPIAUCSL", "obs_period": "2026-09-01", "value": 3.717, "change_6m": 0.431,
                         "note": "2026-10-01 값은 공개됐지만 비교 기간 값이 없어 2026-09-01 기준으로 계산"}],
   "levels": {"real_gdp_yoy_pct": 2.29, "real_gdp_obs": "2026-07-01", "core_pce_yoy_pct": 3.261, "fed_target_pct": 2.0}
  },
  "short_term_debt_cycle": {
   "policy_rate": {"series_id": "DFF", "obs_period": "2026-11-27", "value": 3.88, "change_12m": 0.0, "pct_rank_since_2000": 0.753},
   "policy_stance_12m": "대체로 유지", "real_policy_rate_vs_core_pce": 0.619,
   "curve_10y_3m": {"value": 0.61, "change_12m": 0.47}, "months_10y3m_inverted_last24": 5,
   "credit_baa_spread": {"value": 1.56, "pct_rank_since_2000": 0.046}, "credit_hy_oas": {"value": 3.68, "n_hist": 784}
  },
  "long_term_debt_cycle": {
   "private_credit_to_gdp": {"obs_period": "2026-01-01", "available_from": "2026-09-14", "value": 139.7, "change_60m": -24.7},
   "federal_debt_to_gdp": {"obs_period": "2026-04-01", "value": 121.188},
   "nominal_gdp_yoy_pct": 6.016, "ten_year_minus_nominal_growth": -1.076
  }
 },
 "kr": {"long_term_debt_cycle": {"private_credit_to_gdp": {"value": 191.5, "change_60m": -11.2, "pct_rank_since_2000": 0.781}}},
 "facts_ko": ["미국: 최근 6개월 성장 방향 보합(약한 신호)(점수 0.17), 물가 방향 보합(약한 신호)(점수 0.2) → …",
              "미국 정책금리 3.88%(2026-11-27 기준), 12개월 변화 0.0%p → 대체로 유지.",
              "한국: 성장·물가 지표 데이터가 없어 국면을 판단하지 않음(수집 필요)."]
}
```

- **PIT 점검(실제 데이터):** 2026-11-09 기준으로는 10월 CPI(11-10 공개)가 보이지 않습니다. 2022-06-01 기준 2022-Q1 실질 GDP는 2022-05-26 판(19,731)을 쓰고, 현재 판(21,946, 기준연도 개편 포함)은 쓰지 않습니다. 2020-04-15 기준으로 돌리면 "성장 하락(−0.74), 정책금리 0.05%, 인하 국면"이 나옵니다.
- **2025-10 미국 CPI 공백:** 이 달 값이 FRED에 없어 2026-10 CPI 전년비를 계산할 수 없습니다. 그래서 9월 기준으로 계산하고 `note`에 적었습니다.
- 하이일드 OAS는 FRED 제공 이력이 2023-12 이후뿐이라 백분위 표본이 784개입니다(`n_hist`). 긴 이력 비교에는 Baa 스프레드를 씁니다.

## 5. 13F 신규 편입 모델 실험 (`model/`)

팀 방식(미국 13F 학습 → 업종 안 백분위 특징 → 한국 적용, 워크포워드, 규모 기준선 비교)을 따랐습니다. **사전 등록**(`model/protocol.md`)을 먼저 고정했고, 결과를 본 뒤 기준을 바꾸지 않았습니다.

| 항목 | 내용 |
|---|---|
| 후보·특징 | 버핏 브랜치 D4(미국 SEC Company Facts PIT 재무, 분기·업종 안 백분위). `git show`로 읽기만 했고 병합하지 않았습니다. 버핏 라벨 열은 쓰지 않았습니다. |
| 라벨 | Bridgewater 13F 개별주식(ETF 제외), CUSIP→CIK(버핏 브랜치 표). 행 93.5%, 평가액 97.1% 연결 |
| 표본 | 후보 230,290행, 신규 편입 5,787건. 테스트 2017-Q1~2026-Q1 **37개 분기**, 분기당 후보 약 4,380개·편입 약 128건 |
| 모델 | 로지스틱(C=0.5, balanced, 탐색 없음). B0 규모 순위, B1 규모, **B2 규모+업종(주 기준선)**, **M = B2 + 재무 8개**(ROE·ROE 변동성·영업이익률·매출 성장·자기자본비율·이익수익률·FCF 수익률·배당 연수), B3 = B2 + 과거 8분기 보유 이력, MH = B3 + 재무, MS(탐색) = M + Bridgewater 업종 비중 |
| 검증 | 연 단위 워크포워드(라벨이 테스트 시작 전에 공개된 쌍만 학습), 분기 블록 부트스트랩 90% CI |

**분기 평균 성능 (전체 후보 / 과거 8분기 미보유 후보)**

| 모델 | AUC | AP | 상위 100 재현율 |
|---|---|---|---|
| 무작위(양성 비율) | 0.5 / 0.5 | 0.030 / 0.011 | – |
| B0 규모 순위 | 0.905 / 0.876 | 0.178 / 0.074 | 0.163 / 0.201 |
| B1 규모 로지스틱 | 0.905 / 0.888 | 0.189 / 0.073 | 0.200 / 0.216 |
| **B2 규모+업종** | 0.922 / 0.913 | 0.219 / 0.101 | 0.213 / 0.283 |
| **M 재무 추가** | 0.924 / 0.913 | 0.226 / 0.103 | 0.222 / 0.295 |
| B3 보유 이력 | 0.934 / 0.912 | 0.264 / 0.101 | 0.264 / 0.290 |
| MH 이력+재무 | 0.935 / 0.913 | 0.265 / 0.103 | 0.264 / 0.296 |

**사전 등록 판정**

| 비교 | 집합 | AUC 차이 (90% CI) | AP 차이 (90% CI) | 판정 |
|---|---|---|---|---|
| M − B2 | 전체 | +0.0022 (+0.0011~+0.0032) | +0.0071 (+0.0034~+0.0106) | 통과 |
| M − B2 | 과거 미보유 | +0.0006 (−0.0022~+0.0032) | +0.0023 (−0.0012~+0.0056) | **실패** |
| MH − B3 | 전체 | +0.0005 (−0.0002~+0.0012) | +0.0009 (−0.0019~+0.0037) | **실패** |
| (참고) B3 − B2 | 전체 | +0.0118 (+0.0092~+0.0145) | +0.045 (+0.036~+0.055) | 이력 효과 큼 |
| (참고) MS − M | 전체 | −0.0001 | +0.0002 | 업종 비중 효과 없음 |

**→ 재무 특징은 규모·업종 기준선을 넘지 못했습니다(채택 기준 미충족).** 전체 후보에서 보인 작은 개선은 과거에 들고 있던 회사를 다시 담는 재편입과 겹치고, 이력을 통제하면 사라집니다. AUC 0.92는 버핏 때처럼 "대형주를 주로 담는다"는 분포 차이에서 나온 값입니다. 그래서 **한국 종목 점수는 만들지 않았습니다.** 규모 순위와 거의 같은 점수를 달리오 고유 근거처럼 보여 줄 위험이 있기 때문입니다.

## 6. 서술 통계 중심 제안

**(1) 업종·규모 통제 비교** (`model/results/describe_held_vs_not.csv`, 2020-Q1~2026-Q1, 25개 분기)

같은 분기·업종·규모 5분위 안에서 Bridgewater 보유 기업과 미보유 기업의 백분위 평균 차이입니다(셀 가중, 분기 블록 90% CI).

| 지표(업종 안 백분위) | 보유 − 미보유 | 90% CI | 보유 행 / 회사 |
|---|---|---|---|
| ROE 5년 평균 | **+8.8%p** | +7.9~+9.7 | 14,640 / 1,557 |
| 영업이익률 5년 | **+9.0%p** | +8.1~+9.9 | 12,133 / 1,299 |
| FCF 수익률(Float 기준) | +6.7%p | +6.0~+7.4 | 12,408 / 1,286 |
| 이익수익률(Float 기준) | +6.1%p | +5.3~+7.0 | 10,643 / 1,142 |
| 배당 연수(5년) | +5.8%p | +5.0~+6.6 | 14,893 / 1,561 |
| ROE 변동성 | −1.7%p | −2.6~−0.8 | 14,640 / 1,557 |
| 매출 5년 성장률 | −1.7%p | −2.3~−1.0 | 15,126 / 1,587 |
| 자기자본비율 | −1.3%p | −1.8~−0.7 | 15,496 / 1,632 |

- 예측 개선은 없었지만 **"규모·업종을 맞춰도 보유 기업은 수익성·현금흐름·배당이 높은 편이고 성장률은 약간 낮은 편"**이라는 성향은 안정적으로 보입니다. 다만 같은 회사가 반복되고, 버핏 보고서(6.2절)처럼 대형 기관 공통 특성일 수 있습니다. 투자자 간 차이는 직접 검정하지 않았습니다.

**(2) LLM 결합안**

| 층 | 담당 | 내용 |
|---|---|---|
| 철학 | RAG(『원칙』, 『변화하는 세계 질서』, 『부채 위기』, Bridgewater 공개 글) | 경기·부채 사이클, 올웨더, 분산 원칙 |
| 현재 국면 | `macro_regime` | 미국·한국 성장·물가 방향, 정책금리·곡선·신용, 부채/GDP (기준일·출처 포함) |
| 행동 사실 | `dalio_13f_allocation` + 위 표 | 자산군 이동(ETF ↔ 개별주식, 금·채권 ETF 구간), 업종 비중 변화, 분산 정도 |
| 대상 기업 | 한국 재무(버핏 브랜치 kr_features) | 같은 정의의 업종 안 백분위로 "Bridgewater 보유 기업 성향과 비슷한 편인지" **서술만** |

- LLM에는 "달리오는 개별 종목보다 국면·자산 배분을 먼저 본다 → 13F 개별 종목 편입은 확신의 표시가 아니다"를 시스템 규칙으로 넣는 안을 제안합니다.
- 버핏 보고서 8장처럼 생성 문장의 숫자를 도구 JSON과 대조하는 출력 검증 단계를 함께 둡니다.

## 7. 한계

| 한계 | 영향 |
|---|---|
| 13F는 미국 롱 주식·ETF만 담음. 선물·채권·통화·공매도 없음 | 달리오 핵심(매크로·리스크 패리티)의 일부만 관측 |
| 달리오 2022년 경영 이양, 13F는 회사 전체 | "달리오 본인 판단"과 다를 수 있음 |
| ETF 분류는 티커 수작업표(`common.ETF_CLASS`) | 새 ETF는 '기타ETF'로 빠짐 → 표 갱신 필요 |
| 업종은 우드 패키지 CUSIP 표(현재 SIC 하나) | 개별주식 평가액 6.4% 업종 미확인 |
| D4 후보는 미국 GAAP 회사만 | ADR·외국 법인(평가액 약 3%) 학습 밖 |
| ECOS 미수집(키 대기), 빈티지 없음 | 한국 성장·물가 국면은 아직 판단 불가. 수집 후에도 지연일 규칙 근사·수정치 사용 |
| 모델 비교 다수, 개발·테스트 구간 분리 없음(워크포워드만) | 모든 결과는 탐색적. 2026-Q3 13F(11월 공시)는 봉인용으로 남겨 둠 |

## 8. 다음 단계

1. ECOS 키 설정 → `collect_macro.py --only ecos` 실행 → `sample_output/macro_regime_asof_*.json` 재생성 (FRED는 완료)
2. 13F 자산군 변화와 거시 국면을 맞대어 서술(예: 금·채권 ETF 비중이 컸던 2017~2020-Q1 구간의 국면)
3. 2026-Q3 13F 공시분으로 `build_13f_tables.py` 갱신, 모델 결론 재확인(봉인 데이터 1회 사용)
4. 한국 재무(kr_features)로 위 서술 통계와 같은 정의의 "업종 안 위치" 문장 생성기
