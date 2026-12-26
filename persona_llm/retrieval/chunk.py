"""블록 기반 Chunking.

입력: 문서별 추출 결과(text.txt + blocks.jsonl). 처리: 같은 문서·화자·섹션·part 안의 연속 블록을 목표 길이까지 묶음.
출력: data/chunks/{persona}/{chunk_run_id}/chunks.jsonl + chunk_run.json(설정·해시·통계·검증 결과).

규칙 (docs/retrieval_guide.md 3절)
1. 문서, 화자(speaker), 섹션(heading_path), part가 바뀌면 반드시 끊는다. 구분선(* * *)·제목·서명에서도 끊는다.
2. 연속 블록을 더하다가 길이가 min_chars(1,200자) 이상이 되면 끊고, 다음 블록을 더하면 max_chars(1,600자)를 넘을 때도 끊는다.
3. 한 블록이 max_chars를 넘으면 문장 경계에서 나눈다(문장 하나가 max_chars를 넘을 때만 공백에서 나눔).
4. Overlap: 같은 그룹 안에서 다음 Chunk는 앞 Chunk의 마지막 '완전한 문장'들을 overlap_max_chars(240자 = max의 15%) 이내로
   가져와 시작한다. 문장 단위라 단어·문장 중간에서 잘리지 않는다. 문장 하나가 240자를 넘으면 overlap 없음.
5. 표(table)는 문단과 섞지 않고 독립 Chunk(chunk_type=table, 뒤따르는 table_note 포함). 실적표 쪽(part=performance_table)과
   좌우 항목이 한 줄에 섞인 두 단 표는 searchable=false (원본은 chunks.jsonl에 보존, 인덱스에는 넣지 않음).
5-1. 표가 table_max_chars(1,200자)를 넘으면 행(줄) 경계에서 나눈다(CHUNKER 1.1). 원문 위치는 그대로 두고,
   표의 머리글(열 제목·단위·기준 연도가 있는 앞줄)과 표 주석(table_note)을 각 조각의 context_prefix로 둬
   임베딩 입력에만 붙인다(Chunk 텍스트는 원문 그대로라 위치 매칭이 유지됨).
5-2. 추출기가 context_only로 표시한 블록(녹취·인터뷰의 진행자 질문, 문서별 규칙 questions_as_context)은 따로 묶어
   searchable=false(exclude_reason=question_context)로 두고, 그 질문 텍스트(최대 QUESTION_PREFIX_MAX자)를 다음 질문이 나올 때까지의
   답변 Chunk들 context_prefix('질문: …')로 붙인다(CHUNKER 1.3). Chunk 텍스트는 원문 그대로.
6. Chunk 텍스트는 text.txt[char_start:char_end]를 그대로 쓴다(공백 정리 등 변형 없음) → 정답 근거의 위치 매칭이 정확하다.

실행: python -m retrieval.chunk [--min-chars 1200 --max-chars 1600 --overlap-max-chars 240]
"""
from __future__ import annotations

import argparse
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from .personas import derive_attribution
from .sources import DATA, ROOT, ExtractedDoc, load_all, sha256_bytes, write_json, write_jsonl

CHUNKER_VERSION = "1.3"   # 1.3 (2026-12-04): 추출기가 context_only로 표시한 질문 블록(questions_as_context 규칙)은 검색에서 빼고
#   다음 답변 Chunk들의 context_prefix('질문: …', 임베딩 입력에만)로 붙임. 표시가 없는 문서는 1.2와 같음
#   # 1.2 (2026-12-01): 표 조각이 토큰 한도를 넘으면 글자 기준을 줄여 다시 나눔
#   # 1.1 (2026-12-01): 긴 표를 행 단위로 나누고 머리글·주석을 context_prefix로
SKIP_TYPES = {"separator", "signature", "heading"}       # Chunk 본문에 넣지 않는 블록 (만나면 끊음)
TEXT_TYPES = {"paragraph", "list_item", "footnote", "table_note"}

# 문장 끝: . ! ? (닫는 따옴표·괄호 허용) 뒤 공백, 그 다음이 대문자·따옴표·괄호·숫자로 시작
_SENT_END = re.compile(r"(?<=[.!?])[\"”’')\]]*\s+(?=[\"“‘'(\[A-Z0-9•])")
# 약어 뒤의 마침표는 문장 끝으로 보지 않음
_ABBREV = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Inc|Co|Corp|Ltd|Jr|Sr|vs|No|Pfd|U\.S|e\.g|i\.e|etc|approx)\.|\b[A-Z]\.)$")


def sentence_starts(text: str, base: int = 0) -> list[int]:
    """text 안의 문장 시작 위치(문서 기준 오프셋) 목록. 첫 위치는 항상 base."""
    starts = [base]
    for m in _SENT_END.finditer(text):
        before = text[: m.start()]
        if _ABBREV.search(before[-12:]):
            continue
        starts.append(base + m.end())
    return starts


def is_mixed_two_column(table_text: str) -> bool:
    """한 줄에 '항목 ... 숫자 항목 ... 숫자'처럼 좌우 두 표가 섞인 줄이 2줄 이상이면 True.

    예: 'Cash and equivalents ....... $ 5,765 Notes payable ........ $ 965'
    """
    pat = re.compile(r"\.{3,}[^A-Za-z\n]*\d[\d,]*\)?\s+[A-Z][A-Za-z ,&’'()-]{3,}\.{3,}")
    return sum(1 for line in table_text.splitlines() if pat.search(line)) >= 2


def split_long(start: int, end: int, text: str, max_chars: int) -> list[tuple[int, int]]:
    """[start, end) 구간을 문장 경계에서 max_chars 이하 조각으로 나눈다."""
    starts = [s for s in sentence_starts(text[start:end], start) if s < end] + [end]
    pieces: list[tuple[int, int]] = []
    cur = start
    for i in range(1, len(starts)):
        s = starts[i]
        if s - cur > max_chars and starts[i - 1] > cur:
            pieces.append((cur, starts[i - 1]))
            cur = starts[i - 1]
    # 남은 구간이 여전히 길면(문장 하나가 max 초과) 공백에서 자름
    while end - cur > max_chars:
        cut = text.rfind(" ", cur, cur + max_chars)
        if cut <= cur:
            cut = cur + max_chars
        pieces.append((cur, cut + 1 if text[cut] == " " else cut))
        cur = pieces[-1][1]
    pieces.append((cur, end))
    # 조각 끝의 공백·줄바꿈은 다음 조각 쪽으로 넘기지 않고 잘라 낸다
    out = []
    for s, e in pieces:
        while e > s and text[e - 1].isspace():
            e -= 1
        while s < e and text[s].isspace():
            s += 1
        if e > s:
            out.append((s, e))
    return out


_DATA_LINE = re.compile(r"(\.\s?){3,}|\d[\d,]*\.?\d*\s+[\(\$]?\d")    # 점선 리더 또는 숫자 두 개 이상 = 데이터 행


_TOKEN_LEN = None          # main()이 토크나이저로 채운다(문자열 → 임베딩 입력 토큰 수). 테스트에서는 None
TABLE_RESPLITS: list[dict] = []   # 토큰 한도 때문에 더 작게 나눈 표 (chunk_run.json에 기록)


def table_prefix(k: int, n: int, head: str, note: str) -> str | None:
    """나눈 표의 k번째(0부터) 조각 앞에 붙일 문맥: 첫 조각 외에는 머리글, 마지막 조각 외에는 주석."""
    pre = []
    if k > 0 and head:
        pre.append(head)
    if k < n - 1 and note:
        pre.append(note)
    return "\n".join(pre) or None


def split_table(text: str, blks: list[dict], tmax: int) -> tuple[list[tuple[int, int]], str, str]:
    """긴 표를 줄 경계에서 tmax 이하 구간들로 나눈다. 반환: (구간들, 머리글 텍스트, 주석 텍스트).

    머리글 = 표 블록 앞쪽에서 첫 데이터 행 전까지의 줄(최대 8줄·400자): 열 제목·단위·기준 연도가 여기에 있다.
    주석 = 표 뒤에 붙은 table_note 블록(최대 400자): 'Note:', '(1) ...' 같은 기준 설명.
    """
    tb = blks[0]
    s, e = tb["char_start"], blks[-1]["char_end"]
    body = text[tb["char_start"]:tb["char_end"]]
    starts, pos = [], tb["char_start"]
    lines = body.split("\n")
    for ln in lines:
        starts.append(pos)
        pos += len(ln) + 1
    first_data = next((i for i, ln in enumerate(lines) if _DATA_LINE.search(ln)), 0)
    head = "\n".join(" ".join(ln.split()) for ln in lines[:min(first_data, 8)]
                     if ln.strip() and not set(ln.strip()) <= set("-=_ "))[:400]   # 공백 정리, 구분용 줄(----)은 뺌
    note = " ".join(text[b["char_start"]:b["char_end"]] for b in blks[1:]).strip()
    note = note if len(note) <= 400 else note[:397].rsplit(" ", 1)[0] + " …"
    cuts = [st for st in starts[1:] if st > s]                # 줄 시작 위치 = 자를 수 있는 곳
    spans, cur = [], s
    last_ok = None
    for st in cuts + [e]:
        if st - cur > tmax and last_ok is not None and last_ok > cur:
            spans.append((cur, last_ok - 1 if text[last_ok - 1] == "\n" else last_ok))
            cur = last_ok
        last_ok = st
    spans.append((cur, e))
    # 마지막 조각이 너무 짧으면(주석만 남는 등) 앞 조각에 합친다
    if len(spans) > 1 and spans[-1][1] - spans[-1][0] < tmax // 4:
        a, _ = spans[-2]
        spans[-2:] = [(a, e)]
    return spans, head, note


QUESTION_PREFIX_MAX = 400


def group_key(b: dict) -> tuple:
    return (b["speaker"], tuple(b.get("heading_path") or []), b.get("part"), bool(b.get("context_only")))


def question_prefix(q: str) -> str:
    """질문 블록 텍스트 → '질문: …'(QUESTION_PREFIX_MAX자를 넘으면 단어 경계에서 자르고 … 표시)."""
    q = " ".join(q.split())
    if len(q) > QUESTION_PREFIX_MAX:
        q = q[:QUESTION_PREFIX_MAX].rsplit(" ", 1)[0] + " …"
    return f"질문: {q}"


def chunk_doc(doc: ExtractedDoc, cfg: dict) -> list[dict]:
    text = doc.text
    min_c, max_c, ov_max = cfg["min_chars"], cfg["max_chars"], cfg["overlap_max_chars"]
    blocks = sorted(doc.blocks, key=lambda b: b["seq"])
    chunks: list[dict] = []

    def emit(kind: str, blks: list[dict], spans: list[tuple[int, int]], *, searchable=True, reason=None):
        """spans: 같은 그룹의 연속 구간들. 두 번째부터는 앞 구간 끝 문장들을 overlap으로 붙인다."""
        prev_end = None
        prev_span = None
        for core_s, core_e in spans:
            start = core_s
            if prev_span is not None and kind == "text" and ov_max > 0:
                ps, pe = prev_span
                cands = [s for s in sentence_starts(text[ps:pe], ps) if s > ps and pe - s <= ov_max]
                if cands:
                    start = min(cands)  # 240자 이내에서 가장 긴(문장 수가 많은) 꼬리
            first = blks_for(blks, start, core_e)
            chunks.append({
                "chunk_type": kind, "block_ids": [b["block_id"] for b in first],
                "char_start": start, "char_end": core_e, "core_start": core_s,
                "overlap_chars": core_s - start if start < core_s else 0,
                "page_start": first[0].get("page_start"), "page_end": first[-1].get("page_end"),
                "section": first[0].get("section"), "heading_path": first[0].get("heading_path"),
                "speaker": first[0]["speaker"], "part": first[0].get("part"),
                "searchable": searchable, "exclude_reason": reason,
                "context_prefix": None, "table_part": None,
            })
            prev_span = (core_s, core_e)
            prev_end = core_e
        return prev_end

    def blks_for(blks: list[dict], s: int, e: int) -> list[dict]:
        hit = [b for b in blks if b["char_end"] > s and b["char_start"] < e]
        return hit or blks

    # 1) 그룹 만들기: 끊는 지점(문서·화자·섹션·part 변화, 제목·구분선·서명, 표) 사이의 연속 문단 블록
    groups: list[tuple[str, list[dict]]] = []
    cur: list[dict] = []

    def flush():
        nonlocal cur
        if cur:
            groups.append(("text", cur))
        cur = []

    i = 0
    while i < len(blocks):
        b = blocks[i]
        t = b["type"]
        if t in SKIP_TYPES:
            flush(); i += 1; continue
        if t == "table":
            flush()
            tb = [b]
            j = i + 1
            while j < len(blocks) and blocks[j]["type"] == "table_note" and group_key(blocks[j]) == group_key(b):
                tb.append(blocks[j]); j += 1
            groups.append(("table", tb))
            i = j
            continue
        if t not in TEXT_TYPES:
            raise ValueError(f"알 수 없는 블록 type: {t} ({b['block_id']})")
        if cur and group_key(cur[-1]) != group_key(b):
            flush()
        cur.append(b)
        i += 1
    flush()

    # 2) 그룹 안에서 길이 기준으로 묶기
    question, q_from = None, 0     # 1.3: 바로 앞 질문(context_only)과, 그 뒤 첫 Chunk 번호 — 다음 질문 전까지 답변 Chunk의 머리말

    def apply_question():
        if question:
            for c in chunks[q_from:]:
                if c["chunk_type"] == "text" and c["searchable"] and c["context_prefix"] is None:
                    c["context_prefix"] = question

    for kind, blks in groups:
        if kind == "text" and all(b.get("context_only") for b in blks):
            apply_question()
            s, e = blks[0]["char_start"], blks[-1]["char_end"]
            emit("text", blks, [(s, e)], searchable=False, reason="question_context")
            question, q_from = question_prefix(text[s:e]), len(chunks)
            continue
        if kind == "table":
            s, e = blks[0]["char_start"], blks[-1]["char_end"]
            reason = None
            if blks[0].get("part") == "performance_table":
                reason = "performance_table"
            elif is_mixed_two_column(text[blks[0]["char_start"]:blks[0]["char_end"]]):
                reason = "mixed_two_column_table"
            tmax = cfg.get("table_max_chars")
            if reason is None and tmax and e - s > tmax:
                # 글자 수 기준으로 나눈 조각의 임베딩 입력이 토큰 한도(table_max_tokens)를 넘으면 기준을 15%씩 줄여
                # 다시 나눈다. 점선 리더('. . . .')가 많은 표는 1,200자도 1,024토큰을 넘는다(2008·2009·2013, CHUNKER 1.2).
                tmax_try = tmax
                while True:
                    spans, prefix_head, prefix_note = split_table(text, blks, tmax_try)
                    tok_max = cfg.get("table_max_tokens")
                    if _TOKEN_LEN is None or not tok_max or tmax_try <= 300:
                        break
                    sec = blks[0].get("section")
                    head0 = doc.title + (f" | {sec}" if sec else "")
                    longest = max(_TOKEN_LEN("\n\n".join(
                        x for x in (head0, table_prefix(k, len(spans), prefix_head, prefix_note), text[a:b]) if x))
                        for k, (a, b) in enumerate(spans))
                    if longest <= tok_max:
                        break
                    tmax_try = int(tmax_try * 0.85)
                if tmax_try != tmax:
                    TABLE_RESPLITS.append({"doc_id": doc.doc_id, "block_id": blks[0]["block_id"],
                                           "table_max_chars_used": tmax_try, "n_parts": len(spans)})
                n0 = len(chunks)
                emit("table", blks, spans)
                part = chunks[n0:]
                for k, c in enumerate(part):
                    c["context_prefix"] = table_prefix(k, len(part), prefix_head, prefix_note)
                    c["table_part"] = f"{k + 1}/{len(part)}"
                continue
            emit("table", blks, [(s, e)], searchable=reason is None, reason=reason)
            continue
        spans: list[tuple[int, int]] = []
        acc_s = acc_e = None
        for b in blks:
            bs, be = b["char_start"], b["char_end"]
            if be - bs > max_c:                       # 긴 블록: 지금까지 모은 것을 내보내고 문장 경계로 분할
                if acc_s is not None:
                    spans.append((acc_s, acc_e)); acc_s = acc_e = None
                spans.extend(split_long(bs, be, text, max_c))
                continue
            if acc_s is not None and be - acc_s > max_c:
                spans.append((acc_s, acc_e)); acc_s = acc_e = None
            if acc_s is None:
                acc_s = bs
            acc_e = be
            if acc_e - acc_s >= min_c:
                spans.append((acc_s, acc_e)); acc_s = acc_e = None
        if acc_s is not None:
            spans.append((acc_s, acc_e))
        emit("text", blks, spans)
    apply_question()

    for n, c in enumerate(chunks, 1):
        c["chunk_id"] = f"{doc.doc_id}:c{n:04d}"
        c["doc_id"] = doc.doc_id
        c["output_id"] = doc.output_id
        c["extract_hash"] = doc.extract_hash
        c["title"] = doc.title
        c["fiscal_year"] = doc.doc_meta.get("fiscal_year")
        # 스키마 1.1 (결정 021): 새 Chunk는 처음부터 attribution을 기록(speaker + 투자자 규칙 + 문서 attribution에서 유도)
        c["attribution"] = derive_attribution(c["speaker"], {"persona_id": doc.meta.get("persona_id") or "buffett"},
                                              doc.doc_meta.get("attribution"))
        c["text"] = text[c["char_start"]:c["char_end"]]
        c["n_chars"] = len(c["text"])
    order = ["chunk_id", "doc_id", "title", "fiscal_year", "chunk_type", "searchable", "exclude_reason", "speaker",
             "attribution", "section", "heading_path", "part", "page_start", "page_end", "char_start", "char_end", "core_start",
             "overlap_chars", "n_chars", "table_part", "context_prefix", "block_ids", "output_id", "extract_hash", "text"]
    return [{k: c[k] for k in order} for c in chunks]


# 임베딩 입력의 머리말 방식. title_section이 Baseline(결정 015). 비교 실험용으로 section, none을 둔다.
EMBED_INPUT_MODES = {
    "title_section": "{title} | {section}\\n\\n{text}  (section이 없으면 '{title}\\n\\n{text}')",
    "section": "{section}\\n\\n{text}  (section이 없으면 '{text}')",
    "none": "{text}",
}


def embed_input(c: dict, mode: str = "title_section") -> str:
    """임베딩 모델에 넣는 문자열: 머리말(mode) + Chunk 본문."""
    if mode == "none":
        return c["text"]
    if mode == "section":
        body = f"{c['context_prefix']}\n\n{c['text']}" if c.get("context_prefix") else c["text"]
        return f"{c['section']}\n\n{body}" if c.get("section") else body
    if mode != "title_section":
        raise ValueError(f"알 수 없는 embed_input mode: {mode}")
    head = c["title"]
    if c.get("section"):
        head += f" | {c['section']}"
    if c.get("context_prefix"):                     # 나눈 표 조각: 표 머리글·주석을 함께 넣는다 (Chunk 텍스트는 원문 그대로)
        return f"{head}\n\n{c['context_prefix']}\n\n{c['text']}"
    return f"{head}\n\n{c['text']}"


EMBED_INPUT_FORMAT = EMBED_INPUT_MODES["title_section"]


def validate(docs: dict[str, ExtractedDoc], chunks: list[dict], cfg: dict) -> dict:
    """화자·문서 경계, 위치 보존, 길이, 누락 검사."""
    problems: list[str] = []
    for c in chunks:
        d = docs[c["doc_id"]]
        if d.text[c["char_start"]:c["char_end"]] != c["text"]:
            problems.append(f"{c['chunk_id']}: 텍스트가 원문 위치와 다름")
        bmap = {b["block_id"]: b for b in d.blocks}
        sp = {bmap[x]["speaker"] for x in c["block_ids"]}
        if len(sp) != 1 or c["speaker"] not in sp:
            problems.append(f"{c['chunk_id']}: 화자 혼합 {sp}")
        if any(not x.startswith(c["doc_id"] + ":") for x in c["block_ids"]):
            problems.append(f"{c['chunk_id']}: 다른 문서 블록 포함")
        if c["chunk_type"] == "text" and c["n_chars"] > cfg["max_chars"] + cfg["overlap_max_chars"]:
            problems.append(f"{c['chunk_id']}: 길이 초과 {c['n_chars']}")
    # 누락: 본문 블록(제목·구분선·서명 제외)의 공백이 아닌 모든 문자가 어떤 Chunk의 core 구간에 들어갔는지.
    # 긴 블록을 문장 경계에서 나눌 때 조각 사이 공백은 어느 조각에도 들어가지 않으므로 공백은 세지 않는다
    # (2026-12-01 E3에서 공백 1자 때문에 생긴 오탐 18건 수정).
    missing = []
    for doc_id, d in docs.items():
        mask = bytearray(len(d.text))
        for c in chunks:
            if c["doc_id"] == doc_id:
                mask[c["core_start"]:c["char_end"]] = b"\x01" * (c["char_end"] - c["core_start"])
        for b in d.blocks:
            if b["type"] in SKIP_TYPES:
                continue
            bs, be = b["char_start"], b["char_end"]
            if any(not mask[i] and not d.text[i].isspace() for i in range(bs, be)):
                missing.append(b["block_id"])
    return {"ok": not problems and not missing, "problems": problems[:50], "n_problems": len(problems),
            "uncovered_blocks": missing}


def count_tokens(chunks: list[dict], tokenizer_name: str) -> None:
    from transformers import AutoTokenizer
    from .active import pinned_model                       # C8: 임베딩 모델과 같은 고정 커밋
    pin = pinned_model(tokenizer_name, "embedding")
    tok = AutoTokenizer.from_pretrained(tokenizer_name, revision=pin["revision"], local_files_only=pin["local_files_only"])
    for c in chunks:
        c["n_tokens_text"] = len(tok(c["text"], add_special_tokens=False)["input_ids"])
        c["n_tokens_embed_input"] = len(tok(embed_input(c), add_special_tokens=True)["input_ids"])


def stats(chunks: list[dict]) -> dict:
    import numpy as np

    def dist(vals):
        if not vals:
            return {}
        a = np.array(vals)
        return {"n": len(vals), "min": int(a.min()), "p10": int(np.percentile(a, 10)), "median": int(np.median(a)),
                "p90": int(np.percentile(a, 90)), "max": int(a.max()), "mean": round(float(a.mean()), 1)}
    text_c = [c for c in chunks if c["chunk_type"] == "text"]
    with_ov = [c for c in text_c if c["overlap_chars"] > 0]
    s = {
        "n_chunks": len(chunks), "n_searchable": sum(c["searchable"] for c in chunks),
        "by_type": dict(Counter(c["chunk_type"] for c in chunks)),
        "by_doc": dict(Counter(c["doc_id"] for c in chunks)),
        "by_speaker": dict(Counter(c["speaker"] for c in chunks)),
        "excluded": dict(Counter(c["exclude_reason"] for c in chunks if not c["searchable"])),
        "text_chars": dist([c["n_chars"] for c in text_c]),
        "text_tokens": dist([c.get("n_tokens_text") for c in text_c if c.get("n_tokens_text") is not None]),
        "embed_input_tokens_searchable": dist([c["n_tokens_embed_input"] for c in chunks
                                                if c["searchable"] and "n_tokens_embed_input" in c]),
        "table_chars": dist([c["n_chars"] for c in chunks if c["chunk_type"] == "table"]),
        "overlap": {"n_text_chunks_after_first_in_group_with_overlap": len(with_ov),
                    "overlap_chars": dist([c["overlap_chars"] for c in with_ov]),
                    "overlap_ratio_pct": dist([round(100 * c["overlap_chars"] / c["n_chars"]) for c in with_ov])},
        "short_text_chunks_lt_400": sum(1 for c in text_c if c["n_chars"] < 400),
    }
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--min-chars", type=int, default=1200)
    ap.add_argument("--max-chars", type=int, default=1600)
    ap.add_argument("--overlap-max-chars", type=int, default=240)
    ap.add_argument("--table-max-chars", type=int, default=1200, help="이보다 긴 표는 행 단위로 나눔 (0이면 나누지 않음)")
    ap.add_argument("--table-max-tokens", type=int, default=1024,
                    help="나눈 표 조각의 임베딩 입력이 이 토큰 수를 넘으면 더 작게 나눔 (index의 max_seq_length와 맞춤)")
    ap.add_argument("--tokenizer", default="BAAI/bge-m3")
    ap.add_argument("--docs", default=None, help="쉼표로 구분한 doc_id만 Chunking (비교 실험용, 생략하면 현재 추출된 전체 문서)")
    ap.add_argument("--label", default=None, help="실험 이름 (chunk_run.json에 기록)")
    args = ap.parse_args(argv)
    cfg = {"min_chars": args.min_chars, "max_chars": args.max_chars, "overlap_max_chars": args.overlap_max_chars,
           "table_max_chars": args.table_max_chars or None, "table_max_tokens": args.table_max_tokens or None,
           "table_split": "line_boundary, header+note as context_prefix",
           "overlap_unit": "sentence", "split_long_blocks": "sentence_boundary_then_whitespace",
           "break_on": ["doc", "speaker", "heading_path", "part", "heading", "separator", "signature", "table"],
           "skip_block_types": sorted(SKIP_TYPES),
           "exclude_from_search": ["part=performance_table", "mixed_two_column_table"],
           "tokenizer": args.tokenizer, "embed_input_format": EMBED_INPUT_FORMAT}

    t0 = time.perf_counter()
    docs = {d.doc_id: d for d in load_all(args.persona)}
    if args.docs:
        want = [x.strip() for x in args.docs.split(",") if x.strip()]
        missing_docs = [x for x in want if x not in docs]
        if missing_docs:
            raise SystemExit(f"추출 결과가 없는 doc_id: {missing_docs}")
        docs = {k: docs[k] for k in want}
    cfg["doc_ids"] = sorted(docs)
    cfg["label"] = args.label
    global _TOKEN_LEN
    from transformers import AutoTokenizer
    from .active import pinned_model                       # C8: 임베딩 모델과 같은 고정 커밋
    _pin = pinned_model(args.tokenizer, "embedding")
    _tok = AutoTokenizer.from_pretrained(args.tokenizer, revision=_pin["revision"], local_files_only=_pin["local_files_only"])
    _TOKEN_LEN = lambda s: len(_tok(s, add_special_tokens=True)["input_ids"])   # noqa: E731
    chunks = [c for d in docs.values() for c in chunk_doc(d, cfg)]
    count_tokens(chunks, args.tokenizer)
    check = validate(docs, chunks, cfg)
    st = stats(chunks)

    body = "\n".join(f"{c['chunk_id']}\t{c['char_start']}\t{c['char_end']}\t{c['extract_hash']}\t{c['searchable']}"
                     for c in chunks).encode("utf-8")
    run_id = "chunk_" + datetime.now().strftime("%Y%m%dT%H%M%S")
    out_dir = DATA / "chunks" / args.persona / run_id
    write_jsonl(out_dir / "chunks.jsonl", chunks)
    from .sources import sha256_file
    run = {
        "chunk_run_id": run_id, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "chunker_version": CHUNKER_VERSION, "config": cfg,
        "inputs": {d: {"output_id": x.output_id, "extract_hash": x.extract_hash, "blocks_hash": x.blocks_hash}
                   for d, x in docs.items()},
        "chunks_path": (out_dir / "chunks.jsonl").relative_to(ROOT).as_posix(),
        "chunks_file_sha256": sha256_file(out_dir / "chunks.jsonl"),
        "chunk_spans_sha256": sha256_bytes(body),
        "stats": st, "table_resplits": TABLE_RESPLITS, "validation": check, "seconds": round(time.perf_counter() - t0, 1),
    }
    write_json(out_dir / "chunk_run.json", run)
    import json
    print(json.dumps({k: run[k] for k in ("chunk_run_id", "stats", "validation", "seconds")}, ensure_ascii=False, indent=2))
    print(f"기록: {out_dir.relative_to(ROOT).as_posix()}")
    return 0 if check["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
