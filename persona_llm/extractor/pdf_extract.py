"""PDF 추출: 쪽별 줄(글꼴·좌표) → 쪽 번호 제거 → 블록 → 쪽 경계 문단 잇기.

판정 근거 (실제 문서 확인 결과, docs/archive/text_extraction_plan.md 1.2절)
- 줄 간격: 문단 안은 좁고(2014: 1.5pt, 2023: 2.0pt) 문단 사이는 넓다(11.5pt, 18pt).
  기준값은 문서마다 간격 분포에서 계산한다(estimate_gap_threshold).
- 제목: 줄의 모든 글자가 Bold 글꼴. 가운데 정렬이면 1단계, 왼쪽이면 2단계.
- 쪽 번호: 쪽 아래쪽의 숫자만 있는 마지막 줄.
- 글머리 기호: 'SpecialChar' 글꼴의 문자('‹', '(cid:129)') → '•'
- Symbol 글꼴 문자: 2000년 전후 서한은 줄표·글머리·®를 Symbol 글꼴로 찍었고, pdfplumber는 이를 Latin-1 문자로
  읽는다('—'→'¾', '•'→'·', '®'→'â'). **글꼴이 Symbol일 때만** SYMBOL_FONT_MAP으로 바꾼다
  (일반 글꼴의 실제 분수 '¾'·'¼'는 그대로). 대응표에 없는 Symbol 글꼴 문자는 품질 검사 E2가 잡는다.
- 분수: 작은 글꼴 숫자 + '⁄' + 작은 글꼴 숫자 (예: 9 1⁄2). 공백만 조정한다.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

import pdfplumber

from .blocks import (Block, attach_table_context, is_numbered, is_separator, is_signature, is_table,
                     merge_adjacent_tables,
                     split_mixed_ranges)
from .normalize import BULLET, CharLog, clean_spaces

PDF_DEFAULTS = {"x_tolerance": 1.5, "y_tolerance": 4}
FRACTION_SLASH = "⁄"
# Adobe Symbol 인코딩 코드 → 원래 의도한 문자 (pdfplumber가 Latin-1로 내놓는 문자 기준)
# ""(사용자 정의 영역, Adobe Symbol의 가로 막대 확장 글리프): 2001·2002 SymbolMT/Symbol 글꼴에서 줄표 자리에 쓰임
# ("Borsheim’s  the largest jewelry store"). 2003의 '⎯'(U+23AF)는 정상 유니코드 문자라 바꾸지 않는다.
SYMBOL_FONT_MAP = {"¾": "—", "·": "•", "¼": "…", "â": "®", "ã": "©", "ä": "™", "Ò": "®", "Ó": "©", "Ô": "™",
                   "": "—"}
_PAGE_NO = re.compile(r"^\d{1,4}$")
_TERMINAL = re.compile(r"[.!?:;”\"’)\]]$")


@dataclass
class Line:
    page: int
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float          # 가장 많은 글자 크기
    bold: bool           # 모든 글자가 Bold
    fonts: str           # 가장 많은 글꼴 이름 (검사·디버깅용)
    bullet: bool         # 글머리 기호로 시작


def _font(c: dict) -> str:
    return c.get("fontname", "").split("+")[-1]


class _AlignError(AssertionError):
    pass


def _line_from(raw: dict, page_no: int, log: CharLog, lenient: bool = False) -> Line | None:
    """lenient(1.4, 규칙 pdf.lenient_char_alignment): 글자 정렬에 실패한 줄(차트 축 글자가 겹친 줄 등)은 중단하지 않고
    pdfplumber 줄 텍스트를 그대로 쓰고 기록한다. 기본(False)은 이전과 같이 중단."""
    try:
        return _line_from_strict(raw, page_no, log)
    except _AlignError:
        if not lenient:
            raise
        chars = [c for c in raw["chars"] if c["text"].strip()]
        log.removed.append({"kind": "lenient_alignment", "page": page_no, "text": "", "line": raw["text"][:80]})
        fonts = Counter(_font(c) for c in chars)
        size = Counter(round(c["size"], 1) for c in chars).most_common(1)[0][0] if chars else 0.0
        return Line(page_no, clean_spaces(raw["text"]).strip(), raw["x0"], raw["x1"], raw["top"], raw["bottom"],
                    size, bool(chars) and all("Bold" in _font(c) for c in chars),
                    fonts.most_common(1)[0][0] if fonts else "", False)


def _line_from_strict(raw: dict, page_no: int, log: CharLog) -> Line | None:
    """pdfplumber 줄 하나를 Line으로. 글자 단위 정보로 글머리 기호·분수를 처리한다."""
    # extract_text_lines의 chars에 '(cid:…)' 글자가 중복으로 들어오는 경우가 있어 위치 기준으로 한 번만 남긴다
    # (쪽 전체 글자 목록 page.chars에는 중복이 없음을 확인함)
    seen = set()
    chars = []
    for c in raw["chars"]:
        key = (c["text"], round(c["x0"], 2), round(c["top"], 2))
        if c["text"].strip() and key not in seen:
            seen.add(key)
            chars.append(c)
    if not chars:
        return None
    body_size = Counter(round(c["size"], 1) for c in chars).most_common(1)[0][0]
    out: list[str] = []
    text = raw["text"]
    ti = 0
    bullet = False
    for k, c in enumerate(chars):
        # raw["text"]에서 이 글자 앞의 공백을 그대로 옮긴다
        while ti < len(text) and text[ti].isspace():
            out.append(" ")
            ti += 1
        ct = c["text"]
        if not text.startswith(ct, ti):
            # 1.4: 합자 글자('ﬂ' 등)는 pdfplumber 줄 텍스트에 풀어 쓴 형태('fl')로 들어온다(All Weather Story PDF).
            # 줄 텍스트 쪽(풀어 쓴 글자)을 따르고 대응을 기록한다. 이전에는 이 경우 중단됐으므로 기존 문서 출력은 같다.
            exp = unicodedata.normalize("NFKC", ct)
            if not (exp != ct and text.startswith(exp, ti)):
                raise _AlignError(f"p{page_no}: 글자 정렬 실패 {ct!r} @ {text[ti:ti+20]!r}")
            log.map(ct, exp)
            ct = exp
        ti += len(ct)
        # 글머리 기호: SpecialChar 글꼴의 '‹', 또는 줄 첫 글자인 깨진 글자 '(cid:…)'
        if "Symbol" in _font(c) and ct in SYMBOL_FONT_MAP:
            dst = SYMBOL_FONT_MAP[ct]
            log.map(ct, dst)
            ct = dst
            if k == 0 and dst == BULLET:
                bullet = True
        elif ("SpecialChar" in _font(c) and ct == "‹") or (k == 0 and ct.startswith("(cid:")):
            log.map(ct, BULLET)
            ct = BULLET
            if k == 0:
                bullet = True
        out.append(ct)
    line = "".join(out)
    line = _fix_fractions(line, chars, body_size)
    fonts = Counter(_font(c) for c in chars)
    bold = all("Bold" in _font(c) for c in chars)
    return Line(page_no, clean_spaces(line).strip(), raw["x0"], raw["x1"], raw["top"], raw["bottom"],
                body_size, bold, fonts.most_common(1)[0][0], bullet)


def _fix_fractions(line: str, chars: list[dict], body_size: float) -> str:
    """'91⁄ 2'(9와 작은 글꼴 1⁄2가 붙어 추출됨)을 '9 1⁄2'로. 공백만 넣고 뺀다(비공백 문자는 그대로)."""
    if FRACTION_SLASH not in line:
        return line
    small_digits = "".join(c["text"] for c in chars
                           if c["text"].isdigit() and c["size"] < 0.85 * body_size)
    if not small_digits:
        return line
    # 분수 기호 뒤 공백 제거
    line = re.sub(rf"{FRACTION_SLASH}\s+(?=\d)", FRACTION_SLASH, line)
    line = re.sub(rf"(?<=\d)\s+{FRACTION_SLASH}", FRACTION_SLASH, line)

    # 일반 크기 숫자 바로 뒤에 작은 분자가 붙은 경우 공백을 넣는다: 분자 길이는 작은 숫자 정보로 판단
    def repl(m: re.Match) -> str:
        whole, num = m.group(1), m.group(2)
        # 분자 후보: 작은 숫자 목록에 들어 있는 가장 짧은 꼬리
        for n in range(1, len(whole + num)):
            tail = (whole + num)[-n:]
            head = (whole + num)[:-n]
            if head and tail and tail in small_digits:
                return f"{head} {tail}{FRACTION_SLASH}"
        return m.group(0)
    return re.sub(rf"(\d+?)(\d){FRACTION_SLASH}", repl, line)


def read_pages(path, cfg: dict, log: CharLog) -> tuple[list[list[Line]], list[dict]]:
    """쪽별 줄 목록과 쪽 정보(크기, 원본 글자 수 등 검사용)를 읽는다."""
    pages: list[list[Line]] = []
    info: list[dict] = []
    # 1.4 (2026-12-02) 문서별 규칙(없으면 1.3과 같음): page_range [첫 쪽, 끝 쪽](파일 쪽 순서, 양끝 포함)만 읽고,
    # drop_line_patterns(정규식 전체 일치)인 줄은 버리고 기록한다(쪽 머리말·꼬리말 등).
    rng = cfg.get("page_range")
    drops = [re.compile(x) for x in cfg.get("drop_line_patterns", [])]
    with pdfplumber.open(path) as pdf:
        for i, pg in enumerate(pdf.pages, 1):
            if rng and not (rng[0] <= i <= rng[1]):
                continue
            # 1.8 (2026-12-04) columns [[x0, x1], ...]: 다단 편집 PDF는 단마다 잘라 왼쪽 단부터 차례로 읽는다
            # (단 경계는 사람이 쪽 좌표로 정함). 규칙이 없으면 쪽 전체를 한 번에 읽는 기존 방식과 같다.
            src_pg = pg
            if cfg.get("keep_size_range"):      # 1.8: 범위 밖 크기의 글자는 줄을 만들기 전에 뺀다(본문 줄에 섞인 사진 설명 등)
                lo, hi = cfg["keep_size_range"]
                out = "".join(c["text"] for c in pg.chars if not lo <= c["size"] <= hi)
                if out.strip():
                    log.removed.append({"kind": "rule_drop_size_chars", "page": i, "text": out})
                src_pg = pg.filter(lambda o: o.get("object_type") != "char" or lo <= o["size"] <= hi)
            regions = ([src_pg.crop((a, 0, b, pg.height)) for a, b in cfg["columns"]] if cfg.get("columns")
                       else [src_pg])
            raw_lines = [r for reg in regions
                         for r in reg.extract_text_lines(x_tolerance=cfg["x_tolerance"], y_tolerance=cfg["y_tolerance"],
                                                         return_chars=True)]
            lines = [l for l in (_line_from(r, i, log, bool(cfg.get("lenient_char_alignment"))) for r in raw_lines)
                     if l and l.text]
            if cfg.get("keep_size_range"):      # 1.8: 이 글자 크기 범위 밖의 줄(제목·발췌 인용·쪽 꼬리말)은 버리고 기록
                lo, hi = cfg["keep_size_range"]
                for l in lines:
                    if not lo <= l.size <= hi:
                        log.removed.append({"kind": "rule_drop_size", "page": i, "text": l.text})
                lines = [l for l in lines if lo <= l.size <= hi]
            if drops:
                kept = []
                for l in lines:
                    if any(d.fullmatch(l.text) for d in drops):
                        log.removed.append({"kind": "rule_drop_line", "page": i, "text": l.text})
                    else:
                        kept.append(l)
                lines = kept
            pages.append(lines)
            info.append({"page": i, "width": float(pg.width), "height": float(pg.height),
                         "char_counts": Counter(c["text"] for c in pg.chars if c["text"].strip())})
            pg.flush_cache()     # 1.4: 쪽 캐시 해제(480쪽 PDF 메모리). 출력에는 영향 없음
    return pages, info


def remove_page_numbers(pages: list[list[Line]], info: list[dict], log: CharLog) -> dict[int, str]:
    """쪽 아래쪽의 숫자만 있는 마지막 줄을 제거하고 기록한다. 반환: 쪽 순서 → 인쇄된 쪽 번호."""
    printed: dict[int, str] = {}
    for lines, inf in zip(pages, info):
        if not lines:
            continue
        last = lines[-1]
        if _PAGE_NO.match(last.text) and last.top > 0.85 * inf["height"]:
            printed[last.page] = last.text
            log.removed.append({"kind": "page_number", "page": last.page, "text": last.text})
            lines.pop()
    return printed


def body_geometry(pages: list[list[Line]]) -> dict:
    """본문 글자 크기, 왼쪽 여백, 오른쪽 끝, 줄 간격 기준값을 문서 전체 분포에서 계산한다."""
    lines = [l for p in pages for l in p]
    size = Counter(l.size for l in lines).most_common(1)[0][0]
    body = [l for l in lines if l.size == size and not l.bold]
    left = Counter(round(l.x0) for l in body).most_common(1)[0][0]
    right = Counter(round(l.x1) for l in body).most_common(1)[0][0]
    gaps = []
    for p in pages:
        for a, b in zip(p, p[1:]):
            if a.size == size and b.size == size:
                gaps.append(round(b.top - a.bottom, 1))
    gap_counts = Counter(g for g in gaps if g >= 0)
    g0 = gap_counts.most_common(1)[0][0]                              # 문단 안 간격
    larger = Counter({g: n for g, n in gap_counts.items() if g >= g0 + 1.5})
    g1 = larger.most_common(1)[0][0] if larger else g0 + size         # 문단 사이 간격
    return {"size": size, "left": left, "right": right, "gap_line": g0, "gap_para": g1,
            "gap_threshold": round((g0 + g1) / 2, 2)}


def _is_heading_line(l: Line, geo: dict) -> bool:
    if l.bold:
        return True
    letters = [c for c in l.text if c.isalpha()]
    # 굵지 않은 대문자 제목 (Owner's Manual: "OWNER-RELATED BUSINESS PRINCIPLES"). 숫자·점선이 있으면 표 줄("CORT ..... 36")
    if (letters and all(c.isupper() for c in letters) and len(l.text) <= 60 and len(letters) >= 4
            and not any(c.isdigit() for c in l.text) and "..." not in l.text):
        return True
    return l.size >= geo["size"] * 1.3          # 큰 글꼴 제목 (2023 추모글)


def _heading_level(l: Line, page_width: float, geo: dict) -> int:
    center = (l.x0 + l.x1) / 2
    centered = abs(center - page_width / 2) < 25 and l.x0 > geo["left"] + 30
    return 1 if centered or l.size >= geo["size"] * 1.3 else 2


def page_blocks(lines: list[Line], page_width: float, page_height: float, geo: dict,
                sig_names: list[str]) -> list[Block]:
    """한 쪽의 줄을 블록으로 나눈다."""
    groups: list[list[Line]] = []
    for l in lines:
        if groups:
            prev = groups[-1][-1]
            gap = l.top - prev.bottom
            new = (gap > geo["gap_threshold"] or l.bold != prev.bold or l.bullet
                   or is_separator([l.text]) or is_separator([prev.text])
                   or _is_heading_line(l, geo) != _is_heading_line(prev, geo)
                   or abs(l.size - prev.size) > 1.0)
            if not new:
                groups[-1].append(l)
                continue
        groups.append([l])

    # 표와 문단이 좁은 간격으로 붙어 있으면 나눈다 (2014 1쪽: 실적표 + "Notes: …")
    split_groups: list[list[Line]] = []
    for g in groups:
        if len(g) > 1 and not all(_is_heading_line(l, geo) for l in g):
            for a, b in split_mixed_ranges([l.text for l in g], check_wide_gap=False):
                split_groups.append(g[a:b])
        else:
            split_groups.append(g)
    groups = split_groups

    # 각주: 쪽 맨 아래쪽(높이 60% 이후)에 있는 '*'로 시작하는 마지막 묶음들
    footnote_groups: set[int] = set()
    for gi in range(len(groups) - 1, -1, -1):
        g0 = groups[gi][0]
        if (g0.text.startswith("*") and not is_separator([g0.text]) and g0.top > 0.6 * page_height
                and gi > 0):
            footnote_groups.add(gi)
        else:
            break

    blocks: list[Block] = []
    for gi, g in enumerate(groups):
        texts = [l.text for l in g]
        src = {"x0": [round(l.x0, 1) for l in g], "x1": [round(l.x1, 1) for l in g],
               "top": [round(l.top, 1) for l in g], "bottom": round(g[-1].bottom, 1),
               # 왼쪽 여백에서 멀리 떨어진 한 줄 (표 머리글 후보, 예: "Annual Percentage Change")
               "offset_line": len(g) == 1 and g[0].x0 > geo["left"] + 60,
               "all_bold": all(l.bold for l in g)}
        p = g[0].page
        first = g[0]
        if is_separator(texts):
            t = "separator"
        elif all(_is_heading_line(l, geo) for l in g) and len(g) <= 3:
            blocks.append(Block("heading", texts, p, p, level=_heading_level(first, page_width, geo), src=src))
            continue
        elif gi in footnote_groups:
            t = "footnote"
        elif is_signature(texts, sig_names):
            t = "signature"
        elif first.bullet or is_numbered(texts[0]):
            t = "list_item"
        elif is_table(texts, check_wide_gap=False):
            t = "table"
        else:
            t = "paragraph"
        blocks.append(Block(t, texts, p, p, src=src))
    return blocks


def _continues(prev: Block, nxt: Block, geo: dict) -> bool:
    """다음 쪽 첫 블록이 앞 쪽 마지막 블록(문단·목록)의 이어짐인가.
    - 앞 블록이 문단·목록이고, 다음 블록도 문단이며
    - 다음 블록 첫 줄이 들여쓰기 없이 앞 블록의 이어지는 줄과 같은 x0에서 시작하고
    - 앞 블록 마지막 줄이 오른쪽 끝까지 차 있거나 문장 끝 문장부호로 끝나지 않을 때
    """
    if prev.type not in ("paragraph", "list_item") or nxt.type != "paragraph":
        return False
    cont_x0 = prev.src["x0"][1] if len(prev.src["x0"]) > 1 else geo["left"]
    if abs(nxt.src["x0"][0] - cont_x0) > 3:
        return False
    full = prev.src["x1"][-1] >= geo["right"] - 15
    return full or not _TERMINAL.search(prev.lines[-1].strip())


def join_pages(page_block_lists: list[list[Block]], geo: dict) -> list[Block]:
    """쪽 경계에서 끊긴 문단을 잇는다. 쪽 아래 각주는 이어진 문단 뒤로 보낸다."""
    out: list[Block] = []
    pending_notes: list[Block] = []
    for blocks in page_block_lists:
        if not blocks:
            continue
        body_last = next((b for b in reversed(out) if b.type != "footnote"), None)
        first = blocks[0]
        start = 0
        if body_last is not None and out and _continues(body_last, first, geo):
            body_last.lines.extend(first.lines)
            body_last.page_end = first.page_end
            body_last.src.setdefault("joined_pages", []).append(first.page_start)
            for k in ("x0", "x1", "top"):
                body_last.src[k] = body_last.src[k] + first.src[k]
            body_last.src["bottom"] = first.src["bottom"]
            start = 1
        # 앞 쪽 각주는 (이어 붙인 문단이 있으면 그 뒤에) 내보낸다
        if pending_notes:
            out.extend(pending_notes)
            pending_notes = []
        for b in blocks[start:]:
            if b.type == "footnote":
                pending_notes.append(b)
            else:
                out.append(b)
    out.extend(pending_notes)
    return out


def extract_pdf(path, doc_rules: dict, sig_names: list[str], log: CharLog) -> tuple[list[Block], dict]:
    cfg = {**PDF_DEFAULTS, **doc_rules.get("pdf", {})}
    pages, info = read_pages(path, cfg, log)
    printed = remove_page_numbers(pages, info, log)
    geo = body_geometry(pages)
    per_page = [page_blocks(lines, inf["width"], inf["height"], geo, sig_names)
                for lines, inf in zip(pages, info)]
    blocks = attach_table_context(merge_adjacent_tables(join_pages(per_page, geo)))
    from .html_extract import apply_block_rules      # 1.4: drop_block_patterns·heading_patterns (규칙 있을 때만)
    blocks = apply_block_rules(blocks, doc_rules, log)
    if doc_rules.get("bold_speaker"):     # 1.8: 질문만 굵게 쓴 인터뷰 PDF — 모든 줄이 굵은 문단은 질문자(그 문단만)
        # 굵은 줄은 제목 줄로 판정되므로 3줄 이하 질문은 heading이 된다 → 문단으로 되돌린다.
        # bold_answer_speaker가 있으면 첫 질문 뒤의 굵지 않은 문단은 그 화자(답변).
        asked = False
        for b in blocks:
            if b.type in ("paragraph", "heading") and b.src.get("all_bold"):
                b.type, b.level = "paragraph", None
                b.src["speaker"] = doc_rules["bold_speaker"]
                asked = True
            elif asked and doc_rules.get("bold_answer_speaker") and b.type in ("paragraph", "list_item"):
                b.src["speaker"] = doc_rules["bold_answer_speaker"]
    meta = {"config": cfg, "geometry": geo, "printed_pages": printed, "n_pages": len(pages),
            "page_info": info, "page_lines": pages}
    return blocks, meta
