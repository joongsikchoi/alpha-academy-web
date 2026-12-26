"""재무(연간)·월말 지표 적재. pc/make_fundamentals.py 가 만든 csv.gz를 쓴다. 여러 번 실행해도 안전(같은 키는 덮어씀).

  python batch/load_fundamentals.py data_init/financials.csv.gz data_init/metrics.csv.gz
파일 이름이 financials 로 시작하면 재무, metrics 로 시작하면 월말 지표.
"""
import sys
from datetime import date
from os.path import basename

from common import job
from load_history import CHUNK, _flush, _rows

from app.db import Base, engine
from app.models import StockFinancial, StockMetric


def _f(v):
    return float(v) if v not in (None, "") else None


def _fin(r):
    return dict(code=r["code"], year=int(r["year"]), rcept_date=date.fromisoformat(r["rcept_date"]),
                fs_div=r["fs_div"], revenue=_f(r["revenue"]), assets=_f(r["assets"]), capex=_f(r["capex"]),
                ppe=_f(r["ppe"]))


def _metric(r):
    return dict(code=r["code"], date=date.fromisoformat(r["date"]), marcap=_f(r["marcap"]), shares=int(r["shares"]),
                per=_f(r["per"]), pbr=_f(r["pbr"]), bps=_f(r["bps"]))


KINDS = {"financials": (StockFinancial, ["code", "year"], _fin), "metrics": (StockMetric, ["code", "date"], _metric)}


def main(paths):
    Base.metadata.create_all(engine, tables=[StockFinancial.__table__, StockMetric.__table__])  # 없을 때만 만든다
    with job("load_fundamentals") as (db, run):
        counts = {}
        for p in paths:
            kind = basename(p).split(".")[0]
            model, keys, conv = KINDS[kind]
            buf, n = [], 0
            for r in _rows(p):
                buf.append(conv(r))
                n += 1
                if len(buf) >= CHUNK:
                    _flush(db, model, keys, buf)
            _flush(db, model, keys, buf)
            counts[kind] = n
        run.row_count = sum(counts.values())
        run.message = ", ".join(f"{k} {v:,}행" for k, v in counts.items()) + " 적재"
        print(run.message)


if __name__ == "__main__":
    main(sys.argv[1:])
