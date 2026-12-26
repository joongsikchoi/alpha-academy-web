# 투자자 기준 JSON v2 통일·보강 보고서

> 위치(2026-12-08 정리 후): 기준 JSON은 `data/criteria/`, 원본 v1은 `data/criteria/v1/`, 생성·검사 스크립트는 `scripts/criteria/`, 엔진은 `src/criteria_tool.py`.

작성 2026-12-04 · 대상 4인(버핏·달리오·우드·버리) · 위치 `persona_chat/criteria_v2/`

## 1. 결론

- 네 명의 기준을 공통 스키마 `persona-criteria/v2` 하나로 통일했다. 팀 원본 `ai/train/criteria/*.json`(ai-data 브랜치)은 건드리지 않았고, v2는 이 폴더의 별도 파일이다.
- `criteria_tool.kr_criteria_check`는 이제 v2 JSON만 읽어 판정하는 범용 엔진이다. 투자자별 어댑터 코드(`_buffett` 등)는 `CRITERIA_V2=0`일 때만 쓰는 회귀 비교용으로 남겼다.
- **판정은 v1과 완전히 같다.** 130종목 × 4인 × 기준일 2개 = 1,040건에서 기준별 id·상태·값, 요약 문장, 확인 필요 목록이 모두 일치했다. 기존 정답 기준값 40건(`tests/v1_baseline.json`)도 모두 일치.
- 원칙 41개 중 20개는 로컬 원문·데이터로 근거를 모두 확인(verified), 7개는 일부만 확인(partial), 14개는 로컬에 원문이 없어 인용을 넣지 않았다(not_in_local_sources). 인용문 23개와 데이터 대조 17개, 모두 40개 근거를 `validate_v2.py`가 다시 대조해 전부 통과했다.

## 2. 파일

| 파일 | 내용 |
|---|---|
| `buffett.json` `dalio.json` `wood.json` `burry.json` | v2 기준(엔진이 읽는 파일) |
| `schema.json` | v2 JSON Schema(구조 정의, 필드 설명) |
| `build_v2.py` | 팀 v1 → v2 변환·보강 스크립트. 근거(인용·데이터 대조 조건)는 여기 표에 있음 |
| `validate_v2.py` | v2 검사(구조·엔진 호환·v1 정합·원문 대조·금지 표현) |
| `tests/compare_v1_v2.py` | v1 경로와 v2 엔진의 충족표 비교(회귀) |
| `tests/make_baseline.py`, `tests/v1_baseline.json` | 기존 v1 정답 기준값(그대로 둠) |
| `../criteria_tool.py` | v2 범용 엔진 추가, 기본값 v2 |

## 3. v2 스키마 요약

공통 최상위: `schema, persona, display_name, version, as_of, derived_from{file, ref, version, sha256}, note, summary, criteria[], principles[], output_rule, reference{}, limits[]`.

기준 한 항목(`criteria[]`):

| 필드 | 뜻 |
|---|---|
| `id` `key` `label` `role` | id는 v1 그대로(버핏은 v1 key, 나머지는 v1 id). role은 core·filter·supplementary·warning·question |
| `metric` | `key`(엔진 계산식 이름), `params`, `unit`, `decimals`, `compare`(raw·rounded), `period`(year_end·fin_span:N), `outputs` |
| `rule` | `threshold`(op·value) / `bands`(pass·fail·else) / `any_of`(여러 조건 중 하나) / `manual`(확인 필요, reason·question·reference·value_from) |
| `on_missing` | 값이 없을 때 조건별 상태·이유(예: 버리 C3 PBR은 있는데 PER 없음 → 미충족) |
| `not_applicable` | 해당 없음 조건(예: 금융업, 달리오 D5는 금융업이면서 8배 이상) |
| `threshold_text` `why` `principles[]` `source[]` `data{}` | 화면용 기준선 문구, 이유, 연결 원칙 id, 문헌 출처, 데이터 출처·보유 상태 |

원칙 한 항목(`principles[]`): `id, title, text, source, evidence_status, evidence[]`. 근거는 세 종류다.
- `quote`: 원문 인용(영문 그대로)과 로컬 파일 경로. 검사기가 그 파일에서 글자 그대로 다시 찾는다.
- `data`: 13F 엑셀·CSV·팀 보고서 수치. `check` 조건으로 검사기가 값을 다시 대조한다.
- `not_in_local_sources`: 로컬에 원문이 없음. 인용을 만들지 않고 이유만 적는다(이 종류에 quote가 있으면 검사 오류).

요약 문장은 `summary.template`({n}, {pass}, {partial}), `unknown_suffix`, `bands`(우드 겹침 정도), `all_pass_suffix`(버리)로 JSON에서 정한다. 버리 경고 항목의 상태 이름은 `role_status`로 바꾼다.

## 4. v1 → v2 변환에서 바뀐 것

| 투자자 | v1 형식 | v2에서 한 일 |
|---|---|---|
| 버핏 | key·rule·threshold, 원칙에 key | 모든 기준에 원칙 연결(v1은 기준→원칙 연결 없음). 원칙 2개 추가: BUF-P09 오너 어닝(1986), BUF-P10 단순한 사업(1989 인수 기준). fcf_margin·understandable이 이 원칙을 가리킴 |
| 달리오 | pass·neutral·fail 문자열 | 문자열을 조건식(bands)으로 변환. v1 source에 섞여 있던 데이터 경로·"팀 설정 기준" 문구를 `data`로 분리. D6(이익 체력)의 특수 규칙을 on_missing으로 표현 |
| 우드 | rule이 자연어("25% 또는 업종 상위 20%") | any_of 규칙으로 변환. 업종 비중표는 `reference.sector_weights_2026Q2`에서 엔진이 읽음 |
| 버리 | role 포함, 원칙이 doc_id·title·summary | 원칙을 id·title·text로 통일, 기준마다 원칙 연결. 경고 항목 상태 이름을 role_status로 |

기준선 숫자와 판정 규칙은 하나도 바꾸지 않았다(회귀 0건이 그 확인).

## 5. 근거 확인 결과(로컬 원문 기준)

| 투자자 | verified | partial | 로컬 원문 없음 | 확인에 쓴 로컬 자료 |
|---|---|---|---|---|
| 버핏 | 9 | 1 | 0 | `buffett_research/raw/shareholder_letters` 1979·1986·1989·1992·1996·2007·2008·2017 |
| 달리오 | 6 | 3 | 4 | All Weather Story PDF, Big Debt Crises PDF, Economic Machine PDF, Substack 2편, 13F 엑셀 |
| 우드 | 4 | 0 | 7 | 13F 엑셀·업종 비중 CSV, 팀 보고서 2편(수치만) |
| 버리 | 1 | 3 | 3 | 13F 엑셀(PUT 기록), 팀 보고서(편입률 수치) |

팀이 확인해야 할 것(원칙 문장과 로컬 원문이 다르거나 원문이 없음):

1. **DAL-P01** 원칙 문장의 "15~20개", "위험 약 80% 감소"는 로컬 원문으로 확인되지 않는다. 로컬 Substack 원문은 "15 good uncorrelated investments that are risk balanced"라고만 쓴다. 『Principles』(2017) 책 원문을 확보하거나 문장을 원문에 맞게 고치는 것을 권한다.
2. **DAL-P04·P05**: 'How the Economic Machine Works' 영상 원고가 로컬에 없어 "세 힘", "지출은 다른 사람의 소득", "세 가지 경험칙"은 확인하지 못했다(부채가 소득보다 빨리 늘 수 없다는 부분만 확인).
3. **DAL-P08·P09·P10·P12**: 『Principles』(2017)·『Changing World Order』 본문이 로컬에 없다(principles.com PDF 파일은 실제로는 HTML 안내 페이지였다).
4. **BUF-P04**: Owner's Manual 원문이 로컬에 없다. 대신 2017 서한과 1989 인수 기준 문장으로 근거를 붙였다.
5. **우드 WOOD-P1~P7, 버리 BUR-P04·P05·P07**: ARK 자료, 『The Big Short』, Market Folly·SEC 13D 웹 원문, `knowledge/claude/05-detail-4-education.md`, 가이드 docx가 로컬에 없다. 문장은 팀 요약 그대로 두고 인용은 넣지 않았다.
6. 버핏 earnings_yield의 출처 중 Graham 『The Intelligent Investor』 20장도 로컬에 없다(1989 서한 문장으로 근거 확인).

## 6. 영향(다른 코드·출력)

- `kr_criteria_check` 반환값: 판정·값·요약은 v1과 같다. 달라지는 것은 다음뿐이다.
  - `source.criteria`가 `persona_chat/data/criteria/{inv}.json (v2.0; 원본 … v1, origin/ai-data)`로 바뀜.
  - 기준 줄에 `principle`(연결 원칙 id)이 버핏·버리에도 생김. 버핏 `understandable` 줄에 `question` 문구가 생김.
  - 기준 줄 `source`가 문헌 출처만 담음(달리오의 데이터 경로·"팀 설정 기준" 문구, 우드 W-C1·C2·C4·C5와 버리 S2의 데이터 경로가 빠짐. 데이터 경로는 v2 JSON의 `data`에 있음).
  - `role`은 v1처럼 버리에만 나온다(역할이 모두 core인 투자자는 생략).
- `bot.compact_criteria`는 `principle`·`question`·`source`(기준 줄)를 원래 남기지 않으므로 레벨 1 이상 프롬프트는 v1과 같다. 레벨 0에서만 최상위 `source` 문자열이 바뀐다.
- `checks.py`의 원칙 ID 인용 검사: 버핏·버리 줄에 원칙 id가 새로 붙어, 레벨 0 결과를 받은 답변에서 이 id 인용이 인정되는 범위가 넓어진다(오탐 감소 방향).
- 엔진이 v2 파일을 읽으므로 `data/criteria/*.json`이 저장소에 있어야 한다. 팀 v1 파일은 v1 경로(`CRITERIA_V2=0`)와 `validate_v2.py`의 정합 검사에만 쓴다.
- 새 투자자(애스니스·데니스 등)는 엔진 수정 없이 JSON만 추가하면 된다. 단, 새 계산식이 필요하면 `criteria_tool.METRICS`에 함수 하나를 더해야 한다.

## 7. 실행 방법

```
cd persona_chat\criteria_v2
python build_v2.py                     # 팀 v1이 바뀌었을 때만 다시 생성
python validate_v2.py --run            # 검사(원문 대조 포함). PDF 대조에 pypdf 필요: pip install pypdf
python tests\compare_v1_v2.py --quick  # 정답 10종목 회귀(수 초)
python tests\compare_v1_v2.py          # 130종목 × 2기준일 회귀(약 2분)
set CRITERIA_V2=0                      # 예전 v1 경로로 되돌리기(비상용)
```

`validate_v2.py`는 원문 폴더를 저장소 루트에서 위로 올라가며 `buffett_research`가 있는 곳으로 찾는다(작업 폴더가 저장소 안 깊은 곳에 있어도 상위의 원본 저장소를 찾음). 원문 파일이 없으면 경고, `--strict-sources`면 오류다.

## 8. 검증 기록(2026-12-04)

- `validate_v2.py --strict-sources --run`: 오류 0, 경고 0. 근거 대조 40/40 통과(버핏 13, 달리오 11, 우드 10, 버리 6).
- 일부러 틀린 입력을 넣어 검사기가 잡는지 확인: 인용문 변조, 없는 metric 이름, 없는 원칙 id, evidence_status 불일치, 13F 종목 수 변조(190→191) 모두 오류로 잡힘.
- `compare_v1_v2.py`: 1,040건 판정 차이 0, `--baseline` 40건 불일치 0.
- 클라우드 재현: 팀 데이터(ai-data 브랜치)로 `make_baseline.py`를 다시 돌려 PC의 `v1_baseline.json`과 바이트 단위로 같은 결과를 얻은 뒤 비교했다.

## 추가(2026-12-07): 애스니스·데니스 v2

- 팀 v1 `asness.json`·`dennis.json`(ai-data)을 `build_quant_v2.py`가 v2로 옮긴다. v1의 숫자 규칙(유니버스 90%, 상위 1/3, 20일 돌파·2N·10일 이탈)은 그대로다.
- 형식은 그대로 두고 두 가지만 늘렸다: 규칙 유형 `info`(상태 `참고`, 값만 표시)와 요약 템플릿의 `{v[기준id]}`. `schema.json`·`validate_v2.py`도 같이 고쳤다. 기존 4인 JSON은 바이트 단위로 같다.
- 지표 계산은 `src/quant_metrics.py`(엔진 `METRICS`에 합쳐짐). 원칙 ASN-P01~P12, DEN-P01~P10은 공개 논문·기사 요약이라 `evidence_status: not_in_local_sources`(답변에서 "팀 요약, 원문 미확인"으로 표시).
- 데니스 v1 D-C3·D-C6·D-C8(백테스트 전용 규칙)과 성과 통계는 `reference`로 옮겼고, v1 D-P5는 근거가 약해 빼고 `limits`에 적었다.
- `validate_v2.py --run`: 오류 0. 삼성전자(2026-12-01) 애스니스 3개 중 2개 충족(가치 41.5 미충족, 모멘텀 93.3, 결합 79.8), 데니스 "조건 없음(대기)".
