# 챗봇 구조와 동작 (개발자용)

버핏·달리오·우드·버리·애스니스·데니스 중 한 사람을 고르고 한국 종목이나 원칙을 물으면, 그 투자자의 **투자 방식**을 한국 주식에 대 보고 3인칭으로 해설합니다.
LLM은 **Gemini API 하나만** 씁니다(로컬 모델·LM Studio·llama-server 경로 없음). 계산과 조회는 모두 코드가 하고, LLM은 질문 해석·추가 도구 고르기·답변 작성만 합니다.

## 바로 써 보기

프로젝트 루트의 `run.sh`(리눅스)·`run.ps1`(윈도우)로 실행합니다. 설치·키 등록·권한은 루트 `README.md`에 있습니다.

```bash
export GEMINI_API_KEY="<내 키>"     # 본인 키. ~/.bashrc에 넣어 두면 매번 안 해도 됨
./run.sh
```

`run.sh`는 시스템 `python3`(학과 서버는 3.9, 가상환경 없음)로 `src/bot.py`를 띄우고 인자를 그대로 넘깁니다. 직접 부를 때는 `python3 -X utf8 src/bot.py …`와 같습니다.
코드는 Python 3.9 이상에서 돕니다(3.9.25·3.12·3.13에서 시험). 3.10 이후 문법(`match`, 실행 중 평가되는 `X | None` 등)은 쓰지 않습니다.

- 투자자를 번호(1~6)나 이름(버핏, 달리오, 우드, 버리, 애스니스, 데니스)으로 고른 뒤 질문합니다.
- 후속 질문은 앞 대화를 이어받습니다. 예: "그중 두 번째는?", "그 회사 부채는?", "둘 중 ROE는 어디가 높아?"
- `/달리오`처럼 쓰면 투자자를 바꿉니다(대화 새로 시작). 빈 줄이나 `exit`, Ctrl+C로 끝납니다.
- 질문 하나만 바로 물을 수도 있습니다.

```bash
./run.sh --investor buffett "삼성전자를 버핏 방식으로 보면?"
```

- **사용자 화면이 기본입니다.** 답 본문(①~출처)만 보입니다. 도구 호출(`[도구]`), 검사(`[검증]`), 진행 단계, 걸린 시간, 끝날 때 API 호출 수·비용은
  **개발 모드**에서만 보입니다: `--dev`를 붙이거나 `export BOT_DEV=1`을 설정합니다.

```bash
./run.sh --dev
```

- **대화형이 기본입니다(2026-12-06부터).** 코드는 필요한 자료(재무 수치·기준 점검·원칙·13F)를 찾아 주기만 하고, 무엇을 어떤 형식으로
  답할지는 Gemini가 대화(직전 답 포함)를 보고 정합니다. "ROE 같은 용어 몰라", "1", "안녕", "사도 돼?"도 Gemini가 대화로 받습니다.
  코드가 지키는 것은 두 가지뿐입니다: 숫자는 찾은 자료·앞 대화에 있는 값만(어기면 한 번 다시 쓰고, 그래도 남으면 그 문장만 뺌),
  매수·매도 권유·가격 예측 금지. 사용자 화면에서는 `present.py`가 마크다운을 정리하고 ROE·PER 같은 용어 옆에 쉬운 풀이를 붙이며
  내부 표현(도구 이름·문서 ID 등)을 지웁니다. 주가가 움직인 이유·테마 질문이면 답 아래 최근 뉴스(네이버)가 붙습니다.
- 예전 방식(①~⑤ 고정 틀, 아래 유형별 정해진 답)은 `--strict` 또는 `export BOT_STRICT=1`로 씁니다.

- (예전 방식) **추천·권유 질문**("종목 추천해줘", "삼성전자 사도 돼?", "뭐 살까")은 도구·Gemini를 부르지 않고 정해진 짧은 답을 줍니다:
  추천하지 않는다는 한 줄 + 그 투자자가 종목을 고르는 순서 + 대신 물어볼 질문 3개 + 면책 문구. 종목 분석도 함께 묻는 질문
  ("버리 기준에서 삼성전자는 저평가인가요? 지금 사도 될까요?")은 기존 경로(거절 한 문장 + 기준별 사실)로 답합니다. 규칙은 `bot.py`의 `RECO`.

- **질문 유형 두 가지.** 종목이 있으면 종목 템플릿(② 기준별 실제 수치 / ③ 관련 원칙 / ④ 한국 시장 고려점 / ⑤ 강점과 약점)으로 답합니다. 종목이 없고 13F·거시의 특정 사실을 묻지 않는 질문("버핏의 투자법", "우드는 어떻게 투자해?")은 **투자법 유형**으로 답합니다: ② 판단 단계별 원칙(doc_id 인용) / ③ 실제 공시 행동(13F)에서 보이는 것 / ④ 한국 주식에 적용할 때(종목 면책 없이 일반 규칙만) / ⑤ 정리. 자료 없는 섹션은 생략합니다.
- 답 끝에 걸린 시간을 단계별로 보여 줍니다: `(N초 = 해석 a + 조회 b + 작성 c, API k회)`.
- 다른 파이썬을 쓰려면 먼저 `pip install -r requirements.txt`하고 `PERSONA_PYTHON=<그 파이썬 경로> ./run.sh`로 부릅니다. 폴더 안에 `.venv`가 있으면 그것을 먼저 씁니다.
- 무료 등급은 **키마다** 모델당 하루 호출 한도(500회)가 있습니다. 공유 서버에서는 각자 본인 키를 씁니다. 한도를 넘으면 바로 `[한도] …` 안내가 나오고 대화는 그대로 이어집니다. 한국 시간 오후 5시쯤 풀립니다.

## 설정(환경 변수)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `GEMINI_API_KEY` | (필수) | 본인 Gemini API 키. 환경 변수에서 읽음(Windows는 사용자 환경 변수도). 출력·저장하지 않음. 공유 폴더 안 파일에 적지 말 것 |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | 모델 이름 |
| `GEMINI_REASONING` | `minimal` | thinking 정도(Gemini 3 이상은 완전히 끌 수 없음) |
| `BOT_AGENT` | `1` | 요청 이행 검사·유형별 프롬프트·실패 항목만 재시도. `0`이면 끔 |
| `BOT_PARSE` | `llm` | 질문 해석: `llm`(항상 LLM) / `llm_gated`(애매할 때만) / `rule`(규칙만) |
| `BOT_COMPACT` | `1` | 조회 결과 압축 |
| `BOT_CRITERIA` | `1` | 정량 기준 충족표(kr_criteria_check) 자동 조회 |
| `BOT_WRITE_REASONING` | (없음 → `GEMINI_REASONING`) | 답변 작성 단계만 추론 수준 바꾸기(`low`·`medium`). 측정용 |
| `PERSONA_DATA_DIR` | `data/` | 자료 폴더 전체 위치 |
| `PERSONA_13F_DIR` | `data/13f/` | 13F 표(CSV) 위치 |
| `TEAM_DATA_DIR` | (없음) | 팀 브랜치(ai-data)와 같은 `ai/...` 구조 폴더를 따로 쓸 때만. 없으면 `data/market`·`data/fundamentals`·`data/criteria/v1`을 읽음 |
| `PERSONA_PYTHON` | (없음 → `.venv`가 있으면 그것, 없으면 시스템 `python3`) | `run.sh`가 쓸 파이썬 |
| `PERSONA_RAG_OFF` | (없음) | `1`이면 RAG를 끔(구현이 있어도). 최종 평가의 '챗봇, RAG 끔' 조건을 코드 수정 없이 만듦 |
| `PERSONA_RAG_EXTERNAL_LLM` | `run.sh`·`run.ps1`에서 `all` | RAG 자료를 Gemini에 보내는 범위(`default`·`strict`·`all`). 학내 프로젝트라 전부 허용, 공개 서비스 전 재검토 |
| `PERSONA_RAG_AS_OF` | (없음 → 실제 오늘 날짜) | RAG에만 넘기는 기준일 고정(평가 실행용, `YYYY-MM-DD`). 다른 도구는 자료 기준일 2026-12-01 그대로 |
| `BOT_RAW_FINAL` | (없음) | `1`이면 개발 경로 답(`final`)의 내부 표기 정리를 끔(원본은 늘 `final_raw`에도 있음) |
| `PERSONA_QA_LOG` | `logs/qa_YYYYMMDD.jsonl` | 질문별 로그 위치(파일 `.jsonl` 또는 폴더). `0`이면 끔. 기본 위치에 못 쓰면 `~/alpha-persona-logs/` |

기본값은 Gemini 평가(Gp2, 팀 git 저장소의 eval/REPORT_gemini.md)와 같은 설정입니다.

## 코드 구성 (`src/`)

| 파일 | 하는 일 |
|---|---|
| `bot.py` | 챗봇 본체: 질문 해석 → 도구 조회 → 답변 → 검사·재시도·폴백, 대화형 루프(실행 진입점) |
| `chat.py` | Gemini 호출(429·5xx 재시도, 사용량 USAGE), 키 읽기 |
| `parse_llm.py` | LLM 질문 해석 + 종목 사전 확인 + 규칙 백업 |
| `present.py` | 사용자 화면 정리(마크다운, 용어 풀이, 내부 표현 지우기) |
| `checks.py`, `intent.py`, `validate.py`, `score_auto.py` | 답 검사: 금지 표현·도구 밖 숫자·섹션·출처, 요청 이행, 서비스 금지 목록, 채점 규칙 |
| `tools.py` | 도구 13개 정의(TOOLS)와 디스패처(call_tool), 13F·한국 종목 조회 |
| `method_tools.py` | get_principles, kr_market_rules, 달리오 도구 래퍼 |
| `criteria_tool.py` | kr_criteria_check: 정량 기준 충족표(criteria v2 엔진), 팀 시세·재무 읽기 |
| `quant_metrics.py` | 애스니스(가치·모멘텀 순위)·데니스(터틀 규칙 상태) 지표 계산 |
| `macro_regime.py`, `macro_indicators.py` | 달리오 거시 국면 판정과 지표 정의 |
| `dalio_allocation.py`, `dalio_common.py` | Bridgewater 13F 자산군 배분 조회, 13F 읽기·ETF 분류 공통 |
| `web_search.py` | 주가 변동·테마 질문에 붙이는 네이버 뉴스 |
| `rag_slot.py`, `rag_impl.py`, `rag_server.py`, `rag_impl_example.py` | RAG 접합부, 팀원 RAG 어댑터, RAG 서버, 시험용 예시 |
| `paths.py` | 모든 경로를 정하는 한곳 |

실행 중에는 프로젝트 폴더에 아무것도 쓰지 않습니다(읽기 전용 공유 폴더에서 동작).
13F 원본 엑셀은 들어 있지 않아 엑셀을 읽는 재생성 스크립트(`scripts/data/build_dalio_13f_tables.py`, `scripts/data/dalio_m1.py`)는
이 사본에서 돌지 않습니다. 결과물은 이미 `data/13f/`에 있어 챗봇 실행에는 영향이 없습니다.

## 자료가 어디서 오나 (`data/`)

| 자료 | 위치 | 쓰는 도구 |
|---|---|---|
| 13F(버핏·달리오·우드·버리) | `data/13f/<투자자>_change·hold·summary.csv.gz`(원본 `old_*_데이터.xlsx`에서 쓰는 열만 뽑음) | get_13f_changes, get_13f_top_holdings |
| 버핏 행동 통계 | `data/13f/buffett_behavior_facts_v0.2.json` | get_buffett_behavior_facts |
| 달리오 13F 배분·보유 기업 통계 | `data/13f/dalio_13f_*`, `data/13f/dalio_model_results/` | dalio_13f_allocation, dalio_holding_facts |
| 거시 지표 | `data/macro/*.csv`(FRED/ALFRED·ECOS·BIS, 목록은 `_manifest.json`) | macro_regime |
| 한국 종목 재무·근거 | `data/evidence/*_kr_evidence.csv`(2026-Q3) | kr_financials, kr_stock_pattern_match, kr_similar_stocks |
| 판단 순서·원칙·국장 규칙 | `data/methods/`, `data/summaries/` | get_principles, kr_market_rules |
| 페르소나 지시문·종목 별칭 | `data/config/` | (bot·parse_llm) |
| 정량 기준선 | `data/criteria/*.json`(v2), 원본 `data/criteria/v1/` | kr_criteria_check |
| 시세·재무 원자료 | `data/market/`(일봉·지수·종목 목록), `data/fundamentals/`(재무·월말 지표). 팀 브랜치 `ai-data`의 `ai/data/` 그대로 | kr_criteria_check |
| 평가 문항·채점 기준 | `data/eval/` | (점검 스크립트) |

## 웹 검색(Google 검색 연동) 참고 칸

테마·시황·최근 뉴스 질문("요즘 반도체 시황 어때", "테마주 비교 가장 핫한 것", "하이닉스 왜 올랐어?")이면 본 답 아래에
`[최근 시황 참고(웹 검색)]` 칸을 붙입니다(`web_search.py`). Gemini 네이티브 API의 google_search 도구로 따로 한 번 부르고,
요약 3~5줄과 출처 링크만 보여 줍니다. 본 답 프롬프트·숫자 검증·기준 판단·대화 이력에는 넣지 않고, 과거 기준일 질문에는 쓰지 않습니다.

- **무료 API 키에서는 동작하지 않습니다.** 2026-12-06 확인: 같은 키로 일반 호출은 200, 검색 연동 호출은 429(한도 없음).
  Google AI Studio에서 결제를 등록하면 켜집니다. 그 전에는 개발 모드에서만 "사용 불가" 메모가 보이고 답은 그대로 나옵니다.
- **네이버 뉴스 검색(무료, 권장):** `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`이 있으면 Gemini 검색 대신 네이버 뉴스 검색을 씁니다.
  네이버 검색 API 특약상 결과를 AI 답변에 쓰거나 저장할 수 없어서, **최근 뉴스 5건의 날짜·제목·링크만 그대로** 보여 주고 Gemini에는 넘기지 않습니다.
  새 키는 네이버클라우드 API 허브에서 받습니다(헤더 X-NCP-APIGW-API-KEY-ID/KEY). 개발자센터에서 예전에 받은 키면 `export NAVER_API_LEGACY=1`. 키는 각자 본인 것을 `~/.bashrc`에 넣습니다.
  ```bash
  export NAVER_CLIENT_ID="<Client ID>"
  export NAVER_CLIENT_SECRET="<Client Secret>"
  ```
- 끄기: `export PERSONA_WEB_SEARCH=0`. 검색 모델 바꾸기: `PERSONA_WEB_MODEL`. 점검: `python -X utf8 web_search.py "요즘 한국 증시 테마"`

## 팀원 RAG(persona_rag_6p) 켜고 쓰기

팀원 RAG(bge-m3 + bge-reranker-v2-m3, 6명 인덱스)는 `rag_server.py`가 torch가 있는 파이썬에서 한 번 띄우고, `rag_impl.py`가 HTTP로 부릅니다.
챗봇 자체는 torch가 필요 없어서 시스템 `python3`로 돌고, torch는 RAG 서버를 띄우는 파이썬에만 있으면 됩니다(서버 시스템 python3·python3.11에는 torch가 없음).
서버가 꺼져 있으면 `rag_search`는 "RAG 없이 씀" 메모만 남기고 챗봇은 그대로 동작합니다.

이 사본에는 RAG 인덱스와 모델이 없어서 기본으로는 꺼진 것과 같습니다. 공유 서버에서 켜려면 관리자가 인덱스를 넣고 서버를 **하나만** 띄웁니다.
서버는 `127.0.0.1:8765`(이 기계 안에서만)로 열리므로 같은 서버의 모든 사용자가 함께 씁니다. 두 개를 띄우면 포트가 겹칩니다(`PERSONA_RAG_PORT`로 바꿈).

학과 서버(GPU)에서는 RAG 팀원 안내(2026-12-09)대로 띄웁니다. `persona_rag_env.sh`가 torch의 GPU 라이브러리 경로와 모델 위치(`HF_HOME`)를 잡고,
`rag_server.py`는 이미 잡힌 `HF_HOME`을 그대로 씁니다(우선순위: `PERSONA_RAG_HF_HOME` → `HF_HOME` → `~/persona_rag_models`).

```bash
source ~/persona_rag_env.sh
CUDA_VISIBLE_DEVICES=0 python3 src/rag_server.py      # 우리 팀은 GPU0만. 다른 환경에서는 CUDA_VISIBLE_DEVICES만 뺌
nvidia-smi                                            # GPU0 메모리가 약 5GB 늘었으면 정상(질문당 RAG 약 1초)
```

```bash
# 팀원 환경(persona_rag_env.sh)을 못 쓸 때만, 처음 한 번(관리자): RAG 전용 venv + 모델(약 4.3GB, PERSONA_RAG_HF_HOME 또는 홈의 persona_rag_models)
python3.12 -m venv .venv-rag
.venv-rag/bin/pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
.venv-rag/bin/pip install sentence-transformers==6.3.0 transformers==5.24.1 numpy==2.5.5 psutil==7.2.2 huggingface_hub==2.5.0
.venv-rag/bin/python -X utf8 src/rag_server.py --prepare

# 서버 띄우기(관리자, 약 15초 뒤 'RAG 서버 http://127.0.0.1:8765'). 사용자는 평소처럼 ./run.sh
nohup .venv-rag/bin/python -X utf8 src/rag_server.py --warmup > ~/rag_server.log 2>&1 &
```

- 검색 1건 약 6~8초(CPU, 재정렬 후보 15개). `PERSONA_RAG_TOP_N`(기본 15), `PERSONA_RAG_RERANK=0`(Dense만, 1초 안쪽).
- 공개일: 확인된 공개일 → 확인된 공개 계열 날짜 → 연차 서한은 회계연도+1년 3월 말, 그 밖은 회계연도+1년 말로 추정. as_of 뒤면 버림.
- 외부 LLM 전송: `PERSONA_RAG_EXTERNAL_LLM`=default(usage_terms의 external_llm이 restricted인 문서는 Gemini에 안 보냄) / strict(allowed만) / all.
  default에서는 달리오·우드 문서 대부분이 restricted라 검색 결과가 거의 없습니다. 이번 학내 프로젝트는 `run.sh`·`run.ps1`이 `all`로 둡니다.
- RAG 폴더: `PERSONA_RAG_DIR`(전체 경로, 설정 파일에서는 `~`가 풀리지 않음). 없으면 `<프로젝트>/persona_rag_6p` → `<프로젝트 상위>/persona_rag_6p` → `~/persona_rag_6p` → `<저장소>/persona_llm`(최종 통합 저장소) 중
  처음 있는 곳을 씁니다. 실제로 읽은 곳은 시작 로그와 `/health`의 `rag_dir`에 나옵니다.

### 새 RAG 번들(get_prompt_context, 2026-12-08)

새 번들에는 `retrieval/prompt_evidence.py`의 `get_prompt_context`가 있습니다. `rag_server.py`는 이것이 있으면 이것으로, 없으면 예전 `get_context`로 검색합니다(`/health`의 `prompt_context`).
- 결과: 예전 필드(`evidence` 등) + `prompt_text`(지식 카드 상위 5장 요약 `[K1]…` + 질문과 가까운 문장 중심 원문 발췌 3개 `[E1]…`, 화자·근거 성격 포함) + `prompt_items`(E/K 번호 → doc_id·card_id·basis).
  이 경로에서는 `k`·`PERSONA_RAG_TOP_N`을 쓰지 않고 RAG 기본값(원문 3개, 재정렬 후보 30개)을 씁니다.
- 공개일은 RAG가 근거마다 계산한 `known_from`을 먼저 씁니다(`known_from_kind`가 verified가 아니면 "(공개일 추정)").
- 모델 입력: `rag_search` 결과가 `{"context": prompt_text 전체, "sources": [E번호, doc_id, 제목, 공개일]}`로 들어갑니다. context는 자르지 않고,
  예산(`PROMPT_BUDGET_TOKENS`)을 넘으면 LLM이 고른 도구 → 충족표 다음으로 `rag_search`를 통째로 뺍니다.
- 안전장치: 원문 하나라도 날짜(as_of 뒤)·다른 투자자·외부 전송 규칙에 걸려 빠지면 그 답은 `prompt_text`를 버리고 예전처럼 hits만 씁니다(`prompt_dropped`).
- 답 규칙: `[K1]`·`[E1]` 번호와 카드 ID는 답에 쓰지 않습니다(남으면 코드가 지움). 질문과 관련된 카드만 쓰고, '투자자 직접 발언'이 아닌 근거(다른 인물·언론·제3자, 팀·AI 해석)는
  본인 말로 소개하지 않습니다. `--strict` 모드는 원문 근거를 sources의 `[doc_id]`로, 기본 대화형 모드는 고객 화면 규칙대로 자료 이름과 연도로 밝힙니다.

### RAG 기준일과 개발 경로 답 정리(RAG 팀원 요청서 2026-12-09)

- **RAG 기준일:** 13F·재무·거시 도구는 자료 기준일(2026-12-01)을 그대로 쓰고, RAG에 넘기는 날짜만 `bot.rag_as_of`가 정합니다.
  `PERSONA_RAG_AS_OF`(평가용 고정) → 질문에 '기준'·'시점'과 함께 쓴 날짜("2020-03-31 기준", "2008년 말 기준") → 실제 오늘 날짜.
  "2008년 서한"처럼 연도만 나온 질문은 날짜 지정으로 보지 않습니다(그 서한은 다음 해 2월에 공개돼 연도로 자르면 빠짐). 쓴 날짜는 질문 로그 `rag.as_of`에 남습니다.
- **개발 경로(`--strict`, `--dev`, `bot.ask()`) 답:**
  - 맨 앞 "핵심 답:" 2~3문장(코드가 ① 앞으로 옮김). 사례·실수·인용 질문이면 RAG 카드·원문을 여기에 먼저 씁니다.
  - 투자법 질문은 ③(13F·실제 기록)을 보유·공시·기록을 물을 때만, ④(한국 적용)를 한국·종목을 물을 때만 씁니다(검사도 ②만 필수). 종목 질문은 ②~⑤ 그대로.
  - 길이는 본문 1,000~1,300자 안팎. 수치는 뜻을 짧게 붙이고(투자법 질문은 1~2개만), AUC·샤프 같은 통계 용어는 풀거나 뺍니다.
  - `final`에서는 `[PB-…]`·`[KR-…]`, 괄호 속 변수 이름(`rev_g_sp`), 괄호 속 도구 이름을 지우고 출처 줄·본문 `[doc_id]`를 자료 이름(버크셔 주주서한 1989, RAG 원문 제목)으로 바꿉니다.
    원본은 `final_raw`, 채점용 `answer_for_scoring`은 doc_id가 있는 원본 그대로입니다.
- 시험: `tests/test_dev_path.py`(Gemini 호출 없음).

### 질문별 로그(최종 평가 채점용)

질문 하나마다 `logs/qa_YYYYMMDD.jsonl`에 한 줄을 씁니다(`PERSONA_QA_LOG`로 위치 변경, `0`이면 끔).
항목: 시각, 모델, 투자자, 질문, as_of, 모드(free/strict), 검증 통과·폴백, 소요 시간, 부른 도구, 최종 답, 그리고 `rag`:
`status`(꺼짐 / 미호출 / 검색 실패 / 시간 초과 / 자료 없음 / 사용), RAG 소요 시간·오류, `prompt_items`(evidence_id·card_id·doc_id·basis), `hit_doc_ids`,
`in_prompt`(모델 입력에 실제로 들어갔나; 예산 초과로 빠지면 false), `cited_guess`(답에 RAG 자료 doc_id·제목이 보이나, 대략 추정이라 '답변 미반영' 판정은 사람이 확인).

## RAG 붙이기 (팀원용)

챗봇 쪽 연결은 끝나 있습니다. **함수 하나만 만들어 끼우면** 다른 파일을 고치지 않고 켜집니다.

**1. 만들 것: `search` 함수 하나**

```python
def search(query: str, investor: str, as_of: str, k: int = 5) -> list[dict]:
    # query   : 한국어 질문. 예) "워런 버핏의 투자 원칙: 삼성전자 버핏 기준으로 봐줘"
    # investor: "buffett" | "dalio" | "wood" | "burry" | "asness" | "dennis"
    # as_of   : "YYYY-MM-DD". 이 날짜 뒤에 공개된 문서는 돌려주지 않음
    # 돌려줄 값(최대 k개, 관련도 높은 순):
    return [{"doc_id": "brk_letter_1996_p12",    # 필수. 답변에 [doc_id]로 인용됨
             "title": "Berkshire 1996 주주서한",   # 필수
             "published_at": "1997-02-28",        # 필수(YYYY-MM-DD)
             "text": "단락 본문…",                 # 필수(앞 600자만 씀, 프롬프트에는 300자)
             "investor": "buffett",               # 선택(있으면 다른 투자자 문서는 버림, "common" 허용)
             "score": 0.83, "url": "https://…"}]  # 선택
```

**2. 끼우는 방법 (둘 중 하나)**
- `src/`에 `rag_impl.py`를 만들고 그 안에 `search`를 정의합니다. 이것만으로 켜집니다.
- 또는 다른 곳에 둔 모듈을 환경 변수로 가리킵니다: `export PERSONA_RAG_MODULE=my_rag:search` (모듈은 `src/`나 `PYTHONPATH`에 있어야 함). 환경 변수가 `rag_impl.py`보다 우선입니다.

**3. 끼우면 챗봇이 하는 일 (`rag_slot.py`, `bot.py`)**
- 모든 질문에서 코드가 `rag_search`를 한 번 부릅니다(투자법 질문은 k=5, 종목 질문은 원칙 단계용으로 k=3). Gemini가 고르기를 기다리지 않습니다.
- 결과 검사: 필수 키 없는 항목, `published_at > as_of`(미리보기), 다른 투자자 문서는 버립니다.
- 예외나 시간 초과(기본 15초, `PERSONA_RAG_TIMEOUT`)가 나면 빈 결과로 넘어가고 답은 RAG 없이 씁니다. 챗봇은 멈추지 않습니다.
- 결과는 [조회 결과]에 doc_id·제목·공개일·본문 300자로 들어가고(새 번들의 `prompt_text`가 있으면 위 '새 RAG 번들'처럼 그 글 전체), 답에서 [doc_id]로 인용하게 합니다. 원문 직접 인용은 15단어 이내 한 번만(넘으면 검사에 걸려 다시 씀).
- 답변 검사(checks.py)는 조회 결과에 있는 doc_id면 형식과 관계없이 인용으로 인정합니다.
- 구현이 없으면 도구 목록·프롬프트·답이 RAG를 붙이기 전과 **완전히 같습니다**(평가 재현용으로 확인함).
- 무거운 모델(임베딩 등)은 **모듈을 처음 불러올 때 한 번만** 올려 두세요. `search`는 질문마다 불립니다.

**4. 한 줄 점검**

```bash
python3 -X utf8 src/rag_slot.py "버핏의 안전마진" buffett     # 지금 끼워진 구현으로 검색 결과 보기
python3 -X utf8 tests/test_rag_slot.py                   # 접합부 시험(Gemini 호출 없음)
```

예시 구현으로 미리 써 보기: `export PERSONA_RAG_MODULE=rag_impl_example:search` 뒤 `./run.sh` 실행(팀 요약 yaml에서 단어가 겹치는 문서를 찾는 가짜 검색).

## 토큰 추정과 프롬프트 예산

- `bot.est_tokens`: 한글 음절 0.85, 그 밖 0.42토큰/글자. gemini-3.5-flash-lite countTokens 실측 9건에 맞춘 값(오차 약 ±8%)입니다.
- `bot.PROMPT_BUDGET_TOKENS = 16000`: Gemini 문맥 창은 아주 크므로 한도가 아니라 비용과 답의 초점 때문에 둡니다. 평소 턴은 2~4천 토큰이라 영향이 없고, 큰 도구 결과를 덧붙인 턴만 압축·제외됩니다.


## 애스니스·데니스(퀀트 페르소나, 2026-12-07 추가)

두 사람은 13F 공시 행동 대신 **공개된 규칙**을 한국 주식에 적용해 보여 줍니다. 기준 JSON 형식(`persona-criteria/v2`)은 다른 네 명과 같고,
계산만 `src/quant_metrics.py`가 따로 합니다. 13F·패턴·비슷한 종목 도구는 두 사람에게 쓰지 않습니다(AQR 13F는 아직 수집하지 않음, 데니스는 13F 없음).

| | 애스니스(AQR) | 데니스(터틀) |
|---|---|---|
| 보는 것 | 같은 날 KOSPI+KOSDAQ 시총 누적 90% 안 종목 사이의 상대 순위 | 그 종목이 터틀 시스템 1 규칙상 지금 어떤 상태인지 |
| 핵심 기준 | 가치(1/PBR) 상위 1/3, 모멘텀(12-2개월) 상위 1/3, 둘의 결합 상위 1/3 | 상태(대기·시작 조건·보유 중(가상)·종료 조건·위험 관리 기준선 도달), 20일 고가 대비 |
| 참고 항목 | 중기 모멘텀(12~7개월), 52주 고점 근접, 가치 복합(B/P·E/P·S/P), 간이 품질, BAB 베타, 1개월 반전 경고 | 변동성 N, 55일 돌파, 10·20일 저가, 직전 가상 거래, 시장 지수 추세, 대상 제외(1,000원 미만·거래대금 1억 미만·상하한가) |
| 한국 근거 | AQR 논문엔 한국 주식이 없음 → 한국 수치는 "같은 방법을 한국에 적용한 재현"으로만 말함. 한국은 가치는 뚜렷, 12-2 모멘텀은 약함 | 같은 규칙의 한국 재현은 비용 후 손익계수 0.87(기대값 음수) → 상태만 보여 주고 권유하지 않음 |

- 새 규칙 유형 `info`(상태 `참고`): 충족/미충족 없이 값만 보여 주는 항목. `summary.template`에서 `{v[기준id]}`로 그 값을 쓸 수 있습니다.
- 수정주가 불연속: 하루 변동이 ±30.5%를 넘으면(한국 가격제한폭 ±30% 밖) 액면병합·재상장 등으로 봅니다. 최근 120일 안이면 데니스 상태를 보류합니다.
- 첫 애스니스·데니스 질문은 전 종목 일봉을 읽느라 약 10초 더 걸립니다(그 뒤엔 캐시).
- 다시 만들기: `python scripts/criteria/build_v2.py`(asness·dennis는 v1 JSON만 있으면 됨), 점검: `python scripts/criteria/validate_v2.py --run`.
- 근거 메모: 터틀 원 규칙 PDF(Faith 2003)는 직접 받지 못해 Garner(2010) 등으로 숫자를 교차 확인했습니다.
