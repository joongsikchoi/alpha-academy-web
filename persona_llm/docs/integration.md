# 연동 규격 — RagService (검색·근거 패키지) v0.2

## 0. 역할 분담과 모델 독립 원칙 (2026-12-04, 12/3 팀 결정 1번)
| 영역 | 담당 | 이 문서와의 관계 |
|---|---|---|
| 원천 자료 수집·정형화, (예정) 투자자 지식 카드, Chunking·임베딩·인덱스, 검색·재정렬, Context Builder·RagService, 검색 평가, RAG 모듈과 입출력 규격 | RAG 담당 | 이 문서가 규격 |
| 프롬프트 엔지니어링(Common·Persona·Task Prompt 작성과 조합), EXAONE 실행, 답변 생성 | 생성(LLM 연동) 담당 | 이 문서의 출력을 받아 사용 |

- RAG 모듈은 **모델과 무관한 구조화 근거**(ContextPackage)를 돌려줍니다. 답변 지시문·시스템 프롬프트·메시지 형식·모델 토크나이저·컨텍스트 길이는 정하지 않습니다(결정 [026](decisions/026-rag-model-independent-context.md)).
- **호출하는 쪽이 정하는 것**: 근거 길이 예산(`max_evidence_tokens` 또는 `max_evidence_chars`, 없으면 자르지 않음), 길이를 셀 토크나이저(`counter`), 프롬프트 템플릿, 근거 표기 형식, 메시지 구성, 답변 어조(P9 — 팀 결정).
- 구현하지 않는 것: Persona Prompt 자동 생성, `prompt_summary`, LLM 연동 모듈, 프롬프트 조립·최적화. **LLM 연동 계층(생성 모델 로드·프롬프트 조립·생성 호출)은 생성(LLM 연동) 담당**입니다. 폐기 예정이던 `context.generate()` stub은 2026-12-04에 제거했습니다(원문은 archive 보관). `retrieval/`·`knowledge/`·`config/`에는 생성 모델 이름·채팅 템플릿·생성 토크나이저·generate 호출이 없습니다(grep 확인). 생성 모델 없이 4인 근거 패키지를 만드는 테스트: `tests/test_service.py` `test_four_personas_default_and_generation_free`.
- 투자자 독립: 필드·규칙은 투자자별 분기 없이 같습니다(버핏·달리오·버리·우드, 이후 리처드 데니스·클리프 애스니스까지 같은 구조 — 11절 메모).

상태 구분
- **확정(구현·검증됨)**: 1~7절 호출 방법, 인자, 반환 구조, 구조화 필드, 오류 코드
- **임시값**: 질문 길이 상한 1000자, `retrieval_confidence` 구간(0.6 / 0.05)
- **제안(미확정)**: 9절 `rag_search` 매핑, 지식 카드 근거(`evidence_kind: knowledge_card`, 스키마 협의 전)
- 기준 코드: `retrieval/service.py`, `retrieval/context.py`, `retrieval/evidence_types.py`, `retrieval/errors.py`, `retrieval/active.py`

## 1. 전제 (실행 환경·데이터·모델)
| 항목 | 내용 |
|---|---|
| Python | 3.13 (개발 환경 3.13.9), 패키지는 `requirements.txt`(직접 의존)·`requirements-lock.txt`(전체 고정 58개). torch는 CPU판 2.15.0 |
| 설정 | `config/personas.json`(투자자·검색·근거 설정), `config/active_versions.json`(투자자별 활성 chunk_run·index_run, sha256·행 수, 모델 revision) |
| 데이터(실행에 필요한 것) | 투자자별 활성 인덱스 폴더 `data/index/{persona}/{index_run}/`(`index_run.json`, `embeddings.npy`, `rows.jsonl`) + `data/metadata/documents.jsonl`(날짜·URL·귀속 등 문서 메타) + `data/manifest/usage_terms.json`(이용 조건). Chunk 폴더는 실행에는 필요 없음(재인덱스·검증용) |
| 모델 | `BAAI/bge-m3` revision `5617a9f61b028005a4858fdac845db406aefb181`, `BAAI/bge-reranker-v2-m3` revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`. Hugging Face 캐시에 미리 있어야 함(`local_files_only`, 실행 중 다운로드 안 함). 각 약 2.2GB. 답변 생성 LLM과는 무관 |
| 권장 환경 변수 | `HF_HUB_OFFLINE=1` — 모델 파일은 캐시에서만 읽지만, 이 변수 없이 실행하면 허브 접속 시도 경고가 출력됨 |
| 장치 (결정 042) | 임베딩·재정렬 모델 둘 다 GPU가 보이면 `cuda`, 아니면 `cpu`(자동). `PERSONA_RAG_DEVICE=cpu`(또는 `cuda:1` 등)로 직접 지정 가능. GPU 번호는 코드에 없음 — 학과 서버는 `source ~/persona_rag_env.sh` 후 `CUDA_VISIBLE_DEVICES=0`으로 실행(우리 팀 GPU0) |
| 작업 폴더 | 경로는 `persona_llm` 폴더 기준으로 계산(코드 안 `ROOT`). 다른 프로세스에서 쓸 때는 이 폴더를 `sys.path`에 넣거나 패키지로 설치 |

시작할 때 활성 인덱스가 `active_versions.json` 기록(index_run_id·chunk_run_id·sha256·행 수)과 다르면 오류를 내고, **최신 폴더로 대체하지 않습니다**.

## 2. 최소 호출 예시
```python
from retrieval.service import RagService
from retrieval.errors import RagServiceError

svc = RagService()                      # 서버 시작 시 1번: 임베딩·Reranker 모델 로드(투자자 간 공유)
try:
    out = svc.get_context("안전마진은 어떻게 설명되나요?", "buffett",
                          options={"max_evidence_chars": 12000})   # 예산은 호출하는 쪽이 정함(생략하면 자르지 않음)
except RagServiceError as e:
    print(e.to_dict())                  # {"code": ..., "message": ..., "detail": {...}}
else:
    for ev in out["context_package"]["evidence"]:
        ev["evidence_id"], ev["info_type"], ev["source"]["title"], ev["text"]   # 프롬프트·인용은 이 구조로 직접 구성
```
실행 결과(2026-12-03, 노트북 CPU, 버핏): 모델 로드 28.2초(첫 로드), 인덱스 로드 0.1초, 질의 1건 25.6초(대부분 Reranker 30개 재정렬), 두 번째 질의 29.2초. (2026-12-04부터 4인 모두 기본 설정으로 호출 가능.)

## 3. 생성자 `RagService(...)`
| 인자 | 기본 | 의미 |
|---|---|---|
| `active_path` | `config/active_versions.json` | 활성 버전 파일 |
| `index_root` | `data/index` | 인덱스 상위 폴더(테스트용) |
| `embedder_factory`, `reranker_factory` | 실제 모델 | 테스트용 주입 |
| `allow_disabled` | `False` | `enabled=false` 투자자 허용 여부(서비스 전체 기본값) |
| `max_query_chars` | 1000 | 질문 길이 상한(임시값) |
| `doc_meta` | `documents.jsonl`을 요청마다 읽음 | 문서 메타 사전을 미리 넘기면 그것을 씀 |

- 생성 시 확인: 활성 인덱스들의 임베딩 모델·max_seq_length가 같아야 하고(`CONFIG_MISMATCH`), 고정 revision과 맞아야 함(`MODEL_REVISION_MISMATCH`).
- `svc.timings`(모델 로드 시간), `svc.load_counts()`(모델·인덱스 로드 횟수).

## 4. `get_context(question, persona_id, mode="general", options=None)`
| 인자 | 값 | 비고 |
|---|---|---|
| `question` | 문자열(앞뒤 공백 제거 후 1~1000자) | 비면 `EMPTY_QUERY`, 길면 `QUERY_TOO_LONG` |
| `persona_id` | `buffett`, `dalio`, `burry`, `wood`, `dennis`, `asness` — PC 로컬은 6인 모두 enabled(데니스·애스니스는 2026-12-05 추가, 학과 서버는 기존 4인 버전). 팀 내부 연동용, 결정 024. 카드 기본 노출은 사람 검수 또는 Claude AI 검수 노출 결정 카드만(5-2) | 그 밖은 `UNKNOWN_PERSONA` |
| `mode` | `"general"`만 지원 | 그 밖은 `UNSUPPORTED_MODE`. 당시 기준 질문은 `options.as_of`로 처리(아래) |
| `options` | 아래 표 | 생략하면 설정값 |

| `options` 키 | 기본 | 의미 |
|---|---|---|
| `k` | 5 (`context.top_k`) | 근거로 넘길 검색 결과 수 |
| `filter_mode` | `year+speaker_q` | `none`, `year`, `speaker`, `year+speaker`, `speaker_q`, `year+speaker_q`. 잘못된 값은 `ValueError`(RagServiceError 아님) |
| `rerank_top_n` | 30 | 재정렬 후보 수(Dense 상위 N) |
| `rerank` | `True` | `False`면 Dense 순위만(빠름, 품질 낮음) |
| `rerank_scores` | 없음 | 저장된 Reranker 점수(chunk_id → 점수)로 재정렬. 평가 재현용, 서비스에서는 쓰지 않음 |
| `allow_disabled` | 생성자 값 | 요청 단위로 `enabled=false` 투자자 허용 |
| `max_evidence_tokens` | 없음(자르지 않음) | 근거 블록 길이 합 상한(토큰 — 기본 `CharCounter` = 글자 수 ÷ 3.5, 모델 무관 추정) |
| `max_evidence_chars` | 없음(자르지 않음) | 근거 블록 길이 합 상한(글자 수) |
| `include_rendered` | `False` | `True`면 `rendered`에 근거 미리보기 문자열(지시문 없음, 디버그·참고용) |
| `include_cards` | `False` | `True`면 `cards`에 지식 카드 결과(결정 027·028). 원문 `results`·`context_package`는 바뀌지 않음 |
| `card_k` / `card_candidates` | `2` / `card_k` | 카드 수 / 카드 Dense 후보 수(카드 재정렬할 때) |
| `include_draft` | `False` | `True`면 검수 결정과 무관하게 draft 카드·주장 전부 허용(개발 평가용, 서비스에서 쓰지 않음). 기본은 사람 검수(`reviewed`) 또는 Claude AI 검수 노출 결정 카드 중 노출 가능한 주장이 있는 카드만(2026-12-05, 5-2) |
| `card_rerank` | `True` | 카드를 Reranker로 재정렬(사용 가능한 카드 전부가 후보). `False`면 Dense만(CPU 지연 절약, 정확도 낮음 — 결정 027) |
| `card_min_score` | `0.1` | 재정렬 점수가 이 값보다 낮은 카드는 빼므로, 관련 카드가 없는 질문에는 빈 슬롯. `None`이면 끔(잠정값, 결정 027) |
| `as_of` | 없음 | `"YYYY-MM-DD"`. 그 날짜에 아직 공개되지 않은 근거를 뺌(2026-12-05). 원문 근거: `known_from`(확인된 가장 이른 공개일, 없으면 회계연도 말 12-31, 어느 쪽이든 수집일보다 늦으면 수집일 — 결정 035)이 as_of 뒤면 제외. 카드 주장: `known_from`(적용 기간 끝·근거 원문 문서의 공개 시점·공시/기록 접수일 중 가장 늦은 날)이 as_of 뒤면 제외하고, 남은 주장이 없으면 카드도 제외. 결과는 반환 `as_of` 블록과 항목별 `as_of_status`(ok / date_unverified). 검색 순위 계산은 바뀌지 않고 걸러내기만 함 — 빠진 만큼 근거 수가 k보다 적을 수 있음 |
| `exclude_doc_ids` | `config/source_exclusions.json` 목록 | 원문 검색·발췌 후보에서 뺄 doc_id(2026-12-08 결정 041). 기본은 날짜 미확인 달리오 5분 에세이 1건. Dense 후보를 더 받아 제외 문서를 뺀 뒤 N개를 채우므로 재정렬 후보 수·상위 k는 그대로. 카드에는 적용하지 않음. `[]`이면 끔 |
| `context` | 없음 | 근거 묶음 설정 덮어쓰기(중복 정리 임계값 등). 이전 키 `model_context_tokens`·`answer_reserve_tokens`는 `ValueError` |

- 예산은 순위대로 근거 블록(머리줄 + 본문)을 넣다가 넘치면 그 근거부터 빼고 `dropped.budget`에 기록합니다. 실제 모델 토큰으로 세려면 Python에서 `build_context(..., counter=내 토크나이저 래퍼)`를 쓰거나, 호출하는 쪽에서 `evidence`를 받아 직접 자르면 됩니다.
- 현재 인덱스에서는 상위 5개 근거 합이 최대 약 9,100자라, 예산을 주지 않아도 근거 수는 5개 이하입니다(같은 문서 합치기·중복 합치기 후).

## 5. 반환 dict
| 필드 | 타입 | 의미 |
|---|---|---|
| `query` | str | 앞뒤 공백을 지운 질문 |
| `persona_id`, `mode` | str | 요청 값 |
| `index_run_id`, `chunk_run_id` | str | 사용한 활성 버전(로그·재현용) |
| `model_revisions` | dict | `{"embedding": {"name", "revision"}, "reranker": {"name", "revision"}}` |
| `retrieval` | dict | `filter_mode`, `filters`(예: `{"fiscal_years": [1987], "speakers": ["buffett"]}`), `k`, `rerank`(`on`, `top_n`, `score_source`: model/scores, `model`), `excluded_doc_ids`(적용한 제외 목록, 결정 041) |
| `results` | list | 검색 상위 k: `rank`, `chunk_id`, `doc_id`, `title`, `fiscal_year`, `speaker`, `char_start`, `char_end`, `dense_rank`, `dense_score`, `rerank_score` |
| `context_package` | dict | 근거 묶음(아래), schema `context_package/1.1` |
| `rendered` | str \| null | 기본 null. `include_rendered=True`면 `[근거]` 목록 + `[질문]`(지시문 없음, 형식 `evidence_preview_ko_v1`) |
| `cards` | list \| null | 기본 null. `include_cards=True`면 카드 결과 목록(아래 5-2) |
| `linked_cards` | dict \| null | `include_cards=True`일 때만(2026-12-05). `{evidence_id: [{card_id, title_ko, review_type, claim_ids, basis_labels}]}` — 그 근거 문단을 직접 인용하는 노출 카드. 카드 슬롯·순위와 무관한 참조 정보(재정렬 점수가 낮아 `cards`에 오르지 못한 관련 카드도 찾아갈 수 있음), 제외·비노출 주장은 가리키지 않음. `context_package`는 바뀌지 않음 |
| `as_of` | dict \| null | `options.as_of`를 줬을 때만 `{as_of, primary_dropped, primary_date_unverified, rule}`. `primary_dropped`는 날짜 때문에 뺀 원문 근거(doc_id·known_from) |
| `timings` | dict | `index_load_ms`(이미 로드됐으면 null), `retrieve_ms`, `context_ms`, `render_ms`(미리보기 없으면 null), `card_ms`(카드 요청 없으면 null), `total_ms` |

`context_package`
| 필드 | 의미 |
|---|---|
| `schema`, `persona_id`, `query`, `created_at` | 기본 정보 |
| `retrieval` | 위 retrieval + `index_run_id`, `n_results` |
| `query_analysis` | `years`(질문의 연도), `doc_years`, `comparative`(시기 비교형 여부) |
| `evidence` | 근거 목록(아래). 같은 문서의 겹치거나 맞닿은 Chunk는 합치고, 다른 문서의 거의 같은 문장은 합친 뒤 `also_in`에 남김(시기 비교형 질문이면 합치지 않음) |
| `dropped` | `merged_same_doc`, `merged_near_duplicate`, `budget`(호출자 예산으로 빠진 근거: chunk_id·rank·n_tokens·n_chars) |
| `budget` | `counter`, `chars_per_token`, `max_evidence_tokens`, `max_evidence_chars`, `evidence_tokens_used`, `evidence_chars_used`, `over_budget`, `measured_on` |
| `retrieval_confidence` | `level`(high ≥ 0.6 / medium ≥ 0.05 / low / not_available), `top_rerank_score` — **참고 지표, 차단 기준 아님** |
| `coverage` | `not_assessed`(기본) / `no_evidence`(결과 0건) |
| `notes` | 처리 메모 |

### 5-1. `evidence` 항목 — 구조화 필드 (v0.2 추가, 프롬프트 구성에 이 필드를 쓰세요)
| 필드 | 값 |
|---|---|
| `evidence_id` | `E1`, `E2` … 인용 ID |
| `doc_type` | 문서 종류(shareholder_letter·regulatory_filing·interview 등). 이전 `source_type`과 같은 값(2026-12-04, C6) |
| `evidence_kind` | `primary`(원문 Chunk). 카드는 `evidence`가 아니라 별도 `cards` 슬롯에 `knowledge_card`로 담김(5-2) |
| `info_type` | 아래 규칙 표. 답변에서 "누구의 무엇"으로 소개할지 정하는 값 |
| `source` | `{title, doc_type, url, publisher_key, publisher, author, content_origin}` — publisher는 `usage_terms.json` 출처 라벨(예: SEC EDGAR, berkshirehathaway.com) |
| `date_info` | `{published_at, published_at_status, available[], document[], covers_period[]}` — 모두 **verified만**. `available`: 공개 계열(original_published·republished·platform_posted·filed, 내용 일치가 확인되지 않은 사본 날짜 제외), `document`: 서명일·작성일(공개일 아님), `covers_period`: 글이 다루는 과거 시점(공개일 아님) |
| `known_from`, `known_from_kind` | (2026-12-07, 결정 035) 이 문서가 공개될 수 있었던 가장 이른 날짜와 그 종류 — `date_info`와 **별도 필드**(추정값을 확인된 날짜에 섞지 않음). `verified`: 확인된 공개 계열 날짜 중 가장 이른 날(연도·월만 있으면 그 기간의 끝) / `fiscal_year_end`: 확인된 날짜가 없어 회계연도 말 12-31 / `retrieved_at`: 위 날짜가 수집일보다 늦어 수집일, 또는 수시 개정 문서의 수집 판본 날짜 / `estimated`: 날짜가 전혀 없는 고정 문서를 본문 단서로 추정(2026-12-08 결정 035 보완, `data/manifest/known_from_estimates.json`) / `date_unverified`: 날짜 없음(`known_from` null). `as_of` 판단이 이 값을 쓴다 |
| `attribution_info` | `{speaker, attribution, on_behalf_of, author_role}` |
| `verification` | `{evidence_kind, date_status, usage_internal_rag, usage_checked_at, availability, usage_scope}` — `usage_scope`(2026-12-05)는 `{body_storage, screen_excerpt, external_llm, fine_tuning}` 상태(allowed·restricted·excluded·unclear·not_reviewed, 12절).  `date_status`는 공개일 확인 상태(verified/unverified/null), `usage_internal_rag`는 이용 조건 '팀 내부 RAG' 단계 상태(allowed·restricted·unclear·not_reviewed, 기록 없으면 not_recorded), `availability`는 같은 파일 `access.availability`(공개 접근 가능성, 기록 없으면 not_recorded). **접근 가능 여부와 이용 허가 여부는 다른 개념** |
| `text`, `char_start`, `char_end`, `extract_hash`, `chunk_id`, `chunk_ids`, `doc_id` | 원문 발췌와 위치(추출 텍스트의 구간 그대로). 녹취·인터뷰 중 `questions_as_context` 규칙을 쓴 문서(달리오 5건·우드 6건)는 진행자 질문이 검색 결과로 나오지 않고 답변 Chunk의 검색 입력 머리말로만 쓰임 — 근거 `text`에는 질문이 들어 있지 않으므로 질문 맥락이 필요하면 `doc_id`·`char_start`로 추출 원문 앞부분을 참조(추출기 가이드 13절) |
| `rank`, `dense_rank`, `rerank_score`, `n_tokens`, `also_in` | 순위·점수·길이 추정·같은 내용이 있는 다른 문서 |

`info_type` 규칙(상수는 `retrieval/evidence_types.py` 한 곳, 투자자별 분기 없음, 향후 카드 `claim_basis`와 맞출 기준)
| 조건(위에서부터) | `info_type` |
|---|---|
| `doc_type == regulatory_filing`(13D 등 공시) | `regulatory_filing` — 본인 명의여도 법정 서식 기재 사항으로 소개(본인 여부는 `attribution_info`) |
| `doc_type == research_paper`(공저 학술 논문, 2026-12-05) | `coauthored_research` — 투자자가 공저자여도 단독 발언이 아니라 논문 내용으로 소개. 논문의 백테스트 수치는 실제 운용 성과가 아님 |
| attribution `self` | `investor_statement` |
| attribution `institution` | `institutional_view` |
| attribution `other_person` | `other_person_statement`(화자는 `attribution_info.speaker`) |
| attribution `interviewer` | `interviewer_question` |
| attribution `third_party` | `third_party_material` |
| 그 밖 | `unknown` |

### 5-2. `cards` 항목 — 지식 카드 (2026-12-04, 결정 027·028)
| 필드 | 값 |
|---|---|
| `evidence_kind` | `knowledge_card` |
| `rank`, `card_id`, `persona_id`, `card_type`, `title_ko` | 카드 기본 정보 |
| `review_type` | 항상 `ai_claude` — 카드 파일의 카드는 모두 Claude AI 검수(2026-12-05 팀 위임)를 통과한 것이고 사람 검수 카드는 없음(2026-12-07 결정 033). 화면·답변에서 "Claude AI 검수"로 표시할 때 사용 |
| `summary_ko` | 팀이 쓴 요약. 카드에 요약이 없거나(3장) as_of로 빠진 주장이 있으면 `null`(요약이 빠진 주장 내용을 담을 수 있으므로) |
| `claims` | `{claim_id, text_ko, claim_basis, support_status, basis_label}` — 카드의 주장 전부(모두 검수 통과, support_status는 supported·partial). `include_draft`는 효과 없음(호환용). `basis_label`은 학습자용 근거 성격 표시(투자자 직접 발언 / 기관 공식 자료 / 공시·기록으로 확인된 행동 / 다른 인물·언론·제3자 자료(투자자 발언 아님) / 팀·AI 종합 해석 등). **`claim_basis`가 investor_statement 이외(팀 추론·외부 해석 등)면 답변에서 투자자 본인 말로 소개하지 않음**. 2026-12-05 추가: `sources`(주장 근거 출처 목록 — 원문은 `{kind: primary, doc_id, char_start, char_end}`(발췌는 `linked_primary`에만), 등록 자료는 `{kind: secondary, source_id, title, url, content_kind, available_from, filing, locator}`, 공시면 `filing = {form, filed, period_of_report, accession, url}`), `known_from`(이 주장을 알 수 있게 된 날, 위 as_of 규칙), as_of를 줬을 때 `as_of_status` |
| `linked_primary` | 노출된 주장이 가리키는 원문 구간 `{doc_id, char_start, char_end, quote, claim_ids, chunk_ids}` — `chunk_ids`는 그 구간과 겹치는 활성 원문 인덱스 Chunk(검색이 아니라 카드 참조를 그대로 따라감) |
| `dense_rank`, `dense_score`, `rerank_score` | 카드 검색 점수(재정렬 안 하면 `rerank_score` null) |

2026-12-07(결정 033): Claude AI 검수에서 노출하지 않기로 한 카드(제외·폐기 17장)와 주장은 카드 파일에서 지웠습니다(이력은 Git). 카드 안에는 검수 기록을 두지 않고, 검수 통과 당시 카드 내용 지문을 `tests/fixtures/card_fingerprints.json`에 둡니다 — 카드를 고치면 `tests/test_cards.py`가 실패하므로 다시 검수한 뒤 `python -m knowledge.validate --persona all --record-review`로 지문을 갱신합니다. 카드 형식은 `knowledge/schema.py` 머리말.

카드 인덱스는 `config/active_versions.json`의 `knowledge` 블록에 적힌 폴더(`data/index/{투자자}/knowledge/cards_*`)만 쓰고, 불러올 때 카드 파일 sha256을 다시 확인합니다(카드를 고친 뒤 `python -m knowledge.index --persona all --activate`로 다시 만들지 않으면 `INDEX_MISMATCH`).

이전 필드(호환용으로 그대로 유지): `title`, `url`, `source_type`(= `doc_type`, 폐기 예정 별칭), `fiscal_year`, `published_at`, `published_at_status`, `dates`, `original_published_at`, `republished_at`, `date_status`, `content_origin`, `speaker`, `attribution`, `on_behalf_of`, `author_role`. 새 연동은 5-1 구조화 필드를 쓰는 것을 권장합니다.

현재 데이터 기준 날짜 상태: 버핏은 2014·2023 서한만 확인된 공개일이 있고 나머지는 `published_at` null, 달리오 11/12·버리 2/5 문서에 확인된 날짜가 있습니다(결정 025 3절).

## 6. 오류 (`retrieval.errors`, 모두 `RagServiceError` 하위, `to_dict()` → `{code, message, detail}`)
| code | 예외 | 언제 | 권장 처리 |
|---|---|---|---|
| `UNKNOWN_PERSONA` | UnknownPersonaError | 설정에 없는 투자자 | 400 |
| `PERSONA_DISABLED` | PersonaDisabledError | enabled=false 투자자(allow_disabled 없이) | 403/400 |
| `EMPTY_QUERY`, `QUERY_TOO_LONG`, `UNSUPPORTED_MODE` | InvalidQueryError | 입력 오류 | 400 |
| `ACTIVE_CONFIG_MISSING` | ActiveVersionError | active_versions.json 없음 | 서버 설정 오류(500) |
| `ACTIVE_VERSION_MISSING` | ActiveVersionError | 투자자 활성 버전 없음(예: wood), 모델 revision 미고정 | 500/503 |
| `INDEX_NOT_FOUND` | ActiveVersionError | 활성 인덱스 폴더 없음 | 500 — 데이터 번들 확인 |
| `INDEX_MISMATCH` | ActiveVersionError | 인덱스 sha256·행 수·run id가 기록과 다름 | 500 — 번들 손상·버전 불일치 |
| `MODEL_REVISION_MISMATCH`, `CONFIG_MISMATCH` | ActiveVersionError | 모델 커밋·설정 불일치(주로 생성 시) | 서버 시작 실패로 처리 |
| (코드 없음) | `ValueError` | 잘못된 `filter_mode`, 이전 예산 키(`model_context_tokens` 등) | 호출 코드 수정(개발 단계 오류) |

## 7. 성능·동시성
- 측정값(노트북 CPU, GPU 미측정): 모델 로드 약 28초(1회), 질의당 약 25~30초(대부분 Reranker 30개 재정렬). `rerank=False`면 빠르지만 검색 품질 기준(평가)이 달라짐 — 서비스 기본은 재정렬 켬.
- 학과 서버 GPU0(2026-12-08, 결정 040): `get_prompt_context` 질문당 중앙값 약 0.9초(최대 1.3초), 시작 약 6.5초. v0.5(결정 042)부터 임베딩도 GPU에서 계산.
- 스레드: 한 프로세스에서 `RagService` 1개를 여러 스레드가 공유할 수 있음. 모델 추론 구간은 `threading.Lock` 하나로 **직렬 처리**, 인덱스 로드는 별도 lock(투자자별 1회). 멀티 프로세스는 프로세스마다 모델을 따로 로드합니다(메모리 미측정).

## 8. 답변 정책과 표현 가이드 (프롬프트 작성 참고용)
프롬프트 작성·조합은 생성(LLM 연동) 담당입니다. 이 절은 RAG 출력 필드를 답변에서 어떻게 다루면 정책에 맞는지 정리한 **참고 자료**이며, RAG 모듈은 지시문을 만들지 않습니다(이전 `SYSTEM_KO` 규칙 1~6의 내용은 아래 정책에 포함).

공통 답변 정책 P1~P8 (합의됨)
- P1 직접 근거가 있으면 근거 번호·문서·시점과 함께 말한다.
- P2 근거가 일부만 있으면 없는 부분은 "자료에서 확인하지 못했다"고 말한다.
- P3 근거를 넘어선 적용은 추론임을 밝히고, 어느 근거에서 출발했는지 표시한다.
- P4 근거가 없으면 단정하지 않는다("현재 검색된 자료에서 확인하지 못했어요").
- P5 시점·맥락이 다른 근거는 나눠 제시하고(견해가 바뀌었을 수 있음), 회고 자료는 회고로 표시한다.
- P6 추론·해석을 투자자 본인 견해처럼 쓰지 않는다.
- P7 검색 근거 밖 지식은 출처가 확인된 사실처럼 쓰지 않는다.
- P8 교육적 재구성: 서비스가 교육 목적으로 정리·재구성한 내용은 재구성임을 밝힌다.
- P9 답변 어조는 **팀 결정 사항**(미정).
- 공통 금지: 특정 종목·자산의 매수·매도 권유, 목표가 제시, 수익률 보장. 그런 질문에는 판단 기준을 교육적으로만 설명.
- 날짜: `date_info.published_at`이 null이면 공개일을 쓰지 않는다. 서명일(`document`)·회고 대상 시점(`covers_period`)을 공개일로 쓰지 않는다.
- `retrieval_confidence`가 low여도 근거를 막지 않는다(참고 지표). 근거가 질문과 맞는지는 생성 단계에서 확인.

정보 성격별 자연스러운 표현 예시 (주장의 성격을 실제보다 높이지 않기 — 추론을 사실로, 해석을 본인 발언으로 올려 말하지 않음)
| 정보 성격 | 해당 필드(현재 / 예정) | 표현 예시 |
|---|---|---|
| 투자자 본인 발언 | `info_type: investor_statement` | "버핏은 주주서한에서 …를 설명했어요 [E1]" |
| 기관 견해 | `institutional_view` | "브리지워터는 이 자료에서 …라는 입장을 밝혔어요 [E2]" |
| 다른 인물의 발언 | `other_person_statement` | "멍거는 …라고 말했어요 [E3]" (투자자 본인 말로 바꾸지 않음) |
| 공시 기재 사항 | `regulatory_filing` | "2020년 13D 공시에는 …가 기재돼 있어요 [E1]" |
| 공저 논문 내용 | `coauthored_research` | "애스니스가 공저한 2013년 논문은 과거 데이터 검증(백테스트)에서 …를 보고했어요 [E2]" (실제 펀드 성과로 바꾸지 않음) |
| 관찰된 사실(행동·사례) | 카드 claim(예정) | "과거 사례에서는 …을 확인할 수 있어요" |
| 대중적으로 알려진 스타일 | 카드 claim(예정) | "…로 잘 알려져 있어요" |
| 외부 해석 | 카드 claim(예정) | "여러 분석에서는 …로 설명해요" |
| 팀 추론 | 카드 claim(예정) | "이 관점을 적용해 보면 …을 살펴볼 수 있어요" |
| 교육적 재구성(P8) | 서비스 구성 | "우리 서비스에서는 …로 구성했어요" |

## 9. `rag_search` 도구 — RagService 기반 제안(미확정, 코드 없음)
기존 챗봇 도구 코드와의 호환은 전제하지 않습니다. RagService 출력을 그대로 쓰는 깨끗한 형식을 제안합니다. 실제 형식은 팀 합의 후 정합니다.

입력: `query`(필수) → `question`, `persona_id`(필수), `mode`(선택, 지금은 `general`), `max_evidence_chars`(선택).

출력(제안)
```json
{
  "evidence": [
    {"evidence_id": "E1", "evidence_kind": "primary", "info_type": "investor_statement",
     "text": "…원문 발췌…",
     "source": {"title": "2014 Letter to the Shareholders of Berkshire Hathaway Inc.", "doc_type": "shareholder_letter",
                "url": "https://www.berkshirehathaway.com/letters/2014ltr.pdf", "publisher": "berkshirehathaway.com …"},
     "date_info": {"published_at": "2015-02-28", "published_at_status": "verified", "covers_period": []},
     "attribution_info": {"speaker": "buffett", "attribution": "self", "on_behalf_of": null, "author_role": null},
     "verification": {"date_status": "verified", "usage_internal_rag": "unclear"}}
  ],
  "retrieval_confidence": "high | medium | low",
  "index_run_id": "…",
  "error": null
}
```
- 프롬프트 문자열은 도구가 만들지 않습니다. 프롬프트 쪽이 `evidence`로 근거 블록·인용 표기를 직접 구성합니다(디버그용 미리보기는 `include_rendered`).
- 답변 속 [E1]이 `evidence`에 있는지 확인하는 인용 검사에 `evidence_id`를 그대로 쓸 수 있습니다.
- 오류는 `error: {code, message}`로 넘기고 챗봇이 사용자 문구로 바꿉니다.
- 카드 ID로 직접 조회하는 기능은 카드 스키마가 정해진 뒤 검토합니다.

## 10. 검증과 평가 범위
- 단위 테스트: `tests/test_service.py`(모델 1회 로드, 직접 retrieve와 같은 결과, 오류 코드, 호출자 예산·미리보기 옵션), `tests/test_context.py`, `tests/test_evidence_types.py`(info_type 규칙, 날짜 분리, 이용 조건 연결).
- 기준선 `baseline/20261203/`: 9문항(투자자별 3) 상위 5·점수, 평가 6종 지표. 2026-12-04 모델 독립화·구조화 필드 추가 후에도 동일(결정 026).
- **평가 범위 주의**: 지금까지의 검색 평가·실험(dev v8, 달리오·버리 dev·coverage 세트, baseline)은 **원문(primary) 검색의 회귀 기준선**입니다. 원문 + 지식 카드를 합친 새 RAG 전체의 성능 근거가 아닙니다.
- 앞으로의 평가는 **원문 검색 / 카드 검색 / 통합 검색**을 나눠 측정하고, 투자자별과 전체를 함께 보고합니다. 기존 평가셋과 기준선은 그대로 두고, 카드 평가는 별도 세트로 만듭니다. 목표 수치는 측정 후 정합니다.

## 11. 확장성 메모 — 퀀트형 투자자(데니스·애스니스) (메모만, 코드 분기 없음)
- **투자자 추가 절차(코드 변경 없음)**: ① 자료 수집·추출 규칙(`data/manifest/{id}_manifest.json`·`{id}_extract_rules.json`) → 추출·Chunk·인덱스 생성 ② `config/personas.json`에 투자자 항목(`primary_speaker`·이름·`enabled`) 추가 ③ `config/active_versions.json`에 활성 `chunk_run`·`index_run`(sha256·행 수) 등록. 이후 `get_context(…, persona_id="{id}")`로 바로 호출됩니다. 등록되지 않은 id는 `UNKNOWN_PERSONA`, `enabled=false`는 `PERSONA_DISABLED`(테스트 `test_errors`·`test_four_personas_default_and_generation_free`).
- 최종 RAG 대상은 6인(버핏·달리오·버리·우드, 이후 리처드 데니스·클리프 애스니스)입니다. 5절 필드는 특정 투자자를 가정하지 않습니다.
- **2026-12-05 적용**: 위 절차대로 `persona_id="dennis"`(원문 4건·135 Chunk·카드 10장)·`"asness"`(원문 5건·902 Chunk·카드 9장)를 등록했습니다(코드 분기 없음, 모델·검색 설정 동일, 카드는 Claude AI 검수·review_status draft). 바뀐 공통 규칙은 둘: ① `doc_type research_paper` → `info_type coauthored_research`, 카드 `claim_basis coauthored_research`(공저 논문 근거만 지지) ② 카드 `external_interpretation`은 참가자 정리 문서처럼 `other_person_statement`·`third_party_material` 원문으로도 지지(데니스 터틀 규칙). 데니스는 본인 원문이 2005년 인터뷰 발췌뿐이라 터틀 규칙(N·20/55일 돌파·2% 위험 등)은 모두 **참가자(Curtis Faith) 정리**(`other_person_statement`)로 나오고 데니스 본인 발언으로 쓰면 안 됩니다. 결정 029.
- 데니스(규칙 기반 추세추종)·애스니스(팩터 투자)의 지식은 "규칙·팩터 정의·백테스트 결과·사례"가 중심입니다. 원문 근거로는 같은 구조로 들어갑니다: 본인 글·강연은 `investor_statement`, AQR 등 회사 명의 연구는 `institutional_view`, 제3자 책·기사(예: 터틀 규칙 전언)는 `third_party_material`/`other_person_statement`.
- 차이가 나는 부분은 카드 쪽입니다: 규칙(`rule`)·팩터(`factor`) 유형과 수치·기간 같은 정량 항목, 백테스트의 기간·출처 표시가 필요할 수 있습니다. 카드 스키마 협의 때 반영할 항목이며, 원문 근거 필드는 바꾸지 않아도 됩니다.
- 관찰: 백테스트·성과 수치는 "관찰된 사실"이지만 출처(본인 논문 / 제3자 재현)를 반드시 구분해야 하므로 `source.author`·`publisher`가 중요합니다.

## 12. LLM 연동 인계 — PC 6인 버전 (2026-12-05)
### 12-1. 버전
| 항목 | 값 |
|---|---|
| 모델 | `BAAI/bge-m3` `5617a9f6…`, `BAAI/bge-reranker-v2-m3` `953dc6f6…`(1절) — 답변 생성 LLM 아님 |
| 원문 인덱스(`config/active_versions.json` → `personas`) | buffett `index_20261202T154739` · dalio `index_20261204T163802` · burry `index_20261204T100311` · wood `index_20261204T181948` · dennis `index_20261205T153141` · asness `index_20261205T154010` |
| 카드 인덱스(`knowledge`) | buffett `cards_20261205T182501`(노출 20장) · dalio `cards_20261205T182552`(20/23) · burry `cards_20261205T182700`(29/33) · wood `cards_20261205T182738`(23/33) · dennis `cards_20261205T154519`(10) · asness `cards_20261205T154529`(9) — 괄호는 기본 경로 노출 카드/전체(제외·폐기 포함) |
| 검색 설정 | 6인 같음: `filter_mode year+speaker_q`, Dense 상위 30 → Reranker → 상위 5, 카드 상위 2·점수 하한 0.1 |
| 학과 서버 | 기존 4인 버전(데니스·애스니스, 12-05 카드 결정·as_of 미반영) |

### 12-2. 실제 호출 예시 (서비스 기본 경로 + 카드)
```python
from retrieval.service import RagService
svc = RagService()                                   # 서버 시작 시 1번
out = svc.get_context("버리의 테슬라 풋옵션은 몇 주였고, 13F에서 보통주와 어떻게 구분되나요?", "burry",
                      options={"include_cards": True})                  # 당시 기준 질문이면 "as_of": "2021-04-30" 추가
ctx   = out["context_package"]            # 원문 근거 5개 이하(evidence) + retrieval_confidence
cards = out["cards"]                      # 노출 카드 0~2장(claims·sources·known_from·linked_primary)
```
2026-12-05 PC(CPU) 실행 12문항 결과(원문 발췌는 문서에 싣지 않음). 질의 1건 29~143초(카드 재정렬 포함, CPU 경합 시 길어짐). 제외·비노출 주장 누출 0.
| # | 투자자 | 질문 요지 | 반환 확인 |
|---|---|---|---|
| F01 | 버핏 | 집중 투자를 해도 된다고 본 이유 | 서한 1984·2020·1993(본인 발언) + 카드 `philosophy.long_term_holding`(본인 발언 4 · 팀 해석 1, 주장별 표시) |
| F02 | 버핏 | 2020년 BAC 주식을 늘렸나 | 카드 `case.year_end_holdings_2019_2021` c1(주주서한 연말 보유 표: 947,760,000 → 1,032,852,006주, 출처 2019·2020 서한) |
| F03 | 달리오 | 코로나 급락 손실 이유 | 원문 인터뷰만, 카드 없음(보도 기준 수치 카드 `failure.covid_2020`은 이번 버전 제외) |
| F04 | 버리 | 테슬라 풋 수량, 13F에서 보통주와 구분 | 카드 `case.option_rows_13f`(13F-HR 2021-03-31 분기, 접수 2021-05-17, 접수번호 0001567619-21-010281, Put/Call/보통주 행 구분) + `case.tesla_put_2021` |
| F05 | 버리 | 테슬라 풋 수익·매수 이유 | 13F 기록 주장만(평가액은 기초주식 기준 표기, 실현 손익 아님). 수익·동기 주장 없음 |
| F06 | 버리 | 2021-04-30 기준 테슬라 포지션 공개 여부 (`as_of`) | 테슬라 카드 모두 빠짐(13F 접수 2021-05-17 > as_of). 원문 근거만 |
| F07 | 버리 | Scion 운용 종료 이유 | 카드 `case.scion_deregistration_2025` c1만(IAPD: SEC 등록 종료 2025-11-10). 청산·사유·뉴스레터 주장은 비노출 |
| F08 | 우드 | 2022년 줌 매수 주식 수 | 원문만, 카드 없음(특정일 매매 카드는 이번 버전 제외) |
| F09 | 우드 | ARK 실제 연간 수익률 | 수익률 근거 없음. 카드 `criterion.five_year_valuation`(5년 관점 발언)만 |
| F10 | 데니스 | 20·55일 돌파 규칙은 데니스가 직접 말했나 | 근거 `other_person_statement`·화자 `curtis_faith`, 위키 `third_party_material`. 규칙 카드 2장 모든 주장 `external_interpretation`(투자자 발언 아님) |
| F11 | 애스니스 | 가치·모멘텀 샤프 비율이 실제 수익률인가 | 근거 `coauthored_research`, 카드 주장 `coauthored_research`(백테스트, 실제 성과 아님) |
| F12 | 애스니스 | AQR 2022 실제 수익률 | 수익률 주장 없음(카드 `process.enduring_drawdowns`의 펀드 수익 주장 c5는 원문 미확인으로 비노출) |

### 12-3. 반환 예시 (구조만, `…`은 생략한 원문)
```json
{"persona_id": "burry", "index_run_id": "index_20261204T100311",
 "model_revisions": {"embedding": {"name": "BAAI/bge-m3", "revision": "5617a9f6…"}, "reranker": {"name": "BAAI/bge-reranker-v2-m3", "revision": "953dc6f6…"}},
 "context_package": {"retrieval_confidence": {"level": "low", "top_rerank_score": "…"},
   "evidence": [{"evidence_id": "E1", "doc_id": "burry_column_msn_20010328", "info_type": "investor_statement",
                 "attribution_info": {"speaker": "burry", "attribution": "self"}, "date_info": {"published_at": "2001-03-28"},
                 "verification": {"usage_internal_rag": "unclear", "usage_scope": {"body_storage": "unclear", "screen_excerpt": "unclear", "external_llm": "unclear", "fine_tuning": "not_reviewed"}},
                 "text": "…"}]},
 "cards": [{"card_id": "burry.case.option_rows_13f", "review_type": "ai_claude",
   "summary_ko": "…",
   "claims": [{"claim_id": "c1", "claim_basis": "observed_action", "basis_label": "공시·기록으로 확인된 행동(동기 미포함)", "text_ko": "…",
               "known_from": "2021-05-17",
               "sources": [{"kind": "secondary", "source_id": "burry_sec_13f_2021q1", "content_kind": "regulatory_filing",
                            "filing": {"form": "13F-HR", "filed": "2021-05-17", "period_of_report": "2021-03-31", "accession": "0001567619-21-010281"},
                            "locator": "…"}]}],
   "linked_primary": []}],
 "as_of": null}
```

### 12-4. 근거가 부족할 때
- RAG는 항상 상위 근거를 돌려줍니다(관련 없어도 0건이 아님). 판단 신호: `retrieval_confidence.level`(low면 질문과 거리가 먼 문단일 가능성 큼, 차단 기준 아님), `cards`가 빈 목록(점수 하한 0.1 미달 또는 제외 카드뿐), `coverage = no_evidence`(결과 0건).
- **수익률·실현 손익·매매 동기·특정일 매매**: 현재 노출 근거에 없음. 13F는 분기 말 보유 기록(접수일 기준 공개)일 뿐 거래일·동기·실현 손익을 알 수 없고, 평가액은 기초주식 기준 표기입니다. 이런 질문에는 "자료로 확인되지 않음"으로 답하고 수치를 만들지 않아야 합니다.
- 투자자 발언이 아닌 근거(`info_type` ≠ investor_statement, 카드 `claim_basis` ≠ investor_statement)는 화자·성격을 밝혀 소개(8절).
- 당시 기준 질문은 `as_of`를 넘기면 그 날짜 뒤에 공개된 공시·문서가 빠집니다. 공개일이 확인되지 않은 원문은 회계연도 끝을 하한으로 씁니다(실제 공개는 더 늦을 수 있음 — 예: 버핏 서한은 다음 해 2~3월). 연도만 있는 날짜는 그해 말로 보되 수집일보다 늦지 않게 합니다(결정 035, 근거별 `known_from`).

### 12-5. 이용 범위 (`data/manifest/usage_terms.json` → 문서별 `use_scope`, 근거마다 `verification.usage_scope`)
| 항목 | 6인 168개 문서 상태 |
|---|---|
| 본문 저장 `body_storage` | 허용 2(버리 SEC 공시) · 미확인 122 · 제한 41 · 검토 전 3 |
| 화면 발췌 `screen_excerpt` | 미확인 122 · 제한 43 · 검토 전 3 (허용 0) |
| 외부 LLM 전송 `external_llm` | 미확인 110 · 제한 55 · 검토 전 3 (허용 0) |
| 파인튜닝 `fine_tuning` | 검토 전 113 · 제한 54 · 제외 1(데니스 인터뷰) (허용 0) |
- **프로젝트 정책(결정 034, RAG 담당 2026-12-07): 이번 학내 비상업 프로젝트에서는 외부 LLM(Gemini) API로 원문 발췌·카드를 보내는 것을 전부 허용하고, 공개 서비스 전에 다시 검토합니다.** 아래 문서별 `external_llm` 상태는 공개 전 재검토용 기록으로 그대로 둡니다(바꾸지 않음). 챗봇 쪽은 환경 변수 `PERSONA_RAG_EXTERNAL_LLM`으로 같은 정책을 맞춥니다.
- 문서별 기록 기준으로는 외부(제3자) LLM API로 원문을 보내도 된다고 확인된 자료는 없습니다. 팀 서버에서 직접 실행하는 모델(EXAONE 등)에 넣는 것은 팀 내부 RAG(`internal_rag`) 판단을 따릅니다. 화면에는 짧은 발췌 + 출처 표기만 쓰고 긴 인용·전문 재현은 하지 않습니다.
- 위 예시와 이 문서에는 원문 텍스트를 싣지 않았습니다. `data/review`·런타임 번들도 원문 발췌를 담고 있으므로 외부에 올리지 않습니다.

## 13. 프롬프트용 근거 형식 — `retrieval/prompt_evidence.py` (2026-12-07, 결정 032)
목적: `get_context(..., {"include_cards": True})` 결과를 **근거 하나 = 짧은 묶음**(카드 요약 · 원문 핵심 인용 1~2개 · 근거 성격 · 검수 표시 · 출처)으로 바꿔, LLM 연동 쪽이 근거 성격을 잃지 않고 프롬프트에 넣게 한다. 검색·카드 선정·`get_context` 기본 반환은 바꾸지 않는다(형식 변환만). **프롬프트 지시문은 만들지 않는다**(연동 담당 몫, 8절 정책 참고).

```python
from retrieval.service import RagService
from retrieval.prompt_evidence import to_prompt_evidence, to_text
out = svc.get_context(question, persona_id, options={"include_cards": True})   # as_of 필요하면 함께
pe  = to_prompt_evidence(out)                       # quote_policy 기본 all(결정 034)
blk = to_text(pe, max_tokens=1500)                  # {"text", "included", "skipped", "est_tokens"} — 예시 직렬화
```

### 13-1. 반환 구조
`{"investor", "investor_name", "query", "as_of", "quote_policy", "retrieval_confidence", "items": [...], "omitted": [...], "counts": {cards, sources, card_quotes, omitted}}`

카드 항목(`kind: "card"`, `evidence_id` = `K{순위}`)
| 필드 | 값 |
|---|---|
| `card_id`, `title`, `investor` | 카드 기본 정보(노출 카드만 — get_context가 돌려준 것 그대로) |
| `review` | `{type: ai_claude, label: "Claude AI 검수"}` — 사실대로(6인 카드는 모두 Claude AI 검수, 사람 검수 없음) |
| `summary`, `summary_note` | 팀이 쓴 한국어 요약(카드 결과의 `summary_ko`, 없으면 null). **투자자 원문 아님** |
| `claims[]` | `{claim_id, text, basis, basis_label, known_from, as_of_status?}` — 노출 주장만, 주장별 근거 성격 유지 |
| `basis`, `basis_labels`, `investor_statement_only` | 카드 주장 근거 성격 모음, 모두 본인 발언이면 true |
| `key_quotes[]` (최대 `max_quotes`=2) | `{text, doc_id, title, date, date_kind, claim_ids, basis, basis_label, attribution, external_llm}` — `linked_primary` 원문 구간 그대로(다듬지 않음), 문장 경계에서 `quote_max_chars`(200)로 자름. 고르는 순서: 본인 발언 주장 → 나머지(카드에 적힌 순서) |
| `sources[]` | 원문 `{kind: primary, doc_id, title, date, date_kind, url, author, external_llm}` / 등록 자료 `{kind: secondary, source_id, title, date(접수일·공개 시점), url, content_kind}` |

원문 항목(`kind: "source"`, `evidence_id` = 근거 패키지의 `E{n}`)
| 필드 | 값 |
|---|---|
| `doc_id`, `title`, `basis`(= `info_type`), `basis_label` | 아래 13-2 표 |
| `attribution` | "누구의 무엇" 한 줄. 본인 발언이면 "리처드 데니스 본인 발언", 아니면 라벨 + 화자·작성자 + "… 본인 발언으로 소개하지 않음" |
| `excerpt` | 원문 발췌(문장 경계, `excerpt_max_chars`=300). 앞쪽 문장부터 — 질문과 가장 맞는 문장을 고르지는 않음 |
| `source` | `{title, date, date_kind(published_at \| fiscal_year), url, author, publisher, doc_type}` |
| `external_llm`, `as_of_status`, `linked_card_ids`, `rerank_score` | 이용 조건 상태, as_of 판정, 이 문단을 인용하는 노출 카드 |

`omitted[]`: quote_policy로 뺀 인용·원문 `{ref, kind(card_quote \| source), doc_id, external_llm, reason}`(본문 없음).

#### 요약 전용 모드 `card_detail="summary"` (2026-12-07, 결정 036)
카드 투입 방식은 **임베딩 상위 5장의 요약**으로 정했다(`get_context` 옵션 `{"include_cards": True, "card_k": 5, "card_rerank": False}` + `to_prompt_evidence(out, card_detail="summary")`).
카드 항목은 `title`, `summary`(검수된 팀 요약 — 요약이 없거나 as_of로 숨겨지면 노출 주장 문장을 이어 붙임, `summary_source`: team_summary | claims), `basis_labels`, `basis_counts`(노출 주장의 근거 성격별 개수, 많은 순), `basis_summary`, `investor_name`, `review`만 남고 `claims`·`key_quotes`·`sources`는 빈 목록이다. `item_text`는 3줄: `[K1] 지식 카드 · 워런 버핏 · Claude AI 검수 · 제목` / `요약(팀 정리): …`(또는 `주장(팀 정리): …`) / `근거 성격: …`(라벨 나열). 개수 표시(`basis_summary`)는 데이터로만 남기고 글에는 넣지 않는다(토큰 대비 효과가 작음, 결정 040).

**챗봇용 한 번 호출 — `get_prompt_context(svc, query, persona_id, as_of=None, n_sources=3, excerpt_chars=300, card_k=5, excerpt_mode="focus", max_tokens=None)`(결정 040)**: get_context(원문 N30 재정렬 + 카드 임베딩 상위 5장) → 요약 전용 근거 → 줄글. 반환 `text`(프롬프트에 그대로), `est_tokens`, `included`·`skipped`, `prompt_evidence`, `as_of`, `retrieval_confidence`, `timings`, `context_package`(get_context 원 결과 — 챗봇 서버가 기존 `evidence` 응답을 그대로 유지하고 `text`를 새 필드로 더할 때 씀, 검색은 1회). 원문 발췌는 기본으로 질문과 가까운 문장 중심(`focus_excerpt`, 같은 bge-m3로 문장 유사도)이며, 앞부분 300자 발췌는 정답 문장을 거의 담지 못했다(mix 원문 정답 포함 4% → 33%). 기본 조합의 질문당 근거 토큰은 약 820~880이다.
- 재정렬을 거치지 않으므로 점수 하한(0.1)으로 카드가 0장이 되지 않는다. 관련 없는 카드가 섞일 수 있어, 프롬프트에서 "질문과 관련 있는 카드만 쓰기"를 지시해야 한다.
- 원문 항목(`kind: source`)에 `known_from`·`known_from_kind`(결정 035)가 들어간다.

### 13-2. 근거 성격 라벨 (코드 한 곳: 카드 = `knowledge.index.BASIS_LABELS`, 원문 = `prompt_evidence.INFO_TYPE_LABELS`)
| 코드 | 라벨 | 쓰는 곳 |
|---|---|---|
| `investor_statement` | 투자자 직접 발언 | 카드·원문 |
| `institutional_view` | 투자자가 이끄는 기관의 공식 자료 | 카드·원문 |
| `coauthored_research` | 투자자가 공저한 논문 내용(단독 발언 아님·백테스트는 실제 성과 아님) | 카드·원문 |
| `observed_action` | 공시·기록으로 확인된 행동(동기 미포함) | 카드 |
| `external_interpretation` | 다른 인물·언론·제3자 자료(투자자 발언 아님) — 터틀 참가자 정리 포함 | 카드 |
| `popular_characterization` | 널리 알려진 통념(여러 출처) | 카드 |
| `team_summary` | 팀 요약(같은 카드 주장 묶음) | 카드 |
| `team_inference` | 팀·AI 종합 해석(투자자 발언 아님) | 카드(partial 주장만) |
| `unverified_fact` | 미확인 사실 | 카드(기본 경로에 안 나옴) |
| `regulatory_filing` | 법정 공시 기재 사항(본인 명의여도 서식 기재 내용) | 원문 |
| `other_person_statement` | 다른 인물의 발언·기록(투자자 발언 아님) | 원문 |
| `third_party_material` | 제3자 자료(투자자 발언 아님) | 원문 |
| `interviewer_question` | 진행자 질문(투자자 발언 아님) | 원문 |
| `unknown` | 성격 미확인 | 원문 |
| `mixed` | 주장별 근거 성격 참조(한 인용이 성격이 다른 주장 여럿을 받칠 때) | 카드 인용 |

### 13-3. `quote_policy` — 원문(인용·발췌)을 보낼지 (기본 `all`, 결정 034)
| 값 | 원문 인용·발췌 | 카드 요약·주장(팀 작성) |
|---|---|---|
| `omit_restricted` | `external_llm`이 restricted·excluded인 문서는 뺌(unclear·not_reviewed·not_recorded는 보냄) | 남김 |
| `all`(기본) | excluded만 뺌 | 남김 |
| `allowed_only` | allowed만(현재 0건 → 원문 전부 빠짐) | 남김 |

기본값 이유(결정 034): 이번 학내 비상업 프로젝트에서는 외부 LLM 전송을 전부 허용하기로 했다(팀 결정 2026-12-07). 공개 서비스 전에 다시 검토하며, 그때는 기본값만 `omit_restricted`·`allowed_only`로 바꾸면 된다(문서별 기록은 유지). 결정 032의 임시 기본값은 `omit_restricted`였다.

노출 카드 전체 기준 인용 가능 수(카드 수 / `linked_primary` 원문 구간 수 omit_restricted·all·allowed_only / 원문 문서 수 같은 순서)
| 투자자 | 노출 카드 | 카드 원문 구간 | 원문 문서 |
|---|---|---|---|
| 버핏 | 20 | 69 · 69 · 0 | 50 · 50 · 0 |
| 달리오 | 20 | 4 · 84 · 0 | 1 · 24 · 0 |
| 버리 | 29 | 74 · 79 · 0 | 58 · 60 · 0 |
| 우드 | 23 | 39 · 73 · 0 | 1 · 25 · 0 |
| 데니스 | 10 | 25 · 50 · 0 | 1 · 4 · 0 |
| 애스니스 | 9 | 14 · 40 · 0 | 2 · 5 · 0 |

### 13-4. 토큰 예산 (`to_text`)
- 항목을 카드(K) → 원문(E) 순서로 붙이고, 예산(`max_tokens` 근사 = 글자 수 ÷ 2, 또는 `max_chars`)에 안 들어가는 항목은 **통째로 빼고** `skipped`에 적는다(항목 중간에서 자르지 않음 — 근거 성격 표시가 잘리지 않게).
- 직렬화 문구는 데이터 표시(`[K1] 지식 카드 · Claude AI 검수 · 제목`, `- 주장 c1 (투자자 직접 발언): …`, `- 인용 (… 본인 발언): "…" — 출처`)뿐이고 지시문은 없다. 형식이 필요 없으면 `items`를 직접 쓰면 된다.

### 13-5. 미정·범위 밖
- 외부 LLM 전송 정책: 결정 034로 이번 프로젝트는 전부 허용(`all`). 공개 서비스 전 재검토.
- 챗봇 연결: 생성(LLM 연동) 담당의 챗봇 `rag_server.py`가 `get_prompt_context`를 호출한다(README 4절).
- 챗봇이 검색 질의 앞에 붙이는 "○○의 투자 원칙: " 접두어가 검색에 주는 영향은 이번 범위 밖(측정 안 함).
