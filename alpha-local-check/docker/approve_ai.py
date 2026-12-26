"""운영 서버(api 컨테이너 안)에서 검수 대기 중인 AI 콘텐츠를 종류별로 예시를 보고 승인한다. 비밀번호는 입력 창에서만 받는다."""
import getpass
import json
import sys

import httpx

KINDS = {"opinion_card": "투자자 의견 카드", "faq": "FAQ", "quant_asness": "애스니스 퀀트 분석", "quant_dennis": "데니스 퀀트 분석"}


def text(v):
    if isinstance(v, dict):
        return " / ".join(f"{k}: {text(x)}" for k, x in v.items() if x not in (None, "", [], {}))
    return ", ".join(text(x) for x in v) if isinstance(v, list) else str(v)


with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120) as h:
    r = h.post("/admin/auth/login", json={"email": input("관리자 이메일: ").strip().lower(), "password": getpass.getpass("비밀번호: ")})
    if r.status_code != 200:
        sys.exit(f"로그인 실패 ({r.status_code})")
    h.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    for kind, name in KINDS.items():
        q = {"kind": kind, "check_status": "pass", "size": 1}
        n = h.get("/admin/reviews", params=q).json()["total"]
        if not n:
            print(f"\n[{name}] 검수 대기 없음")
            continue
        print(f"\n[{name}] {n}건, 예시 3건:")
        for page in sorted({1, n // 2 + 1, n}):
            for c in h.get("/admin/reviews", params={**q, "page": page}).json()["items"]:
                print(f"  - {c.get('persona_id')} {c.get('code') or ''} {c.get('as_of')}: {text(c.get('payload') or c.get('content') or {})[:350]}")
        if input(f"{name} {n}건을 공개할까요? (y/n): ").strip().lower() == "y":
            r = h.post("/admin/reviews/approve", json={"kind": kind})
            print("승인:", r.json() if r.status_code == 200 else (r.status_code, r.text[:300]))
        else:
            print("건너뜀 (검수 대기로 남음)")
print("\n끝")
