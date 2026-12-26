# 서비스 DB 테이블 정의서 (v1.0)

작성 2026-11-26 · 대상: AWS RDS MySQL 8.4 `alpha-db` (db.t4g.micro, 20GB, DB `alpha`, utf8mb4) · 원본: `backend/app/models.py` (이 문서는 코드에서 자동 생성) · DDL: `backend/schema.sql`

- 테이블 27개(11-30 `sim_log` 추가). 시간은 UTC로 저장, 거래일·마감 판단은 KST.
- 종목 키는 거래소 6자리 코드. AI 결과는 `ai_content` 한 테이블, 사용자 API는 `payload`만 내보낸다(손절·청산·모델 점수는 `admin_payload`).
- 앱 오프라인 쓰기(주문·노트·진단·이벤트)는 `(user_id, client_ref)` 유니크로 중복 없이 받는다.
- JSON 열은 MySQL JSON(PostgreSQL이면 JSONB). 실수는 DOUBLE, 시각은 DATETIME(6)(동기화 비교용 마이크로초).

## 1. ERD (외래 키 관계)

```mermaid
erDiagram
    admin_user ||--o{ audit_log : "admin_id"
    persona ||--o{ lesson : "persona_id"
    lesson ||--o{ quiz : "lesson_id"
    persona ||--o{ ai_content : "persona_id"
    admin_user ||--o{ ai_content : "reviewed_by"
    app_user ||--o{ lesson_progress : "user_id"
    lesson ||--o{ lesson_progress : "lesson_id"
    app_user ||--o{ quiz_attempt : "user_id"
    quiz ||--o{ quiz_attempt : "quiz_id"
    persona ||--o{ user_diagnosis : "top_persona"
    app_user ||--o{ user_diagnosis : "user_id"
    app_user ||--o{ basket_item : "user_id"
    stock ||--o{ basket_item : "code"
    stock ||--o{ note : "code"
    persona ||--o{ note : "persona_id"
    app_user ||--o{ note : "user_id"
    app_user ||--o{ user_event : "user_id"
    app_user ||--o{ vt_account : "user_id"
    app_user ||--o{ vt_order : "user_id"
    stock ||--o{ vt_order : "code"
    vt_order ||--o{ vt_fill : "order_id"
    app_user ||--o{ vt_fill : "user_id"
    stock ||--o{ vt_holding : "code"
    app_user ||--o{ vt_holding : "user_id"
    app_user ||--o{ sim_log : "user_id"
```

외래 키가 없는 시장 테이블(`stock`·`daily_price`·`index_daily`·`disclosure`)과 `ai_content.code`는 코드 값으로 연결한다(적재 순서와 상장폐지 종목 때문에 FK를 걸지 않음).

## 2. 테이블 목록

| 묶음 | 테이블 | 용도 |
|---|---|---|
| 계정 | `app_user` | 앱 회원. 고지·이용 동의 시각 필수 |
| 계정 | `admin_user` | 관리자 웹 계정(운영자·검수자) |
| 계정 | `audit_log` | 관리자 작업 기록(승인·반려·수정·내리기) |
| 콘텐츠(관리자 등록) | `persona` | 투자자 6인(LLM 4 + 퀀트 2) 소개·진단 벡터·학습 경로 |
| 콘텐츠(관리자 등록) | `lesson` | 레슨(개념 9 + 인물 6) |
| 콘텐츠(관리자 등록) | `quiz` | 레슨별 퀴즈 |
| 콘텐츠(관리자 등록) | `glossary_term` | 용어 사전 |
| 콘텐츠(관리자 등록) | `diagnosis_item` | 성향 진단 문항 6개 |
| 시장 데이터(EC2 batch) | `stock` | 종목 마스터(6자리 코드, 상장 종목) |
| 시장 데이터(EC2 batch) | `daily_price` | 종목 일봉 5년(차트·체결 종가) |
| 시장 데이터(EC2 batch) | `index_daily` | KOSPI·KOSDAQ 지수 일별 |
| 시장 데이터(EC2 batch) | `disclosure` | DART 공시 목록(노트 회고·종목 화면) |
| 시장 데이터(PC 수집) | `stock_financial` | DART 연간 재무(공시일 기준으로 시점 차단) |
| 시장 데이터(PC 수집) | `stock_metric` | KRX 월말 시가총액·PER·PBR·BPS |
| 시장 데이터(EC2 batch) | `market_summary` | 오늘 시장 요약(앱 '지금 시장' + LLM 브리핑 입력) |
| AI 결과(handoff 적재) | `ai_content` | AI 결과 전부(브리핑·의견 카드·논쟁·FAQ·퀀트). 검수 상태와 사용자용/관리자용 payload 분리 |
| AI 결과(handoff 적재) | `handoff_file` | S3 handoff 적재 이력(중복 적재 방지) |
| 운영 | `batch_run` | 배치 실행 이력(관리자 대시보드) |
| 사용자 활동 | `lesson_progress` | 학습 진행(재개·복습) |
| 사용자 활동 | `quiz_attempt` | 퀴즈 풀이 기록 |
| 사용자 활동 | `user_diagnosis` | 성향 진단 결과(6인 유사도) |
| 사용자 활동 | `basket_item` | 내 바구니 종목·비중 |
| 사용자 활동 | `note` | 내 노트(4주 뒤 회고) |
| 사용자 활동 | `user_event` | 앱 이용 이벤트(관리자 통계) |
| 가상 매매 | `vt_account` | 가상 매매 계좌(시작 1,000만 원) |
| 가상 매매 | `vt_order` | 가상 주문(대기·체결·거절·취소) |
| 가상 매매 | `vt_fill` | 체결 내역(체결일 종가) |
| 가상 매매 | `vt_holding` | 보유 종목 |
| 과거 시뮬레이션 | `sim_log` | 과거 시뮬레이션 조회 기록(관리자 통계). 결과는 요청 때 일봉으로 계산 |

## 3. 계정

### `app_user` — 앱 회원. 고지·이용 동의 시각 필수

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| email | VARCHAR(255) | UQ |  |  |
| password_hash | VARCHAR(100) |  |  |  |
| nickname | VARCHAR(50) |  |  |  |
| google_sub | VARCHAR(64) | UQ | Y | Google 계정 고유 id (11-30 추가, Google로만 가입하면 password_hash="!") |
| consent_at | DATETIME(6) |  |  | 고지·이용 동의 시각 (필수) |
| created_at | DATETIME(6) |  |  |  |
| is_active | BOOL |  |  |  |

### `admin_user` — 관리자 웹 계정(운영자·검수자)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| email | VARCHAR(255) | UQ |  |  |
| password_hash | VARCHAR(100) |  |  |  |
| name | VARCHAR(50) |  |  |  |
| role | VARCHAR(20) |  |  | operator(전체) / reviewer(검수·게시만) |
| created_at | DATETIME(6) |  |  |  |

### `audit_log` — 관리자 작업 기록(승인·반려·수정·내리기)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| admin_id | BIGINT | FK→admin_user.id | Y |  |
| action | VARCHAR(50) |  |  |  |
| target | VARCHAR(200) |  |  |  |
| detail | JSON |  | Y |  |
| at | DATETIME(6) | IDX |  |  |

## 4. 콘텐츠(관리자 등록)

### `persona` — 투자자 6인(LLM 4 + 퀀트 2) 소개·진단 벡터·학습 경로

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | VARCHAR(20) | PK |  | buffett, dalio, wood, burry, dennis, asness |
| name | VARCHAR(50) |  |  |  |
| track | VARCHAR(20) |  |  | fundamental(LLM 4인) / quant(규칙+모델 2인) |
| org | VARCHAR(100) |  |  |  |
| tagline | VARCHAR(200) |  |  |  |
| bio | TEXT |  |  | 생애 |
| philosophy | TEXT |  |  | 철학 |
| data_note | TEXT |  | Y | 데이터 한계 안내 |
| image_key | VARCHAR(200) |  | Y | 일반 이미지 |
| card_image_key | VARCHAR(200) |  | Y | 카드 이미지 |
| profile_vector | JSON |  |  | 성향 진단 축 벡터 |
| learning_path | JSON |  |  | 추천 레슨 id 순서 |
| sort_order | INTEGER |  |  |  |
| is_visible | BOOL |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

### `lesson` — 레슨(개념 9 + 인물 6)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| category | VARCHAR(20) |  |  | concept(개념 9) / person(인물 6) |
| persona_id | VARCHAR(20) | FK→persona.id | Y |  |
| title | VARCHAR(200) |  |  |  |
| summary | VARCHAR(500) |  |  |  |
| body_md | TEXT |  |  |  |
| minutes | INTEGER |  |  |  |
| sort_order | INTEGER |  |  |  |
| is_published | BOOL |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

### `quiz` — 레슨별 퀴즈

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| lesson_id | BIGINT | FK→lesson.id IDX |  |  |
| question | TEXT |  |  |  |
| choices | JSON |  |  |  |
| answer_idx | INTEGER |  |  |  |
| explanation | TEXT |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

### `glossary_term` — 용어 사전

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| term | VARCHAR(100) | UQ |  |  |
| definition | TEXT |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

### `diagnosis_item` — 성향 진단 문항 6개

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| sort_order | INTEGER |  |  |  |
| question | TEXT |  |  |  |
| options | JSON |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

## 5. 시장 데이터(EC2 batch)

### `stock` — 종목 마스터(6자리 코드, 상장 종목)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| code | VARCHAR(6) | PK |  |  |
| name | VARCHAR(100) | IDX |  |  |
| market | VARCHAR(10) |  |  | KOSPI / KOSDAQ |
| sector | VARCHAR(50) |  | Y |  |
| corp_code | VARCHAR(8) |  | Y | DART 고유번호 |
| is_listed | BOOL |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

### `daily_price` — 종목 일봉 5년(차트·체결 종가)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| code | VARCHAR(6) | PK |  |  |
| date | DATE | PK |  |  |
| open | DOUBLE |  |  |  |
| high | DOUBLE |  |  |  |
| low | DOUBLE |  |  |  |
| close | DOUBLE |  |  |  |
| volume | BIGINT |  |  |  |

제약: 인덱스 ix_daily_price_date (date)

### `index_daily` — KOSPI·KOSDAQ 지수 일별

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| index_code | VARCHAR(10) | PK |  | KOSPI / KOSDAQ |
| date | DATE | PK |  |  |
| close | DOUBLE |  |  |  |
| change_pct | DOUBLE |  | Y |  |
| open | DOUBLE |  | Y | 시가 (2026-12-02 추가, 수집 전 행은 NULL) |
| high | DOUBLE |  | Y | 고가 |
| low | DOUBLE |  | Y | 저가 |
| volume | BIGINT |  | Y | 거래량(천 주, 네이버 금융 지수 일봉 값) |

### `disclosure` — DART 공시 목록(노트 회고·종목 화면)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| rcept_no | VARCHAR(14) | PK |  |  |
| code | VARCHAR(6) | IDX |  |  |
| corp_name | VARCHAR(100) |  |  |  |
| title | VARCHAR(300) |  |  |  |
| rcept_date | DATE | IDX |  |  |
| url | VARCHAR(300) |  |  |  |

### `stock_financial` — DART 연간 재무 (12-01 추가)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| code | VARCHAR(6) | PK |  |  |
| year | INTEGER | PK |  | 사업연도 |
| rcept_date | DATE |  |  | 공시일. 이 날부터만 노출 |
| fs_div | VARCHAR(3) |  |  | CFS 연결 / OFS 별도 |
| revenue, assets, capex, ppe | DOUBLE |  | Y | 매출액·자산총계·유형자산 취득·유형자산 (원) |
| operating_income, net_income, liabilities, equity | DOUBLE |  | Y | 영업이익·당기순이익·부채총계·자본총계 (원). 12-02 추가, OpenDART 다중회사 주요계정 |
| dps | DOUBLE |  | Y | 보통주 주당 현금배당금(원). 배당 없음 0, 미수집 NULL. 12-02 추가, OpenDART 배당에 관한 사항 |
| fy_end | DATE |  | Y | 결산기준일. 배당수익률 = dps ÷ 이 날(직전 거래일) 종가 × 100 |

기존 DB에는 `batch/load_dart_financials.py --migrate-only`가 빠진 칼럼만 `ALTER TABLE ... ADD COLUMN`으로 추가한다.
ROE = 당기순이익 ÷ 자본총계(기말) × 100 (평균 자본 아님). 계산은 API(`app/services/profile.py`)에서 한다.

### `stock_metric` — KRX 월말 지표 (12-01 추가)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| code | VARCHAR(6) | PK |  |  |
| date | DATE | PK |  | 월말 거래일 |
| marcap | DOUBLE |  |  | 시가총액(원) |
| shares | BIGINT |  |  | 상장 주식 수 |
| per, pbr, bps | DOUBLE |  | Y | 값 없음(적자·미산출)은 NULL |

### `market_summary` — 오늘 시장 요약(앱 '지금 시장' + LLM 브리핑 입력)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| date | DATE | PK |  |  |
| payload | JSON |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

## 6. AI 결과(handoff 적재)

### `ai_content` — AI 결과 전부(브리핑·의견 카드·논쟁·FAQ·퀀트). 검수 상태와 사용자용/관리자용 payload 분리

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| kind | VARCHAR(20) |  |  |  |
| persona_id | VARCHAR(20) | FK→persona.id | Y |  |
| code | VARCHAR(6) |  | Y |  |
| item_key | VARCHAR(100) |  |  | 같은 날 여러 건 구분 (예: FAQ 질문 번호) |
| as_of | DATE |  |  |  |
| batch_key | VARCHAR(200) | IDX |  | handoff 경로 |
| payload | JSON |  |  | 사용자용 |
| admin_payload | JSON |  | Y | 관리자 전용 |
| check_status | VARCHAR(10) |  |  |  |
| check_result | JSON |  | Y |  |
| status | VARCHAR(10) |  |  |  |
| reviewed_by | BIGINT | FK→admin_user.id | Y |  |
| reviewed_at | DATETIME(6) |  | Y |  |
| review_note | VARCHAR(500) |  | Y |  |
| published_at | DATETIME(6) |  | Y |  |
| created_at | DATETIME(6) |  |  |  |
| updated_at | DATETIME(6) | IDX |  |  |

제약: 유니크 (kind, persona_id, code, item_key, as_of); 인덱스 ix_ai_content_code (code, kind, status); 인덱스 ix_ai_content_lookup (kind, status, as_of)

### `handoff_file` — S3 handoff 적재 이력(중복 적재 방지)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| batch_key | VARCHAR(200) | PK |  |  |
| kind | VARCHAR(10) |  |  | weekly / daily |
| as_of | DATE |  |  |  |
| status | VARCHAR(10) |  |  | loaded / failed |
| row_count | INTEGER |  |  |  |
| flagged | INTEGER |  |  |  |
| message | TEXT |  | Y |  |
| loaded_at | DATETIME(6) |  |  |  |

## 7. 운영

### `batch_run` — 배치 실행 이력(관리자 대시보드)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| job | VARCHAR(50) | IDX |  |  |
| started_at | DATETIME(6) |  |  |  |
| ended_at | DATETIME(6) |  | Y |  |
| status | VARCHAR(10) |  |  | running / success / failed |
| row_count | INTEGER |  | Y |  |
| message | TEXT |  | Y |  |

## 8. 사용자 활동

### `lesson_progress` — 학습 진행(재개·복습)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| user_id | BIGINT | PK FK→app_user.id |  |  |
| lesson_id | BIGINT | PK FK→lesson.id |  |  |
| status | VARCHAR(10) |  |  | started / done |
| updated_at | DATETIME(6) |  |  |  |

### `quiz_attempt` — 퀴즈 풀이 기록

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| quiz_id | BIGINT | FK→quiz.id |  |  |
| choice_idx | INTEGER |  |  |  |
| is_correct | BOOL |  |  |  |
| at | DATETIME(6) |  |  |  |

### `user_diagnosis` — 성향 진단 결과(6인 유사도)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| client_ref | VARCHAR(36) |  |  |  |
| answers | JSON |  |  | 문항별 선택 index |
| similarity | JSON |  |  | {persona_id: 0~1} |
| top_persona | VARCHAR(20) | FK→persona.id |  |  |
| created_at | DATETIME(6) |  |  |  |

제약: 유니크 (user_id, client_ref)

### `basket_item` — 내 바구니 종목·비중

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| user_id | BIGINT | PK FK→app_user.id |  |  |
| code | VARCHAR(6) | PK FK→stock.code |  |  |
| weight | DOUBLE |  |  |  |

### `note` — 내 노트(4주 뒤 회고)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| client_ref | VARCHAR(36) |  |  |  |
| code | VARCHAR(6) | FK→stock.code | Y |  |
| persona_id | VARCHAR(20) | FK→persona.id | Y |  |
| body | TEXT |  |  |  |
| created_at | DATETIME(6) |  |  |  |
| review_due | DATE |  |  |  |
| review_body | TEXT |  | Y |  |
| reviewed_at | DATETIME(6) |  | Y |  |

제약: 유니크 (user_id, client_ref)

### `user_event` — 앱 이용 이벤트(관리자 통계)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| client_ref | VARCHAR(36) |  |  |  |
| type | VARCHAR(30) |  |  | view / select / note / quiz ... |
| target | VARCHAR(100) |  | Y |  |
| props | JSON |  | Y |  |
| occurred_at | DATETIME(6) |  |  | 앱 기준 시각(UTC) |
| received_at | DATETIME(6) | IDX |  |  |

제약: 유니크 (user_id, client_ref)

## 9. 가상 매매

### `vt_account` — 가상 매매 계좌(시작 1,000만 원)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| user_id | BIGINT | PK FK→app_user.id |  |  |
| initial_cash | BIGINT |  |  |  |
| cash | DOUBLE |  |  |  |
| created_at | DATETIME(6) |  |  |  |

### `vt_order` — 가상 주문(대기·체결·거절·취소)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| client_ref | VARCHAR(36) |  |  |  |
| code | VARCHAR(6) | FK→stock.code |  |  |
| side | VARCHAR(4) |  |  | buy / sell |
| qty | INTEGER |  |  |  |
| status | VARCHAR(10) | IDX |  |  |
| reject_reason | VARCHAR(200) |  | Y |  |
| fill_date | DATE | IDX |  | 이 날 종가로 체결 예정 (KST) |
| created_at | DATETIME(6) |  |  | 서버 접수 시각 |
| updated_at | DATETIME(6) |  |  |  |

제약: 유니크 (user_id, client_ref)

### `vt_fill` — 체결 내역(체결일 종가)

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| order_id | BIGINT | PK FK→vt_order.id |  |  |
| user_id | BIGINT | FK→app_user.id IDX |  |  |
| code | VARCHAR(6) |  |  |  |
| side | VARCHAR(4) |  |  |  |
| qty | INTEGER |  |  |  |
| price | DOUBLE |  |  | 체결일 종가 |
| fee | DOUBLE |  |  |  |
| trade_date | DATE |  |  |  |
| filled_at | DATETIME(6) |  |  |  |

### `vt_holding` — 보유 종목

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| user_id | BIGINT | PK FK→app_user.id |  |  |
| code | VARCHAR(6) | PK FK→stock.code |  |  |
| qty | INTEGER |  |  |  |
| avg_price | DOUBLE |  |  |  |

## 과거 시뮬레이션 (11-30 추가)

### `sim_log` — 과거 시뮬레이션 조회 기록(관리자 통계)

결과 숫자(종가·수익률)는 저장하지 않는다. `GET /sim` 때마다 `daily_price`·`index_daily`로 다시 계산하므로 가상 매매·차트와 숫자가 어긋날 일이 없다. 행 크기가 작아(약 60바이트) 하루 1만 건이어도 1년 200MB 이하.

| 열 | 타입 | 키 | NULL | 설명 |
|---|---|---|---|---|
| id | BIGINT | PK |  |  |
| user_id | BIGINT | FK→app_user.id IDX | Y | 비로그인 조회는 NULL. 회원 삭제 시 NULL |
| code | VARCHAR(6) | IDX(code, created_at) |  | 종목 코드 |
| base_date | DATE |  |  | 사용자가 고른 날짜 |
| trade_date | DATE |  | Y | 실제 기준 거래일(휴장이면 다음 거래일). 오류면 NULL |
| weeks | INTEGER |  |  | 비교 기간(주, 기본 4) |
| stage | VARCHAR(10) |  |  | before(결과 보기 전) / result(결과까지) |
| status | VARCHAR(10) |  |  | ok / error |
| created_at | DATETIME(6) | IDX |  | 조회 시각(UTC) |
