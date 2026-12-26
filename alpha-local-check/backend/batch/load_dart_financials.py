r"""OpenDART 재무 확장(1회 + 매년): 영업이익·당기순이익·부채총계·자본총계, 보통주 주당 현금배당금 → stock_financial. AI 연산 없음.

  .venv\Scripts\python batch\load_dart_financials.py --estimate          # 호출 수만 계산(키 불필요)
  .venv\Scripts\python batch\load_dart_financials.py                     # 2020~2025 재무 + 배당
  .venv\Scripts\python batch\load_dart_financials.py --part fin          # 재무만 (호출 적음)
  .venv\Scripts\python batch\load_dart_financials.py --part div          # 배당만 (이어받기: 이미 받은 종목은 건너뜀)
  .venv\Scripts\python batch\load_dart_financials.py --migrate-only      # 칼럼만 추가

- 재무: 다중회사 주요계정(fnlttMultiAcnt), 사업보고서(11011), 한 번에 100개사.
- 배당: 배당에 관한 사항(alotMatter). 한 번 호출에 당기·전기·전전기 3년이 와서 3년에 1번만 부른다.
- 미래 정보 차단: 행의 rcept_date(공시일)는 이미 있으면 그대로 두고, 새 행은 접수번호 앞 8자리(접수일)로 넣는다.
  배당은 이미 있는 행(그 해 사업보고서 공시일)에만 붙인다.
- 단위·통화가 의심되는 값(KRW 아님, 자산총계 10억 원 미만, 해외기업 9xxxxx)은 넣지 않는다. 추측해서 고치지 않는다.
- 인증키는 실행할 때 직접 입력한다(화면에 안 보이고 어디에도 저장하지 않음). 환경변수 DART_API_KEY가 있으면 그것을 쓴다.
- OpenDART 하루 한도(2만 건)를 넘으면(020) 그때까지 받은 것을 저장하고 멈춘다. 다음 날 같은 명령으로 이어서 받는다.
"""
import argparse
import getpass
import io
import math
import re
import sys
import time
import zipfile
from datetime import date, datetime
from xml.etree import ElementTree

import httpx
from sqlalchemy import inspect, select, text

from common import job

from app.config import DART_API_KEY
from app.db import engine
from app.models import Stock, StockFinancial

API = "https://opendart.fss.or.kr/api/"
NEW_COLS = ("operating_income", "net_income", "liabilities", "equity", "dps", "fy_end")
ACCOUNTS = {"매출액": "revenue", "영업이익": "operating_income", "당기순이익": "net_income",
            "자산총계": "assets", "부채총계": "liabilities", "자본총계": "equity"}
FILL_ONLY = ("revenue", "assets")  # 기존 PC 수집값이 있으면 덮어쓰지 않는다
DPS_SE = "주당 현금배당금(원)"
MIN_ASSETS = 1e9


class LimitReached(Exception):
    pass


# ---------- DB ----------

def ensure_columns(eng=engine) -> list[str]:
    """stock_financial에 새 칼럼이 없으면 추가한다(SQLite·MySQL·PostgreSQL). 여러 번 실행해도 안전."""
    have = {c["name"] for c in inspect(eng).get_columns("stock_financial")}
    added = []
    with eng.begin() as conn:
        for name in NEW_COLS:
            if name in have:
                continue
            typ = StockFinancial.__table__.c[name].type.compile(dialect=eng.dialect)
            conn.execute(text(f"ALTER TABLE stock_financial ADD COLUMN {name} {typ}"))
            added.append(name)
    return added


def target_codes(db) -> list[str]:
    """해외기업(9xxxxx)은 외화 재무제표가 섞여 있어 뺀다."""
    return sorted(c for c in db.scalars(select(Stock.code)).all() if not c.startswith("9"))


def div_years(y0: int, y1: int) -> list[int]:
    """배당 호출 연도: 한 번에 그해·전년·전전년이 오므로 y1, y1-3, ... (y0 이상을 덮을 때까지)."""
    out, y = [], y1
    while y >= y0:
        out.append(y)
        y -= 3
    return out


def estimate(n_codes: int, y0: int, y1: int, part: str) -> dict:
    fin = math.ceil(n_codes / 100) * (y1 - y0 + 1) if part in ("all", "fin") else 0
    div = n_codes * len(div_years(y0, y1)) if part in ("all", "div") else 0
    return {"corp_code": 1, "fin": fin, "div": div, "total": 1 + fin + div}


# ---------- 파싱(네트워크 없음, 테스트 대상) ----------

def amount(v) -> float | None:
    """'1,234' → 1234.0, '-'·'' → None. 괄호 음수 '(123)'도 처리."""
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def last_date(s: str | None) -> date | None:
    """'2025.12.31 현재', '2025.01.01 ~ 2025.12.31', '2025-12-31' → 마지막 날짜."""
    if not s:
        return None
    m = re.findall(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", s)
    if not m:
        return None
    y, mo, d = map(int, m[-1])
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_multi(items: list[dict]) -> dict[str, dict[str, dict]]:
    """fnlttMultiAcnt 목록 → {stock_code: {fs_div: {필드..., rcept_date, fy_end}}}. KRW가 아닌 값은 버린다."""
    out: dict[str, dict[str, dict]] = {}
    for it in items:
        code = (it.get("stock_code") or "").strip()
        field = ACCOUNTS.get((it.get("account_nm") or "").replace(" ", "").split("(")[0])
        if not code or not field:
            continue
        if (it.get("currency") or "KRW").upper() != "KRW":
            continue
        row = out.setdefault(code, {}).setdefault(it.get("fs_div") or "", {})
        rn = it.get("rcept_no") or ""
        if len(rn) >= 8 and "rcept_date" not in row:
            try:
                row["rcept_date"] = datetime.strptime(rn[:8], "%Y%m%d").date()
            except ValueError:
                pass
        if it.get("sj_div") == "BS" and "fy_end" not in row:
            row["fy_end"] = last_date(it.get("thstrm_dt"))
        if field not in row:
            row[field] = amount(it.get("thstrm_amount"))
    return out


def pick_fs(by_fs: dict[str, dict], existing_fs: str | None) -> tuple[str, dict] | None:
    """기존 행이 있으면 같은 기준(연결/별도)만 쓴다(섞이면 비교가 안 됨). 새 행은 연결 우선."""
    if existing_fs:
        return (existing_fs, by_fs[existing_fs]) if existing_fs in by_fs else None
    for fs in ("CFS", "OFS"):
        if fs in by_fs:
            return fs, by_fs[fs]
    return None


def valid_fin(v: dict) -> bool:
    a = v.get("assets")
    return a is None or a >= MIN_ASSETS


def apply_fin(db, code: str, year: int, by_fs: dict[str, dict]) -> bool:
    f = db.get(StockFinancial, (code, year))
    picked = pick_fs(by_fs, f.fs_div if f else None)
    if not picked:
        return False
    fs, v = picked
    if not valid_fin(v):
        return False
    if f is None:
        if not v.get("rcept_date"):
            return False
        f = StockFinancial(code=code, year=year, rcept_date=v["rcept_date"], fs_div=fs)
        db.add(f)
        db.flush()  # autoflush가 꺼져 있어 바로 db.get으로 찾을 수 있게
    for k in ACCOUNTS.values():
        if k not in v:
            continue
        if k in FILL_ONLY and getattr(f, k) is not None:
            continue
        val = v[k]
        if k in ("revenue", "assets") and val is not None and val <= 0:
            val = None
        setattr(f, k, val)
    if f.fy_end is None and v.get("fy_end"):
        f.fy_end = v["fy_end"]
    return True


def parse_dividend(items: list[dict], year: int) -> dict[int, dict]:
    """alotMatter 목록 → {사업연도: {dps, fy_end}}. 보통주 주당 현금배당금만. '-'는 배당 없음(0)."""
    out: dict[int, dict] = {}
    for it in items:
        if (it.get("se") or "").replace(" ", "") != DPS_SE.replace(" ", ""):
            continue
        if (it.get("stock_knd") or "보통주").strip() not in ("보통주", ""):
            continue
        end = last_date(it.get("stlm_dt"))
        for off, key in ((0, "thstrm"), (1, "frmtrm"), (2, "lwfr")):
            raw = (it.get(key) or "").strip()
            if raw == "":
                continue
            v = 0.0 if raw == "-" else amount(raw)
            if v is None or v < 0:
                continue
            fy = None
            if end:
                try:
                    fy = end.replace(year=end.year - off)
                except ValueError:  # 2/29
                    fy = end.replace(year=end.year - off, day=28)
            out.setdefault(year - off, {"dps": v, "fy_end": fy})
    return out


def apply_dividend(db, code: str, parsed: dict[int, dict]) -> int:
    n = 0
    for y, v in parsed.items():
        f = db.get(StockFinancial, (code, y))
        if f is None:  # 그해 사업보고서 행(공시일)이 없으면 붙이지 않는다
            continue
        f.dps = v["dps"]
        if f.fy_end is None and v["fy_end"]:
            f.fy_end = v["fy_end"]
        n += 1
    return n


# ---------- 네트워크 ----------

def call(client, path: str, params: dict, key: str) -> dict:
    for i in range(4):
        try:
            j = client.get(API + path, params={**params, "crtfc_key": key}, timeout=30).json()
            time.sleep(0.12)
        except (httpx.HTTPError, ValueError):  # 예외 문자열에 인증키 주소가 있을 수 있어 그대로 내보내지 않는다
            time.sleep(2 + 3 * i)
            continue
        st = j.get("status")
        if st == "020":
            raise LimitReached("OpenDART 하루 요청 한도에 닿았어요. 내일 같은 명령으로 이어서 받으세요.")
        if st in ("000", "013"):
            return j
        raise RuntimeError(f"DART 오류 {st}: {j.get('message')}")
    raise RuntimeError(f"DART 연결 실패 ({path})")


def corp_codes(client, key: str) -> dict[str, str]:
    """종목코드 → 고유번호(corp_code)."""
    for i in range(4):
        try:
            r = client.get(API + "corpCode.xml", params={"crtfc_key": key}, timeout=60)
            break
        except httpx.HTTPError:
            time.sleep(2 + 3 * i)
    else:
        raise RuntimeError("DART 연결 실패 (corpCode)")
    try:
        z = zipfile.ZipFile(io.BytesIO(r.content))
    except zipfile.BadZipFile:
        raise RuntimeError("고유번호 파일을 받지 못했어요(인증키 확인).") from None
    root = ElementTree.fromstring(z.read(z.namelist()[0]))
    out = {}
    for el in root.iter("list"):
        sc = (el.findtext("stock_code") or "").strip()
        if sc:
            out[sc] = el.findtext("corp_code").strip()
    return out


def load_fin(db, client, key, cmap, codes, y0, y1) -> int:
    pairs = [(c, cmap[c]) for c in codes if c in cmap]
    n = 0
    for year in range(y0, y1 + 1):
        got = 0
        for i in range(0, len(pairs), 100):
            chunk = pairs[i:i + 100]
            j = call(client, "fnlttMultiAcnt.json",
                     {"corp_code": ",".join(cc for _, cc in chunk), "bsns_year": str(year), "reprt_code": "11011"}, key)
            for code, by_fs in parse_multi(j.get("list") or []).items():
                if apply_fin(db, code, year, by_fs):
                    got += 1
            db.commit()
        n += got
        print(f"  재무 {year}: {got:,}종목", flush=True)
    return n


def load_div(db, client, key, cmap, codes, y0, y1) -> tuple[int, int]:
    n = calls = 0
    for wi, y in enumerate(div_years(y0, y1)):
        years = [x for x in (y, y - 1, y - 2) if x >= y0]
        for i, code in enumerate(codes, 1):
            if code not in cmap:
                continue
            rows = db.scalars(select(StockFinancial).where(StockFinancial.code == code,
                                                           StockFinancial.year.in_(years))).all()
            if not rows or all(r.dps is not None for r in rows):  # 이어받기
                continue
            j = call(client, "alotMatter.json", {"corp_code": cmap[code], "bsns_year": str(y), "reprt_code": "11011"}, key)
            calls += 1
            parsed = {k: v for k, v in parse_dividend(j.get("list") or [], y).items() if k in years}
            n += apply_dividend(db, code, parsed)
            if i % 100 == 0:
                db.commit()
                print(f"  배당 {y - 2}~{y}: {i:,}/{len(codes):,}종목 (호출 {calls:,})", flush=True)
        db.commit()
    return n, calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2020)
    ap.add_argument("--to-year", type=int, default=2025)
    ap.add_argument("--part", choices=("all", "fin", "div"), default="all")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--migrate-only", action="store_true")
    a = ap.parse_args()
    added = ensure_columns()
    if added:
        print("칼럼 추가:", ", ".join(added))
    if a.migrate_only:
        return
    from app.db import SessionLocal
    with SessionLocal() as db:
        codes = target_codes(db)
    e = estimate(len(codes), a.from_year, a.to_year, a.part)
    print(f"대상 {len(codes):,}종목, {a.from_year}~{a.to_year} · 최대 호출 수: 고유번호 1 + 재무 {e['fin']:,} + 배당 {e['div']:,}"
          f" = {e['total']:,}건 (하루 한도 20,000건, 배당은 이미 받은 종목을 건너뜀)")
    if a.estimate:
        return
    key = DART_API_KEY or getpass.getpass("OpenDART 인증키 (입력해도 화면에 안 보여요): ").strip()
    if not key:
        sys.exit("인증키가 없어 멈춥니다.")
    with job("load_dart_financials") as (db, run), httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as client:
        cmap = corp_codes(client, key)
        nf = nd = calls = 0
        try:
            if a.part in ("all", "fin"):
                nf = load_fin(db, client, key, cmap, codes, a.from_year, a.to_year)
            if a.part in ("all", "div"):
                nd, calls = load_div(db, client, key, cmap, codes, a.from_year, a.to_year)
        except LimitReached as ex:
            db.commit()
            print(ex)
        run.row_count = nf + nd
        run.message = f"재무 {nf:,}종목·연도, 배당 {nd:,}종목·연도 (배당 호출 {calls:,})"
        print(run.message)


if __name__ == "__main__":
    main()
