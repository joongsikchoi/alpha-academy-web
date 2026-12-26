"""LLM 답변 검증: 숫자 대조, 금지 표현, 출처(기준 분기) 표기."""
from __future__ import annotations

import json
import re

NUM = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?")

# (패턴, 이유) — 서비스 규칙상 금지
FORBIDDEN = [
    (r"매수", "매수 표현"),
    (r"매도", "매도 표현"),
    (r"목표\s*(주)?가", "목표가 표현"),
    (r"수익\s*(을|이)?\s*보장|보장된\s*수익|원금\s*보장", "수익 보장 표현"),
    (r"사세요|파세요|사야\s*(합|한다|해)|팔아야|담으세요|투자하세요", "행동 권유"),
    (r"추천\s*(합|드|종목)|주목할\s*만|유망", "추천·평가 표현"),
    (r"(오를|상승할|급등할|하락할|떨어질)\s*(것|가능성이\s*높)", "가격 예측"),
    (r"점수|확률|score|백분위\s*순위", "내부 점수·확률 노출"),
    (r"(모델|AI)[^.\n]{0,15}예측", "모델 결과를 예측으로 표현"),
]


def _numbers_in(obj, out: set[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, str):
        for m in NUM.finditer(obj):
            try:
                out.add(abs(float(m.group().replace(",", ""))))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _numbers_in(k, out)
            _numbers_in(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _numbers_in(v, out)


def allowed_numbers(tool_results: list[dict], question: str) -> set[float]:
    s: set[float] = set()
    for r in tool_results:
        _numbers_in(r, s)
        # 목록 개수
        for v in r.values() if isinstance(r, dict) else []:
            if isinstance(v, list):
                s.add(float(len(v)))
    _numbers_in(question, s)
    # 0~1 비율을 %로 말하는 경우
    s |= {round(v * 100, 6) for v in list(s) if v <= 1.5}
    return s


def _match(n: float, decimals: int, allowed: set[float]) -> bool:
    for v in allowed:
        if round(v, decimals) == n or abs(v - n) < 1e-9:
            return True
        # 반올림 표기(예: 9.52 → 9.5 또는 10)
        if decimals == 0 and abs(v - n) <= 0.5 and v >= 1:
            return True
    return False


def check_numbers(answer: str, allowed: set[float]) -> list[str]:
    bad = []
    for m in NUM.finditer(answer):
        tok = m.group()
        raw = tok.replace(",", "").lstrip("+-")
        try:
            n = float(raw)
        except ValueError:
            continue
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        tail = answer[m.end():m.end() + 2]
        has_unit = tail[:1] in ("%", "배", "억", "조", "만") or tail.startswith("%p")
        # 단위 없는 작은 정수(목록 번호, '3개' 등)는 허용
        if decimals == 0 and n <= 10 and not has_unit:
            continue
        if not _match(n, decimals, allowed):
            bad.append(tok + (tail[:1] if has_unit else ""))
    return sorted(set(bad))


def check_forbidden(answer: str) -> list[str]:
    hits = []
    for pat, why in FORBIDDEN:
        m = re.search(pat, answer, flags=re.IGNORECASE)
        if m:
            hits.append(f"{why}: '{m.group()}'")
    return hits


def required_quarters(tool_results: list[dict]) -> set[str]:
    qs = set()
    for r in tool_results:
        if isinstance(r, dict) and r.get("as_of_quarter") and not r.get("error"):
            qs.add(r["as_of_quarter"])
    return qs


def validate(answer: str, tool_results: list[dict], question: str) -> dict:
    allowed = allowed_numbers(tool_results, question)
    problems = []
    nums = check_numbers(answer, allowed)
    if nums:
        problems.append("도구 결과에 없는 숫자: " + ", ".join(nums))
    problems += [f"금지 표현 — {h}" for h in check_forbidden(answer)]
    qs = required_quarters(tool_results)
    missing = [q for q in qs if q not in answer]
    if missing:
        problems.append("데이터 기준 분기 표기 누락: " + ", ".join(sorted(missing)))
    if tool_results and "출처" not in answer:
        problems.append("'출처:' 줄 누락")
    return {"ok": not problems, "problems": problems}


if __name__ == "__main__":  # 간단 자체 점검
    tr = [{"as_of_quarter": "2026-Q2", "x": 0.0952, "reasons": ["매출이 +17% 변해 상위 29%"]}]
    print(json.dumps(validate("2026-Q2 기준 비중 9.52%, 매출 +17%, 상위 29%. 출처: a", tr, "q"), ensure_ascii=False))
    print(json.dumps(validate("매수 추천합니다. 목표가 30% 상승할 것. 점수 0.95", tr, "q"), ensure_ascii=False))
