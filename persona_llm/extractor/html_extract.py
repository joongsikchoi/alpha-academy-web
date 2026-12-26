"""HTML 추출: 디코딩 → 태그 해석(서식 포함 줄) → 블록.

처리하는 두 가지 구조
1) <pre> 본문 (1986 본문, 1988, 1992): 80자 강제 줄바꿈 텍스트.
   빈 줄로 묶음을 나누고, 굵은 글씨만 있는 묶음은 제목, 굵은 'o'로 시작하면 목록,
   표 모양이면 표, 나머지는 문단으로 줄을 잇는다.
2) 일반 HTML 문단 (1986 부록): <P> 하나가 문단 하나, <TABLE>은 행마다 한 줄(칸은 탭 구분),
   <OL><LI>는 번호를 붙인 목록 항목.
<script>, <style>, <head> 내용은 본문이 아니므로 버린다.
"""
from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser

from .blocks import Block, is_numbered, is_separator, is_signature, is_table, split_mixed_runs
from .normalize import BULLET, CharLog, clean_spaces

BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "center", "ol", "ul", "table", "pre"}
SKIP_TAGS = {"script", "style", "head", "title"}
VOID_TAGS = {"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "col", "embed", "param", "track"}


class _Run:
    __slots__ = ("text", "bold", "italic")

    def __init__(self, text: str, bold: bool, italic: bool):
        self.text, self.bold, self.italic = text, bold, italic


class _Parser(HTMLParser):
    """태그를 해석해 단위(unit) 목록을 만든다.
    unit 종류: ("pre", [줄, ...])  줄 = [_Run, ...]
               ("flow", [_Run, ...], {"align", "li_number", "in_li"})
               ("table", [[칸 텍스트, ...], ...])
    """

    def __init__(self, br_as_space: bool = False, skip_classes: tuple = (), heading_tags: bool = False,
                 li_sticky: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        # 1.4 (2026-12-02) 문서별 규칙: 기본값이면 1.3과 동작이 같다(버핏 규칙에는 이 키가 없음)
        self.br_as_space = br_as_space          # <br>을 줄 나눔이 아니라 공백으로 (Vanderbilt 녹취: <p> 안 80자 강제 줄바꿈)
        self.skip_classes = set(skip_classes)   # class에 이 이름이 있는 요소 전체를 버림 (Substack 구독 위젯 등)
        self.heading_tags = heading_tags        # <h1>~<h6>을 제목 블록으로
        self.cls_skip: list = []                # [태그 이름, 같은 태그 중첩 깊이]
        self.li_sticky = li_sticky              # <li> 안의 <p>도 목록 항목으로 (Substack: <li><p>…</p></li>)
        self.li_open = 0
        self.li_pending: int | None = None
        self.units: list[tuple] = []
        self.skip = 0
        self.bold = 0
        self.italic = 0
        self.pre = 0
        self.pre_lines: list[list[_Run]] = []
        self.flow: list[_Run] = []
        self.flow_attrs: dict = {}
        self.table_depth = 0
        self.rows: list[list[str]] = []
        self.cell: list[str] | None = None
        self.ol_stack: list[int] = []

    # --- 흐름 텍스트(일반 HTML) ---
    def _flush_flow(self) -> None:
        if any(r.text.strip() for r in self.flow):
            self.units.append(("flow", self.flow, self.flow_attrs))
            if self.flow_attrs.get("li_number"):
                self.li_pending = None
        self.flow = []
        self.flow_attrs = {}

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = {k.lower(): (v or "") for k, v in attrs}
        if self.cls_skip:
            if tag == self.cls_skip[0] and tag not in VOID_TAGS:
                self.cls_skip[1] += 1
            return
        if self.skip_classes and tag not in VOID_TAGS and self.skip_classes & set(a.get("class", "").split()):
            self.cls_skip = [tag, 1]
            return
        if self.br_as_space and tag == "br" and not self.pre and not self.table_depth:
            self.flow.append(_Run(" ", self.bold > 0, self.italic > 0))
            return
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if tag == "b" or tag == "strong":
            self.bold += 1
        elif tag in ("i", "em"):
            self.italic += 1
        if self.table_depth:
            if tag == "table":
                self.table_depth += 1
            elif tag == "tr":
                self.rows.append([])
            elif tag == "td" or tag == "th":
                self.cell = []
            return
        if tag == "pre":
            self._flush_flow()
            self.pre += 1
            self.pre_lines = [[]]
        elif tag == "table":
            self._flush_flow()
            self.table_depth = 1
            self.rows = []
        elif tag == "ol":
            self._flush_flow()
            self.ol_stack.append(0)
        elif tag in BLOCK_TAGS and not self.pre:
            self._flush_flow()
            if tag == "li":
                if self.ol_stack:
                    self.ol_stack[-1] += 1
                    self.flow_attrs["li_number"] = self.ol_stack[-1]
                self.flow_attrs["in_li"] = True
                if self.li_sticky:
                    self.li_open += 1
                    self.li_pending = self.flow_attrs.get("li_number")
            elif self.li_sticky and self.li_open:
                self.flow_attrs["in_li"] = True
                if self.li_pending:
                    self.flow_attrs["li_number"] = self.li_pending
            if "align" in a:
                self.flow_attrs["align"] = a["align"].lower()
            if self.heading_tags and re.fullmatch(r"h[1-6]", tag):
                self.flow_attrs["heading"] = 1 if tag == "h1" else 2

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.cls_skip:
            if tag == self.cls_skip[0]:
                self.cls_skip[1] -= 1
                if self.cls_skip[1] == 0:
                    self.cls_skip = []
            return
        if self.br_as_space and tag == "br":
            return
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag == "b" or tag == "strong":
            self.bold = max(0, self.bold - 1)
        elif tag in ("i", "em"):
            self.italic = max(0, self.italic - 1)
        if self.table_depth:
            if tag in ("td", "th") and self.cell is not None:
                if self.rows:
                    self.rows[-1].append(" ".join("".join(self.cell).split()))
                self.cell = None
            elif tag == "table":
                self.table_depth -= 1
                if self.table_depth == 0:
                    self.units.append(("table", self.rows))
                    self.rows = []
            return
        if tag == "pre" and self.pre:
            self.pre -= 1
            self.units.append(("pre", self.pre_lines))
            self.pre_lines = []
        elif tag == "ol" and self.ol_stack:
            self._flush_flow()
            self.ol_stack.pop()
        elif tag in BLOCK_TAGS and not self.pre:
            # <P> 안의 속성(정렬, 목록 번호)은 문단이 끝날 때까지 유지
            self._flush_flow()
            if tag == "li" and self.li_sticky and self.li_open:
                self.li_open -= 1
                self.li_pending = None

    def handle_data(self, data):
        if self.skip or self.cls_skip:
            return
        if self.table_depth:
            if self.cell is not None:
                self.cell.append(data)
            return
        if self.pre:
            parts = data.split("\n")
            for i, part in enumerate(parts):
                if i > 0:
                    self.pre_lines.append([])
                if part:
                    self.pre_lines[-1].append(_Run(part, self.bold > 0, self.italic > 0))
            return
        self.flow.append(_Run(re.sub(r"\s+", " ", data), self.bold > 0, self.italic > 0))

    def close(self):
        super().close()
        if self.pre:                      # 닫히지 않은 <pre>
            self.units.append(("pre", self.pre_lines))
        self._flush_flow()


def decode_html(raw: bytes, encoding: str) -> str:
    """strict 디코딩: 정의되지 않은 바이트가 있으면 조용히 넘어가지 않고 오류."""
    return raw.decode(encoding, errors="strict")


def _plain(runs: list[_Run]) -> str:
    return "".join(r.text for r in runs)


def _all_bold(runs: list[_Run]) -> bool:
    chars = [(c, r.bold) for r in runs for c in r.text if not c.isspace()]
    return bool(chars) and all(b for _, b in chars)


def _all_italic(runs: list[_Run]) -> bool:
    chars = [(c, r.italic) for r in runs for c in r.text if not c.isspace()]
    return bool(chars) and all(i for _, i in chars)


def _bold_bullet(runs: list[_Run]) -> bool:
    """줄 첫 비공백 문자가 굵은 'o'이고 뒤에 공백이 오는가 (1988·1992 글머리 기호)."""
    for r in runs:
        s = r.text.lstrip()
        if not s:
            continue
        return r.bold and s[0] == "o" and (len(s) == 1 or s[1].isspace())
    return False


def _replace_bullet(line: str, log: CharLog) -> str:
    i = len(line) - len(line.lstrip())
    log.map("o", BULLET)
    return line[:i] + BULLET + line[i + 1:]


PARA_INDENT = re.compile(r"^ {5}\S")      # <pre> 문단 첫 줄: 정확히 5칸 들여쓰기 (이어지는 줄은 0칸, 번호 항목 이어지는 줄은 9칸)
def _para(lines: list[str], **src) -> Block:
    return Block("list_item" if is_numbered(lines[0]) else "paragraph", lines, src=dict(src))



def _pre_blocks(lines: list[list[_Run]], sig_names: list[str], log: CharLog,
                italic_headings: bool = False) -> list[Block]:
    blocks: list[Block] = []
    groups: list[list[list[_Run]]] = []
    cur: list[list[_Run]] = []
    for runs in lines:
        if _plain(runs).strip():
            cur.append(runs)
        elif cur:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    for g in groups:
        texts = [clean_spaces(_plain(r)) for r in g]
        if is_separator(texts):
            blocks.append(Block("separator", texts))
        elif all(_all_bold(r) for r in g):
            blocks.append(Block("heading", texts, level=2))
        elif (italic_headings and len(g) == 1 and _all_italic(g[0])
              and len(texts[0].strip()) <= 80 and not is_table(texts)):
            # 1.3: 1977~1982 서한은 <pre> 안 섹션 제목이 기울임 한 줄 (규칙 italic_headings인 문서만)
            blocks.append(Block("heading", texts, level=2))
        elif is_signature(texts, sig_names):
            blocks.append(Block("signature", texts))
        elif _bold_bullet(g[0]):
            # 한 묶음 안에 글머리 기호가 여러 개면 기호마다 나눈다
            item: list[str] = []
            for runs, t in zip(g, texts):
                if _bold_bullet(runs) and item:
                    blocks.append(Block("list_item", item))
                    item = []
                item.append(_replace_bullet(t, log) if _bold_bullet(runs) else t)
            blocks.append(Block("list_item", item))
        else:
            for run in split_mixed_runs(texts):
                if is_table(run):
                    blocks.append(Block("table", run))
                    continue
                # 빈 줄 없이 다음 문단이 시작된 경우(들여쓰기 줄)를 나눈다
                para: list[str] = []
                for t in run:
                    if para and PARA_INDENT.match(t):
                        blocks.append(_para(para, split_by_indent=True))
                        para = []
                    para.append(t)
                blocks.append(_para(para))
    return blocks


def content_region(text: str, doc_rules: dict) -> str:
    """1.4: 규칙 content_start / content_end(디코딩한 HTML 안의 고정 문자열)로 본문 영역만 남긴다.
    content_start가 있으면 처음 나오는 위치부터, content_end가 있으면 그 뒤 처음 나오는 위치 전까지.
    문자열을 못 찾으면 조용히 넘어가지 않고 오류(저장 형식이 바뀐 파일을 잘못 추출하지 않게)."""
    s, e = doc_rules.get("content_start"), doc_rules.get("content_end")
    i = 0
    if s:
        i = text.find(s)
        if i < 0:
            raise ValueError(f"content_start를 찾지 못함: {s!r}")
    j = len(text)
    if e:
        j = text.find(e, i + len(s or ""))
        if j < 0:
            raise ValueError(f"content_end를 찾지 못함: {e!r}")
    return text[i:j]


_NUM_TOKEN = re.compile(r"^[-+(]?\$?\d[\d.,]*%?\)?$")


def is_chart_axis_table(lines: list[str], min_ratio: float = 0.6, min_run: int = 5) -> bool:
    """1.4: 차트 축 눈금 글자가 표로 읽힌 블록인가 — 숫자 토큰 비율이 min_ratio 이상이고,
    한 줄에 숫자 토큰이 min_run개 이상 연속(축 눈금: '-60 -48 -36 …', '1910 1920 1930 …')인 줄이 있음."""
    toks = [t for l in lines for t in l.split()]
    if not toks:
        return False
    ratio = sum(1 for t in toks if _NUM_TOKEN.match(t)) / len(toks)
    run_ok = False
    for l in lines:
        run = 0
        for t in l.split():
            run = run + 1 if _NUM_TOKEN.match(t) else 0
            if run >= min_run:
                run_ok = True
    return ratio >= min_ratio and run_ok


def apply_block_rules(blocks: list[Block], doc_rules: dict, log: CharLog) -> list[Block]:
    """1.4: drop_block_patterns(정규식 전체 일치 → 블록 제거, 제거 내용 기록), heading_patterns(→ 1단계 제목),
    drop_chart_axis_tables({min_ratio, min_run}: 차트 축 글자로 판정된 table 블록 제거·기록)."""
    drops = [re.compile(p) for p in doc_rules.get("drop_block_patterns", [])]
    heads = [re.compile(p) for p in doc_rules.get("heading_patterns", [])]
    chart = doc_rules.get("drop_chart_axis_tables")
    demote = doc_rules.get("demote_headings")   # {"max_chars": n, "terminal": ".,;:"} 본문 속 굵은 문장이 제목으로 잡힌 것을 문단으로
    overrides = doc_rules.get("block_overrides", [])
    if not drops and not heads and not chart and not demote and not overrides:
        return blocks
    used = [0] * len(overrides)
    out = []
    for b in blocks:
        t = b.render().strip()
        nt = " ".join(t.split())
        ov = next((i for i, o in enumerate(overrides)
                   if b.page_start == o.get("page") and (nt == " ".join(o["match"].split()) if "match" in o
                                                         else nt.startswith(" ".join(o["match_start"].split())))), None)
        if ov is not None:
            used[ov] += 1
            if overrides[ov]["action"] == "split_at":           # 1.9: 한 블록에 붙은 두 화자의 발언을 이름표 앞에서 나눔
                first, second = _split_block(b, overrides[ov]["at"])
                out.append(first)
                b = second
            else:
                b = _apply_override(b, t, overrides[ov], log)
            if b is None:
                continue
            t = b.render().strip()
        if any(d.fullmatch(t) for d in drops):
            log.removed.append({"kind": "rule_drop", "page": b.page_start, "text": t})
            continue
        if chart and b.type == "table" and is_chart_axis_table(b.lines, chart.get("min_ratio", 0.6),
                                                                chart.get("min_run", 5)):
            log.removed.append({"kind": "chart_axis_table", "page": b.page_start, "text": t})
            continue
        if demote and b.type == "heading" and (len(t) > demote.get("max_chars", 10**9)
                                               or (t and t[-1] in demote.get("terminal", ""))):
            b = Block("paragraph", b.lines, b.page_start, b.page_end, src={**b.src, "demoted_heading": True})
        if b.type != "heading" and any(h.fullmatch(t) for h in heads):
            b = Block("heading", b.lines, b.page_start, b.page_end, level=1, src=b.src)
        out.append(b)
    if overrides and any(n != 1 for n in used):
        bad = [(overrides[i].get("match") or overrides[i]["match_start"])[:40] for i, n in enumerate(used) if n != 1]
        raise ValueError(f"block_overrides가 블록 정확히 1개와 맞지 않음: {bad}")
    return out


def _split_block(b: Block, at: str) -> tuple[Block, Block]:
    """1.9 block_overrides action split_at(문서별 규칙): 블록을 문자열 at이 시작하는 곳에서 두 블록으로 나눈다(글자 추가·삭제 없음).
    PDF 녹취에서 질문 문단 끝에 답변 이름표('RAY DALIO: …')가 붙어 한 블록이 된 경우. at은 블록 안에 정확히 한 번 있어야 함.
    match 대신 match_start(블록 앞부분)로 블록을 찾을 수 있다."""
    hits = [(i, ln.find(at)) for i, ln in enumerate(b.lines) if at in ln]
    if len(hits) != 1 or sum(ln.count(at) for ln in b.lines) != 1:
        raise ValueError(f"split_at: 블록 안에서 {at!r}가 정확히 한 번이 아님")
    i, k = hits[0]
    head = b.lines[:i] + ([b.lines[i][:k].rstrip()] if b.lines[i][:k].strip() else [])
    tail = [b.lines[i][k:]] + b.lines[i + 1:]
    if not head:
        raise ValueError(f"split_at: {at!r} 앞에 남는 글자가 없음")
    return (Block(b.type, head, b.page_start, b.page_end, b.level, src={**b.src, "override": "split_at"}),
            Block(b.type, tail, b.page_start, b.page_end, b.level, src={**b.src, "override": "split_at"}))


def _apply_override(b: Block, t: str, o: dict, log: CharLog) -> Block | None:
    """1.5 block_overrides(P1 차트 잔여, 문서별 규칙에만 둠): 원문 쪽·텍스트가 정확히 같은 블록 하나에 적용.
    action drop        → 블록 제거(kind=chart_residue 기록)
    action retype      → 유형만 바꿈(예: 표로 오인된 본문 문장·표 행 → paragraph). 텍스트 그대로
    action keep_tokens → keep(조각 목록)만 남기고 나머지 토큰 제거. 남기는 토큰은 모두 원래 블록 토큰에서
                         가져와야 함(새 글자 추가 금지 — 아니면 중단). 제거한 토큰은 하나씩 기록."""
    act = o["action"]
    if act == "drop":
        log.removed.append({"kind": "chart_residue", "page": b.page_start, "text": t})
        return None
    if act == "retype":
        return Block(o["type"], b.lines, b.page_start, b.page_end, src={**b.src, "override": "retype"})
    if act == "keep_tokens":
        pool = Counter(t.split())
        keep_lines = []
        for frag in o["keep"]:
            for tok in frag.split():
                if pool[tok] <= 0:
                    raise ValueError(f"keep_tokens: 원래 블록에 없는 토큰 {tok!r} ({t[:40]!r})")
                pool[tok] -= 1
            keep_lines.append(frag)
        for tok, n in pool.items():
            for _ in range(n):
                log.removed.append({"kind": "chart_residue", "page": b.page_start, "text": tok})
        return Block(o.get("type", "paragraph"), keep_lines, b.page_start, b.page_end,
                     src={**b.src, "override": "keep_tokens"})
    raise ValueError(f"알 수 없는 block_overrides action: {act}")


class _ClassParser(HTMLParser):
    """1.7 (2026-12-04) class_blocks 규칙: 지정한 class를 가진 요소의 텍스트만 블록으로 모은다.
    표로 짠 옛 페이지(2000년대 MSN MoneyCentral의 Wayback 사본 등)에서 본문 칸과 시세·메뉴 칸이 같은 표에 섞여
    일반 해석으로는 본문만 고를 수 없을 때 쓴다. 요소 하나 = 블록 하나(안쪽 인라인 태그 글자 포함)."""

    def __init__(self, kinds: dict[str, str], skip_tags: tuple = ()):
        super().__init__(convert_charrefs=True)
        self.kinds = kinds                  # class 이름 → 블록 종류(paragraph / heading)
        self.skip_tags = set(skip_tags)     # 대상 요소 안에서 통째로 뺄 태그(본문 칸 안에 끼운 홍보 상자 표 등)
        self.inner_skip: list = []          # [태그, 깊이]
        self.stack: list = []               # 열린 대상 요소 [태그, 깊이, 종류, 글자 목록]
        self.skip = 0
        self.out: list[tuple[str, str]] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.stack and self.inner_skip:
            if tag == self.inner_skip[0]:
                self.inner_skip[1] += 1
            return
        if self.stack and tag in self.skip_tags:
            self.inner_skip = [tag, 1]
            return
        if self.stack:
            if tag == self.stack[0][0] and tag not in VOID_TAGS:
                self.stack[0][1] += 1
            if tag == "br":
                self.stack[0][3].append(" ")
            return
        cls = set(dict((k.lower(), v or "") for k, v in attrs).get("class", "").split())
        hit = next((self.kinds[c] for c in cls if c in self.kinds), None)
        if hit and tag not in VOID_TAGS:
            self.stack = [[tag, 1, hit, []]]

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip -= 1
            return
        if self.inner_skip:
            if tag == self.inner_skip[0]:
                self.inner_skip[1] -= 1
                if self.inner_skip[1] == 0:
                    self.inner_skip = []
            return
        if self.stack and tag == self.stack[0][0]:
            self.stack[0][1] -= 1
            if self.stack[0][1] == 0:
                t = clean_spaces("".join(self.stack[0][3])).strip()
                if t:
                    self.out.append((self.stack[0][2], t))
                self.stack = []

    def handle_data(self, data):
        if self.stack and not self.skip and not self.inner_skip:
            self.stack[0][3].append(data)


def extract_html(raw: bytes, doc_rules: dict, sig_names: list[str], log: CharLog) -> list[Block]:
    text = content_region(decode_html(raw, doc_rules["encoding"]), doc_rules)
    if doc_rules.get("class_blocks"):
        cp = _ClassParser(doc_rules["class_blocks"], tuple(doc_rules.get("class_blocks_skip_tags", [])))
        cp.feed(text)
        cp.close()
        return apply_block_rules([Block("heading", [t], level=2) if k == "heading" else Block("paragraph", [t])
                                  for k, t in cp.out], doc_rules, log)
    p = _Parser(br_as_space=bool(doc_rules.get("br_as_space")), skip_classes=tuple(doc_rules.get("skip_classes", [])),
                heading_tags=bool(doc_rules.get("heading_tags")), li_sticky=bool(doc_rules.get("li_sticky")))
    bold_speaker = doc_rules.get("bold_speaker")     # 1.7: 굵은 문단의 화자(그 문단만, 이어지는 문단은 원래 화자)
    bh = doc_rules.get("bold_heading")     # 1.4: 굵은 문단을 제목으로 볼 조건 {"max_chars": n, "no_terminal_punct": true}
    p.feed(text)
    p.close()

    blocks: list[Block] = []
    for unit in p.units:
        kind = unit[0]
        if kind == "pre":
            blocks.extend(_pre_blocks(unit[1], sig_names, log, bool(doc_rules.get("italic_headings"))))
        elif kind == "table":
            rows = []
            for row in unit[1]:
                cells = [clean_spaces(c).strip() for c in row]
                cells = [c for c in cells if c]
                if cells:
                    rows.append("\t".join(cells))
            if len(rows) == 1 and rows[0] in doc_rules.get("table_headings", []):
                # 1.3: 표 칸 안에 놓인 부록 제목(1990 "APPENDIX A/B")을 1단계 제목으로 (규칙 table_headings인 문서만)
                blocks.append(Block("heading", rows, level=1))
            elif rows:
                blocks.append(Block("table", rows))
        else:
            runs, attrs = unit[1], unit[2]
            t = clean_spaces(_plain(runs)).strip()
            if not t:
                continue
            if attrs.get("li_number"):
                marker = f"{attrs['li_number']}."
                log.added[marker] += 1
                blocks.append(Block("list_item", [f"{marker} {t}"], src={"added_marker": marker}))
            elif attrs.get("in_li"):
                blocks.append(Block("list_item", [f"{BULLET} {t}"], src={"added_marker": BULLET}))
                log.added[BULLET] += 1
            elif is_separator([t]):
                blocks.append(Block("separator", [t]))
            elif attrs.get("heading"):
                blocks.append(Block("heading", [t], level=attrs["heading"]))
            elif bold_speaker and _all_bold(runs):
                # 1.7 bold_speaker: 질문만 굵게 쓴 인터뷰(이름표 없음) — 굵은 문단 = 질문자 문단(제목으로 보지 않음)
                blocks.append(Block("paragraph", [t], src={"speaker": bold_speaker}))
            elif _all_bold(runs) and (not bh or (len(t) <= bh.get("max_chars", 10**9) and not (
                    bh.get("no_terminal_punct") and re.search(r"[.!?:;,]['\"’”)]*$", t)))):
                blocks.append(Block("heading", [t], level=1 if attrs.get("align") == "center" else 2))
            elif _all_italic(runs) and blocks and blocks[-1].type == "table":
                blocks.append(Block("table_note", [t]))
            else:
                blocks.append(Block("paragraph", [t]))
    return apply_block_rules(blocks, doc_rules, log)
