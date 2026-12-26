# 대가들의 논쟁: 백엔드 연동 안내

이 문서는 백엔드팀이 '대가들의 논쟁' 결과를 받아 사이트에 연결하는 데 필요한 내용을 정리합니다.
같이 드리는 파일: 이 문서, 형식 파일 `data/config/debate_api.schema.json`, 예시 `debate_api.json`(2026-W50).

## 1. 시스템 동작 방식

매주 한 번 아래 순서로 결과 파일 하나를 만듭니다. 방문자가 들어올 때마다 새로 만들지 않고, 만들어 둔 결과를 보여 주는 방식입니다.

```
[네이버 뉴스 지난 7일]
   └─ ① 이슈 고르기: 기사 제목을 모아 가장 많이 다뤄진 투자 이슈 1개 선택(Gemini)
[페르소나 6명: 버핏·버리·우드·달리오·애스니스·데니스]
   ├─ ② 1라운드: 각자 투자 기준과 자료로 입장(기회 쪽/위험 쪽/중립/판단 보류) + 한 줄 + 본문
   ├─ ③ 2라운드: 입장·스타일이 먼 두 명씩 3쌍이 서로 반박
   └─ ④ 정리: 같이 본 점 / 갈린 점 / 판단을 가를 자료
[검사] 권유·예측 표현, 근거 없는 숫자 → 다시 쓰거나 문장 제거 / 형식 검사(스키마) 통과한 것만 저장
   └─ content/debate/<주차>/debate_api.json   (status: "draft")
```

- 실행 1회: Gemini 약 13~17회 호출, 1~2분.
- 결과 파일은 항상 `status: "draft"`로 만들어집니다. 사람이 확인하고 승인한 것만 사이트에 나가야 합니다(3장).

## 2. 실행 위치와 전달 방법

- **생성:** AI팀이 학과 서버(GPU 서버)에서 주 1회 실행합니다. 시스템 `python3`(3.9)로 바로 돌고, 별도 설치나 가상환경이 필요 없습니다.
  ```bash
  cd <프로젝트 폴더> && python3 -X utf8 scripts/debate/run_debate.py
  ```
  - 성공하면 종료 코드 0, 결과는 `content/debate/<주차>/debate_api.json`(주차 예: `2026-W50`).
  - 실패하면 종료 코드가 0이 아니고 `debate_api.json`을 만들지 않습니다(형식이 틀린 파일이 나가지 않게).
- **전달:** 만들어진 `debate_api.json`을 AWS 백엔드로 넘깁니다. DB 저장과 사이트 노출은 백엔드에서 맡아 주세요.
  받는 방법은 아래 중 편한 쪽을 정해 주시면 AI팀이 생성 뒤 자동으로 보내는 단계를 붙입니다.

| 방법 | 백엔드가 준비할 것 | 흐름 |
|---|---|---|
| A. 업로드 API (권장) | `POST /api/debates` 같은 API 하나(본문은 debate_api.json 그대로), 인증 토큰 | 생성 → AI팀 스크립트가 API로 전송 → 백엔드가 스키마 검사 후 DB 저장 |
| B. S3 버킷 | 버킷 경로와 그 경로에만 쓰기 가능한 키 | 생성 → `debates/<주차>.json`으로 업로드 → 백엔드가 읽어 DB 저장 |

- 같은 `id`가 다시 오면(같은 주에 다시 생성) 덮어쓰고 status는 draft로 되돌려 주세요.

## 3. 승인과 노출 규칙

1. **승인된 것만 노출해 주세요.** 관리자 페이지에서 사람이 내용을 확인하고 승인하면, 백엔드 DB에서 approved로 바꿔 그것만 사이트에 보여 줍니다.
   관리자 페이지가 생기기 전까지는 AI팀이 `run_debate.py --approve <주차>`로 파일의 status를 approved로 바꿔 드릴 수 있습니다.
2. **`disclaimer`는 논쟁 화면마다 항상 보이게 넣어 주세요.** "AI가 재구성한 해석이며 실제 인물의 발언이 아님"과 투자 권유가 아니라는 문구입니다.
   문구는 바뀔 수 있으니 고정 문자열로 넣지 말고 이 필드 값을 그대로 써 주세요.
3. 실존 인물 사진은 쓰지 말아 주세요. 이름 첫 글자 아이콘이나 스타일 태그(`style`)를 권합니다.
4. 입장(stance)은 투자 권유가 아니라 해석의 방향입니다. 화면에서 "매수/매도", "추천" 같은 말로 바꾸지 말아 주세요.
5. 문장은 HTML이 아닌 일반 텍스트입니다. 줄바꿈(`\n`)이 들어 있을 수 있으니 이스케이프해서 넣어 주세요.

## 4. 형식 검사

형식 약속은 `data/config/debate_api.schema.json`(JSON Schema 2020-12)입니다. 받은 파일을 표준 검사기로 확인할 수 있습니다.

```python
import json, jsonschema   # pip install jsonschema
jsonschema.validate(json.load(open("debate_api.json", encoding="utf-8")),
                    json.load(open("debate_api.schema.json", encoding="utf-8")))
```

Node.js는 `ajv`(`new Ajv2020().compile(schema)`)를 쓰면 됩니다. 약속에 없는 필드는 들어오지 않습니다(`additionalProperties: false`).
필드가 바뀌면 `schema_version`을 올리고, 기존 필드를 바꾸거나 지우는 변경일 때만 앞자리를 올립니다(1.x → 2.0).

## 5. 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| schema_version | string | 형식 버전(현재 `1.1`. 1.1은 1.0에 generator_version만 더한 것) |
| id | string | `debate-<주차>`. 주차당 하나 |
| week | string | ISO 주차, 예 `2026-W50` |
| status | string | `draft` 또는 `approved` |
| approved_at | string \| null | 승인 시각(ISO 8601), draft면 null |
| generated_at | string | 생성 시각(ISO 8601, 실행한 컴퓨터 시간) |
| generator_version | string | 결과를 만든 AI팀 코드·프롬프트 버전(선택). 화면에 보일 필요 없음, 문의할 때 알려 주면 됨 |
| data_as_of | string | 페르소나가 참고한 재무·시세 자료의 기준일(YYYY-MM-DD). 뉴스 날짜보다 이를 수 있음 |
| issue.title | string | 이번 주 이슈 이름 |
| issue.summary | string | 2~3문장 요약(기사 제목에 있는 사실만). 빈 문자열일 수 있음 |
| issue.question | string | 논쟁 질문 한 문장 |
| issue.related_stocks[] | {code, name} | 관련 한국 상장사 0~2개. code는 6자리 종목코드 |
| issue.articles[] | {title, date, url} | 관련 기사 최대 8건, 최신순. 외부 링크 |
| stance_labels[] | {code, label} | 입장 값 목록과 화면 표시 이름 |
| opinions[] | object | 페르소나별 1라운드 의견. 순서: buffett, burry, wood, dalio, asness, dennis |
| opinions[].persona_id | string | `buffett` `burry` `wood` `dalio` `asness` `dennis` |
| opinions[].name / name_full | string | 짧은 이름(버핏) / 전체 이름(워런 버핏) |
| opinions[].style | string | 스타일 태그(가치·해자 등) |
| opinions[].stance / stance_label | string | 입장 코드 / 표시 이름 |
| opinions[].headline | string | 한 줄 요약 |
| opinions[].body | string | 본문 3~5문장 |
| matchups[] | object | 2라운드 맞대결(보통 3쌍) |
| matchups[].personas | [string, string] | 맞붙은 두 persona_id |
| matchups[].turns[] | {from, to, body} | 반박 발언. 배열 순서가 발언 순서 |
| summary.headline | string | 논쟁 구도 한 줄 |
| summary.agree[] / disagree[] / settle[] | string[] | 같이 본 점 / 갈린 점 / 판단을 가를 자료 |
| disclaimer | string | 면책 문구(항상 표시) |

배열은 비어 있을 수 있습니다(예: 관련 종목이 없는 주). 페르소나 수는 보통 6명이지만 고정값으로 가정하지 말아 주세요.

| stance | 표시 이름 | 뜻 |
|---|---|---|
| opportunity | 기회 쪽 | 그 투자자의 기준으로 이 이슈를 긍정적으로 해석 |
| risk | 위험 쪽 | 그 투자자의 기준으로 이 이슈를 우려 |
| neutral | 중립 | 영향이 크지 않거나 양쪽 다 있음 |
| withhold | 판단 보류 | 자료가 부족하거나, 그 투자자의 방식이 이런 뉴스를 판단 근거로 삼지 않음 |

## 6. 예시 (일부 줄임)

전체 예시는 같이 드리는 `debate_api.json`(2026-W50)을 봐 주세요.

```json
{
 "schema_version": "1.1",
 "id": "debate-2026-W50",
 "week": "2026-W50",
 "status": "draft",
 "approved_at": null,
 "generated_at": "2026-12-10T20:46:13",
 "generator_version": "1.5",
 "data_as_of": "2026-12-01",
 "issue": {
  "title": "미 연준 금리 인상",
  "summary": "미국 연방준비제도가 기준금리를 0.25%p 인상하고 내년 두 차례 추가 인상을 시사했다. …",
  "question": "미 연준 금리 인상, 투자자는 어떻게 봐야 할까?",
  "related_stocks": [],
  "articles": [{"title": "뉴욕증시, 매파 연준에 출렁…낙폭 만회하며 보합권 마감", "date": "2026-12-10", "url": "https://www.yna.co.kr/…"}]
 },
 "stance_labels": [
  {"code": "opportunity", "label": "기회 쪽"}, {"code": "risk", "label": "위험 쪽"},
  {"code": "neutral", "label": "중립"}, {"code": "withhold", "label": "판단 보류"}
 ],
 "opinions": [
  {"persona_id": "buffett", "name": "버핏", "name_full": "워런 버핏", "style": "가치·해자",
   "stance": "neutral", "stance_label": "중립",
   "headline": "금리 인상 소식보다 기업의 본질적 가치와 지속적 경쟁우위에 집중해야 합니다.",
   "body": "버핏의 방식으로 보면 …"}
 ],
 "matchups": [
  {"personas": ["buffett", "wood"], "turns": [
   {"from": "buffett", "to": "wood", "body": "…"},
   {"from": "wood", "to": "buffett", "body": "…"}
  ]}
 ],
 "summary": {"headline": "…", "agree": ["…"], "disagree": ["…"], "settle": ["…"]},
 "disclaimer": "이 콘텐츠는 각 투자자의 공개된 원칙과 자료를 바탕으로 AI가 재구성한 해석이며, 실제 인물의 발언이나 의견이 아닙니다. …"
}
```

## 7. 화면 구성 참고

AI팀 미리보기(`index.html`) 순서: 이슈 제목·요약·질문·기사 → 입장 보드(입장별로 페르소나 묶기) → 1라운드 의견 6개 →
2라운드 맞대결 → 정리 → 면책 문구. 실제 화면 구성은 프론트팀 판단에 맡깁니다.
