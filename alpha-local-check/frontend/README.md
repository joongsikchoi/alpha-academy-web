# 알파 아카데미 웹 (사용자용)

React 18 + Vite 6 + TypeScript. 팀원 데모 소스(11-30)를 백엔드 v1.0(FastAPI)과 연결한 버전. **AI 결과(해설·브리핑·논쟁·퀀트)는 화면 자리만 있고, 관리자가 게시한 것이 생기면 그대로 나온다.**

## 실행

```bash
npm ci
# 개발: 로컬 백엔드(uvicorn :8000)에 /api 로 붙는다. 다른 주소면 API_TARGET=http://... npm run dev
npm run dev
npm run build      # dist/ → EC2 Nginx가 정적 파일로 서비스, /api/ 는 FastAPI로 프록시(backend/deploy/nginx-alpha.conf)
```

- `/` 랜딩, `/login`·`/signup` 이메일 로그인, `/app/` 서비스. 둘러보기는 로그인 없이, 저장 기능(가상 매매·노트·바구니·진단·학습 진도)만 로그인.
- API 주소는 같은 사이트의 `/api`가 기본. 다른 도메인이면 `.env`의 `VITE_API_BASE`와 백엔드 `CORS_ORIGINS`를 맞춘다.

## 주소(영문 해시 라우팅)

`#/learn?unit=basics&lesson=3`, `#/investors/buffett`, `#/market`, `#/market/briefing`, `#/market/debate`, `#/sim?run=…`, `#/practice/stocks?stock=005930`, `#/practice/trade?code=005930`, `#/practice/basket`, `#/notes?note=12`. 예전 한글 주소도 읽는다. 페르소나 id는 백엔드 id(`buffett·dalio·wood·burry·dennis·asness`)로 통일.

## 화면별 연결

| 화면 | API | 비고 |
|---|---|---|
| 헤더 | `GET /health` | 서버 연결 상태, 연결 실패 시 "운영 시간(평일 08:30~18:00) 아님" 안내 |
| 로그인 | `POST /auth/signup·login·refresh`, `GET /auth/me`, `GET /auth/google/config`, `POST /auth/google` | JWT는 localStorage, 401이면 refresh 후 1회 재시도. Google 버튼은 백엔드에 클라이언트 ID가 있을 때만 보임 |
| 홈 | `/me/home`, `/lessons`, `/market/today`, `/briefings/today`, `/debates` | 브리핑·논쟁은 게시본 없으면 "아직 게시된 … 없어요" |
| 학습실 | `/lessons`, `/lessons/{id}`, `/glossary`, `/me/lessons/progress`, `PUT /me/lessons/{id}/progress`, `POST /me/quizzes/{id}/attempt` | 레슨 `category`로 단원 구분: mindset·basics(concept)·company·price·portfolio·person |
| 시장 브리핑 | `/market/today`, `/market/summary/{날짜}`, `/market/disclosures` | 지수·등락 종목 수·업종 등락(사실) + 그날 공시. 뉴스는 확장 |
| 종목 탐색·상세 | `/stocks?with_price=1`, `/stocks/{code}`, `/candles?years=5`, `/disclosures`, `/opinions` | 차트 1·3·5년. PER·PBR·재무표는 준비 중 |
| 가상 매매 | `/me/vt/account`, `POST·GET /me/vt/orders`, `DELETE /me/vt/orders/{id}` | 가격 안 보냄(code·side·qty·client_ref). 대기·연습 체결·거절(사유)·취소 표시, 수수료 0.25%. 메모는 노트로 저장 |
| 내 바구니 | `GET·PUT /me/basket` | 비중·업종 쏠림·경고 문구 |
| 투자 노트 | `/me/journal` CRUD(수정 충돌 409) | 실제 거래를 직접 입력(12-04 화면). 가상 매매 회고는 실습실 최근 거래 내역 → `/me/notes`(order_id) |
| 투자자 탐구 챗봇 | `GET /chat/status`, `POST /chat`, `DELETE /chat/{session}` | 꺼져 있으면 이유만 표시. 답은 서버 금지 표현 검사 후 표시 |
| 대가들의 논쟁 | `/debates` | v1.5(debate_api.json)는 백엔드가 화면 모양으로 변환. 면책 문구는 데이터 값 그대로 |
| 과거 시뮬레이션 | `GET /sim?reveal=false` → 판단 제출 → `GET /sim` | 페르소나 매수·관망·매도 라벨 삭제. LLM 4인=그 시점 해설, 퀀트 2인=조건 충족/미충족. 내 판단 기록은 브라우저 저장 |
| 설정 | `/diagnosis/config`, `POST·GET /me/diagnosis` | 진단 결과는 서버와 같은 식(코사인)으로 계산 후 저장 |
| 행동 기록 | `POST /me/events` | 화면 보기·주문·레슨 열람, 10초마다 묶어 전송 |

## 남은 것 (필수/확장)

| 항목 | 구분 | 지금 |
|---|---|---|
| 관심 종목 서버 저장 | 확장 | 브라우저 저장. 저장 공간은 바구니(`/me/basket`)가 대신함 |
| 가상 계좌 초기화 | 확장 | 버튼 숨김. 필요하면 `POST /me/vt/reset` 추가 |
| PER·PBR·ROE·재무표 | 확장 | DART 재무(`data/dart/fin.parquet`)를 `/stocks/{code}`에 붙이면 표시 가능 |
| 과거 시뮬레이션 판단 서버 저장 | 확장 | 브라우저 저장, "노트에 기록하기"로 서버에 남길 수 있음 |
| 뉴스 | 확장 | DART 공시로 대체 |
| 관리자 웹(`/admin`) | 필수, 별도 작업 | 미착수 |
| AI 결과(해설·브리핑·논쟁·FAQ·퀀트) | 필수, 이번 범위 밖 | 화면 자리만. handoff 게시되면 그대로 표시 |

## Google 로그인 (11-30 추가)

- 방식: Google 로그인 버튼(Google Identity Services) → ID 토큰 → `POST /auth/google` → 백엔드가 Google tokeninfo로 확인(대상=우리 클라이언트 ID, 이메일 인증됨) → 우리 JWT 발급. 클라이언트 보안 비밀은 쓰지 않는다.
- 처음 Google로 오면 이용 동의 창을 띄우고, 동의해야 가입된다(`consent_at`).
- 같은 이메일로 이미 이메일 가입한 계정이 있으면 자동으로 합치지 않고 "이메일로 로그인" 안내(이메일 가입은 주소 소유 확인이 없어서, 합치면 남이 먼저 만든 계정을 같이 쓰게 될 수 있음). 계정 연결 기능은 확장.
- 준비: Google Cloud 콘솔 > API 및 서비스 > OAuth 동의 화면(외부, 테스트 사용자에 팀원 Gmail 추가) → 사용자 인증 정보 > OAuth 클라이언트 ID(웹 애플리케이션). **승인된 JavaScript 원본**: `http://localhost`, `http://localhost:5173`, 배포 주소(`https://<이름>.duckdns.org`). 리디렉션 URI는 필요 없음. 받은 클라이언트 ID를 백엔드 `.env`의 `GOOGLE_CLIENT_ID=`에 넣고 백엔드를 다시 켠다.
- 기존 DB에는 `python init_db.py`를 한 번 실행해 `app_user.google_sub` 칸을 추가한다.

## 00-project-context.md 수정안 (미반영)

1. 사용자 웹 주소는 영문 해시 라우팅(`#/learn`, `#/investors/buffett`, `#/practice/trade` …), 페르소나 id는 `buffett·dalio·wood·burry·dennis·asness`.
2. 백엔드 API 3개 추가: `GET /market/disclosures`, `GET /stocks`의 `codes`·`with_price`, `GET /me/lessons/progress` (backend/DESIGN.md 반영).
3. 투자 노트는 종목 단위 서버 저장(4주 회고), 관심 종목·과거 시뮬레이션 판단 기록은 브라우저 저장(서버 저장은 확장).
4. 과거 시뮬레이션 결과에 페르소나 매수·관망·매도 표시 없음(LLM=해설, 퀀트=조건 충족 여부).
5. 레슨은 관리자가 `is_published`로 게시해야 사용자 화면에 나오고, `category`는 mindset·basics·concept·company·price·portfolio·person 중 하나.
6. 배포: Nginx가 `/`·`/login`·`/app/` 을 프론트 빌드(index.html)로, `/api/` 를 FastAPI로. 현재 nginx 설정은 관리자 웹 root만 있어 사용자 웹 위치 추가 필요.
7. 소셜 로그인: 확장 → Google 로그인 구현(11-30 중식 결정). 같은 이메일 계정 자동 연결은 하지 않음.
