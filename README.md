# 알파 아카데미 (Alpha Academy)

유명 투자자 6인의 AI 페르소나로 나만의 투자 기준을 배우는 주식 교육 웹 서비스입니다.
가천대학교 2026-2학기 P-프로젝트에서 **우수상**을 받았습니다.

- 서비스: https://alpha-academy.duckdns.org (매일 09시 시작, 18시경 종료 · 구글 로그인)
- 기간: 2026.09 – 2026.12 · 5인 팀
- 교육용 서비스이며 매수·매도 권유, 목표가 제시, 수익 보장을 하지 않습니다.

[![시연 영상 보기](docs/demo.png)](https://github.com/joongsikchoi/alpha-academy-web/blob/main/docs/demo.mp4)

그림을 누르면 시연 영상(2분 10초, 소리 없음)을 볼 수 있습니다.

| 홈 | 종목 상세 |
|---|---|
| ![홈](docs/home.png) | ![종목 상세](docs/stock.png) |
| **과거 시뮬레이션** | **시장 브리핑** |
| ![과거 시뮬레이션](docs/simulation.png) | ![시장 브리핑](docs/market.png) |

## 주요 기능
- **학습실**: 11개 코스 69강, 퀴즈, 진도 저장
- **과거 시뮬레이션**: 과거 시점의 정보만 보고 판단한 뒤 4주 뒤 결과와 비교
- **가상 매매와 투자 노트**: 종가 기준 연습 체결, 판단 근거 기록과 회고
- **시장 브리핑과 종목 해설**: 매일 자동 수집, 생성, 검사를 거쳐 게시
- **AI 페르소나 대화**: 투자자 6인 가운데 골라 질문

## 시스템 구성
```
[브라우저] ─HTTPS─ [EC2 API 서버: Nginx + React 웹 + FastAPI + 챗봇] ─ [RDS MySQL]
                                                                        │
                   [EC2 배치 서버: cron] ───────────────────────────────┘
                     시세·공시·경제 지표 수집 → AI 해설 생성 → 자동 검사 → 게시
[학과 GPU 서버] 퀀트 모델 학습과 평가
```
- API 94개, 테이블 30개, 백엔드 자동 테스트 71개
- 자동 검사: 금지 표현, 입력 자료에 없는 수치, 사실/추론 표시 누락을 거른 결과만 게시

## 기술 스택
| 영역 | 기술 |
|---|---|
| 프론트엔드 | React 18, TypeScript, Vite |
| 백엔드 | Python, FastAPI, SQLAlchemy 2, pytest |
| 인프라 | AWS EC2 · RDS(MySQL) · EventBridge, Docker Compose, Nginx |
| 데이터 · AI | pandas, PyTorch, LightGBM, Google Gemini API, bge-m3(검색) |

## 폴더 구조
| 폴더 | 내용 |
|---|---|
| `alpha-local-check/frontend/` | 사용자 웹 |
| `alpha-local-check/backend/` | API 서버, 배치 스크립트, 테스트 |
| `alpha-local-check/docker/` | Docker Compose, Nginx, 배포 설정 |
| `alpha-ai-prompt/` | AI 해설 생성 배치와 자동 검사 |
| `alpha-persona-gemini/` | 페르소나 챗봇과 논쟁 생성기 |
| `persona_llm/` | 투자자 자료 검색(RAG) 코드 |
| `alpha_quant/` | 퀀트 규칙 백테스트와 모델 학습 코드, 평가 결과 |

## 팀과 역할
| 이름 | 역할 |
|---|---|
| **최중식 (팀장)** | 데이터 수집, 퀀트 모델 학습, FastAPI 백엔드·DB, LLM 자동 생성 배치, 웹 연동, AWS·Docker 배포와 운영 자동화 |
| 김태빈 | 학습실·투자자 탐구 콘텐츠 기획, 퀴즈·투자 노트 양식 설계, UX 검토 |
| 김희연 | 투자자 지식 기반(RAG) 구축·검색 시스템, 챗봇 근거 연동, 평가 |
| 김은기 | AI 페르소나 구조·판단 기준 설계, 챗봇·대가들의 논쟁 개발 |
| 이준석 | UI/UX 설계, 프론트엔드 개발, 학습실 콘텐츠 구현, 발표자료 |

## 실행 방법
```bash
# 백엔드 테스트
cd alpha-local-check/backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q

# 프론트엔드
cd ../frontend
npm ci && npm run dev
```

## 이 저장소에 없는 것
코드 공개용으로 정리한 저장소입니다. 저작권과 보안 때문에 아래 항목은 뺐습니다. 그래서 일부 하위 README의 데이터 적재·AI 실행 절차는 이 저장소만으로 실행되지 않습니다.
- 투자자 원문 발췌와 검색 인덱스
- 시세·재무·13F 원본 데이터, AI 생성 결과, 학습된 모델 파일
- API 키, 서버 주소, 운영 문서

## 데이터 출처
네이버 금융, KRX 정보데이터시스템, OpenDART, SEC EDGAR 13F

개발 과정에서 Anthropic Claude(Claude Code)를 보조 도구로 사용했습니다.
