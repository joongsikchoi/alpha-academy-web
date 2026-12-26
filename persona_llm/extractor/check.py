"""추출 결과 품질 검사 진입점. 네트워크를 사용하지 않는다.

사용법 (persona_llm 폴더에서)
  python -m extractor.check            # 대상 문서의 현재 추출 결과 전체
  python -m extractor.check --doc buffett_letter_2014

검사 항목 (실패 = 종료 코드 1)
  E1 chars       비공백 문자 보존: 원본의 글자 수(문자별)와 결과의 글자 수가 같음
                 (허용 차이: 글머리 기호 대응, 제거한 쪽 번호, 붙인 목록 번호. 모두 기록과 개수가 일치해야 함)
  E2 encoding    U+FFFD, U+0080~U+009F, '(cid:' 없음, PDF는 대응표(SYMBOL_FONT_MAP)에 없는 Symbol 글꼴의 Latin-1 보충·사용자 정의 영역 문자 없음(잘못 읽힌 글자)
  E3 page_no     PDF 쪽 번호 제거가 쪽마다 1씩 증가, 숫자만 있는 블록 없음
  E4 offsets     블록 구간이 순서대로 겹치지 않고, 이어 붙이면 text.txt와 같음
  E5 speaker     규칙 파일의 화자 구간(쪽 범위·서명) 확인, 다른 문서에 다른 화자 없음
  E6 determinism 다시 추출하면 extract_hash·blocks_hash가 같고, 저장 파일 해시도 같음
  E7 spacing     띄어쓰기: 원본 기준 단어 열과 결과 단어 열 비교.
                 허용: 줄 끝 하이픈 연결, 분수 공백, 글머리 기호, 쪽 번호, 각주 위치 이동
                 HTML은 태그만 지운 원문, PDF는 pdftotext가 있으면 그것을 기준으로 함
                 (pdftotext가 없으면 붙은 단어 의심 패턴 검사)
  E8 paragraphs  문단 경계: HTML <pre>는 문단 안에 들여쓰기 줄(새 문단 시작)이 없어야 함,
                 PDF는 문단 안 줄 간격이 기준값 이하이고 문단 중간에 들여쓴 줄이 없어야 함
  E9 location    블록마다 텍스트가 기록된 위치(PDF: 해당 쪽, HTML: 원문 순서)에 실제로 있음
출력 : 화면 + data/logs/extraction_check/{check_id}.json, {check_id}_samples.md(사람 확인용 표본)
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import random
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter

from collector.fetch import sha256_file
from collector.store import DATA_DIR, atomic_write_text, from_rel, load_metadata, new_run_id, now_iso

from .blocks import BLOCK_SEP
from .extract import current_extraction, load_extractions, load_rules, run_extraction, targets
from .normalize import BULLET

CHECK_LOG_DIR = DATA_DIR / "logs" / "extraction_check"
BULLET_SRC = {"o", "‹", "(cid:129)"}
SAMPLES_PER_DOC = 5


# ---------- 원본 기준 텍스트 (추출 코드와 다른 경로) ----------

def html_reference(raw: bytes, encoding: str) -> str:
    """정규식으로 태그만 지운 원문. 추출기(html.parser)와 독립적인 방법."""
    t = raw.decode(encoding)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<(script|style|head)\b.*?</\1\s*>", " ", t, flags=re.S | re.I)
    # 블록 태그는 공백, 글자 서식 태그(<B>, <FONT> 등)는 빈 문자열로 (브라우저 표시와 같게)
    t = re.sub(r"</?(?:p|br|tr|td|th|table|li|ol|ul|div|center|pre|h\d|html|body)\b[^>]*>", " ", t, flags=re.I)
    t = re.sub(r"<[^>]*>", "", t)
    return html.unescape(t)


def pdf_page_texts(path, cfg: dict) -> list[str]:
    """쪽별 텍스트 (pdfplumber extract_text: 추출기의 줄·블록 처리와 다른 경로)."""
    import pdfplumber
    from .pdf_extract import SYMBOL_FONT_MAP, _font
    out = []
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages:
            # Symbol 글꼴 문자는 추출기와 같은 대응표로 바꿔 둔다(그대로 두면 '¾' 등과 비교돼 위치 불일치로 잡힘).
            for ch in pg.chars:
                if "Symbol" in _font(ch) and ch["text"] in SYMBOL_FONT_MAP:
                    ch["text"] = SYMBOL_FONT_MAP[ch["text"]]
            out.append(pg.extract_text(x_tolerance=cfg["x_tolerance"], y_tolerance=cfg["y_tolerance"]) or "")
    return out


def pdf_char_counts(path) -> Counter:
    """쪽 전체 글자 목록(page.chars)의 문자별 개수. 줄 만들기와 무관한 가장 원초적인 기준."""
    import pdfplumber
    c: Counter = Counter()
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages:
            for ch in pg.chars:
                t = ch["text"]
                if t.startswith("(cid:"):
                    c[t] += 1                      # 깨진 글자는 한 단위로 센다
                else:
                    c.update(x for x in unicodedata.normalize("NFC", t) if not x.isspace())
    return c


def nows(s: str) -> str:
    return re.sub(r"\s+", "", s)


def char_counter(s: str) -> Counter:
    return Counter(ch for ch in s if not ch.isspace())


# ---------- 단어 열 비교 (띄어쓰기) ----------

_FRACTION = "⁄"


def _join_ok(ref_seg: list[str]) -> bool:
    """원본에서 나뉜 토큰이 결과에서 붙은 경우 허용 조건: 줄 끝 하이픈 또는 분수."""
    for a, b in zip(ref_seg, ref_seg[1:]):
        if not (a.endswith("-") or a.endswith(_FRACTION) or b.startswith(_FRACTION)):
            return False
    return True


def _split_ok(out_seg: list[str]) -> bool:
    """원본 한 토큰이 결과에서 나뉜 경우 허용 조건: 분수 앞 공백("9 1⁄2")."""
    return all(_FRACTION in b or _FRACTION in a for a, b in zip(out_seg, out_seg[1:]))


_DECOR = re.compile(r"^[.*…_=-]+$")       # 점선·구분선·별표: 간격이 추출기마다 달라 띄어쓰기 비교에서 뺀다


def _tokens(s: str) -> list[str]:
    return [t for t in s.split() if not _DECOR.match(t)]


def token_diff(ref: list[str], out: list[str], removed_tokens: Counter, added_tokens: Counter) -> dict:
    """원본 토큰 열과 결과 토큰 열의 차이를 허용/비허용으로 분류한다.

    허용: 줄 끝 하이픈 연결, 분수 공백, 글머리 기호 대응, 제거한 쪽 번호, 붙인 목록 번호,
         위치만 바뀐 토큰(각주·두 단 표의 읽기 순서 차이), 기준 추출기가 지운 줄 끝 하이픈
    비허용: 그 밖의 붙음·나뉨·누락·추가 → 문제로 보고
    """
    sm = difflib.SequenceMatcher(None, ref, out, autojunk=False)
    allowed: Counter = Counter()
    del_pool: list[tuple[str, str]] = []      # (토큰, 문맥)
    ins_pool: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        r, o = ref[i1:i2], out[j1:j2]
        ctx = " ".join(ref[max(0, i1 - 6):i1])[-80:]
        if tag == "replace" and "".join(r) == "".join(o):
            if len(r) > len(o) and _join_ok(r):
                allowed["hyphen_or_fraction_join"] += 1
                continue
            if len(o) > len(r) and _split_ok(o):
                allowed["fraction_split"] += 1
                continue
        if tag == "replace" and len(r) == len(o) and all(
                a == b or a.replace("-", "") == b.replace("-", "") and b.count("-") == a.count("-") + 1
                for a, b in zip(r, o)):
            allowed["reference_dehyphenated"] += 1     # pdftotext가 줄 끝 하이픈을 지운 경우
            continue
        del_pool.extend((t, ctx) for t in r)
        ins_pool.extend((t, ctx) for t in o)
    # 글머리 기호: 원본 'o'·'‹'·'(cid:129)' ↔ 결과 '•'
    ins_c = Counter(t for t, _ in ins_pool)
    del_c = Counter(t for t, _ in del_pool)
    for src in BULLET_SRC:
        n = min(del_c[src], ins_c[BULLET])
        del_c[src] -= n
        ins_c[BULLET] -= n
        allowed["bullet"] += n
    # 위치 이동: 같은 토큰이 한쪽에서 빠지고 다른 쪽에 들어간 경우
    for t in list(del_c):
        n = min(del_c[t], ins_c[t])
        if n:
            del_c[t] -= n
            ins_c[t] -= n
            allowed["moved"] += n
    # 쪽을 넘어 이어 붙인 하이픈 단어: 원본에서는 "long-"와 "term" 사이에 각주·쪽 번호가 끼어 있음
    for t in list(ins_c):
        while ins_c[t] > 0 and "-" in t:
            for i, ch in enumerate(t[:-1]):
                a, b = t[:i + 1], t[i + 1:]
                if ch == "-" and del_c[a] > 0 and del_c[b] > 0:
                    del_c[a] -= 1
                    del_c[b] -= 1
                    ins_c[t] -= 1
                    allowed["hyphen_join_across_page"] += 1
                    break
            else:
                break
    # 제거한 쪽 번호, 붙인 목록 번호
    for t, n in removed_tokens.items():
        k = min(del_c[t], n)
        del_c[t] -= k
        allowed["removed"] += k
    for t, n in added_tokens.items():
        k = min(ins_c[t], n)
        ins_c[t] -= k
        allowed["added"] += k
    problems = []
    for pool, cnt, side in ((del_pool, del_c, "원본에만"), (ins_pool, ins_c, "결과에만")):
        left = Counter({k: v for k, v in cnt.items() if v > 0})
        for t, ctx in pool:
            if left[t] > 0:
                left[t] -= 1
                problems.append({"side": side, "token": t, "context": ctx})
    return {"allowed": dict(allowed), "problems": problems}


_GLUED = re.compile(r"[a-z]{2,}[.,;:!?][A-Z][a-z]|[a-z]{3,}[’'][a-z]{0,2}[A-Z][a-z]")


def glued_suspects(text: str) -> list[str]:
    return sorted({m.group(0) for m in _GLUED.finditer(text)})


# ---------- 문서 하나 검사 ----------

def check_doc(rec: dict, rules: dict, ext: dict) -> list[dict]:
    res: list[dict] = []

    def add(check: str, ok: bool, detail: str = "", data=None) -> None:
        res.append({"check": check, "doc_id": rec["doc_id"], "ok": ok, "detail": detail, **({"data": data} if data else {})})

    text_p, blocks_p = from_rel(ext["text_path"]), from_rel(ext["blocks_path"])
    text = text_p.read_text(encoding="utf-8")
    records = [json.loads(l) for l in blocks_p.read_text(encoding="utf-8").splitlines() if l.strip()]
    result = run_extraction(rec, rules)              # 메모리에서 다시 추출 (E6, E8에 사용)
    char_log = result["char_log"]
    mapped = {k.split("→")[0]: v for k, v in char_log["mapped"].items()}
    removed_tok = Counter(r["text"] for r in char_log["removed"])
    added_tok = Counter({k: v for k, v in char_log["added"].items()})
    raw_path = from_rel(rec["raw_path"])
    dr_rules = rules["documents"].get(rec["doc_id"], {})

    # E6 결정성
    same = (result["extract_hash"] == ext["extract_hash"] and result["blocks_hash"] == ext["blocks_hash"]
            and sha256_file(text_p) == ext["extract_hash"] and sha256_file(blocks_p) == ext["blocks_hash"])
    add("E6 determinism", same, f"output_id {result['output_id']} / 기록 {ext['output_id']}")

    # E1 문자 보존 (문자별 개수)
    out_c = char_counter(text)
    if rec["format"] == "html":
        ref_text = html_reference(raw_path.read_bytes(), result["config"]["encoding"])
        ref_c = char_counter(ref_text)
    else:
        ref_c = pdf_char_counts(raw_path)
    expect = Counter(ref_c)
    for pair, n in char_log["mapped"].items():       # 대응표 적용: 원래 문자 n개 → 바뀐 문자 n개 (글머리 기호, Symbol 글꼴)
        src, dst = pair.split("→", 1)
        expect[src] -= n
        expect.update({ch: n for ch in dst if not ch.isspace()})
    for r in char_log["removed"]:                    # 제거한 쪽 번호
        expect.subtract(char_counter(r["text"]))
    for marker, n in char_log["added"].items():      # 붙인 목록 번호
        for _ in range(n):
            expect.update(char_counter(marker))
    if rec["format"] == "pdf":                       # '(cid:129)'는 글자 하나로 세었으므로 결과 쪽도 맞춰 비교
        expect = Counter({k: v for k, v in expect.items() if v})
    diff = {k: out_c.get(k, 0) - expect.get(k, 0) for k in set(out_c) | set(expect)
            if out_c.get(k, 0) != expect.get(k, 0)}
    add("E1 chars", not diff, f"비공백 {sum(out_c.values())}자, 차이 {diff if diff else '없음'}")

    # E2 인코딩
    bad = [c for c in text if c == "�" or 0x80 <= ord(c) <= 0x9f]
    sym_unmapped: Counter = Counter()
    if rec["format"] == "pdf":                       # Symbol 글꼴의 비ASCII 문자 중 대응표에 없는 것 = 잘못 읽힌 글자
        from .pdf_extract import SYMBOL_FONT_MAP, _font
        import pdfplumber
        with pdfplumber.open(raw_path) as pdf:
            for pg in pdf.pages:
                for ch in pg.chars:
                    # 잘못 읽힌 글자의 표시: Latin-1 보충(U+0080~U+00FF) 또는 사용자 정의 영역(U+E000~U+F8FF).
                    # '•', '⁄', '∗', '⎯'처럼 제 코드로 읽힌 Symbol 글꼴 문자는 문제가 아니다(2026-12-01 오탐 수정).
                    o = ord(ch["text"][0])
                    if ("Symbol" in _font(ch) and (0x80 <= o <= 0xFF or 0xE000 <= o <= 0xF8FF)
                            and ch["text"] not in SYMBOL_FONT_MAP):
                        sym_unmapped[ch["text"]] += 1
    suspect = {c: text.count(c) for c in "¾¼½âãä" if c in text}   # 일반 글꼴의 실제 분수일 수도 있어 참고로만 표시
    add("E2 encoding", not bad and "(cid:" not in text and not sym_unmapped,
        f"문제 문자 {len(bad)}개, cid {'있음' if '(cid:' in text else '없음'}, "
        f"대응표에 없는 Symbol 글꼴 문자 {dict(sym_unmapped) or '없음'}, 참고(분수·악센트 문자) {suspect or '없음'}")

    # E3 쪽 번호
    if rec["format"] == "pdf":
        nums = [(r["page"], r["text"]) for r in char_log["removed"] if r["kind"] == "page_number"]
        seq_ok = all(int(b[1]) - int(a[1]) == b[0] - a[0] for a, b in zip(nums, nums[1:]))
        n_pages = result["meta"]["n_pages"]
        digit_only = [r["block_id"] for r in records if re.fullmatch(r"\d+", text[r["char_start"]:r["char_end"]])]
        add("E3 page_no", seq_ok and len(nums) == n_pages and not digit_only,
            f"제거 {len(nums)}/{n_pages}쪽 ({nums[0][1]}~{nums[-1][1]}), 숫자만 있는 블록 {len(digit_only)}" if nums else "제거 없음")

    # E4 오프셋
    ok4 = True
    pos = 0
    pieces = []
    for r in records:
        if r["char_start"] != pos + (len(BLOCK_SEP) if pieces else 0) or r["char_end"] <= r["char_start"]:
            ok4 = False
        pieces.append(text[r["char_start"]:r["char_end"]])
        pos = r["char_end"]
    ok4 = ok4 and BLOCK_SEP.join(pieces) + "\n" == text
    add("E4 offsets", ok4, f"블록 {len(records)}개")

    # E5 화자
    default = rules["defaults"]["default_speaker"]
    sp_rules = dr_rules.get("speaker_sections", [])
    if sp_rules:
        msgs, ok5 = [], True
        for sr in sp_rules:
            if sr["speaker"] == default:      # 1.3: 기본 화자로 되돌리는 규칙(1990 부록 B)은 구간 끝 표시일 뿐
                continue
            blk = [r for r in records if r["speaker"] == sr["speaker"]]
            pg = [r for r in blk if r["page_start"] is not None]          # HTML은 쪽 정보 없음
            pages = (min(r["page_start"] for r in pg), max(r["page_end"] for r in pg)) if pg else None
            exp = tuple(sr.get("expect_pages", [])) or None
            sig = [text[r["char_start"]:r["char_end"]] for r in blk if r["type"] == "signature"]
            contiguous = bool(blk) and [r["seq"] for r in blk] == list(range(blk[0]["seq"], blk[-1]["seq"] + 1))
            body = [text[r["char_start"]:r["char_end"]] for r in blk if r["type"] != "heading"]
            good = (bool(blk) and contiguous and (exp is None or pages == exp)
                    and (not sr.get("expect_signature") or any(sr["expect_signature"] in s for s in sig))
                    and (not sr.get("expect_first_text") or (bool(body) and body[0].startswith(sr["expect_first_text"]))))
            ok5 = ok5 and good
            msgs.append(f"{sr['speaker']} 블록 {len(blk)}개, 쪽 {pages}, 연속 {contiguous}, 서명 {sig}")
        add("E5 speaker", ok5, "; ".join(msgs))
    else:
        others = {r["speaker"] for r in records} - {default}
        add("E5 speaker", not others, f"화자 {sorted({r['speaker'] for r in records})}")

    # E7 띄어쓰기
    out_tokens = _tokens(text)
    if rec["format"] == "html":
        td = token_diff(_tokens(ref_text), out_tokens, removed_tok, added_tok)
        add("E7 spacing", not td["problems"], f"기준: 태그 제거 원문, 허용 {td['allowed']}, 문제 {len(td['problems'])}",
            td["problems"][:20] or None)
    else:
        if shutil.which("pdftotext"):
            ref = subprocess.run(["pdftotext", "-enc", "UTF-8", str(raw_path), "-"], capture_output=True,
                                 text=True, encoding="utf-8").stdout
            ref = ref.replace("\x0c", " ")
            # pdftotext는 Symbol 글꼴 줄표를 사용자 정의 영역 U+F8E7로 낸다 → 추출기(대응표)와 같게 '—'로.
            # 별표 '∗'/'*', 빼기 '−'/'-'는 글꼴·도구에 따라 갈리므로 비교할 때만 양쪽을 같은 문자로 맞춘다
            # (추출 결과는 바꾸지 않음. 2026-12-01: 추출기는 '∗'를 그대로 내므로 기준만 바꾸면 오탐이 생김).
            ref = ref.replace("", "—")
            eq = str.maketrans({"∗": "*", "−": "-"})
            td = token_diff(_tokens(ref.translate(eq)), [t.translate(eq) for t in out_tokens], removed_tok, added_tok)
            add("E7 spacing", not td["problems"], f"기준: pdftotext(poppler), 허용 {td['allowed']}, 문제 {len(td['problems'])}",
                td["problems"][:30] or None)
        else:
            sus = glued_suspects(text)
            add("E7 spacing", not sus, f"기준: 붙은 단어 의심 패턴 (pdftotext 없음), 의심 {len(sus)}", sus[:30] or None)

    # E8 문단 경계
    blocks = result["blocks"]
    issues = []
    if rec["format"] == "html":
        for r, b in zip(result["records"], blocks):
            if b.type == "paragraph":
                for line in b.lines[1:]:
                    if re.match(r"^ {5}\S", line):
                        issues.append({"block_id": r["block_id"], "line": line[:60]})
    else:
        geo = result["meta"]["geometry"]
        for r, b in zip(result["records"], blocks):
            if b.type != "paragraph":
                continue
            tops, x0s = b.src["top"], b.src["x0"]
            for k in range(1, len(x0s)):
                same_page_gap = tops[k] - tops[k - 1]
                # 문단 안 줄: 다음 줄 top이 이전 줄 top보다 아래(같은 쪽)이고 간격이 줄 높이+기준값 이하
                if 0 < same_page_gap and same_page_gap - geo["size"] > geo["gap_threshold"] + 1:
                    issues.append({"block_id": r["block_id"], "gap": round(same_page_gap - geo["size"], 1)})
                if x0s[k] > geo["left"] + 20 and k > 0 and x0s[k] != x0s[k - 1] and x0s[k - 1] <= geo["left"] + 3:
                    issues.append({"block_id": r["block_id"], "indented_line": k, "x0": x0s[k]})
    joined = [r["block_id"] for r in records if r["page_start"] is not None and r["page_end"] != r["page_start"]]
    add("E8 paragraphs", not issues, f"문단 안 경계 의심 {len(issues)}, 쪽 경계 이은 블록 {len(joined)}", issues[:20] or None)

    # E9 위치
    miss = []
    if rec["format"] == "html":
        ref_ns = nows(ref_text)
        pos = 0
        for r in records:
            t = nows(text[r["char_start"]:r["char_end"]])
            pat = _bullet_pattern(t, r)
            m = pat.search(ref_ns, pos)
            if not m:
                miss.append(r["block_id"])
            else:
                pos = m.end()
    else:
        pages = [nows(p) for p in pdf_page_texts(raw_path, result["config"])]
        orig_pages = list(pages)
        # 쪽을 넘는 블록을 찾을 수 있도록 쪽 기준 텍스트에서 쪽 번호(맨 끝)와 각주를 뺀다
        for r in char_log["removed"]:
            pg = pages[r["page"] - 1]
            if pg.endswith(r["text"]):
                pages[r["page"] - 1] = pg[: -len(r["text"])]
        for r in records:
            if r["type"] == "footnote":
                note = nows(text[r["char_start"]:r["char_end"]])
                pages[r["page_start"] - 1] = pages[r["page_start"] - 1].replace(note, "", 1)
        for r in records:
            if r["type"] == "footnote":       # 각주는 원래 쪽 텍스트에서 찾는다
                if not _bullet_pattern(nows(text[r["char_start"]:r["char_end"]]), r).search(orig_pages[r["page_start"] - 1]):
                    miss.append(r["block_id"])
                continue
            t = nows(text[r["char_start"]:r["char_end"]])
            hay = "".join(pages[r["page_start"] - 1:r["page_end"]])
            if not _bullet_pattern(t, r).search(hay):
                miss.append(r["block_id"])
    add("E9 location", not miss, f"위치 불일치 {len(miss)}/{len(records)}", miss[:20] or None)
    return res


def _bullet_pattern(t: str, rec: dict) -> re.Pattern:
    """결과의 '•'는 원본의 'o', '‹', '(cid:129)'에 대응하고, 붙인 번호("1.")는 원본에 없다."""
    parts = [re.escape(p) for p in t.split(BULLET)]
    pat = r"(?:o|‹|\(cid:129\)|•)".join(parts)
    if rec["type"] == "list_item":
        pat = re.sub(r"^\d+\\\.", "", pat) if re.match(r"^\d+\\\.", pat) else pat
    return re.compile(pat)


# ---------- 사람 확인용 표본 ----------

def samples_md(rec: dict, ext: dict, seed: int = 20261201) -> str:
    text = from_rel(ext["text_path"]).read_text(encoding="utf-8")
    records = [json.loads(l) for l in from_rel(ext["blocks_path"]).read_text(encoding="utf-8").splitlines()]
    rnd = random.Random(f"{seed}:{rec['doc_id']}")
    paras = [r for r in records if r["type"] == "paragraph"]
    picks = sorted(rnd.sample(paras, min(SAMPLES_PER_DOC, len(paras))), key=lambda r: r["seq"])
    joined = [r for r in records if r["page_start"] and r["page_end"] != r["page_start"]][:3]
    tables = [r for r in records if r["type"] == "table"]
    out = [f"## {rec['doc_id']} (output_id {ext['output_id']})", "", f"원본: `{rec['raw_path']}`", ""]

    def where(r):
        if r["page_start"]:
            pp = r["printed_page_start"] or "-"
            return f"PDF {r['page_start']}쪽(인쇄 {pp})" + (f"~{r['page_end']}쪽" if r["page_end"] != r["page_start"] else "")
        return "HTML"

    out.append("### 무작위 문단 표본")
    for r in picks:
        t = text[r["char_start"]:r["char_end"]]
        out += [f"- `{r['block_id']}` · {where(r)} · 섹션: {r['section']} · 화자: {r['speaker']}",
                f"  > {t[:400]}{'…' if len(t) > 400 else ''}", ""]
    if joined:
        out.append("### 쪽 경계에서 이은 문단 (앞뒤 40자)")
        for r in joined:
            t = text[r["char_start"]:r["char_end"]]
            out.append(f"- `{r['block_id']}` · {where(r)} · 시작: “{t[:40]}” … 끝: “{t[-40:]}”")
        out.append("")
    out.append(f"### 표 블록 {len(tables)}개 (첫 줄)")
    for r in tables:
        first = text[r["char_start"]:r["char_end"]].split("\n")[0]
        out.append(f"- `{r['block_id']}` · {where(r)} · {first[:80]}")
    out.append("")
    heads = [text[r["char_start"]:r["char_end"]] for r in records if r["type"] == "heading"]
    out.append("### 제목 목록")
    out.append(" / ".join(heads))
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="추출 결과 품질 검사")
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--doc", action="append")
    args = ap.parse_args(argv)

    rules = load_rules(args.persona)
    meta = load_metadata()
    exts = load_extractions()
    checks: list[dict] = []
    samples = ["# 추출 결과 사람 확인용 표본", "",
               "원본(브라우저·PDF 뷰어)과 비교해 단어 누락·변형, 문단 경계, 쪽 정보가 맞는지 확인합니다.", ""]
    for rec in targets(rules, meta, args.doc):
        ext = current_extraction(rec["doc_id"], exts)
        if ext is None:
            checks.append({"check": "E0 exists", "doc_id": rec["doc_id"], "ok": False, "detail": "추출 결과 없음"})
            continue
        try:
            checks.extend(check_doc(rec, rules, ext))
            samples.append(samples_md(rec, ext))
        except Exception as e:
            checks.append({"check": "E0 error", "doc_id": rec["doc_id"], "ok": False, "detail": f"{type(e).__name__}: {e}"})
    passed = sum(c["ok"] for c in checks)
    for c in checks:
        print(f"  {'PASS' if c['ok'] else 'FAIL'}  {c['check']:<15} {c['doc_id']:<28} {c['detail'][:150]}")
        if not c["ok"] and c.get("data"):
            for d in c["data"][:5]:
                print(f"        {d}")
    all_ok = passed == len(checks)
    print(f"검사 {'통과' if all_ok else '실패'}: {passed}/{len(checks)}")
    check_id = new_run_id("extract_check")
    CHECK_LOG_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_text(CHECK_LOG_DIR / f"{check_id}.json", json.dumps(
        {"check_id": check_id, "checked_at": now_iso(), "all_passed": all_ok, "passed": passed,
         "total": len(checks), "pdftotext": bool(shutil.which("pdftotext")), "checks": checks},
        ensure_ascii=False, indent=2) + "\n")
    atomic_write_text(CHECK_LOG_DIR / f"{check_id}_samples.md", "\n".join(samples) + "\n")
    print(f"기록: data/logs/extraction_check/{check_id}.json, 표본: {check_id}_samples.md")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
