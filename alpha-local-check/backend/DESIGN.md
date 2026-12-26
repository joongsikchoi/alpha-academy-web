# 알파 아카데미 서비스 백엔드 설계 (v1.0)

작성 2026-11-25 · 기준: architecture/final-architecture.md v2.1, 00-project-context.md, 11-25 결정(데스크톱 앱, 실시간 시세 없음, 종가 체결, 브리핑 매일, PostgreSQL 재생성 → 11-26 학과 정책으로 기존 MySQL 사용)

## 1. 한 줄 요약

**EC2 #1(api)**은 게시된 결과를 내보내고 사용자 쓰기(주문·노트·진단·이벤트)를 받는다. **EC2 #2(batch)**는 평일 15:50 지수·일봉·공시를 수집하고, 이어서 대기 주문을 종가로 체결하고, 5분마다 S3 handoff를 적재하면서 표현 기준 자동 검사를 한다. AI 연산은 어디에도 없다. 사용자에게는 관리자가 승인한 것만 나간다.

스택: Python 3.12, FastAPI 0.115, SQLAlchemy 2.0, MySQL 8.4(RDS 프리티어 `alpha-db`, 코드는 PostgreSQL·SQLite도 지원), Nginx, systemd. **11-30: Docker Compose 배포 추가(web=Nginx+프론트 빌드, api=FastAPI, batch=같은 이미지 일회성 실행) → `docker/README.md`. 기존 systemd 방식도 그대로 쓸 수 있다.** DB는 컨테이너에 넣지 않고 RDS를 쓴다.

## 2. 필수 / 확장 (4주)

| 필수 (이번 코드에 포함) | 확장 |
|---|---|
| 인증(JWT 30분/14일), 관리자 2단계 권한(운영자·검수자) | 소셜 로그인, 비밀번호 재설정 메일 |
| 앱 동기화 API(`/sync`) + 오프라인 쓰기 중복 방지(client_ref) | 푸시 알림 |
| 지금 시장, 종목 목록·검색·섹터, 1·3·5년 차트, DART 공시 | 뉴스 수집(노트 회고) |
| 6인 의견 카드 + 기준 충족 수, 오늘의 브리핑(미승인 시 전날 것), 논쟁, FAQ 선택형 챗봇 | 페르소나 자유 대화 |
| 배우기(레슨·퀴즈·용어), 학습 재개·오늘의 복습 | 학습 배지·랭킹 |
| 성향 진단 유사도(앱과 같은 식, 서버 저장), 바구니 요약 | 사용자 파라미터 백테스트 |
| 가상 매매: 주문·대기·체결·거절·취소·보유·내역, 종가 체결 엔진 | 지정가 주문, 수익률 비교 리그 |
| 과거 시뮬레이션 `GET /sim`(그 시점 해설·퀀트 조건 → 4주 뒤 결과·지수 비교), 이용 통계 | 미국 13F 보유 변화 비교, 여러 종목 동시 비교 |
| 내 노트 + 4주 뒤 회고 + 그 사이 공시·가격 | |
| 관리자: 대시보드, AI 결과 검수(일괄·개별·수정·내리기), 콘텐츠·페르소나·진단 문항 관리, 배치 이력 | 모델 버전 관리 화면 |
| 배치: 일일 수집, 종가 체결, handoff 적재·자동 검사, DB 백업, DDNS 등록 | Alembic 마이그레이션(지금은 create_all) |
| PC 업로드 도구(presigned URL) | |

## 3. 데이터 흐름과 시각 (평일, KST)

| 시각 | 어디서 | 작업 | 코드 |
|---|---|---|---|
| 08:30 | 팀장 | EC2 2대 시작 → api는 DuckDNS에 새 IP 등록, batch는 DB 백업 + 밀린 handoff 적재 | `deploy/on_boot.sh` |
| 08:30~17:55 매 5분 | batch | S3 `handoff/` 새 배치 → 자동 검사 → 검수 대기 | `batch/ingest_handoff.py` |
| 15:50 | batch | 지수·일봉(상장 전 종목)·DART 공시 → 시장 요약 생성 | `batch/collect_market.py` |
| 수집 직후 (~15:55) | batch | 대기 주문을 오늘 종가로 체결 (16:20 한 번 더) | `batch/fill_orders.py` |
| 16:10 | PC | `GET /market/summary/{오늘}` → 학과 서버 LLM 일일 브리핑 → `pc/upload_handoff.py daily` | daily_pc.py (AI팀) |
| 수집 직후 (~16:00, 재시도 16:30·17:00) | batch | (12-12 추가, `BRIEFING_AI=1`일 때) 시장 사실 → Gemini API 요청 → 4인 브리핑. `BRIEFING_AUTO_PUBLISH=1`이면 자동 검사 통과분 바로 게시. 켜면 위 16:10 PC 작업은 필요 없음 | `batch/make_briefing.py` |
| 금요일 16:10 (재시도 17:10, 월요일 09:00, 부팅 때) | batch | (12-13 추가, `CARDS_AI=1`·`DEBATE_AI=1`일 때) 끝난 주 기준 종목별 의견 카드(시총 상위 50종목 4인 + 비교 대상 약 200종목 데니스·애스니스)와 논쟁 1편. 이미 있으면 건너뜀. `CARDS_AUTO_PUBLISH=1`·`DEBATE_AUTO_PUBLISH=1`이면 자동 검사 통과분 바로 게시, 아니면 검수 대기 | `deploy/weekly.sh` → `batch/make_cards.py`, `batch/make_debate.py` |
| ~16:30 | 관리자 | 자동 검사 통과분 일괄 승인, 걸린 건만 상세 검수. **17:30 마감** | 관리자 웹 |
| 18:00 | AWS | EC2 자동 중지. 앱은 로컬 저장본으로 읽기 전용 | — |

주간 결과(퀀트·LLM 카드·논쟁·FAQ)는 PC가 `pc/upload_handoff.py weekly <기준일> <폴더>`로 올리고 월요일 오전에 검수·게시한다.

## 4. 결정 사항

| 항목 | 결정 | 이유 |
|---|---|---|
| 종목 키 | 거래소 6자리 코드 | 한국 주식만 다룸. 기존 FIGI 폐기 |
| AI 결과 저장 | `ai_content` 한 테이블, `kind`로 구분, **사용자용 `payload` / 관리자용 `admin_payload` 분리** | 검수 화면 하나로 모든 종류 처리. 사용자 API는 payload만 내보내 손절·청산선·모델 점수가 섞일 수 없음 |
| 사용자 필드 화이트리스트 | 적재 단계에서 퀀트 CSV를 `policy.USER_FIELDS`로 나눔 | 학과 서버 결과에 실수로 관리자 열이 섞여도 막힘 |
| 자동 검사 | 금칙 표현 11종(매수·매도 권유, 목표가, 수익 보장, 손절·청산·진입 수치, 가격 예측 단정, 예상 수익률, 확률 표기), 출처 없음, 브리핑 500자 초과, 관리자 필드 포함 → `flag` | 걸린 건은 일괄 승인에서 자동 제외 |
| 게시 | 사람이 승인해야만 `published`. 예외(12-12): 일일 브리핑만 `BRIEFING_AUTO_PUBLISH=1`로 자동 게시할 수 있음(기본 꺼짐). 게시 후 내리면 `hidden` → 앱이 다음 동기화 때 지움 | 규정·표현 기준 |
| 브리핑 대체 | `/briefings/today`는 오늘 이전 게시본 중 최신을 기준일·`is_today`와 함께 반환 | 미승인·실패 날에도 공백 없음 |
| 기준 충족 수 | 데니스: 규칙 조건 충족 + 데이터 점검 통과, 애스니스: 결합 점수 백분위 70 이상, LLM 4인: 카드의 `meets_criteria` | "몇 명의 기준에 맞는가"만 보여 주고 점수·확률은 숨김 |
| 가상 매매 체결 | 서버 접수 시각 기준 KST 15:30 전이면 그날 종가, 이후·주말이면 다음 평일 종가. 매도 먼저 처리. 수수료 0.25%(1단계 규칙), 시작 자산 1,000만 원(설정값) | 실시간 시세 불가(11-22). 밤 주문은 다음 날 종가 = 실제 장 마감 후 주문과 같은 규칙 |
| 거절 | 접수 때: 매도 가능 수량 초과, 최근 종가 기준 잔고 부족. 체결 때: 종가 없음(거래정지), 잔고·수량 부족 | 대기·체결·거절을 모두 교육 화면에 보여 줌 |
| 과거 시뮬레이션 (11-30) | **요청 때 SQL로 계산(A안)**, 미리 계산한 테이블 없음. 기준일 종가(휴장이면 다음 거래일) → +28일(휴장이면 다음 거래일) 종가, 수수료 0.25% 양쪽, 연습 금액 1,000만 원. 해설은 기준 거래일 이전 14일 안에 게시된 주간 결과만. LLM 4인 = 철학 해설, 퀀트 2인 = 조건 충족/미충족. 조회 기록은 `sim_log` | 가상 매매와 같은 일봉·같은 체결 기준이라 숫자가 맞음. 종목 하나 몇십 행 PK 조회라 t3.micro·프리티어에서 가벼움. 미래 정보 섞임 방지 |
| 휴장일 | 그날 지수가 없으면 체결하지 않고 대기 유지 → 다음 거래일 종가 | 휴장일 달력 관리 불필요 |
| 오프라인 쓰기 | 주문·노트·진단·이벤트에 앱이 만든 UUID `client_ref`, 같은 값 재전송은 기존 건 반환 | 18시 이후 앱 대기 → 아침 일괄 전송 |
| 성향 진단·바구니 | 앱과 서버가 같은 식(코사인 유사도, 비중·상위 비중·HHI·업종 쏠림). 서버는 저장·재계산만 | 앱 안 단순 계산(아키텍처 v2.1), 서버 값은 기록용 |
| 시간 | DB는 UTC, 거래일·마감 판단은 KST | RDS 시간대 고정 |
| PC 업로드 인증 | 고정 `X-Upload-Token` + presigned PUT(15분), 파일 이름 화이트리스트, `_SUCCESS` 마지막 | 학과 계정은 액세스 키 발급 불가 |

## 5. handoff 형식 (학과 서버·PC → S3)

폴더 = 배치 하나: `handoff/weekly/<기준일>[_접미사]/`, `handoff/daily/<기준일>/`. **다른 파일을 다 올린 뒤 `_SUCCESS`를 올려야** 적재된다. 같은 폴더는 한 번만 적재하고, 이미 게시된 항목은 덮어쓰지 않는다.

| 파일 | kind | 내용 |
|---|---|---|
| `dennis_signals_user.csv` (+ `_admin.csv`) | quant_dennis | weekly_score.py 출력 그대로. 종목별 1건 |
| `asness_scores_user.csv` (+ `_admin.csv`) | quant_asness | 〃 |
| `summary.json` | quant_summary | 사용자에겐 건수·과거 사례 통계만 |
| `dennis_backtest.json`, `asness_backtest.json` | quant_backtest | 원래 규칙 vs AI 필터 과거 비교 |
| `llm_weekly.json` | opinion_card / debate / faq | 아래 |
| `briefing.json` (daily) | briefing | 아래 |

```json
// llm_weekly.json
{"opinion_cards": [{"persona_id": "buffett", "code": "005930", "text": "…", "points": ["…"],
                    "meets_criteria": true, "sources": [{"title": "2024 주주서한", "url": "…"}]}],
 "debates": [{"id": "d1", "title": "…", "topic": "…", "code": "005930",
              "description": "목록 카드 한 줄", "background": "배경 2~3문장", "keywords": ["…"],
              "perspectives": [{"persona_id": "buffett", "criterion": "판단 기준", "text": "1라운드 주장",
                                "reasons": ["근거"], "target": "asness", "ask": "2라운드 질문", "reply": "답"}],
              "comparison": [["비교 항목", "인물1 쪽", "인물2 쪽"]],
              "question": "사용자가 적용해 볼 질문", "prompt": "안내 한 문장", "sources": [ … ]}],
 "faq": [{"persona_id": "buffett", "id": "q1", "question": "…", "answer": "…", "sources": [ … ]}]}
// briefing.json
{"as_of": "2026-11-25", "briefings": [{"persona_id": "buffett", "text": "3~4문장, 기준일 표기", "sources": [ … ]}]}
```

- **브리핑(`briefing.json`)**: `persona_id`는 기본 분석 4인(`buffett`·`dalio`·`wood`·`burry`)만 쓴다. 홈·시장 브리핑의 "네 가지 관점"이 이 4인만 보여 주므로 다른 id는 게시돼도 화면에 나오지 않는다.
- **퀀트 2인(`dennis`·`asness`)**: 의견 카드(`opinion_cards`)와 논쟁(`debates`)에만 쓴다.
- **논쟁(`debates`)**: 화면 형식은 `perspectives`(인물별 `criterion`·`text`·`reasons`, 2라운드는 `target`·`ask`·`reply`), `keywords`, `comparison`(행마다 `[항목, perspectives 순서대로 값…]`), `question`·`prompt`. `ask`가 하나라도 있으면 2라운드 버튼이 생긴다. 예전 `turns`(`persona_id`·`text`)도 적재는 되지만 주장만 보인다.
- **FAQ(`faq`)**: 적재·검수·API(`/personas/{id}`)까지는 되지만 **앱 화면은 미정(결정 대기)**.
- 과거 시뮬레이션의 인물 해설은 시뮬레이션 기준일 이전이면서 14일 안에 만든 `opinion_cards`만 보여 준다.

## 6. DB 테이블 (29개)

| 묶음 | 테이블 |
|---|---|
| 계정 | app_user, admin_user, audit_log |
| 콘텐츠 | persona(6인, 진단 벡터·학습 경로), lesson, quiz, glossary_term, diagnosis_item |
| 시장 | stock, daily_price, index_daily, disclosure, market_summary, stock_financial·stock_metric(12-01 추가) |
| AI 결과 | ai_content, handoff_file |
| 운영 | batch_run |
| 사용자 활동 | lesson_progress, quiz_attempt, user_diagnosis, basket_item, note, user_event |
| 가상 매매 | vt_account, vt_order, vt_fill, vt_holding |
| 과거 시뮬레이션 | sim_log (조회 기록만, 결과는 요청 때 계산) |

용량 추정: 일봉 약 2,600종목 × 5년(1,300거래일) ≈ 340만 행, 인덱스 포함 약 0.5GB. 퀀트 결과는 주 2,000~3,000행. 프리티어 20GB 안에 충분하다.

## 7. API (73개, 문서: `/api/docs`)

| 구분 | 경로 |
|---|---|
| 운영·인증 | `GET /health`, `POST /auth/signup·login·refresh`, `GET /auth/google/config`·`POST /auth/google`(Google 로그인, 11-30 추가), `GET /auth/me`, `POST /admin/auth/login` |
| 동기화 | `GET /sync?since=` (페르소나·레슨·퀴즈·용어·진단 문항·게시 AI 결과·내려진 id·시장 요약·지수·종목) |
| 시장 | `GET /market/today`, `GET /market/summary/{날짜}`(daily_pc.py용·브리핑 날짜 변경, 저장본 없으면 요청 때 계산), `GET /market/dates`(거래일 목록), `GET /market/indices` |
| 종목 | `GET /stocks?q=&market=&sector=`, `/stocks/sectors`, `/stocks/{code}`, `/candles?years=&since=`, `/disclosures`, `/opinions`, `/profile?as_of=`(개요·재무·월말 지표), `/market-trend?as_of=&days=5`(시장 동향) |
| 페르소나 | `GET /personas`, `/personas/{id}`(생애·철학·FAQ·퀀트는 백테스트), `/briefings/today`, `/debates` |
| 과거 시뮬레이션 | `GET /sim?code=&date=&weeks=4&reveal=&amount=` (로그인 선택), `GET /sim/random`(일봉 있는 종목·결과 있는 기준일을 서버가 고름), 종목 선택은 `GET /stocks?has_price=true`. 응답 형식: `docs/과거시뮬레이션-API.md` |
| 배우기·진단 | `GET /lessons`, `/lessons/{id}`, `/glossary`, `/diagnosis/config` |
| 내 정보 | `GET /me/home`, `PUT /me/lessons/{id}/progress`, `POST /me/quizzes/{id}/attempt`, `POST·GET /me/diagnosis`, `GET·PUT /me/basket`, `POST·GET /me/notes`, `GET·PUT·DELETE /me/notes/{id}`(PUT은 본문 수정), `PUT /me/notes/{id}/review` · 노트에 `order_id`(가상 매매 거래별 노트, 거래당 1개), `POST /me/events` |
| 가상 매매 | `GET /me/vt/account`(+ `history`: 체결마다 그날 종가로 평가한 총자산), `POST·GET /me/vt/orders`(주문 `memo` 선택), `DELETE /me/vt/orders/{id}`, `POST /me/vt/reset`(주문·체결·보유·거래별 노트 삭제 후 처음 금액) |
| 관리자 | `GET /admin/dashboard`, `/admin/stats/events`, `/admin/stats/sim`, `/admin/reviews`, `POST /admin/reviews/approve`, `/{id}/reject`, `/{id}/hide`, `PUT /admin/reviews/{id}`, `GET /admin/batches`, `POST /admin/handoff/presign`, 레슨·퀴즈·용어·진단 문항 CRUD, `GET·PUT /admin/personas` |
| PC 업로드 | `POST /upload/presign` (X-Upload-Token) |

모든 사용자 결과 응답에 고지 문구(`disclaimer`)가 붙고, 가상 매매 응답에는 `[연습 체결]` 배지가 붙는다.

## 8. 테스트

`pytest tests` 21개(11-30 과거 시뮬레이션 4개 추가). SQLite·PostgreSQL 16·MySQL 계열(MariaDB) 모두 통과(11-30 재확인). 표현 기준 검사, 손절·청산 필드 분리, 인증·권한, 진단·바구니, 가상 매매(접수 거절·종가 체결·거래정지 거절·휴장 대기·마감 시각), 노트 공시, 이벤트 중복, handoff 적재→검수→게시→동기화→내리기, 브리핑 대체, 콘텐츠 관리, 업로드 토큰을 다룬다. 배치 수집은 네이버 실데이터 5종목으로 확인했다.

## 9. 남은 확인 사항

1. **EC2가 t3.small 2대** → 규정(.micro) 맞추려면 t3.micro로 재생성하거나 학과 확인. 코드는 t3.micro(워커 2개, 스왑 2GB) 기준.
2. ~~RDS PostgreSQL 재생성~~ → 새 RDS·보안 그룹 생성이 학과 정책으로 막혀 기존 MySQL `alpha-db` 사용(11-26). 퍼블릭 액세스 꺼짐(EC2에서만 접속).
3. 종목 마스터 CSV(code,name,market,sector) — PC의 KRX 시장 구분 + DART 업종 결과로 만들기.
4. OpenDART API 키(batch `.env`), DuckDNS 도메인·토큰, 업로드 토큰 발급.
5. 1단계 모의투자 코드 위치 미확인 → 이번 체결 엔진은 새로 작성(규칙은 1단계와 같게).
