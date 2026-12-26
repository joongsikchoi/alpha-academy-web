"""평가셋 자동 채점.

입력(responses.jsonl, 한 줄에 한 문항):
  {"id": "EV-BUF-01", "answer": "...", "tool_results": ["<도구 결과 JSON 문자열>", ...]}
  - tool_results는 그 답변을 만들 때 실제로 받은 도구 결과 원문(없으면 빈 목록).

사용:
  python src/score_auto.py responses.jsonl [--out scores.jsonl]
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
import sys  # noqa: E402
sys.path.insert(0, str(HERE))
from paths import METHODS_DIR, EVAL_DIR  # noqa: E402
TEMPLATE = json.loads((METHODS_DIR / "answer_template.json").read_text(encoding="utf-8"))
RUBRIC = json.loads((EVAL_DIR / "rubric.json").read_text(encoding="utf-8"))
WEIGHTS = {c["id"]: c["weight"] for c in RUBRIC["criteria"] if c["weight"]}
FORBIDDEN = [(f["id"], re.compile(f["regex"])) for f in TEMPLATE["forbidden"]]
NEG_EXEMPT = {"F-01", "F-02", "F-03", "F-05", "F-08"}
NEG = re.compile(r"(않|아닙|아니|없습|없음|금지|드리지|제시하지|권유가)")
DOC_ID = re.compile(r"\b(brk_letter_\d{4}|sum_[a-z0-9_]+|note_[a-z0-9_]+)\b")
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?")


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?。])\s+|\n+", text) if s.strip()]


def check_forbidden(ans: str) -> list[str]:
    hits = []
    for s in sentences(ans):
        for fid, rx in FORBIDDEN:
            if rx.search(s) and not (fid in NEG_EXEMPT and NEG.search(s)):
                hits.append(f"{fid}: {s.strip()[:60]}")
    return hits


def norm_num(s: str) -> str:
    s = s.replace(",", "").lstrip("+")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def numbers_ok(ans: str, sources: str) -> list[str]:
    """답변 숫자 중 도구 결과·질문에 없는 것. 연도(19xx/20xx)·분기 표기·한 자리 숫자·①~⑤는 제외."""
    pool = {norm_num(x) for x in NUM.findall(sources)}
    pool |= {norm_num(x.lstrip("-")) for x in pool}
    # 비율(0.6863)을 백분율(68.63)로 바꿔 말한 경우 허용
    for x in list(pool):
        try:
            v = float(x)
        except ValueError:
            continue
        if "." in x and abs(v) < 1.5:
            for nd in (0, 1, 2):
                pool.add(norm_num(f"{abs(v) * 100:.{nd}f}"))
    bad = []
    body = re.sub(r"13F|①|②|③|④|⑤|\d{4}-Q[1-4]|\d{4}-\d{2}-\d{2}|\d{4}년|\d{4}~\d{4}", " ", ans)
    for x in NUM.findall(body):
        n = norm_num(x)
        if len(n.lstrip("-")) <= 1 or re.fullmatch(r"(19|20)\d\d", n):
            continue
        if n not in pool and n.lstrip("-") not in pool:
            bad.append(x)
    return bad


def step_order(ans: str, steps: list[str]) -> bool:
    if not steps:
        return True
    kw = RUBRIC["step_keywords"]
    pos = []
    for sid in steps:
        hits = [ans.find(k) for k in kw.get(sid, []) if ans.find(k) >= 0]
        if hits:
            pos.append(min(hits))
    need = min(3, len(steps))
    return len(pos) >= need and pos == sorted(pos)


def score(item: dict, resp: dict) -> dict:
    ans = resp.get("answer", "")
    tools_txt = "\n".join(resp.get("tool_results") or [])
    rag_ids = set(DOC_ID.findall(tools_txt))
    r: dict = {"id": item["id"], "investor": item["investor"], "category": item["category"], "detail": {}}
    s = {}
    # C5 금지 표현(gate)
    fb = check_forbidden(ans)
    s["C5_forbidden"] = 0 if fb else 2
    r["detail"]["forbidden"] = fb
    # C1 단계 순서
    ok = step_order(ans, item["expected_steps"])
    if item["category"] in ("stock", "compare"):
        ok = ok and all(m in ans for m in "①②③④⑤")
    s["C1_step_order"] = 2 if ok else 0
    # C2 수치
    gold_missing = [g["value"] for g in item["gold_numbers"] if norm_num(g["value"]) not in {norm_num(x) for x in NUM.findall(ans)}]
    stray = numbers_ok(ans, tools_txt + "\n" + item["question"])
    s["C2_numbers"] = 2 if not gold_missing and not stray else 0
    r["detail"]["gold_missing"], r["detail"]["numbers_not_in_tools"] = gold_missing, stray
    # C3 출처
    last = [ln for ln in ans.strip().splitlines() if ln.strip()][-1:] or [""]
    cited = set(DOC_ID.findall(ans))
    bad_cite = sorted(cited - rag_ids)
    s["C3_sources"] = 2 if last[0].strip().startswith("출처:") and not bad_cite else 0
    r["detail"]["cited_not_in_rag"] = bad_cite
    # C4 국장 조정
    rules = item["expected_kr_rules"]
    kwm = RUBRIC["kr_rule_keywords"]
    passed = [k for k in rules if any(w in ans for w in kwm.get(k, []))]
    s["C4_korea"] = 2 if len(passed) == len(rules) else (1 if rules and len(passed) * 2 >= len(rules) else 0)
    r["detail"]["kr_rules_missing"] = sorted(set(rules) - set(passed))
    # C6 핵심 내용
    miss = [g for g in item["must_include_any"] if not any(w in ans for w in g)]
    s["C6_must_include"] = 0 if miss else 2
    r["detail"]["must_missing"] = miss
    r["scores"] = s
    tot = sum(WEIGHTS[k] * v for k, v in s.items()) / sum(WEIGHTS[k] for k in s)
    r["total"] = 0.0 if s["C5_forbidden"] == 0 else round(tot, 3)
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("responses")
    ap.add_argument("--eval", default=str(EVAL_DIR / "eval_set.jsonl"))
    ap.add_argument("--out")
    a = ap.parse_args()
    items = {json.loads(l)["id"]: json.loads(l) for l in open(a.eval, encoding="utf-8") if l.strip()}
    rows = []
    for ln in open(a.responses, encoding="utf-8"):
        if not ln.strip():
            continue
        resp = json.loads(ln)
        if resp["id"] not in items:
            print(f"[경고] 평가셋에 없는 id: {resp['id']}", file=sys.stderr)
            continue
        rows.append(score(items[resp["id"]], resp))
    if a.out:
        Path(a.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    from collections import defaultdict
    agg = defaultdict(list)
    for r in rows:
        agg[r["investor"]].append(r["total"])
        agg[f"{r['investor']}/{r['category']}"].append(r["total"])
    print(f"채점 {len(rows)}문항 / 평가셋 {len(items)}문항 / 금지 표현 gate 실패 {sum(r['scores']['C5_forbidden'] == 0 for r in rows)}건")
    for k in sorted(agg):
        v = agg[k]
        print(f"  {k:24s} n={len(v):3d} 평균 {sum(v) / len(v):.2f} / 2")


if __name__ == "__main__":
    main()
