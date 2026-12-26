r"""⑤·Ⓓ PC → S3 handoff 업로드 (weekly_pc.py·daily_pc.py 마지막 단계에서 호출).
api가 발급한 presigned URL로 HTTPS PUT. 학과 계정은 액세스 키가 없어서 이 방식만 쓴다.
EC2가 켜진 시간(평일 08:30~17:30)에만 된다.

  python upload_handoff.py weekly 2026-11-27 alpha_quant_weekly\out\2026-11-27
  python upload_handoff.py daily  2026-11-25 daily_out\2026-11-25

환경 변수: ALPHA_API (예: https://<이름>.duckdns.org/api), ALPHA_UPLOAD_TOKEN (채팅·저장소에 올리지 않음)
"""
import json
import os
import sys
import urllib.request

ALLOWED = {"dennis_signals_user.csv", "dennis_signals_admin.csv", "asness_scores_user.csv", "asness_scores_admin.csv",
           "summary.json", "dennis_backtest.json", "asness_backtest.json", "dennis_yearly.csv", "asness_yearly.csv",
           "llm_weekly.json", "briefing.json", "manifest.json"}


def _req(method, url, data=None, headers=None):
    r = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return resp.read()


def upload(kind: str, batch: str, folder: str):
    api, token = os.environ["ALPHA_API"].rstrip("/"), os.environ["ALPHA_UPLOAD_TOKEN"]
    files = sorted(f for f in os.listdir(folder) if f in ALLOWED)
    if not files:
        raise SystemExit(f"올릴 파일이 없습니다: {folder}")
    body = json.dumps({"kind": kind, "batch": batch, "files": files + ["_SUCCESS"]}).encode()
    res = json.loads(_req("POST", f"{api}/upload/presign", body,
                          {"Content-Type": "application/json", "X-Upload-Token": token}))
    for f in files:  # 결과 파일 먼저
        with open(os.path.join(folder, f), "rb") as fh:
            _req("PUT", res["urls"][f], fh.read())
        print("업로드:", f)
    _req("PUT", res["urls"]["_SUCCESS"], b"")  # 마지막에 완료 표시 → EC2가 5분 안에 적재
    print("완료:", res["prefix"], "→ 관리자 웹 검수 대기로 올라갑니다")


if __name__ == "__main__":
    upload(*sys.argv[1:4])
