"""원본(HTML·PDF)에서 텍스트를 추출하고 전처리하는 패키지.

원칙: 단어·숫자·문장부호는 바꾸지 않는다. 바꾸는 것은 공백·줄바꿈과
normalize.CHAR_MAP에 적힌 문자뿐이며, 바꾼 횟수와 제거한 내용은 모두 기록한다.

모듈 구성
- normalize.py    : 문자 대응표, 줄 연결, 공백 정리 (형식 공통)
- blocks.py       : Block 자료형, 표·서명·구분선 판정, 섹션·화자 부여, text.txt 조립
- html_extract.py : HTML → 줄(서식 포함) → 블록
- pdf_extract.py  : PDF → 쪽별 줄(글꼴·좌표 포함) → 블록
- extract.py      : 실행 진입점. 문서 순회, 저장, 기록
- check.py        : 품질 검사 진입점 (E1~E10)
"""

# 출력(text.txt, blocks.jsonl)이 달라질 수 있는 수정을 하면 올린다.
EXTRACTOR_VERSION = "1.9"   # 1.9: 문서별 규칙 questions_as_context(진행자·질문자 블록에 context_only 표시 → chunker가 검색에서 빼고 다음 답변의 맥락 머리말로 사용. 2026-12-04 달리오 녹취·인터뷰. 규칙이 없는 문서 출력은 1.8과 같음) / 1.8: PDF 문서별 규칙 pdf.columns(단마다 잘라 읽기 — 다단 편집 잡지)·pdf.keep_size_range(본문 글자 크기 밖 줄 제외)·PDF bold_speaker (2026-12-04 달리오 LEADERS 2010. 규칙이 없는 문서 출력은 1.7과 같음) / 1.7: 문서별 규칙 class_blocks(+class_blocks_skip_tags, 지정 class 요소만 블록으로 — 표로 짠 옛 웹 페이지의 Wayback 사본)·speaker_turns(문단 머리 이름표로 화자 전환 — 인터뷰 녹취)·bold_speaker(굵은 문단 = 질문자, 그 문단만) (2026-12-04 우드·버리·달리오 추가 자료. 규칙이 없는 문서 출력은 1.6과 같음) / 1.6: 문서별 규칙 parts·primary_extract(원본이 여러 파일인 문서 — SEC 공시 본문 + 첨부 서한, 2026-12-03 버리. 규칙이 없는 문서 출력은 1.5와 같음) / 1.5: 문서별 규칙 block_overrides(쪽·텍스트가 정확히 같은 블록 1개에 drop/retype/keep_tokens, 2026-12-02 달리오 BDC 차트 잔여 P1. 규칙이 없는 문서 출력은 1.4와 같음) / 1.4: 문서별 규칙 content_start/end·skip_classes·br_as_space·heading_tags·drop/heading_patterns·page_range·drop_line_patterns·default_speaker (2026-12-02, 달리오·버리용. 규칙이 없는 문서 출력은 1.3과 같음) / 1.1: 성과표 쪽 제목을 section 계층에서 제외 / 1.2: Symbol 글꼴 문자 대응 (2026-12-01) / 1.3: HTML 문서별 규칙 italic_headings·table_headings (2026-12-02, 해당 문서만 출력 변화)
SCHEMA_VERSION = "1.0"
