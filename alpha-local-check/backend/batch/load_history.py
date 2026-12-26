"""초기 1회: 과거 5년 일봉·지수를 파일에서 한 번에 적재 (네이버 2,600번 호출 대신).
PC가 이미 모은 퀀트 원본(prices.parquet·index.parquet)에서 만든 csv.gz를 쓴다 (data_init/README.md).
이미 있는 (종목, 날짜) 행은 새 값으로 덮어쓴다. 여러 번 실행해도 안전.

  python batch/load_history.py data_init/daily_price_*.csv.gz data_init/index_daily.csv.gz
파일 이름이 index 로 시작하면 지수, 나머지는 일봉으로 읽는다 (일봉은 여러 파일로 나눠도 됨).
"""
import csv
import gzip
import sys
from datetime import date

from common import job
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db import engine
from app.models import DailyPrice, IndexDaily, Stock

CHUNK = 20000


def _rows(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def _flush(db, model, keys, buf):
    """PostgreSQL: 임시 테이블에 COPY → ON CONFLICT. MySQL: 다중 행 INSERT … ON DUPLICATE KEY. SQLite: upsert."""
    if not buf:
        return
    if engine.dialect.name == "postgresql":
        t, cols = model.__tablename__, list(buf[0])
        upd = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in keys)
        cur = db.connection().connection.cursor()
        cur.execute(f"CREATE TEMP TABLE IF NOT EXISTS _tmp_{t} (LIKE {t} INCLUDING DEFAULTS) ON COMMIT DELETE ROWS")
        with cur.copy(f"COPY _tmp_{t} ({', '.join(cols)}) FROM STDIN") as cp:
            for r in buf:
                cp.write_row([r[c] for c in cols])
        cur.execute(f"INSERT INTO {t} ({', '.join(cols)}) SELECT {', '.join(cols)} FROM _tmp_{t} "
                    f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {upd}")
    elif engine.dialect.name in ("mysql", "mariadb"):
        # RDS MySQL(alpha-db): 여러 행 INSERT … ON DUPLICATE KEY UPDATE (PyMySQL executemany가 한 문장으로 묶음)
        t, cols = model.__tablename__, list(buf[0])
        upd = ", ".join(f"{c} = VALUES({c})" for c in cols if c not in keys)
        cur = db.connection().connection.cursor()
        cur.executemany(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                        f"ON DUPLICATE KEY UPDATE {upd}", [[r[c] for c in cols] for r in buf])
    else:  # SQLite(로컬 시험): 한 행씩 merge하면 300만 행에 몇 시간이 걸려 묶음 upsert로 넣는다
        st = sqlite_insert(model.__table__)
        db.execute(st.on_conflict_do_update(index_elements=keys,
                                            set_={c: st.excluded[c] for c in buf[0] if c not in keys}), buf)
    db.commit()
    buf.clear()


def load_prices(db, path):
    listed = {c for (c,) in db.query(Stock.code).all()}
    buf, n, skip = [], 0, 0
    for r in _rows(path):
        code = r["code"].zfill(6)
        if listed and code not in listed:  # 종목 마스터에 없는 코드는 건너뜀 (FK는 없지만 화면에 안 쓰임)
            skip += 1
            continue
        buf.append(dict(code=code, date=date.fromisoformat(r["date"]), open=float(r["open"]), high=float(r["high"]),
                        low=float(r["low"]), close=float(r["close"]), volume=int(float(r["volume"]))))
        n += 1
        if len(buf) >= CHUNK:
            _flush(db, DailyPrice, ["code", "date"], buf)
            print(f"  일봉 {n:,}행", flush=True)
    _flush(db, DailyPrice, ["code", "date"], buf)
    return n, skip


def load_index(db, path):
    buf = [dict(index_code=r["index_code"], date=date.fromisoformat(r["date"]), close=float(r["close"]),
                change_pct=float(r["change_pct"]) if r.get("change_pct") else None) for r in _rows(path)]
    n = len(buf)
    _flush(db, IndexDaily, ["index_code", "date"], buf)
    return n


def main(paths):
    from os.path import basename
    with job("load_history") as (db, run):
        n = skip = m = 0
        for p in paths:
            if basename(p).startswith("index"):
                m += load_index(db, p)
            else:
                a, b = load_prices(db, p)
                n, skip = n + a, skip + b
        run.row_count = n + m
        run.message = f"일봉 {n:,}행(마스터에 없는 코드 {skip:,}행 제외), 지수 {m:,}행 적재"
        print(run.message)


if __name__ == "__main__":
    main(sys.argv[1:])
