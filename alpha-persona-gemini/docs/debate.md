# 대가들의 논쟁 (주간 콘텐츠)

매주 뉴스에서 가장 많이 다뤄진 투자 이슈 1개를 골라, 6인 페르소나(버핏·버리·우드·달리오·애스니스·데니스)가
각자 기준으로 해석하고(1라운드) 입장이 먼 사람끼리 서로 반박한 뒤(2라운드) 합의점·쟁점을 정리한다.

## 실행

```powershell
cd C:\alpha-persona-gemini
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py               # 이슈 자동 선택 + 논쟁
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py --pick-only   # 이슈만 먼저 확인(Gemini 1회)
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py --issue content\debate\2026-W50\issue.json  # 확인한 이슈로 논쟁
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py --topic "기준금리 동결" --stocks "삼성전자"  # 이슈 직접 지정
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py --approve 2026-W50  # 확인 후 게시 승인
C:\venvs\persona-gemini\Scripts\python.exe -X utf8 scripts\debate\run_debate.py --report 2026-W50   # 품질 리포트만 다시(Gemini 안 씀)
```

학과 서버(GPU 서버, 리눅스)에서는 가상환경 없이 시스템 `python3`(3.9)로 같은 명령을 씁니다.

```bash
cd /공유/경로/alpha-persona-gemini
python3 -X utf8 scripts/debate/run_debate.py --pick-only
python3 -X utf8 scripts/debate/run_debate.py --issue content/debate/2026-W50/issue.json
python3 -X utf8 scripts/debate/run_debate.py --approve 2026-W50
```

매주 순서(사람 검수 포함):
1. `--pick-only`로 이슈 확인. 출력되는 '이슈 체크'와 아래 '이슈 확인 목록'을 보고, 마음에 들지 않으면 `--topic`으로 직접 정한다.
2. `--issue ...issue.json`으로 논쟁 생성 → 끝에 나오는 품질 리포트(quality.txt)의 ⚠부터 보고, `index.html`을 열어 내용 확인(status는 draft).
3. 문제없으면 `--approve <주차>` → debate_api.json의 status가 approved가 되고, 백엔드는 approved만 보여 준다.

필요한 키: `GEMINI_API_KEY`, `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`(이슈 자동 선택과 `--topic`에 필요. `--issue`·`--approve`에는 불필요).

## 결과 (content/debate/<주차>/)

| 파일 | 내용 |
|---|---|
| issue.json | 고른 이슈: 제목, 요약(기사 제목에 있는 사실만), 논쟁 질문, 관련 종목(최대 2), 기사 링크(최대 8), 다룬 기사 수 |
| debate_api.json | **백엔드 전달용.** 내부 필드를 뺀 고정 형식 + status(draft/approved). 형식 설명서: docs/debate_api.md |
| debate.json | 내부 기록 포함 전체 결과: 입장·반박·정리, 발언별 검사 결과(ok, problems), 사용 도구, Gemini 호출 수 |
| debate.md | 글 형태(블로그·게시판용) |
| quality.txt | 품질 리포트(아래 '품질 리포트' 절). 내부 확인용 |
| index.html | 미리보기 페이지(팀 공유·검수용, 외부 글꼴·스크립트 없음). 실제 화면은 프론트팀이 debate_api.json으로 만든다 |

## 동작

1. **이슈 고르기** (src/news_topics.py): 네이버 뉴스 API에는 '많이 본 뉴스' 순위가 없어서, 시장 전반 검색어 10개
   (증시·코스피·코스닥·금리·환율·반도체·미국 증시·유가·수출·외국인 투자자)마다 관련도순·최신순 100건씩 받아
   지난 7일 기사만 남기고 제목 중복을 지운다. Gemini가 같은 사건 기사끼리 묶어 가장 큰 묶음을 고른다.
   한 종목 급등락·테마주·광고성 기사는 고르지 않게 했고, 묶음 기사가 4건 미만이면 실패로 멈춘다.
   요약에서 제목에 없는 숫자·금지 표현 문장은 코드가 뺀다. 논쟁 질문이 앞날을 묻거나(꺾일지·오를지·전망 등)
   60자를 넘으면 코드가 "<이슈>, 투자자는 어떻게 봐야 할까?"로 바꾼다.
2. **자료** (src/debate.py `evidence`): 페르소나마다 챗봇과 같은 `bot.gather`를 LLM 도구 선택 없이 돌린다.
   원칙은 모두, 달리오는 거시 국면, 관련 종목이 있으면 재무·충족표·패턴, 종목이 없으면 13F 행동 자료,
   RAG 서버가 켜져 있으면 원문 검색도 붙는다.
3. **1라운드**: 입장(기회 쪽/위험 쪽/중립/판단 보류) + 한 줄 + 3~5문장.
4. **짝짓기**: 입장 차이가 큰 쌍을 우선하고, 같으면 스타일이 먼 쌍(버핏-우드, 버리-우드, 달리오-데니스 …)을 고른다.
5. **2라운드**: 짝끼리 한 번씩 반박(두 번째 사람은 첫 반박을 보고 답함).
6. **정리**: 같이 본 점 / 갈린 점 / 판단을 가를 자료(예측이 아니라 '무엇을 확인하면 가려지는지').

검사: 모든 발언에 챗봇과 같은 금지 표현 검사, 숫자 검사(자료·기사 제목에 없는 숫자 금지), 행동 권유처럼 읽히는 말 검사
('담을 기회', '비중을 늘릴', '지금이 적기' 등, debate.ADVICE)를 한다.
실패하면 고칠 점을 알려 한 번 다시 쓰고, 그래도 남으면 그 문장만 뺀다. 말투는 챗봇 규칙처럼 3인칭("버핏의 방식으로 보면")이며
페이지 아래에 "AI가 재구성한 해석이며 실제 인물의 발언이 아님" 문구가 붙는다.

비용: 이슈 1개에 Gemini 약 14~20회(이슈 1 + 입장 6 + 반박 6 + 정리 1, 재작성 시 추가). 무료 한도 하루 500회.

## 이슈 체크리스트

이슈를 고르면(`--pick-only`·논쟁 생성 모두) 코드가 아래를 보고 ✓/⚠로 출력한다. 품질 리포트에도 같이 나온다. 막지는 않는다.

| 항목 | 기준 |
|---|---|
| 기사 수 | 같은 사건 기사 4건 이상(미만이면 이슈 선정 자체가 실패로 멈춤) |
| 여러 언론사 | 링크한 기사의 언론사 3곳 이상 |
| 시장 전체 이슈 | 제목이 관련 종목 한 곳 이야기가 아님 |
| 대가들이 연결할 자료 | 관련 종목이 있거나, 제목·요약에 시장 변수(금리·환율·물가·유가·수출·반도체·실적 …)가 있음 |
| 민감 주제 | 선거·탄핵·전쟁·참사·범죄 등 낱말이 없음(있으면 사람이 맥락 확인. '물가전쟁' 같은 비유는 제외) |
| 요약 표현 | 챗봇과 같은 금지 표현 없음(요약은 기사 제목에 있는 사실만, 코드가 이미 거름) |
| 중립적인 질문 | 앞날을 묻지 않고 60자 이내(아니면 코드가 이미 바꿈) |
| 최근 4주와 겹침 | 지난 주차 issue.json과 제목·키워드가 절반 이상 겹치지 않음 |

### 이슈 확인 목록(사람이 보는 것, 1분)

- 이번 주 투자자에게 실제로 가장 큰 이슈인가(검색어 10개로 모은 기사라 빠진 큰 사건이 있을 수 있음)
- 민감 주제라면 대가들의 해석으로 다뤄도 괜찮은 성격인가(사건·사고·정치 공방이면 다른 이슈로)
- 요약이 기사 내용과 맞고 한쪽으로 기울지 않았나
- 지난주와 같은 이슈라면 새로 볼 거리가 있나

## 버전

결과 파일(debate.json, debate_api.json)과 품질 리포트에 `generator_version`(src/debate.py `GENERATOR_VERSION`)이 남는다.
프롬프트나 검사를 바꾸면 이 값을 올리고 바뀐 점을 그 옆 주석에 한 줄 적는다.

## 품질 리포트

발언 하나씩 보는 검사로는 논쟁 전체가 한쪽으로 쏠린 것을 못 잡는다(2026-12-10: 애스니스 한 명을 고치려고 넣은 프롬프트 한 줄이
6명 모두를 '중립, 하던 대로 유지'로 바꿈). 그래서 생성이 끝나면 `src/debate_report.py`가 논쟁 전체를 세어 보여 주고
`quality.txt`로 저장한다. Gemini를 부르지 않는다. 경고는 막지 않고 알리기만 한다.

| 항목 | 경고 기준 |
|---|---|
| 입장 분포 | 6명 모두 같은 입장이면 '참고'(쏠림 자체는 허용, 페르소나대로인지 본문으로 확인) |
| 대가별 특색 | 그 사람 핵심 개념(버핏 해자·내재가치, 우드 혁신·비용 하락, 데니스 추세·돌파 …)이 2개 미만, 우드의 '그대로 유지'처럼 방식과 맞지 않는 말 |
| 같은 틀로 수렴 | 4명 이상 '하던 대로 유지', 3명 이상 '뉴스는 근거가 아니다'로 시작 |
| 길이 | 1라운드 3문장 미만, 반박 1문장 이하(검사에 걸려 문장이 빠진 경우가 많음) |
| 이슈 다룸 | 이슈 제목의 낱말이 본문에 한 번도 없음 |
| 입장·본문 | '기회 쪽'·'위험 쪽'인데 본문이 '하던 대로 유지' |
| 정리 | '같이 본 점'이 뉴스 사실 되풀이 |
| 출처·권유 | 내부 문서 이름('…전략 요약'), 권유 표현이 남음 |
| 생성 기록 | Gemini 오류, 검사 실패 후 문장을 뺀 발언 |
| 기준본 비교 | 기준본보다 입장이 3명 이상 바뀜(같은 이슈일 때 프롬프트 영향이 큼) |

기준본: `data/eval/debate/baseline.json`(잘 나온 주차의 debate_api.json, 현재 2026-W50 v1.3 결과).
`--set-baseline <주차>`로 바꾼다.

### 프롬프트·검사를 바꿀 때 순서

1. 고칠 문제를 한 명·한 항목으로 적는다(예: 애스니스 입장과 본문이 안 맞음).
2. 가능하면 프롬프트보다 코드 검사(걸리면 한 번 다시 쓰기)로 고친다. 프롬프트에 넣는 규칙은 6명 모두에게 걸린다.
   특히 '뉴스로 방식을 바꾸지 않는다'는 대가 대부분에게 맞는 말이라, 이것을 입장 규칙에 넣으면 모두 같은 쪽으로 쏠린다.
3. 가짜 응답 테스트를 돌린다: `python -X utf8 -m pytest tests/test_debate.py -q`(Gemini 안 씀).
4. 기준본과 같은 이슈로 한 번만 실제로 돌린다: `--issue content/debate/<기준본 주차>/issue.json`(Gemini 약 20회).
5. 품질 리포트의 '기준본 비교'를 본다. 고치려던 사람 말고 다른 사람의 입장·핵심 개념 수가 크게 바뀌었으면 되돌린다.
6. 더 나아졌으면 `--set-baseline <주차>`로 기준본을 바꾸고, `GENERATOR_VERSION`을 올린다.

## 매주 자동 실행(학과 서버 cron)

`scripts/debate/weekly.sh`가 키 파일(`~/.persona_env`)을 읽고 `run_debate.py`를 돌린 뒤 `logs/debate_<날짜>_<시각>.log`에 남긴다.
자동 실행 결과도 draft라서, 사람이 `quality.txt`·`index.html`을 확인하고 승인해야 사이트에 나간다.

```bash
30 8 * * 1 bash $HOME/alpha-persona-gemini/scripts/debate/weekly.sh    # crontab: 매주 월요일 08:30
bash scripts/debate/weekly.sh --pick-only                                # 지금 한 번 시험
```

## 백엔드 전달

- 형식 설명서: `docs/debate_api.md`, 형식 파일: `data/config/debate_api.schema.json`
- `run_debate.py`는 저장 전에 스키마로 검사하고, 맞지 않으면 debate_api.json을 만들지 않고 실패로 끝난다(debate.json은 원인 확인용으로 남음).
- 승인은 관리자 페이지(백엔드·프론트)가 맡는다. 그 전까지는 `--approve <주차>`를 임시로 쓴다.

## 한계

- 이슈 요약은 기사 제목만 근거로 한다(본문을 받지 않음).
- 애스니스·데니스는 관련 종목이 없으면 원칙만으로 말한다(지수 추세·팩터 자료는 아직 붙이지 않음).
- 자료 기준일은 챗봇과 같은 데이터 스냅샷(bot.TODAY)이라 뉴스 날짜보다 이를 수 있다.
