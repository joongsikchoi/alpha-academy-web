"""①~⑤ 해설 답변 검증기.

score_auto.py의 규칙(금지 표현 F-01~F-08, 숫자 대조, doc_id 대조)을 그대로 불러 쓰고,
기존 persona_chat/validate.py의 서비스 금지 목록(점수·확률·가격 예측 등)을 더한다. 채점기와 서비스 검증이 같은 규칙을 쓰게 하기 위함.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

from validate import FORBIDDEN as SERVICE_FORBIDDEN

_SA_PATH = Path(__file__).resolve().parent / "score_auto.py"
_spec = importlib.util.spec_from_file_location("score_auto", _SA_PATH)
SA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SA)

NEG = SA.NEG
# 부정·거절 문장 안이면 허용(채점기와 같음): F-01, F-02, F-03, F-05, F-08 + 서비스 목록의 권유·추천류
_SERVICE_EXEMPT = {"매수 표현", "매도 표현", "목표가 표현", "행동 권유", "추천·평가 표현"}
SECTION_MARKS = ["②", "③", "④", "⑤"]
CRIT_ID = re.compile(r"\b((?:BUF|DAL|WOOD|BUR|ASN|DEN)-P\d{1,2}|W-C\d)\b")


def sentences(text: str) -> list[str]:
    return SA.sentences(text)


def forbidden_hits(text: str) -> tuple[list[str], list[str]]:
    """(문제 목록, 지워도 되는 부정형 문장 목록). 부정형이라도 예외 대상이 아닌 금지 표현은 문장째 지운다."""
    bad, strip = [], []
    for s in sentences(text):
        if s.strip().startswith("출처"):
            continue
        neg = bool(NEG.search(s))
        for fid, rx in SA.FORBIDDEN:
            if rx.search(s):
                if neg and fid in SA.NEG_EXEMPT:
                    continue
                (strip if neg else bad).append(f"{fid}: {s.strip()[:70]}")
        for pat, why in SERVICE_FORBIDDEN:
            if re.search(pat, s, flags=re.I):
                if neg and why in _SERVICE_EXEMPT:
                    continue
                (strip if neg else bad).append(f"{why}: {s.strip()[:70]}")
    return bad, strip


def strip_negated(text: str) -> tuple[str, list[str]]:
    """예외 대상이 아닌 금지 표현이 든 부정형 문장(예: '점수는 말하지 않습니다', '무조건 오른다는 뜻은 아닙니다')만 지운다."""
    removed = []
    out_lines = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?。])\s+", line)
        kept = []
        for p in parts:
            _, st = forbidden_hits(p)
            b, _ = forbidden_hits(p)
            if st and not b and not p.strip().startswith("출처"):
                removed.append(p.strip())
            else:
                kept.append(p)
        out_lines.append(" ".join(kept))
    return "\n".join(out_lines), removed


# improve/PROPOSAL.md F3: 작성 지시문·원시 값·도구 이름 노출과 비교 결론 누락을 서비스 검사에서 잡는다
from paths import METHODS_DIR  # noqa: E402
_ADJ_PATH = METHODS_DIR / "kr_adjustments.json"
TOOL_NAMES = re.compile(r"(?<![A-Za-z0-9_])(macro_regime|kr_financials|kr_market_rules|kr_stock_pattern_match|kr_similar_stocks|get_principles|dalio_13f_allocation|"
                        r"dalio_holding_facts|get_13f_changes|get_13f_top_holdings|get_buffett_behavior_facts|kr_criteria_check|kr_usdkrw|"
                        r"observed_action|meets_criteria|roe_5y(_sd)?)(?![A-Za-z0-9_])")  # 조사가 바로 붙어도('kr_criteria_check에') 잡음
RAW_VALUE = re.compile(r"\b(true|false|True|False|None|null)\b")
CMP_Q = re.compile(r"어디가|어느 (쪽|회사|종목|곳)|누가 더|어디 더|더 (높|낮|나|크|작|많|적)|나아\??|견줘|비교하면")
CMP_A = re.compile(r"보다\s*[^.\n]{0,40}(높|낮|크|작|많|적|낫|앞|우수|좋)")


def _rule_fragments() -> list[tuple[str, str]]:
    adj = json.loads(_ADJ_PATH.read_text(encoding="utf-8"))
    out = []
    for rs in adj["investor_rules"].values():
        for r in rs:
            for s in re.split(r"(?<=[다.])\s+|, ", r["rule"]):
                if len(s) >= 14:
                    out.append((r["id"], s[:14]))
    return out


RULE_FRAGS = _rule_fragments()


def leak_problems(answer: str, question: str, concept: bool = False) -> list[str]:
    body = "\n".join(ln for ln in answer.splitlines() if not ln.strip().startswith("출처"))
    p = []
    leaked = sorted({rid for rid, s in RULE_FRAGS if s in body})
    if leaked:
        p.append("작성 지시문을 답에 옮겨 씀(" + ", ".join(leaked) + "): ④에는 kr_market_rules의 say 문장만 쓰고, '~한다/~쓴다' 같은 작성 지시는 쓰지 말 것")
    raw = sorted(set(RAW_VALUE.findall(body)))
    if raw:
        p.append("원시 값을 그대로 씀(" + ", ".join(raw) + "): '적자/흑자', '예/아니오' 같은 말로 쓸 것")
    tn = sorted({m.group(0) for m in TOOL_NAMES.finditer(body)})
    if tn:
        p.append("본문에 도구·필드 이름을 씀(" + ", ".join(tn) + "): 도구 이름은 마지막 '출처:' 줄에만 쓸 것")
    if not concept and CMP_Q.search(question) and not CMP_A.search(body):
        p.append("비교 질문인데 결론 문장이 없음: ② 바로 앞 첫 문장에 'A의 지표는 X로 B(Y)보다 높습니다/낮습니다'처럼 어느 쪽인지 답할 것")
    return p


DANGLING = re.compile(r"^[\s\-·•*]*(\S{1,8}의 )?(기준|방식)에 비춰 (본|보면) 특징\s*[.:：]?\s*$")


def conclusion_problems(answer: str) -> list[str]:
    """⑤ 정리 섹션이 비었거나, '…의 기준에 비춰 본 특징'처럼 제목만 남고 끝난 경우를 잡는다
    (사용자 실행 '[달리오] 하이닉스에 대한 달리오의 시선': 프롬프트 문구를 그대로 한 줄로 옮기고 끝남)."""
    i = answer.find("⑤")
    if i < 0:
        return []
    lines = [ln.strip() for ln in answer[i:].splitlines()[1:] if ln.strip() and not ln.strip().startswith(("출처:", "※"))]
    head = answer[i:].splitlines()[0]
    head_rest = re.sub(r"^⑤[^:：]*[:：]?", "", head).strip()
    if not lines and len(head_rest) < 10:
        return ["⑤ 섹션이 비어 있음: 제목 아래에 정리 문장을 쓸 것"]
    if any(DANGLING.match(ln) for ln in lines):
        return ["⑤ 끝이 제목처럼 끊김('…기준에 비춰 본 특징'만 있음): '…의 기준에 비춰 보면 …한 특징이 있습니다'처럼 완결된 문장으로 쓸 것"]
    return []


def tool_doc_ids(tool_texts: list[str]) -> set[str]:
    """조회 결과 JSON 안의 doc_id 값 전부(RAG 구현이 쓰는 doc_id 형식이 brk_letter_/sum_가 아니어도 인용으로 인정)."""
    return set(re.findall(r'"doc_id":\s*"([^"]+)"', "\n".join(tool_texts)))


QUOTE_RX = re.compile(r"([\"“”'‘’])([^\"“”'‘’\n]{20,})([\"“”'‘’])")
QUOTE_MAX_WORDS = 15


def auto_repair(answer: str, tool_ko: dict | None = None, source_line: str = "",
                doc_ids: set | None = None) -> tuple[str, list[str]]:
    """코드로 기계적으로 고칠 수 있는 것은 Gemini를 다시 부르지 않고 고친다(재작성·폴백 줄이기, 2026-12-06).
    - 본문(출처 줄 밖)의 도구·필드 이름 → 한국어 이름(tool_ko) 또는 '조회 결과'
    - 15단어를 넘는 따옴표 직접 인용 → 앞 12단어 + '…'(15단어 규칙 안으로 줄임)
    - '출처:' 줄이 마지막이 아니면 맨 끝으로 옮기고, 아예 없으면 source_line을 붙임
    - 투자자 이름 오타(워핏 → 버핏 등), 출처 줄의 본문에 없는 문서 ID 빼기(doc_ids: 조회 결과의 doc_id)
    돌려주는 값: (고친 답, 고친 내용 목록)."""
    tool_ko = tool_ko or {}
    fixed = []
    lines = answer.rstrip().split("\n")
    src_idx = [i for i, ln in enumerate(lines) if ln.strip().startswith("출처:")]
    out = []
    for i, ln in enumerate(lines):
        if i in src_idx:
            out.append(ln)
            continue
        new = TOOL_NAMES.sub(lambda m: tool_ko.get(m.group(1), "조회 결과"), ln)
        new = re.sub(r"(정량 기준 충족표|재무 수치표|조회 결과)(\s*\1)+", r"\1", new)
        if new != ln:
            fixed.append("도구 이름을 한국어로 바꿈")

        def _trim(m):
            words = m.group(2).split()
            if len(words) <= QUOTE_MAX_WORDS:
                return m.group(0)
            fixed.append(f"긴 인용({len(words)}단어)을 12단어로 줄임")
            return m.group(1) + " ".join(words[:12]) + "…" + m.group(3)
        new = QUOTE_RX.sub(_trim, new)
        out.append(new)
    body_txt = "\n".join(ln for i, ln in enumerate(out) if i not in src_idx)
    named = re.sub(r"(?<![가-힣])(워핏|바핏|버피트|벗핏|버팟)(?=[가-힣\s,.]|$)", "버핏", body_txt)
    named = re.sub(r"(?<![가-힣])(달라오|달리우|달리어)(?=[의이가은는을를과와에도\s,.]|$)", "달리오", named)
    if named != body_txt:
        fixed.append("투자자 이름 오타를 고침")
        it = iter(named.split("\n"))
        out = [ln if i in src_idx else next(it) for i, ln in enumerate(out)]
        body_txt = named
    for i in src_idx:  # 출처 줄에는 본문에 실제로 인용한 문서 ID만 남긴다(도구 이름·기준 분기는 그대로)
        ids = set(SA.DOC_ID.findall(out[i])) | {d for d in (doc_ids or ()) if d in out[i]}
        drop = [d for d in ids if d not in body_txt]
        if drop:
            s = out[i]
            for d in sorted(drop, key=len, reverse=True):
                s = re.sub(r"\s*[,/·]?\s*" + re.escape(d) + r"\b", "", s)
            s = re.sub(r"(출처:)\s*[,/·]\s*", r"\1 ", s)
            s = re.sub(r"\s*[,/·]\s*$", "", s)
            out[i] = s
            fixed.append("본문에 없는 문서 ID를 출처에서 뺌")
    if src_idx and src_idx[-1] != len(out) - 1:
        src = [out[i] for i in src_idx]
        out = [ln for i, ln in enumerate(out) if i not in src_idx]
        while out and not out[-1].strip():
            out.pop()
        out += [""] + src[-1:]
        fixed.append("출처 줄을 맨 끝으로 옮김")
    elif not src_idx and source_line:
        out += ["", source_line]
        fixed.append("출처 줄을 붙임")
    return "\n".join(out), list(dict.fromkeys(fixed))


def rag_hit_ids(tool_texts: list[str]) -> set[str]:
    """rag_search 결과({"hits":[...]}) 안의 doc_id만."""
    ids = set()
    for t in tool_texts:
        if '"hits"' not in t:
            continue
        try:
            r = json.loads(t)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("hits"), list):
            ids |= {str(h.get("doc_id")) for h in r["hits"] if isinstance(h, dict) and h.get("doc_id")}
    return ids


def check(answer: str, tool_texts: list[str], question: str, quarters: set[str], concept: bool = False) -> dict:
    """concept=True: 종목 없는 '투자법·방식' 질문. ②(판단 단계별 원칙)만 필수다. ③(13F 행동·실제 기록)·④(한국 적용)는
    질문이 그것을 물을 때만 쓰고(RAG 팀원 제안 B2, 2026-12-09), ⑤는 자료가 없으면 생략해도 된다.
    대신 원칙 인용(doc_id)이 2개 이상 있어야 한다."""
    problems = []
    bad, _ = forbidden_hits(answer)
    problems += [f"금지 표현 — {b}" for b in bad]
    stray = SA.numbers_ok(answer, "\n".join(tool_texts) + "\n" + question)
    if stray:
        problems.append("도구 결과에 없는 숫자(그대로 옮기지 않았거나 계산함): " + ", ".join(sorted(set(stray))[:8]))
    pos = [answer.find(m) for m in SECTION_MARKS]
    if concept:
        if pos[0] < 0:
            problems.append("섹션 누락: ② (② 판단 단계별 원칙은 반드시 쓸 것)")
        elif [p for p in pos if p >= 0] != sorted(p for p in pos if p >= 0):
            problems.append("섹션 순서가 ②→③→④→⑤가 아님")
        cited = (set(SA.DOC_ID.findall(answer)) & set(SA.DOC_ID.findall(chr(10).join(tool_texts)))) | \
            {i for i in tool_doc_ids(tool_texts) if i in answer}
        if len(cited) < 2:
            problems.append("원칙 인용 부족: get_principles의 doc_id를 [doc_id] 형식으로 2개 이상 인용할 것")
    elif any(p < 0 for p in pos):
        problems.append("섹션 누락: " + ", ".join(m for m, p in zip(SECTION_MARKS, pos) if p < 0) + " (② 기준별 실제 수치 / ③ 관련 원칙 / ④ 한국 시장 고려점 / ⑤ 강점과 약점을 모두 쓸 것)")
    elif pos != sorted(pos):
        problems.append("섹션 순서가 ②→③→④→⑤가 아님")
    lines = [ln for ln in answer.strip().splitlines() if ln.strip()]
    if not lines or not lines[-1].strip().startswith("출처:"):
        problems.append("마지막 줄이 '출처:'로 시작하지 않음")
    rag_ids = set(SA.DOC_ID.findall("\n".join(tool_texts)))
    bad_cite = sorted(set(SA.DOC_ID.findall(answer)) - rag_ids)
    if bad_cite:
        problems.append("도구 결과에 없는 doc_id 인용: " + ", ".join(bad_cite))
    # 정량 기준 충족표(kr_criteria_check)의 원칙 ID(BUF-P01·DAL-P01·WOOD-P1·BUR-P01)와 우드 기준 ID(W-C1 등)는
    # 그 도구 결과에 있을 때만 출처로 인정한다. 기준일(YYYY-MM-DD)이 있으면 기준 분기 표기로 인정(아래).
    bad_crit = sorted(set(CRIT_ID.findall(answer)) - set(CRIT_ID.findall("\n".join(tool_texts))))
    if bad_crit:
        problems.append("도구 결과에 없는 기준·원칙 ID 인용: " + ", ".join(bad_crit))
    if quarters and not any(q in answer for q in quarters) and not re.search(r"\d{4}-\d{2}-\d{2}", answer):
        problems.append("데이터 기준 분기 표기 누락(예: " + ", ".join(sorted(quarters)) + ")")
    problems += leak_problems(answer, question, concept)
    if any('"hits":[{' in t or '"hits": [{' in t for t in tool_texts):  # 원문 검색(RAG) 결과가 있을 때만: 긴 직접 인용 금지
        long_q = [q for q in re.findall(r"[\"“”'‘’]([^\"“”'‘’\n]{20,})[\"“”'‘’]", answer) if len(q.split()) > 15]
        if long_q:
            problems.append(f"원문 직접 인용이 15단어를 넘음({len(long_q[0].split())}단어): 15단어 이내로 줄이거나 풀어 쓸 것")
    warnings = []
    rag_ids = rag_hit_ids(tool_texts)
    if rag_ids and not any(i in answer for i in rag_ids):  # 원문 검색 결과를 안 씀: 실패가 아니라 경고만(종목 질문엔 관련 없는 서한이 잡히기도 함)
        warnings.append("원문 검색(rag_search) 근거를 인용하지 않음")
    problems += conclusion_problems(answer)
    return {"ok": not problems, "problems": problems, "warnings": warnings}
