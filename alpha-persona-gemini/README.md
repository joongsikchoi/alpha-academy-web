# 6인 투자 방식 해설 챗봇 — 공유 서버용

버핏·달리오·우드·버리·애스니스·데니스 중 한 사람을 고르고 한국 종목이나 원칙을 물으면, 그 투자자의 **투자 방식**을 한국 주식에 대 보고 해설하는 챗봇입니다.
LLM은 Gemini API를 씁니다. 이 폴더는 공유 서버에 한 번 설치해 두고 여러 사람이 각자 실행하는 용도입니다.

```
alpha-persona-gemini/
├── README.md            이 문서(설치·실행)
├── run.sh / run.ps1     실행기(리눅스 공유 서버 / 윈도우)
├── requirements.txt     필요한 파이썬 패키지
├── .env.example         환경 변수 이름 목록(값은 각자 환경 변수로)
├── src/                 챗봇 코드. 진입점 src/bot.py, 경로 설정 src/paths.py
├── data/                챗봇이 읽는 자료(실행 중 쓰지 않음)
│   ├── criteria/        투자자별 정량 기준(v2) + 팀 원본 v1(criteria/v1/)
│   ├── methods/         판단 순서 명세(specs/), 한국 시장 규칙, 답변 틀
│   ├── summaries/       원칙 요약 문서(yaml)
│   ├── config/          페르소나 지시문, 종목 별칭, 논쟁 전달 형식(debate_api.schema.json)
│   ├── market/          팀 시세: 일봉·지수·종목 목록
│   ├── fundamentals/    팀 재무·월말 지표
│   ├── 13f/             13F 표(버핏·달리오·우드·버리), 버핏 행동 통계, 달리오 배분표
│   ├── macro/           거시 지표(FRED·ECOS·BIS)
│   ├── evidence/        한국 종목 근거 CSV
│   └── eval/            평가 문항·채점 기준
├── scripts/             다시 만들기·수집·점검(챗봇 실행에는 필요 없음)
│   ├── criteria/        기준 JSON 생성(build_v2.py)·검사(validate_v2.py)
│   ├── data/            거시 지표 수집, 달리오 13F 표·모델 재생성
│   ├── eval/            평가 문항 생성, 명세 참조 검사
│   ├── check_server.py  서버 점검(파이썬·패키지·코드·자료·시험, pytest 없이)
│   └── debate/          주간 콘텐츠 '대가들의 논쟁' 만들기(run_debate.py), 주간 자동 실행(weekly.sh, cron)
├── tests/               RAG 접합부·대가들의 논쟁 시험
├── docs/                개발 문서(챗봇 구조, 기준 변환 기록, 방법 명세, 달리오 모델, 대가들의 논쟁, 서버 올리기)
├── persona_rag_6p/      팀원 RAG 번들 자리(용량이 커서 따로 받음. 홈의 ~/persona_rag_6p에 둬도 됨)
├── logs/                질문별 로그(쓰기 권한이 있을 때만 생김. 없으면 각자 홈의 ~/alpha-persona-logs/)
└── content/             만든 콘텐츠(대가들의 논쟁 주간 결과: content/debate/<주차>/, git에 넣지 않음)
```

개발자용 자세한 설명은 `docs/chatbot.md`(코드 구성·도구·환경 변수·RAG)에 있습니다.
주간 콘텐츠 '대가들의 논쟁'(이번 주 뉴스 이슈를 6인 관점으로 토론) 만드는 법은 `docs/debate.md`, 백엔드팀에 넘기는 결과 형식(debate_api.json)은 `docs/debate_api.md`에 있습니다.
RAG(투자자 원문·지식 카드 검색)를 켜는 방법은 `docs/chatbot.md`의 '팀원 RAG(persona_rag_6p) 켜고 쓰기'를 보세요. RAG가 없어도 챗봇은 그대로 동작합니다.

> 투자 교육용 설명이며 투자 권유가 아닙니다. 챗봇도 매수·매도 권유와 가격 예측은 하지 않습니다.

## 사용하기 (모든 사용자)

### 1. 본인 Gemini API 키 받기 (한 번)

[Google AI Studio](https://aistudio.google.com/apikey)에서 **본인 계정으로** 키를 받습니다. 무료입니다.

- 키는 **각자 본인 것**을 씁니다. 남의 키를 빌리거나 내 키를 공유하지 마세요. 무료 키는 하루 호출 한도(모델당 약 500회)가 키마다 따로 있어서, 한 키를 같이 쓰면 금방 막힙니다.
- 키를 이 공유 폴더 안 파일에 적지 마세요. 다른 사람이 읽을 수 있습니다.

### 2. 키 등록 (한 번)

본인 홈의 `~/.bashrc` 끝에 한 줄을 넣고, 그 파일을 본인만 읽게 합니다.

```bash
echo 'export GEMINI_API_KEY="<내 키>"' >> ~/.bashrc && chmod 600 ~/.bashrc && source ~/.bashrc
```

이번 접속에서만 쓰려면 `export GEMINI_API_KEY="<내 키>"`만 입력해도 됩니다.

### 3. 실행

```bash
/공유/경로/alpha-persona-gemini/run.sh
```

- 투자자를 번호(1~6)나 이름(버핏, 달리오, 우드, 버리, 애스니스, 데니스)으로 고른 뒤 질문합니다.
- 후속 질문은 앞 대화를 이어받습니다. 예: "그중 두 번째는?", "그 회사 부채는?"
- `/달리오`처럼 쓰면 투자자를 바꿉니다. 빈 줄이나 `exit`, Ctrl+C로 끝납니다.

| 실행 방법 | 뜻 |
|---|---|
| `run.sh` | 대화 시작 |
| `run.sh --investor buffett "삼성전자를 버핏 방식으로 보면?"` | 질문 하나만 |
| `run.sh --dev` | 개발 모드: 도구 호출·검사·단계별 시간·API 호출 수 표시 |
| `run.sh --strict` | 예전 방식: ①~⑤ 고정 틀 답 |

질문 예: "삼성전자를 버핏 방식으로 보면?", "우드는 어떻게 투자해?", "달리오가 보는 지금 거시 국면은?", "버리 최근 13F에서 새로 산 종목은?", "삼성전자를 애스니스 방식으로 보면?", "에코프로는 데니스 규칙상 지금 어떤 상태야?"

### 선택: 최근 뉴스 칸

주가 변동·테마 질문에 최근 뉴스(네이버)를 붙이려면 본인 네이버 검색 API 키도 `~/.bashrc`에 넣습니다. 없어도 답은 정상으로 나옵니다.

```bash
export NAVER_CLIENT_ID="<Client ID>"
export NAVER_CLIENT_SECRET="<Client Secret>"
```

### 자주 나오는 안내

| 안내 | 뜻 |
|---|---|
| `GEMINI_API_KEY가 없습니다` | 2단계를 안 했거나 새 접속에서 `source ~/.bashrc`가 안 된 경우 |
| `[한도] …` | 본인 키의 하루 무료 한도를 다 씀. 한국 시간 오후 5시쯤 풀림 |
| `파이썬(...)이 없거나 …` | 서버 `python3`에 pandas·numpy·requests가 없음. 관리자에게 알림 |

### 윈도우에서 실행

```powershell
# 처음 한 번: 패키지 설치(Python 3.9 이상. 가상환경을 쓰려면 폴더 안 .venv에 만들면 run.ps1이 먼저 씀)
python -m pip install -r requirements.txt
# 키는 사용자 환경 변수 GEMINI_API_KEY로 등록(설정 > 시스템 > 정보 > 고급 시스템 설정 > 환경 변수)
.\run.ps1                      # 대화 시작
.\run.ps1 --dev                # 개발 모드
```

다른 파이썬을 쓰려면 `$env:PERSONA_PYTHON = "<python.exe 경로>"`를 먼저 설정합니다.

## 설치 (관리자, 한 번)

가상환경 없이 서버의 시스템 `python3`(학과 서버 GPU 서버는 3.9.21)로 돕니다. 코드는 Python 3.9 이상이면 됩니다. 아래 `<그룹>`은 이 챗봇을 쓸 사람들의 리눅스 그룹입니다.

1. **폴더 옮기기.** 폴더를 통째로 복사하지 않고, 노트북 git(`ai-local` 브랜치)에 커밋된 버전을 git bundle로 보내 서버에서 `git clone` 합니다. 서버 `LANG`이 UTF-8인지 확인합니다.

2. **파이썬 확인.** 시스템 `python3`에 pandas·numpy·requests가 있으면 설치할 것이 없습니다(GPU 서버에는 이미 있음).

```bash
python3 -c "import sys, pandas, numpy, requests; print(sys.version.split()[0], pandas.__version__, numpy.__version__)"
```

없으면 `python3 -m pip install --user -r requirements.txt`. `run.sh`는 `PERSONA_PYTHON` → 폴더 안 `.venv`(있을 때만) → 시스템 `python3` 순서로 고릅니다.
`run.sh` 없이 직접 부를 때는 `python3 -X utf8 src/bot.py`입니다.

3. **권한 설정.** 사용자는 읽고 실행만 하고, 고치는 것은 관리자만 합니다. 그래서 사용자 실행 중에는 이 폴더에 아무것도 쓰지 않고, 질문별 로그는 각자 홈(`~/alpha-persona-logs/`)에 쌓입니다.

```bash
chgrp -R <그룹> . && chmod -R u+rwX,g+rX,g-w,o-rwx . && chmod 750 run.sh
```

자료(시세·재무·13F 정리본)를 서버의 다른 사용자에게도 보여도 되면 `o-rwx` 대신 `o+rX`로 두고 `run.sh`는 `755`로 합니다.

4. **점검.** 관리자 본인 키로 한 번 돌려 봅니다. `[도구]` 줄에 13F와 kr_criteria_check 결과가 오류 없이 나오면 자료 경로까지 맞은 것입니다.

```bash
./run.sh --dev --investor buffett "삼성전자를 버핏 방식으로 보면?"
```

```bash
python3 -X utf8 scripts/check_server.py      # 파이썬·패키지·코드·자료·시험(tests/ 전부, pytest 없이). 마지막 줄 '모두 통과'
```

## 알아 둘 것

- **여러 명이 동시에 써도 됩니다.** 실행마다 따로 돌고, 공유 폴더에 쓰는 파일이 없어서 서로 영향을 주지 않습니다.
- **질문과 답은 로그로 남습니다(평가 채점용).** 질문 하나마다 본인 홈의 `~/alpha-persona-logs/qa_YYYYMMDD.jsonl`에 한 줄(질문·투자자·답·RAG 사용 여부)이 쌓이고,
  파일은 본인만 읽을 수 있습니다(권한 600). 남기지 않으려면 `export PERSONA_QA_LOG=0`, 다른 곳에 두려면 `export PERSONA_QA_LOG=<폴더 또는 .jsonl 경로>`.
- **질문과 답은 Gemini API(Google)로 보내집니다.** 개인 정보는 질문에 넣지 마세요.
- **기준일은 2026-12-01로 고정**돼 있습니다(`src/bot.py`·`src/chat.py`의 `TODAY`, `src/criteria_tool.py`의 `DEFAULT_AS_OF`). 함께 들어 있는 자료의 기준일이므로 자료를 새로 넣을 때만 같이 바꿉니다.
- **빠진 것:** 13F 원본 엑셀(쓰는 열만 뽑은 `data/13f/*.csv.gz`를 읽음), 평가·실험 결과물, 팀원 RAG 인덱스(약 6GB)와 RAG 모델. RAG가 없으면 RAG 참고 칸만 비고 답은 정상으로 나옵니다.
- **업데이트:** 노트북에서 고쳐 커밋한 뒤 bundle을 다시 보내고 서버에서 `git pull ~/alpha-persona-gemini.bundle ai-local` 합니다. 서버에서는 코드를 직접 고치지 않습니다. 팀 데이터(`data/market`, `data/fundamentals`, `data/criteria/v1`)가 바뀌어도 노트북에 넣고 커밋해서 같은 길로 보냅니다. 받은 뒤 3단계 권한 설정을 다시 합니다.
