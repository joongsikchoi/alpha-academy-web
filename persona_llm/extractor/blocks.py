"""블록 자료형과 형식 공통 판정, text.txt 조립.

블록 = 원문 위치의 최소 단위(제목, 문단, 목록 항목, 표, 서명 등).
Chunk는 이후 단계에서 블록을 묶거나 나눠 만들며, 블록 정보(쪽·섹션·화자)를 물려받는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalize import join_lines, keep_layout

BLOCK_TYPES = ("heading", "paragraph", "list_item", "table", "table_note", "footnote",
               "signature", "separator")
LAYOUT_TYPES = ("table", "signature")          # 줄 배치를 그대로 두는 유형
BLOCK_SEP = "\n\n"                             # text.txt에서 블록 사이 구분


@dataclass
class Block:
    type: str
    lines: list[str]                           # 원본 줄(전처리 전, 글머리 기호 대응만 적용)
    page_start: int | None = None              # PDF 파일 쪽 순서(1부터). HTML은 None
    page_end: int | None = None
    level: int | None = None                   # heading만: 1(문서·부 제목, 가운데 정렬) / 2(섹션 제목)
    src: dict = field(default_factory=dict)    # 검사용 원본 정보(줄 좌표, 들여쓰기 등). 저장하지 않음
    text: str = ""

    def render(self) -> str:
        if self.type in LAYOUT_TYPES:
            self.text = keep_layout(self.lines)
        else:
            self.text = join_lines(self.lines)
        return self.text


# ---------- 형식 공통 판정 ----------

# 점선 뒤에 숫자나 $가 오는 줄만 표 줄로 본다 (본문 인용의 말줄임표 ". . . . ."는 제외)
_DOT_LEADER = re.compile(r"(?:\.{4,}|(?:\. ){5,}|…{2,}).*[\d$]")
_NUMBERED = re.compile(r"^\s*(?:\(\d{1,2}\)|\d{1,2}\.)\s+\S")      # "(1) …", "1. …" 번호 항목
_RULE_LINE = re.compile(r"^\s*[-=_]{3,}(?:\s+[-=_]{3,})*\s*$")
_WIDE_GAP = re.compile(r"\S {3,}\S")
_SEPARATOR = re.compile(r"^\s*(?:\*\s*){3,}$")
_NUMERIC_TOKEN = re.compile(r"[\d$%]")


def numeric_ratio(line: str) -> float:
    toks = line.split()
    if not toks:
        return 0.0
    return sum(bool(_NUMERIC_TOKEN.search(t)) for t in toks) / len(toks)


def is_layout_line(line: str, check_wide_gap: bool = True) -> bool:
    """표의 한 줄로 보이는가: 점선, 구분선, 넓은 열 간격(고정폭 텍스트), 숫자 위주."""
    if not line.strip():
        return False
    if _DOT_LEADER.search(line) or _RULE_LINE.match(line):
        return True
    if check_wide_gap and _WIDE_GAP.search(line.strip()):
        return True
    return numeric_ratio(line) >= 0.5


def is_separator(lines: list[str]) -> bool:
    return len(lines) == 1 and bool(_SEPARATOR.match(lines[0]))


def _lead(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def layout_flags(lines: list[str], check_wide_gap: bool = True) -> list[bool]:
    """줄마다 표의 일부인지 판정한다.
    1) 강한 신호: 점선, 구분선, 넓은 열 간격, 숫자 위주 (is_layout_line)
    2) 약한 신호: 짧은 줄(45자 미만) 또는 많이 들여쓴 줄(10칸 이상)이 표 줄 바로 옆에 있으면 표의 일부
       (표 머리글 "Berkshire's Share", 항목 이름 "Insurance Group:", 두 줄 항목 이름 등)
    """
    flags = [is_layout_line(l, check_wide_gap) for l in lines]
    weak = [bool(l.strip()) and (len(l.strip()) < 45 or _lead(l) >= 10) for l in lines]
    changed = True
    while changed:
        changed = False
        for i, l in enumerate(lines):
            if flags[i] or not weak[i]:
                continue
            if (i > 0 and flags[i - 1]) or (i + 1 < len(lines) and flags[i + 1]):
                flags[i] = True
                changed = True
    return flags


def is_table(lines: list[str], check_wide_gap: bool = True) -> bool:
    nonblank = [l for l in lines if l.strip()]
    if not nonblank:
        return False
    if len(nonblank) == 1:      # 한 줄: 점선·구분선, 또는 모든 토큰이 숫자("2014 2013 2012")
        return bool(_DOT_LEADER.search(nonblank[0]) or _RULE_LINE.match(nonblank[0])
                    or numeric_ratio(nonblank[0]) == 1.0)
    flags = layout_flags(nonblank, check_wide_gap)
    return sum(flags) / len(nonblank) >= 0.5


_DATE = r"(?:[A-Z][a-z]+ \d{1,2}, \d{4})"


def is_signature(lines: list[str], names: list[str]) -> bool:
    """서명 블록: 4줄 이하이고, 어느 한 줄이 이름만 있거나 '날짜 + 이름'인 경우."""
    nonblank = [l for l in lines if l.strip()]
    if not 0 < len(nonblank) <= 4:
        return False
    for l in nonblank:
        for n in names:
            if re.fullmatch(rf"(?:{_DATE}\s+)?{re.escape(n)}", l.strip()):
                return True
    return False


def is_numbered(line: str) -> bool:
    return bool(_NUMBERED.match(line))


def split_mixed_ranges(lines: list[str], check_wide_gap: bool = True) -> list[tuple[int, int]]:
    """빈 줄 없이 문단과 표가 붙어 있는 경우를 나눈다. 반환: (시작, 끝) 줄 번호 구간 목록.
    표 줄이 2줄 이상 연속으로 시작되는 지점, 또는 표 뒤에 문단 줄이 2줄 이상 이어지는 지점에서 자른다."""
    flags = layout_flags(lines, check_wide_gap)
    if all(flags) or not any(flags):
        return [(0, len(lines))]
    ranges: list[tuple[int, int]] = []
    start = 0
    cur_flag = flags[0]
    i = 0
    while i < len(lines):
        f = flags[i]
        run = 1
        while i + run < len(lines) and flags[i + run] == f:
            run += 1
        if f != cur_flag and run >= 2 and i > start:
            ranges.append((start, i))
            start = i
            cur_flag = f
        i += run
    ranges.append((start, len(lines)))
    return ranges


def split_mixed_runs(lines: list[str], check_wide_gap: bool = True) -> list[list[str]]:
    return [lines[a:b] for a, b in split_mixed_ranges(lines, check_wide_gap)]


_NOTE_START = re.compile(r"^\s*(\*(?!\s*\*)|Note|Source)")


def attach_table_context(blocks: list["Block"]) -> list["Block"]:
    """표 바로 앞의 들여쓴 한 줄 머리글("Statutory")은 표에 합치고,
    표 바로 뒤의 짧은 주석("*Excludes…", "Source: …", "Notes: …")은 table_note로 바꾼다."""
    out: list[Block] = []
    for b in blocks:
        prev = out[-1] if out else None
        if (b.type == "table" and prev is not None and prev.type == "paragraph" and len(prev.lines) == 1
                and (_lead(prev.lines[0]) >= 10 or prev.src.get("offset_line"))
                and prev.page_end == b.page_start):
            b.lines = prev.lines + b.lines
            b.src["merged_header"] = True
            out[-1] = b
            continue
        if (prev is not None and prev.type == "table" and b.type == "paragraph"
                and b.lines and _NOTE_START.match(b.lines[0]) and len(b.lines) <= 8):
            b.type = "table_note"
        out.append(b)
    return out


def merge_adjacent_tables(blocks: list[Block]) -> list[Block]:
    """연속된 표 블록(같은 쪽 범위)을 하나로 합친다. 표 머리글과 본체가 간격 때문에 나뉜 경우."""
    out: list[Block] = []
    for b in blocks:
        prev = out[-1] if out else None
        if (prev and prev.type == "table" and b.type == "table"
                and (b.page_start is None or b.page_start == prev.page_end)):
            prev.lines.extend(b.lines)
            prev.src.setdefault("merged", 0)
            prev.src["merged"] += 1
            continue
        out.append(b)
    return out


# ---------- 조립: 섹션·화자·부 부여, text.txt와 오프셋 ----------

def assemble(doc_id: str, blocks: list[Block], doc_rules: dict, default_speaker: str) -> tuple[str, list[dict]]:
    """블록을 이어 text.txt 내용과 blocks.jsonl 레코드를 만든다.

    - section: 가장 가까운 제목, heading_path: [1단계 제목, 2단계 제목]
    - speaker: 기본값은 문서 작성자. 규칙 파일의 speaker_sections에 맞는 제목부터 바뀐다
    - part: main / appendix / performance_table
    """
    speaker_rules = doc_rules.get("speaker_sections", [])
    # 1.7 (2026-12-04) speaker_turns: 인터뷰 녹취처럼 문단 머리의 이름표('Cathie Wood:')로 화자가 바뀌는 문서.
    # [{"pattern": 정규식(문단 시작), "speaker": 이름}] — 일치한 문단부터 다음 이름표 전까지 그 화자
    turn_rules = [(re.compile(r["pattern"]), r["speaker"]) for r in doc_rules.get("speaker_turns", [])]
    appendix_heading = doc_rules.get("appendix_start_heading")
    perf_pages = set(doc_rules.get("performance_table_pages", []))
    printed = doc_rules.get("_printed_pages", {})       # pdf_extract가 채움: 쪽 순서 → 인쇄된 쪽 번호

    h1: str | None = None
    h2: str | None = None
    speaker = doc_rules.get("default_speaker", default_speaker)   # 1.4: 문서별 기본 화자(기관 작성 문서 등)
    part = "main"
    parts: list[str] = []
    records: list[dict] = []
    pos = 0
    para_no = 0
    for seq, b in enumerate(blocks, 1):
        text = b.render()
        if not text:
            continue
        if b.type == "heading" and b.page_start in perf_pages:
            pass    # 성과표 쪽의 표 제목은 본문 제목 계층(section)에 넣지 않는다 (2010 4쪽 표 제목이 1단계 제목이 되어 뒤 본문 전체의 section이 틀어짐)
        elif b.type == "heading":
            for r in speaker_rules:
                if text.startswith(r["start_heading"]):
                    speaker = r["speaker"]
            if appendix_heading and text.startswith(appendix_heading):
                part = "appendix"
            if b.level == 1:
                h1, h2 = text, None
            else:
                h2 = text
        if turn_rules and b.type != "heading":
            for rx, sp in turn_rules:
                if rx.match(text):
                    speaker = sp
                    break
        block_part = "performance_table" if (b.page_start in perf_pages) else part
        if b.type in ("paragraph", "list_item", "table", "footnote", "table_note"):
            para_no += 1
        if parts:
            parts.append(BLOCK_SEP)
            pos += len(BLOCK_SEP)
        start = pos
        parts.append(text)
        pos += len(text)
        rec = {
            "block_id": f"{doc_id}:b{seq:04d}",
            "doc_id": doc_id,
            "seq": seq,
            "type": b.type,
            "level": b.level,
            "char_start": start,
            "char_end": pos,
            "page_start": b.page_start,
            "page_end": b.page_end,
            "printed_page_start": printed.get(b.page_start),
            "printed_page_end": printed.get(b.page_end),
            "para_no": para_no if b.type not in ("heading", "separator", "signature") else None,
            "section": h2 or h1,
            "heading_path": [h for h in (h1, h2) if h],
            "part": block_part,
            "speaker": b.src.get("speaker") or speaker,      # 1.7 bold_speaker: 그 블록만의 화자
        }
        # 1.9 (2026-12-04) questions_as_context: 진행자·질문자(interviewer) 블록은 검색 대상이 아니라 다음 답변의 맥락으로만 쓴다
        # (chunker가 이 표시를 보고 질문 Chunk를 검색에서 빼고 답변 Chunk의 context_prefix로 붙임). 규칙이 없으면 키 자체를 쓰지 않음
        if doc_rules.get("questions_as_context") and rec["speaker"] == "interviewer" and b.type != "heading":
            rec["context_only"] = True
        records.append(rec)
    # seq를 빈 블록 제외 후 다시 매김 (block_id 연속성)
    for i, rec in enumerate(records, 1):
        rec["seq"] = i
        rec["block_id"] = f"{doc_id}:b{i:04d}"
    return "".join(parts), records
