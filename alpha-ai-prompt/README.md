# 6인 페르소나 × Gemini 프롬프트 배치 (팀장 PC용)

작성 2026-12-04 · 결정: LLM은 **Google Gemini API 무료 등급**, 파인튜닝 없음, 프롬프트 엔지니어링.
AWS에서는 AI를 돌릴 수 없고 학과 서버는 퀀트 전용이라 **중식 PC에서 주 1회** 실행 → `llm_weekly.json` → 기존 `upload_handoff.py`로 업로드한다.

```
ai/train/*.json, criteria/*.json  (학습 형식 1,386개, 읽기만)
        │ build_prompts.py
        ▼
personas/<인물>.json   페르소나 카드 + few-shot 4개      inputs/<기준일>.json   종목별 기준 충족표
        └──────────────── run_weekly.py ────────────────┘
                     │ Gemini (인물별로 5종목씩 묶어 1회 호출)
                     ▼ 금지 표현 필터 → 판정·출처는 프로그램이 붙임
          out/<기준일>/llm_weekly.json  (+ run_log.json)
                     │ backend/pc/upload_handoff.py
                     ▼
          S3 handoff → EC2 적재 → 관리자 검수 → 게시
```

## 폴더

| 파일 | 내용 |
|---|---|
| `personas/<인물>.json` | 페르소나 카드: 시스템 문구, 원칙(id·내용·출처), 정량 기준표, 표시 규칙, 말투, 금지 표현, 판정 규칙(`meets_rule`), few-shot(종목 해설 3 + 권유 거절 1) |
| `inputs/sample_2026-11-24.json` | 첫 테스트용 입력 18건(인물당 3종목). 학습 데이터의 기준 충족표에서 뽑음 |
| `inputs/all_from_train_2026-11-24.json` | 같은 방식 전체 423건 |
| `build_prompts.py` | 학습 JSON → 카드·입력 다시 만들기 (`python build_prompts.py`) |
| `run_weekly.py` | 배치 본체 |
| `guard.py` | 금지 표현 필터(백엔드 `app/policy.py` + `ai/train/validate.py` 목록 합침, 사칭·ML 점수 노출 추가) |
| `.env.example` | 설정 견본. 실제 키는 `.env`에만 |

## 1. API 키 발급 (5분)

1. **개인 Google 계정**으로 [Google AI Studio](https://aistudio.google.com/apikey)에 로그인한다. 학교 계정은 관리자 설정 때문에 AI Studio가 막혀 있을 수 있다.
2. **Get API key → Create API key**. 결제(빌링)는 연결하지 않는다. 연결하지 않으면 무료 등급이고 요금이 나가지 않는다.
3. 키는 이 폴더의 `.env`에만 넣는다. 채팅·카톡·GitHub에 올리지 않는다(`.gitignore`에 `.env` 있음). 새면 AI Studio에서 지우고 다시 만든다.
4. [AI Studio 사용량 화면](https://aistudio.google.com/rate-limit)에서 내 프로젝트의 모델별 분당 요청(RPM)·분당 토큰(TPM)·하루 요청(RPD)을 확인한다. Google 문서는 무료 등급 숫자를 따로 적지 않고 이 화면에서 보라고 한다.

## 2. PC 설정

```powershell
cd <프로젝트 폴더>\ai\prompt
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env            # GEMINI_API_KEY 붙여 넣기
python run_weekly.py --list-models    # 키가 되는지 + 쓸 수 있는 모델 이름 확인
```
기본 모델은 `gemini-3.5-flash-lite`(12-04 중식 키로 확인). `--list-models`에 없으면 목록의 다른 `...flash-lite...` 이름을 `.env`의 `GEMINI_MODEL`에 넣는다.

## 3. 실행

```powershell
python run_weekly.py --input inputs\sample_2026-11-24.json --dry-run   # 호출 없이 프롬프트만 out\...\prompts\ 에 저장
python run_weekly.py --input inputs\sample_2026-11-24.json --mock      # 호출 없이 전체 흐름 점검
python run_weekly.py --input inputs\sample_2026-11-24.json             # 실제 호출(6회, 약 2분)
python run_weekly.py --input inputs\sample_2026-11-24.json --personas buffett,wood   # 일부 인물만
```
결과: `out\2026-11-24\llm_weekly.json`(업로드 대상), `run_log.json`(호출 수·토큰·실패·걸린 표현).
종료 코드 0 = 모두 성공, 1 = 일부 실패(지난 결과로 채움), 2 = 전부 실패(파일 안 만듦).

업로드(EC2 켜진 평일 낮):
```powershell
python ..\..\backend\pc\upload_handoff.py weekly 2026-11-24_llm out\2026-11-24
```
퀀트 결과와 같은 폴더에 넣어 한 번에 올려도 된다(파일 이름이 다르므로).

## 4. 무료 한도와 대응

- 무료 숫자는 Google이 공지 없이 바꾼다. 2026년 10월 외부 측정 기준으로 Flash 계열은 분당 5회·하루 20회, **Flash-Lite 계열은 분당 15회·하루 500회** 안팎이라 기본값을 Flash-Lite로 했다. 실제 값은 1-4의 AI Studio 화면이 기준이다.
- 하루 한도는 **미국 태평양 자정에 초기화**된다(12월 기준 한국 시간 오후 5시).
- 한도는 키가 아니라 **Google Cloud 프로젝트 단위**라, 키를 여러 개 만들어도 늘지 않는다.
- 스크립트 대응:
  - 인물별로 `STOCKS_PER_CALL`(기본 5)종목을 한 번에 요청 → 호출 수를 줄인다. 1회 입력은 약 5~7천 토큰.
  - `GEMINI_RPM`·`GEMINI_TPM`을 넘지 않게 스스로 기다린다.
  - 429(분당 초과)는 서버가 알려 준 대기 시간 또는 15→30→60→120초 뒤 재시도(최대 5회). 5xx도 재시도.
  - 하루 한도 초과가 오면 남은 요청을 멈추고, 성공분 + 지난 결과로 파일을 만든다.
  - `MAX_CALLS_PER_RUN`(기본 40)으로 한 번 실행의 호출 수 상한.
- 규모 예: 6인 × 20종목 = 120카드 → 호출 24회. Flash-Lite 하루 한도 안에 들어간다.

## 5. 프롬프트 구조 (멘토 방향 ①+②+③)

- **시스템**: 학습 데이터의 공통 system 문구 + 역할 + 말투 규칙 + 금지 표현 + 인물 표시 규칙 + **정량 기준표** + **원칙(id·출처)** + few-shot 4개.
- **사용자**: 종목마다 `[자동 집계] N개 중 M개 충족` + 기준 충족표 + 질문.
- **출력 JSON 스키마**(Gemini `response_json_schema`로 강제): `cards[{code, summary, points[], check_questions[], used_principles[]}]`.
- **LLM에 맡기지 않는 것**: `meets_criteria`(표에서 계산, 규칙은 `build_prompts.py`의 `MEETS_RULE`), 출처(입력 데이터 출처 + 쓴 원칙 id의 출처를 프로그램이 붙임 → 출처 지어내기 방지), 마지막 문장 `기준일 … · 교육용 해설이며 투자 권유가 아니에요.`
- **금지 표현**: 걸린 줄(points)만 지우고, 본문에 있으면 카드를 버린다 → 지난 결과로 채움. EC2 적재 때 `policy.py`가 한 번 더 검사하고, 관리자 검수가 마지막이다.

`llm_weekly.json` 카드 예:
```json
{"persona_id": "buffett", "code": "000660", "name": "SK하이닉스", "as_of": "2026-11-24",
 "text": "요약 한 문장\n확인 질문: … / …\n기준일 2026-11-24 · 교육용 해설이며 투자 권유가 아니에요.",
 "points": ["[사실 · roe_latest] …", "[추론 · BUF-P02] …라고 봐요."],
 "meets_criteria": true, "sources": [{"title": "KRX 시세·지표(PER·PBR·시가총액)"}, {"title": "Berkshire Hathaway Shareholder Letter 2007"}],
 "generated_by": "gemini", "prompt_version": "p1-2026-12-04"}
```
백엔드 적재(`ingest.py`)는 `text·points·meets_criteria·sources`만 쓰고 나머지 키는 무시한다.

## 6. 입력 만들기 (매주)

`inputs/<기준일>.json`:
```json
{"as_of": "2026-12-11",
 "items": [{"persona": "buffett", "code": "005930", "name": "삼성전자", "as_of": "2026-12-11",
            "table": "[버핏 기준 충족표 v1] 5개 중 2개 충족\n- 최근 ROE(근사): 10.3% (기준 ≥15%) → 미충족\n…",
            "question": "버핏의 관점에서 이 회사를 어떻게 볼지 설명해 줘.",
            "data_sources": [{"title": "KRX 시세·지표(PER·PBR·시가총액)"}, {"title": "OpenDART 재무제표"}]}]}
```
- `table`은 학습 데이터의 기준 충족표와 **같은 글 형식**(기준마다 `→ 충족/미충족`)이면 된다. 인물별 생성 코드가 이미 이 글을 만든다: 버핏 `train/src/buffett/`, 달리오 `train/build/`, 우드 `train/wood_src/`, 버리 `train/burry_tools/`, 데니스 `train/dennis_src/`, 애스니스 `train/asness_src/`. AI팀이 이 코드의 "충족표 만드는 부분"을 최신 데이터로 돌려 위 형식으로 저장하면 된다.
- 데니스·애스니스는 학과 서버 주간 퀀트 결과(`dennis_signals_user.csv`, `asness_scores_user.csv`)로 충족표를 만든다. 지금 예시 입력의 데니스는 과거 사례(2015~2022)다.
- **공개 데이터만** 넣는다(KRX 시세, DART 공시, 13F, 공개 저술). 무료 등급 입력은 Google이 서비스 개선에 쓸 수 있으므로 사용자 정보·비공개 자료·ML 점수는 넣지 않는다.

## 7. 문제 해결

| 증상 | 조치 |
|---|---|
| `GEMINI_API_KEY가 없습니다` | `.env`가 이 폴더에 있는지, 이름이 `.env.txt`가 아닌지 확인 |
| 400/403 `API key not valid` | 키를 다시 복사. AI Studio에서 키가 지워졌는지 확인 |
| 404 모델 없음 | `--list-models`로 이름 확인 후 `GEMINI_MODEL` 변경 |
| 429가 계속 | `GEMINI_RPM`을 3으로, `STOCKS_PER_CALL`을 늘림. 하루 한도면 다음 날 오후 5시 이후 다시 |
| 스키마 관련 400 | 스크립트가 자동으로 스키마 없이 다시 요청한다 |
| 카드가 버려짐 | `run_log.json`의 `guard_dropped`에서 걸린 표현 확인 |

## 8. 아직 안 한 것

- 토론·데일리 브리핑·과거 시뮬레이션용 시점 카드는 `run_extra.py`로 만든다(12-04 추가):
  ```powershell
  python run_extra.py briefing --api http://localhost:8000          # 4회 호출 → out\daily\<날짜>\briefing.json
  python run_extra.py debate --weekly out\2026-11-24                # 1회 호출 → out\2026-11-24_debate\llm_weekly.json
  python run_extra.py sim-inputs --dates 2026-09-15,2026-09-30      # 호출 없음 → inputs\sim_<날짜>.json
  python run_weekly.py --input inputs\sim_2026-09-15.json --no-carry # 날짜당 8~10회
  ```
  운영에서는 `--api`를 EC2 주소(`https://<도메인>/api`)로 두고, 결과는 `upload_handoff.py daily|weekly`로 올린다.
- FAQ는 `--with-faq 5`로 학습 데이터의 FAQ 답변을 호출 없이 그대로 `faq[]`에 넣을 수 있다.
- 실제 Gemini 호출 검증은 키가 있는 중식 PC에서 해야 한다(클라우드에서는 `--mock`·`--dry-run`만 확인함).
