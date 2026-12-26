"""서버 점검(pytest 없이): 파이썬·패키지·코드 불러오기·자료 경로·시험을 한 번에 확인한다. Gemini·네이버는 부르지 않는다.

    python3 -X utf8 scripts/check_server.py          전체
    python3 -X utf8 scripts/check_server.py --quick  시험(tests/) 빼고

학과 서버(GPU 서버)는 패키지를 설치할 수 없어서 pytest 대신 이 파일로 tests/test_*.py를 돌린다.
시험 함수가 쓰는 monkeypatch·tmp_path만 간단히 흉내 낸다.
"""
from __future__ import annotations

import importlib
import inspect
import os
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY") or "check-only")
os.environ.setdefault("PERSONA_QA_LOG", "0")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True

results = []


def ok(name, good, detail=""):
    results.append(good)
    print(f"{'통과' if good else '실패'}  {name}" + (f": {detail}" if detail else ""))


class MonkeyPatch:
    """pytest monkeypatch 중 시험에서 쓰는 것만."""

    def __init__(self):
        self._env, self._attr = [], []

    def setenv(self, k, v):
        self._env.append((k, os.environ.get(k)))
        os.environ[k] = str(v)

    def delenv(self, k, raising=True):
        self._env.append((k, os.environ.get(k)))
        os.environ.pop(k, None)

    def setattr(self, obj, name, value, raising=True):
        self._attr.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, v in reversed(self._attr):
            setattr(obj, name, v)
        for k, v in reversed(self._env):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def check_python():
    v = sys.version_info
    ok("파이썬 3.9 이상", v >= (3, 9), sys.version.split()[0] + f" ({sys.executable})")
    for m in ("pandas", "numpy", "requests"):
        try:
            ok(f"패키지 {m}", True, importlib.import_module(m).__version__)
        except ImportError as e:
            ok(f"패키지 {m}", False, str(e))


def check_imports():
    bad = []
    for f in sorted((ROOT / "src").glob("*.py")):
        if f.stem in ("rag_server",):  # RAG 서버는 torch가 필요(팀원 RAG 환경에서만)
            continue
        try:
            importlib.import_module(f.stem)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{f.stem}: {type(e).__name__}: {e}")
    ok("src 코드 불러오기", not bad, "; ".join(bad[:3]) or f"{len(list((ROOT / 'src').glob('*.py'))) - 1}개")


def check_data():
    need = ["data/criteria/buffett.json", "data/methods/specs/buffett.json", "data/config/persona_prompts.json",
            "data/config/debate_api.schema.json", "data/market/stocks.csv", "data/fundamentals/stock_metric.csv.gz",
            "data/macro/us_ffr.csv", "data/13f/buffett_hold.csv.gz", "data/eval/debate/baseline.json"]
    miss = [p for p in need if not (ROOT / p).exists()]
    ok("자료 파일", not miss, ("없음: " + ", ".join(miss)) if miss else f"{len(need)}개 확인")
    try:
        import debate
        import json
        api = json.loads((ROOT / "data/eval/debate/baseline.json").read_text(encoding="utf-8"))
        errs = debate.check_api(api)
        ok("논쟁 전달 형식 검사(기준본)", not errs, "; ".join(errs[:2]))
    except Exception as e:  # noqa: BLE001
        ok("논쟁 전달 형식 검사(기준본)", False, f"{type(e).__name__}: {e}")


def run_tests():
    sys.path.insert(0, str(ROOT / "tests"))
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        try:
            mod = importlib.import_module(f.stem)
        except Exception as e:  # noqa: BLE001
            ok(f"{f.name} 불러오기", False, f"{type(e).__name__}: {e}")
            continue
        fns = [(n, fn) for n, fn in vars(mod).items() if n.startswith("test_") and callable(fn)]
        fails = []
        for n, fn in fns:
            mp = MonkeyPatch()
            kw = {}
            with tempfile.TemporaryDirectory() as td:
                for p in inspect.signature(fn).parameters:
                    kw[p] = mp if p == "monkeypatch" else Path(td) if p == "tmp_path" else None
                try:
                    fn(**kw)
                except Exception:  # noqa: BLE001
                    fails.append(n + "\n" + traceback.format_exc(limit=3))
                finally:
                    mp.undo()
        ok(f"시험 {f.name}", not fails, f"{len(fns) - len(fails)}/{len(fns)}" + ("\n" + "\n".join(fails) if fails else ""))


if __name__ == "__main__":
    check_python()
    check_imports()
    check_data()
    if "--quick" not in sys.argv:
        run_tests()
    n_bad = results.count(False)
    print(f"\n{'모두 통과' if not n_bad else f'실패 {n_bad}개'} ({len(results)}개 항목)")
    sys.exit(1 if n_bad else 0)
