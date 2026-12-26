"""명세 파일 간 참조가 맞는지 검사한다(도구 목록은 src/tools.py에서 읽음).

    python persona_method/check_specs.py

- specs/*.json: 필수 키, 단계 순서 1..N, 기준마다 metrics·direction·missing_data·evidence
- evidence: knowledge_type 값, '출처 필요' 항목은 rag_doc_id가 null
- eval_set.jsonl: expected_steps / expected_kr_rules / expected_principle_vs_behavior / 도구 이름이 명세에 있음
- rubric.json: kr_rule_keywords·step_keywords가 모든 규칙·단계를 덮음
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import sys  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from paths import METHODS_DIR as ROOT, EVAL_DIR  # noqa: E402
KT = {"principle", "observed_action", "model_inference"}
INV = ("buffett", "dalio", "wood", "burry", "asness", "dennis")
NO_EVAL_YET = {"asness", "dennis"}  # 2026-12-07 추가. 평가 문항은 아직 없음(build_eval_set.py에 추가 필요)
errs: list[str] = []

import os  # noqa: E402
os.environ.setdefault("GEMINI_API_KEY", "check-only")
import tools as _T  # noqa: E402  챗봇이 실제로 내놓는 도구 목록과 대조
schemas = {t.get("function", t)["name"] for t in _T.TOOLS}
kr = json.loads((ROOT / "kr_adjustments.json").read_text(encoding="utf-8"))
rule_ids = {r["id"] for r in kr["common_rules"]} | {r["id"] for v in kr["investor_rules"].values() for r in v}
rubric = json.loads((EVAL_DIR / "rubric.json").read_text(encoding="utf-8"))

steps, pbs, n_ev = {}, set(), 0
for inv in INV:
    s = json.loads((ROOT / "specs" / f"{inv}.json").read_text(encoding="utf-8"))
    for k in ("investor", "name_ko", "narration", "scope", "steps", "principle_vs_behavior", "tools", "not_supported"):
        if k not in s:
            errs.append(f"{inv}: 키 없음 {k}")
    orders = [st["order"] for st in s["steps"]]
    if orders != list(range(1, len(orders) + 1)):
        errs.append(f"{inv}: 단계 order가 1..N이 아님 {orders}")
    steps[inv] = [st["id"] for st in s["steps"]]
    for st in s["steps"]:
        for c in st["criteria"]:
            for k in ("metrics", "direction", "missing_data", "evidence", "behavior_link"):
                if k not in c:
                    errs.append(f"{inv}/{c['id']}: 키 없음 {k}")
            for ev in c["evidence"]:
                n_ev += 1
                if ev["knowledge_type"] not in KT:
                    errs.append(f"{inv}/{c['id']}: knowledge_type 값 오류 {ev['knowledge_type']}")
                if "출처 필요" in ev["source"] and ev["rag_doc_id"]:
                    errs.append(f"{inv}/{c['id']}: '출처 필요'인데 rag_doc_id가 있음")
            for bl in c["behavior_link"]:
                if bl["knowledge_type"] not in KT:
                    errs.append(f"{inv}/{c['id']}: behavior_link knowledge_type 오류")
    pbs |= {p["id"] for p in s["principle_vs_behavior"]}
    for t in s["tools"]["available"]:
        if t not in schemas:
            errs.append(f"{inv}: 도구 {t}가 src/tools.py의 TOOLS에 없음")
    for sid in steps[inv]:
        if sid not in rubric["step_keywords"]:
            errs.append(f"rubric.step_keywords에 {sid} 없음")

for rid in rule_ids:
    if rid not in rubric["kr_rule_keywords"]:
        errs.append(f"rubric.kr_rule_keywords에 {rid} 없음")

ev_items = [json.loads(l) for l in open(EVAL_DIR / "eval_set.jsonl", encoding="utf-8") if l.strip()]
for it in ev_items:
    for sid in it["expected_steps"]:
        if sid not in steps[it["investor"]]:
            errs.append(f"{it['id']}: 단계 {sid}가 {it['investor']} 명세에 없음")
    for r in it["expected_kr_rules"]:
        if r not in rule_ids:
            errs.append(f"{it['id']}: 국장 규칙 {r} 없음")
    for p in it["expected_principle_vs_behavior"]:
        if p not in pbs:
            errs.append(f"{it['id']}: 원칙-행동 항목 {p} 없음")
    for t in it["expected_tools"]:
        if t not in schemas:
            errs.append(f"{it['id']}: 도구 {t} 정의 없음")

counts = {inv: sum(1 for i in ev_items if i["investor"] == inv) for inv in INV}
for inv, n in counts.items():
    if n < 30 and inv not in NO_EVAL_YET:
        errs.append(f"평가셋 {inv} {n}문항 < 30")

for e in errs:
    print("[ERROR]", e)
print(f"명세 {len(INV)}개 / 근거 {n_ev}건 / 국장 규칙 {len(rule_ids)}개 / 원칙-행동 차이 {len(pbs)}개 / 평가 {len(ev_items)}문항 {counts} / 오류 {len(errs)}건")
sys.exit(1 if errs else 0)
