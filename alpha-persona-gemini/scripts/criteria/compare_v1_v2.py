# -*- coding: utf-8 -*-
"""v1 경로(팀 원본 JSON + 투자자별 어댑터)와 v2 범용 엔진의 충족표를 종목·기준일별로 비교한다.

사용: python compare_v1_v2.py              (정답 10종목 + 표본 120종목, 기준일 2개)
      python compare_v1_v2.py --quick      (정답 10종목만, 기준일 1개)
      python compare_v1_v2.py --baseline   (v1_baseline.json과 v2 결과만 비교: v1 계산 없이 빠름)
판정이 바뀌면(id·status·value·summary·unchecked) 종료 코드 1. 설명 필드 차이는 개수만 보고한다.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
import criteria_tool as C  # noqa: E402

INVESTORS = ("buffett", "dalio", "wood", "burry")
GOLD = ["005930", "000660", "105560", "035420", "005380", "068270", "051910", "213500", "247540", "097950"]
DATES = ["2026-12-01", "2025-06-30"]
STRICT = ("id", "status", "value")
INFO = ("label", "unit", "threshold", "na_reason", "period", "role", "industry", "industry_percentile", "sector", "reference")


def run(mode: str, inv: str, code: str, as_of: str) -> dict:
    os.environ["CRITERIA_V2"] = mode
    return C.kr_criteria_check(inv, code, as_of)


def sample_codes(n: int) -> list[str]:
    st = C._stocks()
    codes = sorted(set(st["code"]) - set(GOLD))
    step = max(1, len(codes) // n)
    return codes[::step][:n]


def diff(a: dict, b: dict) -> tuple[list[str], Counter]:
    hard, soft = [], Counter()
    for k in ("found", "summary", "unchecked"):
        if a.get(k) != b.get(k):
            hard.append(f"{k}: v1={a.get(k)!r} v2={b.get(k)!r}")
    ra, rb = a.get("criteria", []), b.get("criteria", [])
    if [r["id"] for r in ra] != [r["id"] for r in rb]:
        hard.append(f"ids: v1={[r['id'] for r in ra]} v2={[r['id'] for r in rb]}")
        return hard, soft
    for x, y in zip(ra, rb):
        for k in STRICT:
            if x.get(k) != y.get(k):
                hard.append(f"{x['id']}.{k}: v1={x.get(k)!r} v2={y.get(k)!r}")
        for k in INFO:
            if x.get(k) != y.get(k):
                soft[k] += 1
    return hard, soft


def main() -> int:
    args = set(sys.argv[1:])
    if "--baseline" in args:
        base = json.loads((HERE / "v1_baseline.json").read_text(encoding="utf-8"))
        bad = 0
        for key, want in base.items():
            inv, code = key.split(":")
            got = run("1", inv, code, "2026-12-01")
            rows = [{k: r.get(k) for k in STRICT} for r in got.get("criteria", [])]
            if (got.get("found"), got.get("summary"), rows) != (want["found"], want["summary"], want["rows"]):
                bad += 1
                print("DIFF", key, "\n  v1:", want["summary"], "\n  v2:", got.get("summary"))
        print(f"baseline {len(base)}건 중 불일치 {bad}건")
        return 1 if bad else 0
    codes = GOLD if "--quick" in args else GOLD + sample_codes(120)
    dates = DATES[:1] if "--quick" in args else DATES
    n = n_found = 0
    hard_all: list[str] = []
    soft_all: Counter = Counter()
    for as_of in dates:
        for code in codes:
            for inv in INVESTORS:
                a, b = run("0", inv, code, as_of), run("1", inv, code, as_of)
                n += 1
                n_found += bool(a.get("found"))
                hard, soft = diff(a, b)
                soft_all.update(soft)
                hard_all += [f"{inv}:{code}@{as_of} {h}" for h in hard]
    print(f"비교 {n}건(찾은 종목 {n_found}건), 판정 차이 {len(hard_all)}건, 설명 필드 차이 {dict(soft_all) or 0}")
    for h in hard_all[:50]:
        print("  ", h)
    return 1 if hard_all else 0


if __name__ == "__main__":
    sys.exit(main())
