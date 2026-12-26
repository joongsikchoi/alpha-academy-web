# -*- coding: utf-8 -*-
r"""로컬 사이트 매일 갱신(평일 장 마감 뒤): 시세·공시 수집 → 4인 브리핑 해설 생성·게시. 여러 번 실행해도 안전.

  python run_daily.py

배포 서버는 이 파일이 필요 없다. 같은 일을 EC2 cron이 한다(backend/batch/crontab.txt).
"""
import os
import subprocess
import sys

from run_weekly import HERE, load_env

BACKEND = HERE.parent / "alpha-local-check" / "backend"

if __name__ == "__main__":
    load_env()  # GEMINI_API_KEY
    if "latest" in os.environ.get("GEMINI_MODEL", "latest"):  # gemini-flash-lite-latest 는 404 (12-04 확인)
        os.environ["GEMINI_MODEL"] = "gemini-3.5-flash-lite"
    os.environ |= {"PYTHONUTF8": "1", "BRIEFING_AI": "1", "BRIEFING_AUTO_PUBLISH": "1"}
    for job in ("collect_market.py", "make_briefing.py"):
        r = subprocess.run([str(BACKEND / ".venv" / "Scripts" / "python.exe"), f"batch/{job}"], cwd=BACKEND)
        if r.returncode:
            sys.exit(r.returncode)
