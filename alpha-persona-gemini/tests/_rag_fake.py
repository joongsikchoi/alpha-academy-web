"""test_rag_slot.py가 쓰는 가짜 RAG 구현들(정상·미래 문서 섞임·예외·시간 초과)."""
import time


def search(query, investor, as_of, k=5):
    return [
        {"doc_id": "rag_test_doc_1", "title": "시험 문서 1", "published_at": "2000-03-01",
         "text": "능력 범위 안의 사업만 평가한다는 원칙을 설명한 시험용 단락.", "investor": investor, "score": 0.9},
        {"doc_id": "rag_future_doc", "title": "미래 문서", "published_at": "2030-01-01", "text": "기준일 뒤 공개 문서", "investor": investor},
        {"doc_id": "rag_other_investor", "title": "다른 투자자", "published_at": "2001-01-01", "text": "다른 사람 문서", "investor": "wood" if investor != "wood" else "burry"},
        {"title": "doc_id 없음", "published_at": "2001-01-01", "text": "형식 오류"},
    ]


def search_boom(query, investor, as_of, k=5):
    raise RuntimeError("index not found")


def search_slow(query, investor, as_of, k=5):
    time.sleep(3)
    return []


# 팀원 구현이 계약과 이름이 다른 경우들
def search_other_names(question, investors, top_k=3, date=None):
    assert isinstance(investors, list)
    return {"results": [{"id": "team_chunk_7", "content": "자기자본이익률을 먼저 본다는 단락.", "date": "1988-03-01",
                         "persona": investors[0], "similarity": 0.7},
                        {"id": "team_chunk_8", "content": "날짜 없는 단락"}]}


class _Doc:
    def __init__(self, page_content, metadata):
        self.page_content, self.metadata = page_content, metadata


def search_langchain(query, k=4):
    return [(_Doc("해자에 대한 단락", {"source_id": "lc_doc_1", "published": "2007"}), 0.81)]


# 새 RAG 번들(get_prompt_context)처럼 hits와 함께 prompt_text·prompt_items를 돌려주는 경우
PROMPT_TEXT = ("[K1] 지식 카드 · 워런 버핏 · 능력 범위: 이해할 수 있는 사업만 평가한다는 원칙(팀 정리 요약).\n"
               "[K2] 지식 카드 · 워런 버핏 · 안전마진: 가격과 가치의 차이를 둔다.\n"
               "[E1] 원문 발췌 · 투자자 직접 발언 · 시험 문서 1 (2000-03-01): " + "능력 범위 안의 사업만 평가한다. " * 40 + "\n"
               "[E2] 원문 발췌 · 다른 인물 기록 · 시험 문서 2 (2001-05-01): 동료가 전한 이야기.")
PROMPT_ITEMS = [{"evidence_id": "K1", "kind": "card", "card_id": "buffett_card_circle", "doc_id": None, "basis": "team_synthesis"},
                {"evidence_id": "K2", "kind": "card", "card_id": "buffett_card_mos", "doc_id": None, "basis": "team_synthesis"},
                {"evidence_id": "E1", "kind": "evidence", "card_id": None, "doc_id": "rag_test_doc_1", "basis": "investor_statement"},
                {"evidence_id": "E2", "kind": "evidence", "card_id": None, "doc_id": "rag_test_doc_2", "basis": "third_party"}]


def search_prompt(query, investor, as_of, k=5):
    return {"hits": [{"doc_id": "rag_test_doc_1", "title": "시험 문서 1", "published_at": "2000-03-01", "evidence_id": "E1",
                      "text": "능력 범위 안의 사업만 평가한다. " * 40, "investor": investor},
                     {"doc_id": "rag_test_doc_2", "title": "[third_party] 시험 문서 2", "published_at": "2001-05-01", "evidence_id": "E2",
                      "text": "동료가 전한 이야기.", "investor": investor}],
            "prompt_text": PROMPT_TEXT, "prompt_items": PROMPT_ITEMS}


def search_prompt_future(query, investor, as_of, k=5):
    r = search_prompt(query, investor, as_of, k)
    r["hits"][1]["published_at"] = "2030-01-01"   # E2 원문이 기준일 뒤 → prompt_text째 버려야 함
    return r
