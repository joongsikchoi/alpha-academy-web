"""운영 서버(api 컨테이너 안)에서 논쟁을 올리고 승인한다. 비밀번호는 입력 창에서만 받고 저장·출력하지 않는다.
  docker exec -it alpha-api-1 python /tmp/publish_debate.py /tmp/debate_api.json
관리자 계정이 없으면 처음 한 번 만든다(operator). 승인 전에 내용을 보여 주고 y 를 받는다."""
import getpass
import json
import sys

import httpx
from sqlalchemy import select

sys.path.insert(0, "/app")
from app import models
from app.db import SessionLocal
from app.security import hash_pw

BASE = "http://127.0.0.1:8000"


def main(path):
    d = json.load(open(path, encoding="utf-8"))
    email = input("관리자 이메일: ").strip().lower()
    with SessionLocal() as db:
        exists = db.scalar(select(models.AdminUser).where(models.AdminUser.email == email))
        if not exists:
            print("처음 만드는 관리자 계정입니다. 새 비밀번호를 정해 주세요(10자 이상, 화면에 보이지 않습니다).")
            pw = getpass.getpass("새 비밀번호: ")
            if len(pw) < 10 or pw != getpass.getpass("한 번 더: "):
                sys.exit("10자 미만이거나 서로 다릅니다. 만든 것 없이 끝냅니다. 다시 실행해 주세요.")
            db.add(models.AdminUser(email=email, name="운영자", role="operator", password_hash=hash_pw(pw)))
            db.commit()
            print("관리자 계정을 만들었습니다.")
        else:
            pw = getpass.getpass("비밀번호: ")
    with httpx.Client(base_url=BASE, timeout=30) as h:
        r = h.post("/admin/auth/login", json={"email": email, "password": pw})
        if r.status_code != 200:
            sys.exit(f"로그인 실패 ({r.status_code})")
        h.headers["Authorization"] = "Bearer " + r.json()["access_token"]
        r = h.post("/admin/debates/import", json=d)
        if r.status_code != 200:
            sys.exit(f"업로드 실패 ({r.status_code}): {r.text[:500]}")
        up = r.json()
        items = [c for c in h.get("/admin/reviews", params={"kind": "debate"}).json()["items"] if c.get("batch_key") == up["batch_key"]]
        print(f"\n올림: {up['batch_key']} / {up['rows']}건 / 자동 검사에 걸린 것 {up['flagged']}건")
        print("주제:", next((v if isinstance(v, str) else v.get("title") for v in (d.get("title"), d.get("issue"), d.get("topic")) if v), ""))
        for c in items:
            print(" - 기준일", c.get("as_of"), "자동 검사", c.get("check_status"))
        if up["flagged"] or not items:
            sys.exit("자동 검사에 걸렸거나 검수 대기 항목이 없어 승인하지 않았습니다.")
        if input("\n운영 사이트에 공개할까요? (y/n): ").strip().lower() != "y":
            sys.exit("승인하지 않았습니다. 검수 대기로 남아 있습니다.")
        r = h.post("/admin/reviews/approve", json={"batch_key": up["batch_key"]})
        print("승인:", r.json() if r.status_code == 200 else (r.status_code, r.text[:300]))


main(sys.argv[1])
