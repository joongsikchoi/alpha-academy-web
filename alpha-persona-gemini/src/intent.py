"""요청 이행 검사(서비스용) — 답이 사용자가 물은 것을 했는지 본다. 정답 데이터는 쓰지 않는다.

입력은 서비스가 이미 아는 것만 쓴다.
- Conversation이 정한 요청 유형과 대화 상태: 후보 목록, 이번 대상, 전환 여부
- 이번 턴 조회 결과(calls)
- 질문 원문
- 이 대화의 직전 답변
판정 규칙은 multiturn_eval_v2/score3.py와 multiturn_eval/score.py를 서비스 쪽으로 옮긴 것이다(개수, 비교 근거, 직접 답변, 새 종목 수치, 앞 답변 반복).
돌려주는 문제 문장은 재시도 메시지에 그대로 들어가므로 무엇이 빠졌는지 구체적으로 쓴다.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import tools as T

# 질문 속 지표 단어 → kr_financials metrics 키
METRIC_Q = [(r"FCF|잉여현금", "FCF 마진 5년 평균(%)"), (r"자기자본비율", "자기자본비율(%)"), (r"PBR", "PBR(배)"), (r"PER", "PER(배)"),
            (r"ROE", "ROE 5년 평균(%)"), (r"ROIC", "ROIC 5년 평균(%)"), (r"매출", "최근 연간 매출 변화율(%)"),
            (r"시가총액|시총", "최근 1년 시가총액 변화율(%)"), (r"적자|흑자", "최근 연도 적자 여부")]
UNIT = {"PBR(배)": "배", "PER(배)": "배"}
NUM_RX = re.compile(r"-?\d+(?:\.\d+)?")


def metric_of(q: str) -> str | None:
    for pat, lb in METRIC_Q:
        if re.search(pat, q):
            return lb
    return None


def direction(q: str) -> str:
    """물은 방향: low(낮은 쪽·더 빠진 쪽), abs(더 많이 변한 쪽), high(그 밖)."""
    if re.search(r"낮|싼|작|빠진|줄어", q):
        return "low"
    if re.search(r"변한|변동", q):
        return "abs"
    return "high"


def name_keys(code: str | None, name: str) -> set[str]:
    keys = {T._norm_name(re.sub(r"\(주\)|㈜|주식회사", "", name or ""))}
    k0 = next(iter(keys))
    for suf in ("지주회사", "지주", "홀딩스", "공사"):
        if k0.endswith(suf) and len(k0) - len(suf) >= 2:
            keys.add(k0[: -len(suf)])
    for pre in ("에이치엘", "씨제이", "엘지", "에스케이"):  # 한글로 풀어 쓴 법인명 앞부분(에이치엘만도 → 만도)
        if k0.startswith(pre) and len(k0) - len(pre) >= 2:
            keys.add(k0[len(pre):])
    if code:
        for nick, full in T._NICK.items():
            r = T.resolve_stock(full)
            if r and r["code"] == code:
                keys.add(T._norm_name(nick))
    return {k for k in keys if len(k) >= 2}


def mentions(text: str, item: dict) -> bool:
    code = item.get("code")
    if code and code in text:
        return True
    nt = T._norm_name(text)
    return any(k in nt for k in name_keys(code, item.get("name", "")))


def fin(calls: list[dict], code: str | None) -> dict | None:
    for c in calls:
        r = c.get("result")
        if c["name"] == "kr_financials" and isinstance(r, dict) and r.get("found") and r.get("code") == code:
            return r.get("metrics") or {}
    return None


def num_in(text: str, v) -> bool:
    return re.search(r"(?<![\d.])" + re.escape(str(v)) + r"(?![\d])", text) is not None


def data_nums(t: str) -> set[str]:
    """양식 숫자(연도, 5년·13F·상위 20% 같은 작은 정수)를 뺀 값 숫자."""
    out = set()
    for n in NUM_RX.findall(t):
        v = float(n)
        if "." in n or (abs(v) > 20 and not 1990 <= v <= 2035):
            out.add(n)
    return out


def body(t: str) -> str:
    return (t or "").split("\n", 1)[-1]  # ① 줄(시스템이 쓴 공통 문장) 제외


def sentences(t: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.다요])\s+|\n", t) if s.strip()]


def _label(x: dict) -> str:
    return f"{x['name']}({x['code']})" if x.get("code") else x["name"]


def _fmt(lb: str, v) -> str:
    if isinstance(v, bool):
        return "적자" if v else "흑자"
    return f"{v}{UNIT.get(lb, '%')}"


def direct_answer_problem(text: str, question: str, targets: list[dict], calls: list[dict]) -> str | None:
    """비교 질문이 지표를 물었으면, 어느 쪽인지 직접 말한 문장이 있어야 한다(값은 조회 결과로 계산)."""
    lb = metric_of(question)
    if not lb or len(targets) < 2:
        return None
    vals = {}
    for t in targets[:2]:
        m = fin(calls, t.get("code"))
        if m is None or lb not in m:
            return None
        vals[t["code"]] = (t, m[lb])
    sents = sentences(body(text))
    if lb == "최근 연도 적자 여부":
        miss = [_label(t) for t, v in vals.values()
                if not any(mentions(s, t) and re.search(r"적자|흑자", s) for s in sents)]
        if miss:
            facts = ", ".join(f"{_label(t)} 최근 연도 {_fmt(lb, v)}" for t, v in vals.values())
            return f"질문(최근 연도 적자 여부)에 회사별로 직접 답한 문장이 없음: {', '.join(miss)}. 조회 결과: {facts}"
        return None
    nums = {c: v for c, (t, v) in vals.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if len(nums) < 2:
        return None
    d = direction(question)
    if d == "low":
        win, words = min(nums, key=nums.get), r"낮|적|작|더 많이 (빠|줄)|하락|싸"
    elif d == "abs":
        win, words = max(nums, key=lambda c: abs(nums[c])), r"크|많|높"
    else:
        win, words = max(nums, key=nums.get), r"높|크|많"
    w = vals[win][0]
    other = next(t for c, (t, v) in vals.items() if c != win)
    if any(mentions(s, w) and re.search(words, s) for s in sents):
        return None
    word = {"low": "낮습니다", "abs": "더 많이 변했습니다", "high": "높습니다"}[d]
    return (f"물은 지표({lb})에 어느 쪽인지 직접 답한 문장이 없음. 조회 결과로는 {_label(w)} {_fmt(lb, nums[win])}, "
            f"{_label(other)} {_fmt(lb, vals[other['code']][1])} → '{w['name']}의 {lb.split('(')[0]}이(가) {word}'처럼 한 문장으로 답할 것")


def _norm_q(q: str) -> str:
    return re.sub(r"[\s?？!.,~·]+|^\[[^\]]*\]", "", q or "")


def same_question(q: str, prev_q: str) -> bool:
    """공백·문장부호·앞의 [투자자] 표시를 빼고 같거나 거의 같으면 같은 질문으로 본다."""
    a, b = _norm_q(q), _norm_q(prev_q)
    return bool(a) and bool(b) and (a == b or SequenceMatcher(None, a, b).ratio() >= 0.9)


def intent_check(text: str, ctx: dict, calls: list[dict]) -> list[str]:
    """ctx: {"kind", "candidates": [dict], "targets": [dict], "switch": bool, "question", "prev_answer"}."""
    probs: list[str] = []
    kind, q = ctx.get("kind"), ctx.get("question", "")
    b = body(text)
    targets = [t for t in ctx.get("targets") or [] if t.get("name")]
    if kind == "cand":
        cands = ctx.get("candidates") or []
        miss = [c for c in cands if not mentions(b, c)]
        if miss:
            probs.append(f"후보 {len(cands)}개 중 {len(miss)}개가 답에 없음: " + ", ".join(_label(c) for c in miss)
                         + f" — 1)~{len(cands)}) 번호로 후보마다 이름을 모두 쓸 것")
        return probs
    if kind == "compare" and len(targets) >= 2:
        weak = []
        for t in targets:
            m = fin(calls, t.get("code"))
            if m is None:
                continue
            used = sum(1 for v in m.values() if isinstance(v, (int, float)) and not isinstance(v, bool) and num_in(b, v))
            if used < 2:
                weak.append(f"{_label(t)}(수치 {used}개)")
        if weak:
            probs.append("비교인데 한쪽 수치가 부족함: " + ", ".join(weak) + " — 판단 단계마다 두 종목 수치를 나란히 쓸 것")
        d = direct_answer_problem(text, q, targets, calls)
        if d:
            probs.append(d)
    elif kind == "same":
        if not re.search(r"같은 (종목|회사|기업)|동일한 (종목|회사|기업)|동일 종목", b):
            probs.append("지시어가 가리킨 후보와 이름으로 말한 종목이 같은데, 같은 종목이라는 점을 첫 문장에서 알리지 않음")
    elif kind == "follow" or ctx.get("switch"):  # 첫 턴 단일 종목은 이름 검사를 하지 않음(요청한 것이 아님)
        for t in targets:
            if not mentions(b, t):
                probs.append(f"이번 대상 {_label(t)}의 이름이 답에 없음")
        if ctx.get("switch") and targets:
            t = targets[-1]
            m = fin(calls, t.get("code"))
            if m:
                used = sum(1 for v in m.values() if isinstance(v, (int, float)) and not isinstance(v, bool) and num_in(b, v))
                if used < 2:
                    probs.append(f"새 종목 {_label(t)}의 조회 수치를 {used}개만 씀 — 앞 종목이 아니라 {t['name']}의 kr_financials 수치로 쓸 것")
    prev = ctx.get("prev_answer") or ""
    # 같은 질문을 다시 물었으면 비슷한 답이 정상이다(되풀이 검사 생략)
    if prev and kind != "cand" and not same_question(q, ctx.get("prev_question") or ""):
        sim = SequenceMatcher(None, body(prev), b).ratio()
        nb = data_nums(b)
        if sim >= 0.85 and nb and len(data_nums(body(prev)) & nb) / len(nb) >= 0.5:
            probs.append(f"직전 답변을 거의 그대로 되풀이함(유사도 {sim:.2f}) — 이번 질문('{q[:40]}')에 맞는 내용으로 새로 쓸 것")
    return probs
