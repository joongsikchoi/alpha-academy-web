"""거시 지표 수집기: 미국 FRED(ALFRED 빈티지) + 한국은행 ECOS.

API 키는 환경 변수에서만 읽습니다(코드·파일·로그에 키를 남기지 않음).
  FRED_API_KEY  https://fredaccount.stlouisfed.org/apikeys
  ECOS_API_KEY  https://ecos.bok.or.kr/api/  (인증키 신청)

사용:
  python scripts/data/collect_macro.py            # 전체
  python scripts/data/collect_macro.py --only fred
  python scripts/data/collect_macro.py --keys us_cpi kr_cpi --start 2000-01-01

저장 형식(data/macro/<key>.csv, 공통 열):
  date            관측 기간 시작일(월간=그 달 1일, 분기=분기 첫날, 일간=그 날)
  value           값
  available_from  이 값을 처음 알 수 있었던 날(PIT 기준일). FRED 빈티지는 realtime_start,
                  그 외는 기간 종료일 + lag(보수적 규칙)
  available_to    이 값이 다른 값으로 바뀐 전날(최신값은 9999-12-31)
  method          alfred_vintage | alfred_vintage_approx_first | lag_rule_latest
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date

import pandas as pd
import requests

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "src"))
from dalio_common import MACRO_DIR, get_env_key
from macro_indicators import INDICATORS, Ind

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
ECOS_URL = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{s}/{e}/{path}/{t0}/{t1}"
FAR = "9999-12-31"
UA = {"User-Agent": "alpha-persona-macro-collector/0.1"}


def period_end(d: pd.Series, freq: str) -> pd.Series:
    if freq == "M":
        return d + pd.offsets.MonthEnd(0)
    if freq == "Q":
        return d + pd.offsets.QuarterEnd(0)
    return d


def _get(url: str, params: dict | None = None, tries: int = 4) -> requests.Response:
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            return r
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError):
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))
    raise RuntimeError("unreachable")


# ─────────────────────────── FRED / ALFRED ───────────────────────────
def fetch_fred(ind: Ind, key: str, start: str) -> pd.DataFrame:
    params = {"series_id": ind.id, "api_key": key, "file_type": "json", "observation_start": start,
              "limit": 100000, "offset": 0}
    if ind.vintage:  # 모든 실시간 기간: 값이 바뀔 때마다 한 행
        params.update(realtime_start="1776-07-04", realtime_end=FAR)
    obs = []
    while True:
        r = _get(FRED_URL, params)
        if r.status_code != 200:
            msg = r.json().get("error_message", r.text[:200]) if r.headers.get("content-type", "").startswith("application/json") else r.text[:200]
            raise RuntimeError(f"FRED {ind.id}: HTTP {r.status_code} {msg}")
        j = r.json()
        obs += j["observations"]
        if len(obs) >= int(j.get("count", 0)) or not j["observations"]:
            break
        params["offset"] = len(obs)
        time.sleep(0.6)
    df = pd.DataFrame(obs)
    df = df[df["value"] != "."].copy()
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = df["value"].astype(float)
    pe = period_end(df["date"], ind.freq)
    rule_avail = pe + pd.to_timedelta(ind.lag, "D")
    if ind.vintage:
        df["available_from"] = pd.to_datetime(df["realtime_start"])
        df["available_to"] = df["realtime_end"]
        df["method"] = "alfred_vintage"
        # ALFRED 보관이 시작되기 전 관측치: 첫 빈티지가 발표 규칙보다 한참 늦으면
        # 첫 빈티지 값을 '규칙상 발표일'부터 알았다고 근사(수정 전 값이 아닐 수 있음 → method 표시)
        first = df.groupby("date")["available_from"].transform("min")
        late = (df["available_from"] == first) & (first > rule_avail + pd.Timedelta(days=60))
        df.loc[late, "available_from"] = rule_avail[late]
        df.loc[late, "method"] = "alfred_vintage_approx_first"
    else:
        df["available_from"] = rule_avail
        df["available_to"] = FAR
        df["method"] = "lag_rule_latest"
    return df[["date", "value", "available_from", "available_to", "method"]]


# ─────────────────────────── ECOS ───────────────────────────
def _ecos_time(d: date, freq: str) -> str:
    if freq == "D":
        return d.strftime("%Y%m%d")
    if freq == "M":
        return d.strftime("%Y%m")
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def _ecos_parse_time(s: pd.Series, freq: str) -> pd.Series:
    if freq == "D":
        return pd.to_datetime(s, format="%Y%m%d")
    if freq == "M":
        return pd.to_datetime(s, format="%Y%m")
    return pd.PeriodIndex(s.str.replace("Q", "-Q"), freq="Q").to_timestamp()


def fetch_ecos(ind: Ind, key: str, start: str) -> pd.DataFrame:
    code, cyc, *items = ind.id.split("/")
    t0, t1 = _ecos_time(pd.Timestamp(start).date(), cyc), _ecos_time(date.today(), cyc)
    rows, s, step = [], 1, (10 if key == "sample" else 10000)  # sample 키는 10건 제한(시험용)
    while True:
        url = ECOS_URL.format(key=key, s=s, e=s + step - 1, path=f"{code}/{cyc}", t0=t0, t1=t1)
        if items:  # 순서: 통계코드/주기/시작/끝/항목1/항목2
            url += "/" + "/".join(items)
        j = _get(url).json()
        if "StatisticSearch" not in j:
            res = j.get("RESULT", {})
            if res.get("CODE") == "INFO-200" and rows:
                break
            raise RuntimeError(f"ECOS {ind.id}: {res.get('CODE')} {res.get('MESSAGE')}")
        block = j["StatisticSearch"]["row"]
        rows += block
        if len(rows) >= int(j["StatisticSearch"]["list_total_count"]) or len(block) < step:
            break
        s += step
        time.sleep(0.3)
    df = pd.DataFrame(rows)
    df = df[pd.to_numeric(df["DATA_VALUE"], errors="coerce").notna()].copy()
    df["date"] = _ecos_parse_time(df["TIME"], cyc)
    df["value"] = df["DATA_VALUE"].astype(float)
    df["available_from"] = period_end(df["date"], cyc) + pd.to_timedelta(ind.lag, "D")
    df["available_to"] = FAR
    df["method"] = "lag_rule_latest"
    return df[["date", "value", "available_from", "available_to", "method"]].sort_values("date")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["fred", "ecos"])
    ap.add_argument("--keys", nargs="*")
    ap.add_argument("--start", default="1995-01-01")
    a = ap.parse_args(argv)
    keys = {"fred": get_env_key("FRED_API_KEY"), "ecos": get_env_key("ECOS_API_KEY")}
    MACRO_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MACRO_DIR / "_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    todo = [i for i in INDICATORS if (not a.only or i.src == a.only) and (not a.keys or i.key in a.keys)]
    missing = sorted({i.src for i in todo if not keys[i.src]})
    for m in missing:
        env = "FRED_API_KEY" if m == "fred" else "ECOS_API_KEY"
        print(f"[건너뜀] {m.upper()} 키 없음: 사용자 환경 변수 {env}를 설정한 뒤 다시 실행하세요.", file=sys.stderr)
    fails = 0
    for ind in todo:
        if not keys[ind.src]:
            continue
        try:
            df = (fetch_fred if ind.src == "fred" else fetch_ecos)(ind, keys[ind.src], a.start)
        except Exception as e:  # 키가 들어간 URL은 출력하지 않음
            msg = str(e).replace(keys[ind.src], "***")
            print(f"[실패] {ind.key} ({ind.id}): {msg}", file=sys.stderr)
            fails += 1
            continue
        df.to_csv(MACRO_DIR / f"{ind.key}.csv", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
        manifest[ind.key] = {"src": ind.src, "id": ind.id, "rows": int(len(df)), "n_dates": int(df["date"].nunique()),
                             "first": str(df["date"].min().date()), "last": str(df["date"].max().date()),
                             "collected_at": str(date.today()), "methods": df["method"].value_counts().to_dict()}
        print(f"[완료] {ind.key:20s} {ind.id:28s} 행 {len(df):6d}  관측 {manifest[ind.key]['first']}~{manifest[ind.key]['last']}")
        time.sleep(0.6 if ind.src == "fred" else 0.2)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
