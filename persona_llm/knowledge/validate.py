"""지식 카드·등록부 검증 (결정 028·033). 오류가 있으면 종료 코드 1.

  python -m knowledge.validate --persona buffett|dalio|burry|wood|dennis|asness|all [--warn]
  python -m knowledge.validate --persona all --fix-display     # 출처 표시(title·speakers·date·url)를 메타데이터로 다시 채움
  python -m knowledge.validate --persona all --record-review   # 다시 검수한 뒤: 지금 카드 내용을 검수 통과 지문으로 기록

카드를 고치면 tests의 지문 확인(test_cards)이 실패한다 — 고친 카드·주장을 다시 검수한 뒤 --record-review로 지문을 갱신한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge.schema import (FINGERPRINTS_PATH, PrimaryResolver, card_fingerprint, read_cards,  # noqa: E402
                              read_fingerprints, registry, validate_persona, validate_registry, with_display,
                              write_cards)

PERSONAS = ("buffett", "dalio", "burry", "wood", "dennis", "asness")


def record_review(personas) -> dict:
    fp = read_fingerprints()
    for p in personas:
        fp = {k: v for k, v in fp.items() if not k.startswith(p + ".")}
        fp.update({c["card_id"]: card_fingerprint(c) for c in read_cards(p)})
    body = {"_note": "검수(Claude AI 검수, 2026-12-05 팀 위임)를 통과한 카드의 내용 지문(knowledge.schema.card_fingerprint). "
                     "카드를 고치면 tests/test_cards.py가 실패 → 다시 검수한 뒤 python -m knowledge.validate --record-review",
            "cards": dict(sorted(fp.items()))}
    FINGERPRINTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    FINGERPRINTS_PATH.write_bytes((json.dumps(body, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return body


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--persona", required=True, choices=(*PERSONAS, "all"))
    ap.add_argument("--warn", action="store_true", help="경고도 모두 출력")
    ap.add_argument("--fix-display", action="store_true", help="출처 표시 필드를 다시 계산해 카드 파일에 씀")
    ap.add_argument("--record-review", action="store_true", help="지금 카드 내용을 검수 통과 지문으로 기록")
    a = ap.parse_args(argv)
    reg, res = registry(), PrimaryResolver()
    personas = PERSONAS if a.persona == "all" else (a.persona,)
    if a.fix_display:
        for p in personas:
            cards = read_cards(p)
            for c in cards:
                c["sources"] = [with_display(s, reg, res) for s in c["sources"]]
            write_cards(p, cards)
    issues = validate_registry(reg)
    all_ids = {c["card_id"] for p in PERSONAS for c in read_cards(p)}
    for p in personas:
        cards = read_cards(p)
        found = validate_persona(p, cards=cards, reg=reg, resolver=res, all_card_ids=all_ids)
        n_err = sum(i["level"] == "error" for i in found)
        print(f"{p}: 카드 {len(cards)}장, 주장 {sum(len(c['claims']) for c in cards)}개, 오류 {n_err}, 경고 {len(found) - n_err}")
        issues += found
    for i in issues:
        if i["level"] == "error" or a.warn:
            print(f"  {i['level']:5} {i['card_id']} {i['claim_id']} {i['rule']}: {i['msg']}")
    bad = any(i["level"] == "error" for i in issues)
    if a.record_review:
        if bad:
            print("오류가 있어 지문을 기록하지 않음")
        else:
            print(f"지문 기록: {len(record_review(personas)['cards'])}장 → {FINGERPRINTS_PATH.relative_to(ROOT).as_posix()}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
