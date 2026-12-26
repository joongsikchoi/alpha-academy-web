# 과거 시뮬레이션 API (프론트 연결용)

작성 2026-11-30 · 결정: **요청 때 DB 일봉으로 SQL 계산(A안)**, 미리 계산한 테이블 없음 · 코드: `app/routers/sim.py`, `app/services/sim.py`, 테스트 `tests/test_sim.py`

## 1. 화면 흐름 (2단계)

| 단계 | 호출 | 화면 |
|---|---|---|
| ① 그 시점 보기 | `GET /sim?code=005930&date=2025-03-14&reveal=false` | 기준일 종가 + 6인 그 시점 관점(LLM 4인 철학 해설, 퀀트 2인 조건 충족/미충족). **4주 뒤 정보 없음** → 사용자가 먼저 자기 생각을 적음(노트) |
| ② 결과 보기 | `GET /sim?code=005930&date=2025-03-14` (reveal 기본 true) | ①의 내용 + 4주 뒤 종가, 가격 변화율, 수수료 반영, 1,000만 원 연습 결과, 지수 비교, 기간 차트, 그 사이 공시 |

- 로그인 없이 쓸 수 있다(둘러보기). 로그인 상태면 `Authorization: Bearer …`를 붙이면 통계에 사용자가 남는다.
- 프론트 `src/sim/data.ts`의 가상 시세 생성은 지우고, 날짜 고르기 범위는 아래 오류의 `latest_selectable_date`까지로 막는다.

## 2. 요청

`GET /sim`

| 파라미터 | 필수 | 기본 | 설명 |
|---|---|---|---|
| `code` | O | | 6자리 종목 코드 |
| `date` | O | | 기준일 `YYYY-MM-DD`. 휴장일이면 다음 거래일 종가 |
| `weeks` | | 4 | 1~12. 몇 주 뒤와 비교할지 |
| `reveal` | | true | false면 `result: null` (1단계) |
| `amount` | | 10000000 | 연습 금액(원), 1만~10억 |

## 3. 계산 기준 (가상 매매와 같음)

- 거래일 = 그날 KOSPI 지수가 있는 날(가상 매매 체결 엔진과 같은 판단). 휴장 달력 관리 없음.
- 기준가 = 기준 거래일 종가. 4주 뒤 = 기준 거래일 + 28일, 그날이 휴장이면 다음 거래일 종가.
- 수수료 0.25%를 살 때·팔 때 모두 적용(`VT_FEE_RATE`). `practice`는 "연습 금액으로 기준일 종가에 살 수 있는 만큼 사서 4주 뒤 종가로 판다면"이고, 같은 수량을 가상 매매로 넣으면 현금 변화가 원 단위까지 같다(테스트로 확인).
- 지수 비교: 종목 시장(KOSPI/KOSDAQ) 지수. 시장 구분이 비어 있으면 KOSPI.
- 해설·조건은 **기준 거래일 이전 14일 안에 게시(published)된 주간 결과만** 쓴다. 그보다 오래됐거나 없으면 빈 값(미래 정보 섞임 방지).
- 매수·관망·매도 라벨, 추천, 점수·확률은 내보내지 않는다.

## 4. 응답 (200)

```jsonc
{
  "code": "005930", "name": "삼성전자", "market": "KOSPI",
  "stage": "result",                        // before(reveal=false) | result
  "requested_date": "2026-10-09",
  "base_date": "2026-10-12",                // 실제 기준 거래일
  "base_date_note": "휴장일이라 다음 거래일 종가를 기준으로 했습니다",   // 같으면 null
  "base_close": 62800.0,
  "rule": {"price": "기준일 종가(휴장이면 다음 거래일), 가상 매매와 같은 기준", "weeks": 4, "fee_rate": 0.0025},
  "personas": [                             // 항상 6명, persona.sort_order 순
    {"persona": {"id": "buffett", "name": "워런 버핏", "track": "fundamental", "org": "…", "tagline": "…",
                 "image_key": null, "card_image_key": null, "sort_order": 1},
     "track": "fundamental", "type": "commentary",
     "as_of": "2026-10-02",                 // 해설 기준일. 없으면 null
     "commentary": {"text": "버핏의 관점에서는 …", "points": ["해자: …"],
                    "sources": [{"title": "버크셔 2024 주주서한", "url": "…"}]}},   // 없으면 null
    {"persona": {"id": "dalio", …}, "track": "fundamental", "type": "commentary", "as_of": null, "commentary": null},
    {"persona": {"id": "dennis", …}, "track": "quant", "type": "condition",
     "rule": "추세 돌파 규칙의 조건과 데이터 점검을 모두 통과했는지",
     "as_of": "2026-10-02", "condition_met": true, "label": "조건 충족"},          // false → "조건 미충족", null → "그 시점 결과 없음"
    {"persona": {"id": "asness", …}, "track": "quant", "type": "condition",
     "rule": "모멘텀·가치 결합 순위가 상위 30%(백분위 70 이상)에 드는지",
     "as_of": "2026-10-02", "condition_met": false, "label": "조건 미충족"}
  ],
  "result": {                               // reveal=false면 null
    "end_date": "2026-11-09", "end_close": 64800.0,
    "price_change_pct": 3.18,               // 종가 기준 변화율(%)
    "after_fee_pct": 2.67,                  // 수수료 0.25%×2 반영(%)
    "practice": {"amount": 10000000.0, "qty": 158, "buy_amount": 9922400.0, "buy_fee": 24806.0,
                 "sell_amount": 10238400.0, "sell_fee": 25596.0, "pnl": 265598.0, "pnl_pct": 2.67},
    "index": {"code": "KOSPI", "base_close": 2528.0, "end_close": 2548.0, "change_pct": 0.79,
              "diff_pct_point": 2.39},      // 종목 변화율 - 지수 변화율(%p). 지수 없으면 index=null
    "high": {"date": "2026-11-09", "close": 64800.0},     // 기간 중 최고·최저 종가
    "low":  {"date": "2026-10-12", "close": 62800.0},
    "path": {"fields": ["date", "close", "index_close"],  // 차트용, 약 20행
             "rows": [["2026-10-12", 62800.0, 2528.0], ["2026-10-13", 62900.0, 2529.0], …, ["2026-11-09", 64800.0, 2548.0]]},
    "disclosures": [{"date": "2026-10-15", "title": "분기보고서", "url": "https://dart.fss.or.kr/…"}]
  },
  "notices": {"disclaimer": "투자 권유가 아닌 교육용 정보이며, …", "past_performance": "과거 성과는 미래 수익을 보장하지 않습니다.",
              "persona": "해당 인물·운용사와 무관한 공개 자료 기반 분석입니다."}
}
```

TypeScript 타입 (`src/api/sim.ts`에 그대로 쓰면 됨)

```ts
export type PersonaId = 'buffett' | 'dalio' | 'wood' | 'burry' | 'dennis' | 'asness';
export interface PersonaRef { id: PersonaId; name: string; track: 'fundamental' | 'quant'; org: string; tagline: string;
  image_key: string | null; card_image_key: string | null; sort_order: number }
export type SimPersona =
  | { persona: PersonaRef; track: 'fundamental'; type: 'commentary'; as_of: string | null;
      commentary: { text: string; points: string[]; sources: { title: string; url: string }[] } | null }
  | { persona: PersonaRef; track: 'quant'; type: 'condition'; rule: string; as_of: string | null;
      condition_met: boolean | null; label: '조건 충족' | '조건 미충족' | '그 시점 결과 없음' };
export interface SimResult { end_date: string; end_close: number; price_change_pct: number; after_fee_pct: number;
  practice: { amount: number; qty: number; buy_amount: number; buy_fee: number; sell_amount: number; sell_fee: number;
              pnl: number; pnl_pct: number | null };
  index: { code: 'KOSPI' | 'KOSDAQ'; base_close: number; end_close: number; change_pct: number; diff_pct_point: number } | null;
  high: { date: string; close: number }; low: { date: string; close: number };
  path: { fields: ['date', 'close', 'index_close']; rows: [string, number, number | null][] };
  disclosures: { date: string; title: string; url: string }[] }
export interface SimResponse { code: string; name: string; market: string | null; stage: 'before' | 'result';
  requested_date: string; base_date: string; base_date_note: string | null; base_close: number;
  rule: { price: string; weeks: number; fee_rate: number }; personas: SimPersona[]; result: SimResult | null;
  notices: { disclaimer: string; past_performance: string; persona: string } }
```

## 5. 오류 (422, `detail`)

| `error` | 뜻 | 함께 오는 값 | 화면 문구 예 |
|---|---|---|---|
| `future_date` | 오늘 이후 날짜 | | "오늘 이후 날짜는 고를 수 없어요" |
| `no_data` | 그 무렵 시세 없음(5년 범위 밖) | `last_trading_day` | "고를 수 있는 기간이 아니에요" |
| `no_base_price` | 기준일 종가 없음(상장 전·거래정지) | `base_date` | "그날은 거래되지 않았어요" |
| `result_not_ready` | 4주 뒤 종가가 아직 없음 | `base_date`, `last_trading_day`, `latest_selectable_date` | "결과는 ○월 ○일 이후에 볼 수 있어요" |
| `no_end_price` | 4주 뒤 종가 없음(거래정지) | `end_date` | "4주 뒤에 거래정지 상태였어요" |

종목이 없으면 404. 예: `{"detail": {"error": "result_not_ready", "message": "4주 뒤 종가가 아직 없습니다", "base_date": "2026-11-10", "last_trading_day": "2026-11-20", "latest_selectable_date": "2026-10-23"}}`

## 6. 프론트 `src/sim/resultData.ts`에서 바꿀 것

| 지금 | 바꿀 것 |
|---|---|
| 페르소나별 `signal: '매수' \| '관망' \| '매도'` | **삭제.** LLM 4인은 `commentary.text`·`points`·`sources`, 퀀트 2인은 `label`(조건 충족/미충족)과 `rule` 문장 |
| 데니스 문구 "진입 신호" | `label` + `rule` 그대로("추세 돌파 규칙의 조건…") |
| 페르소나 id `warren-buffett` 등 | 백엔드 id(`buffett·dalio·wood·burry·dennis·asness`)로 통일 권장. 바꾸기 어렵다면 `src/api/ids.ts`에서 변환 |
| 가상 시세로 계산한 수익률 | `result.price_change_pct`·`after_fee_pct`·`practice` 그대로 표시(프론트 계산 없음) |
| "운용사 보유 변화와 비교" | "그 시점 철학 해설·규칙 조건과 비교"(한국 종목엔 13F 없음, 미국 13F 비교는 확장) |
| 해설이 없을 때 | `commentary: null` / `label: "그 시점 결과 없음"` → "이 시점에는 해설이 준비되지 않았어요" |

결과 화면에 `notices.past_performance`를 꼭 표시한다.

## 7. 해설 데이터 (AI팀 확인 필요)

해설·조건은 주간 handoff(`llm_weekly.json`의 `opinion_cards`, `dennis_signals_user.csv`, `asness_scores_user.csv`)로 게시된 것을 그대로 쓴다. 새 파일 형식은 없다. 다만 **서비스 시작 전 날짜에는 게시본이 없어 해설이 비어 나온다.** 과거 날짜에서 보여 주려면 AI팀이 과거 기준일 폴더(`handoff/weekly/2025-03-14/` 등)로 같은 형식을 올리고 관리자가 검수·게시하면 된다(데모용 대표 종목·날짜 몇 개만 먼저 권장). 퀀트는 백테스트에 이미 과거 신호가 있어 `weekly_score.py`를 과거 날짜로 돌리면 된다.

## 8. 관리자 통계

`GET /admin/stats/sim?days=7` → `{"days", "counts": {"before_ok", "result_ok", "result_error", …}, "total", "logged_in_users", "top_stocks": [{code, name, count}], "base_months": [{month, count}]}`. 조회마다 `sim_log`에 한 줄(종목·고른 날짜·기준 거래일·단계·성공 여부)만 남기고 결과 숫자는 저장하지 않는다.

## 9. 부하

요청 1건 = 종목 일봉 PK 범위 조회 약 20행 + 지수 20행 + 해설 6건 + 공시 + 로그 insert 1건. t3.micro·RDS 프리티어(db.t4g.micro)에서 수 ms~수십 ms 수준이며 AI 연산은 없다.


## 12-01 추가

- `GET /sim/random?weeks=4` → `{code, name, market, date, weeks}`. 일봉이 있는 상장 종목 중 하나와, 그 종목의 `weeks`주 뒤 종가까지 있는 기준 거래일을 서버가 고른다. 결과는 주지 않으니 이어서 `GET /sim`으로 조회한다. 고를 수 없으면 404.
- 종목 직접 선택 목록은 `GET /stocks?q=&has_price=true`로 일봉이 있는 종목만 받는다(종목 마스터 2,633개 중 일봉 없는 종목을 고르면 날짜를 고를 수 없음).


## 12-01 추가: 당시 시장 정보

- `GET /stocks/{code}/profile?as_of=기준일` → 기업 개요(시장·업종 사실 문장), 공시일이 기준일 이전인 최근 3개 사업연도 재무, 기준일 이전 마지막 월말 지표(시가총액·PER·PBR·BPS).
- `GET /stocks/{code}/market-trend?as_of=기준일&days=5` → 기준일까지 최근 거래일의 지수·등락 종목 수·업종 평균 등락. 뉴스는 수집하지 않으므로 '시장 동향' 탭에 쓴다.
- 적재: `pc/make_fundamentals.py`(PC) → `batch/load_fundamentals.py`. 과거 공시는 `batch/backfill_disclosures.py`(OpenDART 키 직접 입력).
