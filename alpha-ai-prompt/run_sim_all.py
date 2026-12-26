# -*- coding: utf-8 -*-
r"""과거 시뮬레이션용 시점 카드(기업·시장 분석 4인)를 전체 기간에 걸쳐 만든다. 이어서 실행 가능.

  python run_sim_all.py --api http://localhost:8000            # 최근 시점부터 거꾸로, 하루 한도에 걸리면 멈춤
  python run_sim_all.py --dry-run                               # 만들 기준일 목록만

- 기준일 간격: 앞 기준일 + 14일 안의 마지막 거래일(백엔드는 기준일보다 14일 넘게 오래된 카드를 쓰지 않음 → 빈틈 없음)
- 범위: 일봉 60거래일이 쌓인 날 ~ 마지막 일봉 28일 전(4주 뒤 결과가 있는 날까지)
- 이미 out/<기준일>/llm_weekly.json 이 있으면 건너뜀. 하루 한도에 걸리면 멈추고, 다음 날 같은 명령으로 이어서
- 한 번 호출에 STOCKS_PER_CALL(기본 이 스크립트에서 10)종목 → 기준일당 4회 호출
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import run_extra as rx

HERE = Path(__file__).resolve().parent


def snapshot_dates(api):
    kospi = sorted(r["date"] for r in rx.get_json(api, "/market/indices?days=1825") if r["index"] == "KOSPI")
    rows = rx.get_json(api, "/stocks/005930/candles?years=5")["rows"]
    first, last = rows[min(60, len(rows) - 1)][0], rows[-1][0]
    end = (date.fromisoformat(last) - timedelta(days=28)).isoformat()
    days = [d for d in kospi if first <= d <= end]
    out, cur = [], days[0]
    out.append(cur)
    while True:
        lim = (date.fromisoformat(cur) + timedelta(days=14)).isoformat()
        nxt = [d for d in days if cur < d <= lim]
        if not nxt:
            later = [d for d in days if d > cur]
            if not later:
                break
            nxt = later[:1]
        cur = nxt[-1]
        out.append(cur)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-dates", type=int, default=999)
    a = ap.parse_args()
    dates = snapshot_dates(a.api)
    todo = [d for d in reversed(dates) if not (HERE / "out" / d / "llm_weekly.json").exists()]
    print(f"기준일 {len(dates)}개 ({dates[0]} ~ {dates[-1]}), 남은 것 {len(todo)}개")
    if a.dry_run:
        print(", ".join(dates)); return 0
    env = {**os.environ, "STOCKS_PER_CALL": os.environ.get("STOCKS_PER_CALL", "10")}
    idx = rx.get_json(a.api, "/market/indices?days=1825")
    for d in todo[:a.max_dates]:
        items = []
        for code in rx.SIM_CODES:
            r = rx.build_tables(a.api, code, d, idx)
            if r:
                name, src, tabs = r
                items += [{"persona": p, "code": code, "name": name, "as_of": d, "table": t, "question": q, "data_sources": src}
                          for p, (t, q) in tabs.items()]
        if not items:
            print(d, "자료 부족, 건너뜀"); continue
        f = HERE / "inputs" / f"sim_{d}.json"
        f.write_text(json.dumps({"as_of": d, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{d}] {len(items)}건 요청…", flush=True)
        subprocess.run([sys.executable, str(HERE / "run_weekly.py"), "--input", str(f), "--no-carry"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log = HERE / "out" / d / "run_log.json"
        lg = json.loads(log.read_text(encoding="utf-8")) if log.exists() else {}
        print(f"   카드 {len(lg.get('ok', []))} · 실패 {len(lg.get('failed', []))} · 호출 {lg.get('calls')}", flush=True)
        if lg.get("stopped") == "daily_quota":
            print("하루 한도 소진 → 여기서 멈춤. 내일(한국 시간 17시 이후) 같은 명령으로 이어서 실행"); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
