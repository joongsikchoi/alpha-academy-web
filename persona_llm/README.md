# persona_llm — 투자자 관점 학습용 RAG (검색·근거 모듈) 최종본

투자 입문자가 저명한 투자자의 관점과 판단 기준을 배우도록 돕는 교육 서비스의 **검색(RAG) 모듈**입니다.
질문과 투자자 ID를 받아, 그 투자자의 원문 근거(영어 원문 발췌 + 출처·날짜·발언 주체)와 지식 카드를 돌려줍니다.

- **최종본**: 학과 서버 RAG 번들 **v0.5**(2026-12-08, 개발 저장소 커밋 `ea8a8d1`)와 코드·설정·데이터가 같습니다(sha256 대조). 다만 주석·메모 문자열의 개인 이름만 역할명(RAG 담당)으로 바꿨습니다(동작·검색 결과 동일, 인덱스·카드 파일은 그대로). 챗봇(생성 담당의 `rag_server.py`)과 최종 평가가 이 판을 씁니다.
- 답변 문장을 만들지 않습니다. 답변 생성(LLM 호출·프롬프트 조립)은 챗봇(LLM 연동 계층)이 담당합니다.
- 매수·매도 권유, 목표가, 수익률 보장은 다루지 않습니다. 근거는 학습용이며 투자 조언이 아닙니다.
- **실행 자료 제외**: 투자자 원문 발췌가 들어 있는 인덱스·지식 카드·문서 메타(`data/`)는 저작권 때문에 이 공개 저장소에 넣지 않았습니다. 코드 구조 확인용이며, 검색을 실행하려면 원문을 직접 수집해 인덱스를 만들어야 합니다.
- 넣지 않은 것: 검색 모델(각자 다운로드), API 키, 원문 파일·추출본·Chunk, 평가 질문·채점 자료.

| 상태 | 내용 |
|---|---|
| 확정(구현·테스트됨) | 6인 호출, 챗봇용 `get_prompt_context`(원문 3개 × 300자 + 카드 상위 5장 요약), 반환 구조, 오류 코드, 모델 revision 고정, 과거 시점 질문(`as_of`), 원문 제외 목록, GPU 자동 선택 |
| 임시값 | 질문 길이 상한 1000자, `retrieval_confidence` 구간(0.6 / 0.05) |
| 미확정 | 지식 카드 사람 검수(현재 Claude AI 검수만 통과), 공개 서비스 때 외부 LLM 전송 범위(지금은 학내 프로젝트라 전부 허용) |

## 0. 이전 공유본(4인, 12-04)에서 바뀐 것

| 항목 | 이전(12-04) | 최종본(v0.5) |
|---|---|---|
| 투자자 | 버핏·달리오·버리·우드 | + 리처드 데니스·클리프 애스니스(6인) |
| 챗봇 연결 | `get_context` 결과를 챗봇이 직접 가공 | `retrieval/prompt_evidence.py`의 `get_prompt_context` 한 줄(프롬프트용 근거 글 + 구조) |
| 지식 카드 | 모두 `draft`라 기본 응답에 안 나옴 | 검수를 통과한 카드·주장만 파일에 남김(간결 카드, 6인 115장). 기본 응답에 나옴 |
| 장치 | 임베딩은 항상 CPU | GPU가 보이면 임베딩·재정렬 모두 GPU(`PERSONA_RAG_DEVICE`로 지정 가능) |
| 원문 제외 | 없음 | `config/source_exclusions.json`(공개일을 확인할 수 없는 글 1건을 원문 발췌 후보에서만 제외) |
| 과거 시점 | 없음 | `as_of`: 그 날짜에 공개될 수 없던 원문·카드 주장을 뺌 |
| 지운 파일 | — | 카드 명세(`knowledge/drafts/`)·`build_cards`·`review_export`·`import_ai_check`(카드 파일이 유일한 원본이 됨) |

## 1. 폴더 구성

| 경로 | 내용 |
|---|---|
| `retrieval/` | 검색 서비스(`service.py` — `RagService`), 챗봇용 근거 형식(`prompt_evidence.py` — `get_prompt_context`), 근거 묶음(`context.py`), 근거 필드 규칙(`evidence_types.py`), 오류(`errors.py`), 활성 버전 확인(`active.py`), Chunking·임베딩·인덱스·평가 도구 |
| `knowledge/` | 지식 카드 스키마·검증(`schema.py`, `validate.py`), 카드 인덱스(`index.py`) |
| `collector/`, `extractor/` | 원문 수집기·추출기(인덱스를 다시 만들 때만 필요) |
| `config/personas.json` | 투자자별 설정(이름, 주 화자, 검색·근거 설정, 사용 여부) |
| `config/active_versions.json` | 서비스가 쓰는 투자자별 활성 원문 인덱스·카드 인덱스 버전(run id, sha256, 행 수)과 모델 revision |
| `config/source_exclusions.json` | 원문 발췌 후보에서 빼는 문서 |
| `tests/` | 모델 없이 도는 단위 테스트(실행 자료·개발 자료가 필요한 테스트는 없으면 건너뜀) |
| `docs/integration.md` | 연동 규격 상세(인자·반환 필드·오류, 13절 프롬프트용 근거 형식) |
| `docs/eval_summary.md` | 검색 평가 요약(수치만, 원문 없음) |
| `requirements.txt`, `requirements-lock.txt` | 직접 의존 패키지 / 전체 고정 버전 |

경로는 모두 이 `persona_llm/` 폴더 기준입니다(코드 안 `ROOT`). 다른 프로세스(백엔드)에서 쓸 때는 이 폴더를 작업 디렉터리로 두거나 `sys.path`에 추가하세요.

## 2. 설치

### 1단계 — Python과 패키지
Python 3.13(개발 PC 3.13.9). torch는 CPU판 2.15.0입니다.
```powershell
cd <저장소>\persona_llm
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-lock.txt --extra-index-url https://download.pytorch.org/whl/cpu
```
macOS·Linux는 `.venv/bin/python`을 씁니다. GPU 서버에서는 torch만 해당 CUDA 판으로 바꿉니다(다른 패키지는 같은 버전). 학과 서버는 팀 환경(`source ~/persona_rag_env.sh`)에 torch·sentence-transformers가 이미 있어 따로 설치하지 않습니다.

### 2단계 — 임베딩·Reranker 모델(고정 revision)
서비스는 실행 중 모델을 내려받지 않습니다(`local_files_only`). Hugging Face 캐시에 아래 커밋을 미리 받아 두세요. 각 약 2.2GB이고 답변 생성 LLM과는 무관합니다.

| 용도 | 모델 | revision |
|---|---|---|
| 임베딩(Dense) | `BAAI/bge-m3` | `5617a9f61b028005a4858fdac845db406aefb181` |
| Reranker | `BAAI/bge-reranker-v2-m3` | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` |

```powershell
.\.venv\Scripts\python -c "from huggingface_hub import snapshot_download as d; d('BAAI/bge-m3', revision='5617a9f61b028005a4858fdac845db406aefb181', allow_patterns=['*.json','*.model','pytorch_model.bin','1_Pooling/*']); d('BAAI/bge-reranker-v2-m3', revision='953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e', allow_patterns=['*.json','*.model','model.safetensors'])"
```
- 캐시 위치를 바꾸려면 `HF_HOME`(또는 `HF_HUB_CACHE`)을 설정합니다. 실행할 때도 같은 값을 써야 합니다.
- 학과 서버는 `persona_rag_env.sh`가 `HF_HOME`을 팀 모델 위치로 잡습니다.

### 3단계 — 실행 자료(인덱스·카드·문서 메타) — 저장소에 포함
실행 자료 v0.5가 이미 아래 위치에 들어 있습니다(따로 할 일 없음). 파일별 sha256은 별도 자료 목록, 묶음 버전은 `VERSION`.
```
persona_llm/
  data/index/{persona}/{index_run}/                 원문 인덱스(index_run.json, embeddings.npy, rows.jsonl) × 6
  data/index/{persona}/knowledge/{cards_run}/       카드 인덱스 × 6
  data/knowledge/{persona}.jsonl                    지식 카드 × 6
  data/metadata/documents.jsonl                     문서 메타(날짜·URL·발언 주체)
  data/manifest/usage_terms.json                    출처별 이용 조건
  data/manifest/known_from_estimates.json           공개일 추정값(as_of 판단)
  data/manifest/secondary_sources.json              2차 자료·팀 조사 등록부(카드 출처 표시·as_of 판단)
```
공개 저장소에는 `data/` 폴더 전체를 넣지 않았습니다.

### 4단계 — 확인
```powershell
$env:HF_HUB_OFFLINE = "1"; $env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python -m unittest discover -s tests
.\.venv\Scripts\python -c "from retrieval.service import RagService; from retrieval.prompt_evidence import get_prompt_context as g; s=RagService(); print(s.device, [g(s, '핵심 투자 원칙은?', p)['est_tokens'] for p in ('buffett','dalio','burry','wood','dennis','asness')])"
```
두 번째 명령이 장치(`cpu`/`cuda`)와 투자자마다 0보다 큰 숫자를 출력하면 준비가 끝난 것입니다. 활성 인덱스가 `config/active_versions.json`과 다르면 오류를 내며, 다른 폴더로 대체하지 않습니다.

## 3. 투자자 `persona_id`

| `persona_id` | 투자자 | 원문 인덱스 | 지식 카드 |
|---|---|---|---|
| `buffett` | 워런 버핏 | 49개 문서, 3,176 Chunk | 22장 |
| `dalio` | 레이 달리오 | 19개 문서, 574 Chunk | 20장 |
| `burry` | 마이클 버리 | 58개 문서, 256 Chunk | 30장 |
| `wood` | 캐시 우드 | 25개 문서, 369 Chunk | 23장 |
| `dennis` | 리처드 데니스 | 4개 문서, 135 Chunk | 11장 |
| `asness` | 클리프 애스니스 | 5개 문서, 902 Chunk | 9장 |

여섯 명 모두 `enabled`이며, 코드에는 투자자별 분기가 없습니다(차이는 `config/personas.json`에만). 수치는 `config/active_versions.json` 기준입니다.

## 4. 호출 방법

### 4-1. 챗봇·백엔드 기본 경로 — `get_prompt_context` (권장)
챗봇이 실제로 쓰는 경로입니다. 검색 1회로 프롬프트에 바로 넣을 근거 글(`text`)과 그 구조(`prompt_evidence`)를 돌려줍니다.

```python
from retrieval.service import RagService
from retrieval.prompt_evidence import get_prompt_context
from retrieval.errors import RagServiceError

svc = RagService()   # 서버 시작 때 1번: 임베딩·Reranker 모델 로드(6인 공유). GPU가 보이면 GPU

try:
    out = get_prompt_context(svc, "버핏은 좋은 회사인지 판단할 때 무엇부터 봤나요?", "buffett")
    # 과거 시점 질문: get_prompt_context(svc, q, "buffett", as_of="2008-12-31")
except RagServiceError as e:
    print(e.to_dict())   # {"code": ..., "message": ..., "detail": {...}}
else:
    print(out["text"])          # 프롬프트에 넣을 근거 글: 카드 요약 [K1]… + 원문 발췌 [E1]…(화자·근거 성격·출처·공개일 포함)
    print(out["est_tokens"])    # 대략의 토큰 수
    for it in out["prompt_evidence"]["items"]:   # 근거 번호 → 원본 연결(로그·출처 표시용)
        print(it["evidence_id"], it["kind"], it.get("card_id") or it.get("doc_id"))
```

| 기본값 | 값 | 바꾸는 인자 |
|---|---|---|
| 원문 발췌 수 | 3개(재정렬 후보 30개 중 상위) | `n_sources` (0이면 카드만) |
| 발췌 길이 | 300자, 질문과 가까운 문장 중심 | `excerpt_chars`, `excerpt_mode`(`focus`/`head`) |
| 카드 | 임베딩 상위 5장, 제목 + 요약 + 근거 성격 | `card_k` (0이면 원문만) |
| 토큰 상한 | 없음 | `max_tokens` |
| 외부 LLM 전송 | 전부 허용(학내 프로젝트, 공개 전 재검토) | `quote_policy` |

반환 키: `text`, `est_tokens`, `included`, `skipped`, `prompt_evidence`, `as_of`, `retrieval_confidence`, `timings`, `context_package`(아래 `get_context`의 원 결과). 형식 상세는 [`docs/integration.md`](docs/integration.md) 13절.

### 4-2. 학과 서버에서 HTTP로 쓰기(챗봇 구성)
챗봇은 이 모듈을 직접 import하지 않고, torch가 있는 파이썬에서 작은 검색 서버(챗봇 저장소의 `src/rag_server.py`)를 한 번 띄운 뒤 HTTP로 부릅니다.
```bash
source ~/persona_rag_env.sh
CUDA_VISIBLE_DEVICES=0 python3 src/rag_server.py      # 127.0.0.1:8765, 팀은 GPU0만
```
- `GET /health`, `POST /search {"query", "investor", "as_of"?}` → `prompt_text`(= 위 `text`), `prompt_items`, `evidence` 등. 상세는 챗봇 저장소 `docs/chatbot.md`.
- RAG 폴더는 `PERSONA_RAG_DIR`(전체 경로)로 지정하고, 없으면 챗봇 폴더 안·위·홈의 `persona_rag_6p` 순으로 찾습니다. 그 폴더가 이 저장소 코드 + 실행 자료 묶음입니다.
- 학과 서버 규칙: 웹 서버를 오래 띄워 두지 않습니다. 쓰는 동안만 띄우고 끝나면 끕니다.

### 4-3. 원문 근거 묶음 직접 받기 — `get_context`
```python
out = svc.get_context("안전마진은 어떻게 설명되나요?", "buffett",
                      options={"include_cards": True, "max_evidence_chars": 12000})
for ev in out["context_package"]["evidence"]:
    print(ev["evidence_id"], ev["info_type"], ev["source"]["title"], ev["date_info"]["published_at"])
print(out["cards"])
```

| 주요 `options` | 기본 | 의미 |
|---|---|---|
| `k` | 5 | 근거로 넘길 원문 수 |
| `rerank` | `True` | `False`면 Dense 순위만(빠름, 품질 낮음) |
| `max_evidence_chars` / `max_evidence_tokens` | 없음 | 근거 길이 합 상한 |
| `include_cards`, `card_k`, `card_rerank` | `False`, 2, `True` | 지식 카드 슬롯 |
| `as_of` | 없음 | `YYYY-MM-DD`. 그 날짜에 공개될 수 없던 원문·카드 주장을 뺌 |
| `exclude_doc_ids` | `config/source_exclusions.json` | 원문 후보에서 뺄 문서. `[]`이면 끔 |

전체 목록은 `retrieval/service.py`의 `get_context` 설명과 `docs/integration.md` 4절.

### 4-4. 성능
| 환경 | 모델 로드 | 질문당 |
|---|---|---|
| 학과 서버 GPU0(v0.5, 12-08 측정) | 3.6초(1회) | `get_prompt_context` 0.77~1.06초, GPU 메모리 최대 약 4.7GB |
| 노트북 CPU(4인 당시 12-04 측정, `get_context` 재정렬 포함) | 약 28초(1회) | 약 25~30초 |

## 5. 반환 결과 읽는 법

| 필드 | 의미 |
|---|---|
| `context_package.evidence[]` | 원문 근거 목록(순위순) |
| `context_package.retrieval_confidence` | `level`(high/medium/low/not_available)과 `top_rerank_score`. 참고 지표이며 차단 기준이 아님 |
| `context_package.coverage` | `no_evidence`면 검색 결과 0건 — "근거를 찾지 못했다"고 답하는 경로로 처리 |
| `cards` | `include_cards=True`일 때 지식 카드 목록, 아니면 `null` |
| `as_of` | `as_of`를 줬을 때 뺀 근거 수와 규칙 |
| `index_run_id`, `chunk_run_id`, `model_revisions` | 사용한 버전(로그·재현용) |
| `timings` | 단계별 소요 시간(ms) |

원문 근거 한 건(`evidence[]`)

| 필드 | 쓰는 법 |
|---|---|
| `evidence_id` | `E1`, `E2` … 답변에서 인용 표시에 사용 |
| `info_type` | 누구의 무엇인지: `investor_statement`(투자자 본인 발언·글), `institutional_view`(회사·기관 명의), `other_person_statement`, `interviewer_question`, `third_party_material`, `regulatory_filing`, `unknown`. **`investor_statement`가 아닌 근거를 투자자 본인 말로 소개하지 마세요** |
| `text` | 영어 원문 발췌. 번역·요약은 생성 단계에서 |
| `source` | `title`, `doc_type`, `url`, `publisher`, `author` |
| `date_info` | `published_at`(확인된 공개일만), `covers_period`(글이 다루는 시점 — 공개일 아님) |
| `attribution_info` | `speaker`, `attribution` |
| `doc_id`, `char_start`, `char_end`, `extract_hash` | 원문 위치(재현·감사용) |

오류는 모두 `RagServiceError` 하위이고 `to_dict()`가 `{code, message, detail}`를 돌려줍니다.

| code | 언제 | 권장 처리 |
|---|---|---|
| `UNKNOWN_PERSONA` | 등록되지 않은 `persona_id` | 400 |
| `PERSONA_DISABLED` | `enabled=false` 투자자 | 403/400 |
| `EMPTY_QUERY`, `QUERY_TOO_LONG`, `UNSUPPORTED_MODE` | 입력 오류 | 400 |
| `ACTIVE_CONFIG_MISSING`, `ACTIVE_VERSION_MISSING` | 설정 파일·활성 버전 없음 | 500 |
| `INDEX_NOT_FOUND` | 실행 자료(인덱스 폴더) 미배치 | 500 — 2절 3단계 확인 |
| `INDEX_MISMATCH` | 인덱스·카드 파일 sha256·행 수가 기록과 다름 | 500 — 실행 자료 버전 확인 |
| `MODEL_REVISION_MISMATCH`, `CONFIG_MISMATCH` | 모델 커밋·설정 불일치 | 서버 시작 실패로 처리 |

## 6. 지식 카드

- 투자자의 판단 기준·사례·실패 사례를 한국어로 정리하고, 주장마다 근거(원문 구간·등록 자료)와 근거 성격(`claim_basis`: 투자자 발언, 관찰된 행동, 팀 해석 등)을 붙인 것입니다.
- 카드 파일(`data/knowledge/{persona}.jsonl`)이 유일한 원본입니다. **Claude AI 검수(팀 위임)를 통과한 카드·주장만** 남겼고, 사람 검수 카드는 아직 없습니다. 결과의 `review_type`은 `ai_claude`입니다.
- 카드를 고치면 `tests/test_cards.py`가 실패합니다(내용 지문 `tests/fixtures/card_fingerprints.json`). 다시 검수한 뒤 `python -m knowledge.validate --persona all --record-review`로 기록하고, `python -m knowledge.index --persona P --activate`로 카드 인덱스와 `active_versions.json`을 갱신합니다.
- `claim_basis`가 `investor_statement`가 아닌 주장(팀 해석·외부 해석 등)은 답변에서 투자자 본인 말로 소개하지 않습니다.

## 7. 원문 근거와 AI 추론의 구분

- `evidence[].text`는 실제 원문이고, `info_type`이 발언 주체를 알려 줍니다. `get_prompt_context`의 `text`에도 근거마다 화자·근거 성격이 적혀 있습니다.
- 생성 단계에서 "투자자가 말한 것"과 "AI가 근거를 바탕으로 추론한 것"을 구분해 표시하는 것을 권장합니다(`docs/integration.md` 8절).

## 8. 생성 LLM과의 관계(모델 독립)

- 이 모듈은 특정 생성 모델을 가정하지 않습니다. `retrieval/`·`knowledge/`·`config/`에는 생성 모델 이름, 채팅 템플릿, generate 호출이 없습니다.
- 생성 모델을 바꿔도 임베딩·인덱스·카드는 바꿀 필요가 없습니다.

## 9. 투자자 추가 방법(코드 변경 없음)

1. 원천 자료 목록과 추출 규칙을 만듭니다: `data/manifest/{id}_manifest.json`, `{id}_extract_rules.json`.
2. 수집·추출·Chunking·인덱스를 만듭니다.
3. `config/personas.json`에 투자자 항목을 추가하고, `config/active_versions.json`의 `personas`에 활성 `chunk_run`·`index_run`과 sha256·행 수를 등록합니다.
4. (선택) 카드 파일 `data/knowledge/{id}.jsonl` 작성 → `python -m knowledge.validate --persona {id}` → `python -m knowledge.index --persona {id} --activate`.
5. `get_prompt_context(svc, 질문, "{id}")`로 바로 호출됩니다. 등록되지 않은 id는 `UNKNOWN_PERSONA`입니다.

## 10. 테스트

```powershell
$env:HF_HUB_OFFLINE = "1"
.\.venv\Scripts\python -m unittest discover -s tests
```
모델 없이 가짜 임베딩으로 돕니다. 실행 자료·원문 추출본·평가셋이 필요한 테스트는 그 파일이 없으면 이유를 표시하고 건너뜁니다(`tests/_devdata.py`).

## 11. 평가

검색 평가 요약은 [`docs/eval_summary.md`](docs/eval_summary.md)에 있습니다(수치만). 평가 문항과 정답 근거에는 원문 인용이 들어 있어 이 저장소에 넣지 않았습니다. 챗봇 답변 최종 평가(일반 LLM / 챗봇 RAG 끔 / 챗봇 RAG 켬)는 진행 중입니다.

## 12. 저장소에 넣지 않은 것과 이유

| 항목 | 이유 |
|---|---|
| 원문 PDF·HTML, 추출 텍스트, Chunk | 저작권 자료. 각 출처의 이용 조건 안에서 팀 내부 RAG에만 사용 |
| 평가 질문·평가 실행 결과·채점·검수 자료, 그것을 읽는 테스트 | 평가 자료는 실행에 불필요, 원문 인용 포함 |
| 모델 캐시 | 용량. 2절 2단계로 각자 다운로드 |
| API 키·비밀값·개인 경로 | 저장소에 두지 않음(`.env`는 `.gitignore`). RAG 모듈은 키를 쓰지 않음(생성 LLM 키는 백엔드·챗봇에서 연결) |
