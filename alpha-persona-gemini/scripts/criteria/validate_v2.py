# -*- coding: utf-8 -*-
"""criteria_v2/*.json 검사(구조·엔진 호환·v1 정합·근거 원문 대조).

사용: python validate_v2.py                     (이 폴더의 기준 파일 전부)
      python validate_v2.py buffett.json         (특정 파일)
      python validate_v2.py --strict-sources     (로컬 원문·데이터 파일이 없으면 경고 대신 오류)
      python validate_v2.py --run                (엔진으로 005930 충족표를 실제로 만들어 봄; 팀 데이터 캐시 필요)
      python validate_v2.py --sources-root DIR   (원문 폴더 루트. 기본: 저장소 루트에서 위로 올라가며 buffett_research가 있는 곳)
오류가 하나라도 있으면 종료 코드 1. 경고는 종료 코드에 영향 없음.

검사 항목
 1. 구조: schema.json의 필수 키·값 범위(jsonschema가 있으면 그것으로, 없으면 내장 검사)
 2. 엔진 호환: metric 이름이 criteria_tool.METRICS/BASE_METRICS에 있는지, rule·조건식·summary 템플릿이 엔진이 읽는 형태인지
 3. 연결: 기준이 가리키는 원칙 id가 있는지, id 중복이 없는지
 4. v1 정합: derived_from.sha256이 지금 팀 v1 파일과 같은지(다르면 팀 기준이 바뀐 것 → build_v2.py 재실행), v2 파일이 build_v2.py 출력과 같은지
 5. 근거: quote가 로컬 원문 파일에 글자 그대로 있는지(공백·문장부호·대소문자 무시), data 근거의 check 값이 엑셀·CSV·보고서와 맞는지,
    evidence_status가 근거 종류와 맞는지
 6. 표현: 권유·목표가·보장 표현 금지(validate.py와 같은 목록 일부)
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from paths import CRITERIA_DIR  # noqa: E402
import criteria_tool as C  # noqa: E402

STATUSES = {"충족", "부분", "미충족", "자료 없음", "확인 필요", "해당 없음", "경고 해당", "경고 아님", "참고"}
ROLES = {"core", "filter", "supplementary", "warning", "question"}
RULE_TYPES = {"threshold", "bands", "any_of", "manual", "question", "info"}
OPS = set(C._OPS)
EVIDENCE_STATUS = {"verified", "partial", "not_in_local_sources"}
BANNED = [r"사세요", r"파세요", r"매수\s?추천", r"매도\s?추천", r"담으세요", r"지금이\s?기회", r"확실히\s?오른다", r"수익(률)?\s?보장",
          r"원금\s?보장", r"목표가는\s?\d", r"적정\s?주가는?\s?\d"]


class Report:
    def __init__(self):
        self.err: list[str] = []
        self.warn: list[str] = []
        self.ok: list[str] = []

    def e(self, m): self.err.append(m)
    def w(self, m): self.warn.append(m)


# ---------------------------------------------------------------- 원문 읽기
def find_sources_root(start: Path) -> Path | None:
    for p in [start, *start.parents]:
        if (p / "buffett_research").is_dir() or (p / "dalio_research").is_dir():
            return p
    return None


def norm(t: str) -> str:
    t = html.unescape(t).replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9]", "", t.lower())


@lru_cache(maxsize=None)
def read_text(path: Path) -> str | None:
    """원문을 평문으로. PDF는 pypdf → pdftotext 순서로 시도, 둘 다 없으면 None."""
    suf = path.suffix.lower()
    if suf == ".pdf":
        try:
            import logging
            import pypdf
            logging.getLogger("pypdf").setLevel(logging.ERROR)
            return "\n".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(path)).pages)
        except ImportError:
            pass
        if shutil.which("pdftotext"):
            return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, encoding="utf-8",
                                  errors="ignore").stdout
        return None
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if suf == ".json":
        try:
            d = json.loads(raw)
            raw = d.get("body_html") or raw
        except json.JSONDecodeError:
            pass
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    return re.sub(r"<[^>]+>", " ", raw)


# ---------------------------------------------------------------- 데이터 근거 대조
def check_data(ev: dict, path: Path) -> str | None:
    """None이면 통과, 문자열이면 불일치 설명."""
    ck = ev.get("check")
    if not ck:
        return None
    if "contains" in ck:
        txt = path.read_text(encoding="utf-8", errors="ignore")
        miss = [s for s in ck["contains"] if s not in txt]
        return f"보고서에 없음: {miss}" if miss else None
    import pandas as pd
    if "csv_where" in ck:
        df = pd.read_csv(path, encoding="utf-8-sig")
        for k, v in ck["csv_where"].items():
            df = df[df[k].astype(str) == str(v)]
        got = {r[ck["key"]]: round(float(r[ck["column"]]), ck.get("round", 6)) for _, r in df.iterrows()}
        bad = {k: (v, got.get(k)) for k, v in ck["equals_map"].items() if got.get(k) != v}
        return f"값 불일치(기대, 실제): {bad}" if bad else None
    df = pd.read_excel(path, sheet_name=ck["sheet"])
    for k, v in (ck.get("where") or {}).items():
        df = df[df[k].astype(str).str.upper() == str(v).upper()]
    if df.empty:
        return f"조건에 맞는 행 없음: {ck.get('where')}"
    col = df[ck["column"]]
    if "contains_all" in ck:
        have = set(col.astype(str))
        miss = [t for t in ck["contains_all"] if t not in have]
        return f"없음: {miss} (있음: {sorted(have)})" if miss else None
    val = float(col.iloc[0]) * ck.get("scale", 1)
    if "round" in ck:
        val = round(val, ck["round"])
    return None if val == ck["equals"] else f"기대 {ck['equals']}, 실제 {val}"


# ---------------------------------------------------------------- 구조 검사(내장)
def check_condition(c, where: str, rep: Report):
    if not isinstance(c, dict):
        rep.e(f"{where}: 조건이 객체 아님")
        return
    if "all" in c or "any" in c:
        for i, s in enumerate(c.get("all") or c.get("any")):
            check_condition(s, f"{where}[{i}]", rep)
    elif "not" in c:
        check_condition(c["not"], where + ".not", rep)
    elif "sector_in" in c:
        if not isinstance(c["sector_in"], list):
            rep.e(f"{where}: sector_in은 배열")
    elif "present" in c:
        k = c["present"]
        if not k.startswith("table:") and k not in C.METRICS and k not in C.BASE_METRICS:
            rep.e(f"{where}: present의 metric '{k}'를 엔진이 모름")
    elif "metric" in c:
        if c["metric"] != "self" and c["metric"] not in C.METRICS and c["metric"] not in C.BASE_METRICS:
            rep.e(f"{where}: metric '{c['metric']}'를 엔진이 모름")
        check_cmp(c, where, rep)
    else:
        rep.e(f"{where}: 알 수 없는 조건 {c}")


def check_cmp(c: dict, where: str, rep: Report):
    if "between" in c:
        b = c["between"]
        if not (isinstance(b, list) and len(b) == 2 and all(isinstance(v, (int, float)) for v in b) and b[0] <= b[1]):
            rep.e(f"{where}: between은 [작은 값, 큰 값]")
    elif c.get("op") not in OPS or not isinstance(c.get("value"), (int, float)):
        rep.e(f"{where}: op({c.get('op')})·value({c.get('value')}) 형식 오류")


def check_structure(doc: dict, name: str, rep: Report):
    for k in ("schema", "persona", "display_name", "version", "as_of", "derived_from", "summary", "criteria", "principles"):
        if k not in doc:
            rep.e(f"{name}: 필수 키 없음 {k}")
    if doc.get("schema") != C.V2_SCHEMA:
        rep.e(f"{name}: schema 값 {doc.get('schema')} (기대 {C.V2_SCHEMA})")
    if f"{doc.get('persona')}.json" != name:
        rep.e(f"{name}: persona({doc.get('persona')})와 파일 이름 불일치")
    sm = doc.get("summary") or {}
    try:
        from collections import defaultdict
        sm.get("template", "").format(n=1, v=defaultdict(str), **{"pass": 1, "partial": 0})
        bad_v = set(re.findall(r"\{v\[([^\]]+)\]\}", sm.get("template", ""))) - {c.get("id") for c in doc.get("criteria", [])}
        if bad_v:
            rep.e(f"{name}: summary 템플릿의 v[...]가 없는 기준 id를 가리킴 {sorted(bad_v)}")
        (sm.get("unknown_suffix") or "").format(unknown=1)
    except (KeyError, IndexError) as ex:
        rep.e(f"{name}: summary 템플릿 변수 오류 {ex} (쓸 수 있는 것: n, pass, partial, v[기준id] / unknown)")
    for r in sm.get("count_roles", []):
        if r not in ROLES:
            rep.e(f"{name}: summary.count_roles 값 이상 {r}")
    for role, mp in (doc.get("role_status") or {}).items():
        if role not in ROLES or not set(mp) <= STATUSES or not set(mp.values()) <= STATUSES:
            rep.e(f"{name}: role_status.{role} 값 이상")
    pids = [p.get("id") for p in doc.get("principles", [])]
    for dup in {x for x in pids if pids.count(x) > 1}:
        rep.e(f"{name}: 원칙 id 중복 {dup}")
    cids = [c.get("id") for c in doc.get("criteria", [])]
    for dup in {x for x in cids if cids.count(x) > 1}:
        rep.e(f"{name}: 기준 id 중복 {dup}")
    for c in doc.get("criteria", []):
        w = f"{name}:{c.get('id')}"
        for k in ("id", "key", "label", "role", "rule", "why", "principles", "source"):
            if k not in c:
                rep.e(f"{w}: 필수 키 없음 {k}")
        if c.get("role") not in ROLES:
            rep.e(f"{w}: role 값 이상 {c.get('role')}")
        for p in c.get("principles") or []:
            if p not in pids:
                rep.e(f"{w}: 없는 원칙 id {p}")
        if not c.get("principles") and c.get("role") != "filter":
            rep.w(f"{w}: 연결된 원칙 없음")
        rule = c.get("rule") or {}
        t = rule.get("type")
        if t not in RULE_TYPES:
            rep.e(f"{w}: rule.type 값 이상 {t}")
            continue
        if t in ("manual", "question"):
            if not rule.get("reason"):
                rep.e(f"{w}: manual에는 reason 필요")
            if rule.get("value_from") and rule["value_from"] not in C.METRICS and rule["value_from"] not in C.BASE_METRICS:
                rep.e(f"{w}: value_from '{rule['value_from']}'를 엔진이 모름")
            if "metric" in c:
                rep.w(f"{w}: manual 기준에 metric이 있음(쓰이지 않음)")
            continue
        m = c.get("metric") or {}
        if m.get("key") not in C.METRICS and m.get("key") not in C.BASE_METRICS:
            rep.e(f"{w}: metric.key '{m.get('key')}'를 엔진이 모름")
        for o in m.get("outputs", []):
            if o != "industry_percentile" and o not in C.METRICS and o not in C.BASE_METRICS:
                rep.e(f"{w}: metric.outputs '{o}'를 엔진이 모름")
        if m.get("compare", "rounded") not in ("raw", "rounded"):
            rep.e(f"{w}: metric.compare는 raw 또는 rounded")
        if m.get("period") and not (m["period"] == "year_end" or re.fullmatch(r"fin_span:\d", m["period"])):
            rep.e(f"{w}: metric.period 형식 오류 {m['period']}")
        if t == "info":
            pass
        elif t == "threshold":
            check_cmp(rule, w + ".rule", rep)
        elif t == "bands":
            for k in ("pass", "fail"):
                if rule.get(k):
                    check_cmp(rule[k], f"{w}.rule.{k}", rep)
            if not rule.get("pass"):
                rep.e(f"{w}: bands에는 pass 필요")
            if rule.get("else", "부분") not in STATUSES:
                rep.e(f"{w}: bands.else 값 이상")
        elif t == "any_of":
            for i, r in enumerate(rule.get("rules") or []):
                if "metric" in r and r["metric"] not in C.METRICS and r["metric"] not in C.BASE_METRICS:
                    rep.e(f"{w}.rule.rules[{i}]: metric '{r['metric']}'를 엔진이 모름")
                check_cmp(r, f"{w}.rule.rules[{i}]", rep)
        for i, om in enumerate(c.get("on_missing") or []):
            if "if" in om:
                check_condition(om["if"], f"{w}.on_missing[{i}]", rep)
            if om.get("status", "자료 없음") not in STATUSES:
                rep.e(f"{w}.on_missing[{i}]: status 값 이상")
        na = c.get("not_applicable")
        if na:
            check_condition(na.get("if"), f"{w}.not_applicable", rep)
    for p in doc.get("principles", []):
        w = f"{name}:{p.get('id')}"
        for k in ("id", "title", "text", "source", "evidence_status", "evidence"):
            if k not in p:
                rep.e(f"{w}: 필수 키 없음 {k}")
        if p.get("evidence_status") not in EVIDENCE_STATUS:
            rep.e(f"{w}: evidence_status 값 이상 {p.get('evidence_status')}")
        kinds = {e.get("kind") for e in p.get("evidence", [])}
        want = (("verified" if kinds <= {"quote", "data"} else "partial") if kinds & {"quote", "data"} else "not_in_local_sources")
        if p.get("evidence_status") != want:
            rep.e(f"{w}: evidence_status={p.get('evidence_status')}인데 근거 종류로는 {want}")
        for e in p.get("evidence", []):
            if e.get("kind") == "quote" and not (e.get("quote") and e.get("path") and e.get("doc")):
                rep.e(f"{w}: quote 근거에는 quote·doc·path 필요")
            if e.get("kind") == "data" and not (e.get("claim") and e.get("path")):
                rep.e(f"{w}: data 근거에는 claim·path 필요")
            if e.get("kind") == "not_in_local_sources" and e.get("quote"):
                rep.e(f"{w}: 로컬 원문이 없는 근거에 quote가 있음(확인 안 된 인용 금지)")


def check_schema_file(doc: dict, name: str, rep: Report):
    try:
        import jsonschema
    except ImportError:
        return
    schema = json.loads((CRITERIA_DIR / "schema.json").read_text(encoding="utf-8"))
    for er in jsonschema.Draft202012Validator(schema).iter_errors(doc):
        rep.e(f"{name}: schema.json 위반 {'/'.join(map(str, er.path))}: {er.message}")


def check_v1(doc: dict, name: str, rep: Report):
    inv = doc["persona"]
    try:
        p = C.team_file(doc["derived_from"]["file"])
    except FileNotFoundError as ex:
        rep.w(f"{name}: 팀 v1 파일을 못 읽어 정합 검사 생략 ({ex})")
        return
    import build_v2 as B
    if B.sha256(p) != doc["derived_from"].get("sha256"):
        rep.e(f"{name}: 팀 v1 {doc['derived_from']['file']}이 v2를 만든 뒤 바뀜 → build_v2.py 다시 실행하고 회귀 비교 필요")
    rebuilt = json.loads(json.dumps(B.build(inv), ensure_ascii=False))
    if rebuilt != doc:
        keys = sorted(k for k in set(rebuilt) | set(doc) if rebuilt.get(k) != doc.get(k))
        rep.w(f"{name}: build_v2.py 출력과 다름(손으로 고쳤다면 build_v2.py에도 반영): {keys}")


def check_evidence(doc: dict, name: str, root: Path | None, strict: bool, rep: Report) -> tuple[int, int]:
    n_ok = n_all = 0
    for p in doc.get("principles", []):
        for e in p.get("evidence", []):
            if e["kind"] not in ("quote", "data"):
                continue
            n_all += 1
            w = f"{name}:{p['id']} ({e.get('doc') or e.get('claim')})"
            path = (root / e["path"]) if root else None
            if path is None or not path.exists():
                (rep.e if strict else rep.w)(f"{w}: 로컬 파일 없음 {e['path']}")
                continue
            if e["kind"] == "quote":
                txt = read_text(path)
                if txt is None:
                    (rep.e if strict else rep.w)(f"{w}: PDF를 읽을 도구 없음(pip install pypdf)")
                    continue
                if norm(e["quote"]) not in norm(txt):
                    rep.e(f"{w}: 인용문이 원문에 없음 → '{e['quote'][:60]}…'")
                    continue
            else:
                try:
                    bad = check_data(e, path)
                except Exception as ex:  # noqa: BLE001
                    (rep.e if strict else rep.w)(f"{w}: 데이터 대조 실패 {type(ex).__name__}: {ex}")
                    continue
                if bad:
                    rep.e(f"{w}: {bad}")
                    continue
            n_ok += 1
    return n_ok, n_all


def check_words(doc: dict, name: str, rep: Report):
    txt = json.dumps(doc, ensure_ascii=False)
    for pat in BANNED:
        for m in re.finditer(pat, txt):
            rep.e(f"{name}: 금지 표현 '{m.group(0)}'")


def smoke_run(inv: str, rep: Report):
    import os
    os.environ["CRITERIA_V2"] = "1"
    try:
        r = C.kr_criteria_check(inv, "005930", C.DEFAULT_AS_OF)
    except Exception as ex:  # noqa: BLE001
        rep.e(f"{inv}: 엔진 실행 실패 {type(ex).__name__}: {ex}")
        return
    if not r.get("found"):
        rep.w(f"{inv}: 005930 충족표를 못 만듦(팀 데이터 캐시 확인): {r.get('message') or r.get('error')}")
        return
    bad = [x["id"] for x in r["criteria"] if x["status"] not in STATUSES]
    if bad:
        rep.e(f"{inv}: 알 수 없는 상태 값 {bad}")
    rep.ok.append(f"{inv}: 005930 → {r['summary']}")


def main() -> int:
    args = sys.argv[1:]
    strict, run = "--strict-sources" in args, "--run" in args
    root = None
    if "--sources-root" in args:
        root = Path(args[args.index("--sources-root") + 1])
    root = root or find_sources_root(HERE)
    files = [CRITERIA_DIR / Path(a).name for a in args if a.endswith(".json")] or sorted(p for p in CRITERIA_DIR.glob("*.json") if p.name != "schema.json")
    rep = Report()
    print(f"원문 루트: {root or '(못 찾음)'}")
    for f in files:
        name = f.name
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except Exception as ex:  # noqa: BLE001
            rep.e(f"{name}: JSON 파싱 실패 {ex}")
            continue
        n_err = len(rep.err)
        check_structure(doc, name, rep)
        check_schema_file(doc, name, rep)
        check_words(doc, name, rep)
        if len(rep.err) == n_err:
            check_v1(doc, name, rep)
        ok, alln = check_evidence(doc, name, root, strict, rep)
        st = {s: sum(p.get("evidence_status") == s for p in doc.get("principles", [])) for s in sorted(EVIDENCE_STATUS)}
        rep.ok.append(f"{name}: 기준 {len(doc.get('criteria', []))}개, 원칙 {len(doc.get('principles', []))}개 {st}, 근거 대조 {ok}/{alln} 통과")
        if run:
            smoke_run(doc["persona"], rep)
    for m in rep.ok:
        print("  ✓", m)
    for m in rep.warn:
        print("  경고:", m)
    for m in rep.err:
        print("  오류:", m)
    print(f"결과: 오류 {len(rep.err)}건, 경고 {len(rep.warn)}건")
    return 1 if rep.err else 0


if __name__ == "__main__":
    sys.exit(main())
