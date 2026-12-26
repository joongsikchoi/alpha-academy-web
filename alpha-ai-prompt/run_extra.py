# -*- coding: utf-8 -*-
r"""의견 카드 외 AI 결과 2종을 같은 방식(Gemini 무료 등급 · 프롬프트 엔지니어링 · 공개 데이터만 · 금지 표현 필터)으로 만든다.

  python run_extra.py briefing --date 2026-12-01                 # 데일리 브리핑(4인) → out/daily/<날짜>/briefing.json
  python run_extra.py debate   --weekly out\2026-11-24            # 주간 논쟁(4인)    → out/<기준일>_debate/llm_weekly.json
  옵션: --api http://localhost:8000 (시장 사실을 받을 백엔드, 운영은 https://<도메인>/api) · --mock · --dry-run

호출 수: 브리핑 4회/일, 논쟁 1회/주 (Flash-Lite 무료 하루 한도 안).
LLM에 맡기지 않는 것: 기준일 문구, 출처(입력 자료 + 쓴 원칙 id의 출처를 프로그램이 붙임), 금지 표현 판정.
출력 형식은 backend/DESIGN.md 5장(handoff) 그대로라 upload_handoff.py로 올리면 된다.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from guard import find_issues
from run_weekly import (OUT_DIR, PERSONA_DIR, DailyQuotaExceeded, RateLimiter, call_with_retry, cfg, est_tokens,
                        has_ctrl, load_env, merge_sources, principle_sources, _fix)

PROMPT_VERSION = "x1-2026-12-04"
FUNDAMENTAL = ["buffett", "dalio", "wood", "burry"]
ALL = FUNDAMENTAL + ["dennis", "asness"]


def card(p):
    return json.loads((PERSONA_DIR / f"{p}.json").read_text(encoding="utf-8"))


class Caller:
    """run_weekly.GeminiCaller와 같되 출력 스키마를 받는다."""

    def __init__(self, model, temperature, schema):
        import os
        from google import genai
        from google.genai import types
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("GEMINI_API_KEY가 없습니다. .env 에 넣어 주세요(README 1단계).")
        self.c, self.t, self.model, self.temp, self.schema = genai.Client(api_key=key), types, model, temperature, schema

    def __call__(self, system, user):
        kw = dict(system_instruction=system, temperature=self.temp, response_mime_type="application/json")
        if self.schema:
            kw["response_json_schema"] = self.schema
        try:
            r = self.c.models.generate_content(model=self.model, contents=user, config=self.t.GenerateContentConfig(**kw))
        except Exception as e:
            if self.schema and getattr(e, "code", None) == 400 and "schema" in str(e).lower():
                self.schema = None
                return self(system, user)
            raise
        u = r.usage_metadata
        return r.text or "", ({"input": u.prompt_token_count, "output": u.candidates_token_count} if u else {})


class Mock:
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, system, user):
        return json.dumps(self.fn(user), ensure_ascii=False), {"input": est_tokens(system + user), "output": 300}


def rules_block(c):
    L = ["# 말투·작성 규칙"] + [f"- {t}" for t in c["tone"] if "points" not in t and "확인 질문" not in t]
    L += ["\n# 절대 쓰지 않는 표현 (거절 문장 안에서도 단어 자체를 쓰지 않는다)"] + [f"- {b}" for b in c["banned"]]
    L += ["\n# 원칙 (id: 내용 — 출처). 해석에 쓴 원칙 id를 used_principles에 넣는다"]
    L += [f"- {p['id']}: {p['text']} — {p['source']}" for p in c["principles"]]
    return "\n".join(L)


def parse(text):
    t = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(t)


def texts(obj):
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in ("persona_id", "target", "used_principles") for s in texts(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in texts(v)]
    return []


def issues_of(obj):
    return [i for t in texts(obj) for i in find_issues(t)]


def get_json(api, path):
    with urllib.request.urlopen(api.rstrip("/") + path, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def run_call(caller, system, user, limiter, log, check):
    """호출 → JSON 파싱 → 제어문자·금지 표현 검사. 걸리면 한 번만 다시 요청한다."""
    extra = ""
    for attempt in range(2):
        try:
            out = parse(call_with_retry(caller, system, user + extra, limiter, log))
        except (json.JSONDecodeError, ValueError):
            extra = "\n\n반드시 올바른 JSON 하나만 출력해."
            continue
        bad = issues_of(out)
        if not bad and not has_ctrl(out) and check(out):
            return out
        log.setdefault("retry", []).append({"issues": bad, "ctrl": has_ctrl(out)})
        extra = ("\n\n다음 표현은 쓰면 안 돼: " + ", ".join(sorted({b["match"] for b in bad})) if bad else "") + \
                "\n형식을 지키고 한글·가운데점(·)을 정상 문자로, 문장을 끝까지 완성해."
    return None


# ------------------------------------------------------------------ 데일리 브리핑
BRIEF_SCHEMA = {"type": "object", "properties": {
    "lens": {"type": "string"}, "text": {"type": "string"},
    "used_principles": {"type": "array", "items": {"type": "string"}}}, "required": ["text", "used_principles"]}


def market_facts(api, date):
    m = get_json(api, f"/market/summary/{date}") if date else get_json(api, "/market/today")
    d = get_json(api, f"/market/disclosures?date={m['date']}&limit=200")
    pct = lambda v: "—" if v is None else f"{v:+.2f}%"
    L = [f"[시장 사실] 기준일 {m['date']} (자료: 네이버 금융 지수·일봉, OpenDART 공시)"]
    for k, v in (m.get("indices") or {}).items():
        L.append(f"- {k} 종가 {v['close']:,} ({pct(v.get('change_pct'))})")
    b = m.get("breadth")
    if b:
        L.append(f"- 전체 종목: 오른 종목 {b['up']:,}개, 내린 종목 {b['down']:,}개, 보합 {b['flat']:,}개")
    for k, v in (m.get("breadth_by_market") or {}).items():
        L.append(f"  · {k}: 상승 {v['up']} / 하락 {v['down']} / 보합 {v['flat']}")
    sec = [s for s in (m.get("sector_moves") or []) if s["sector"] != "기타" and s.get("count", 0) >= 5]
    if sec:
        L.append("- 업종 평균 등락 상위: " + ", ".join(f"{s['sector']} {pct(s['avg_change_pct'])}({s['count']}종목)" for s in sec[:5]))
        L.append("- 업종 평균 등락 하위: " + ", ".join(f"{s['sector']} {pct(s['avg_change_pct'])}({s['count']}종목)" for s in sec[-5:]))
    items = d.get("items", [])
    kinds = {}
    for x in items:
        t = x["title"].replace("[기재정정]", "").strip()
        k = t.split("(")[1].rstrip(")") if t.startswith("주요사항보고서(") else t.split("(")[0].strip()
        kinds[k] = kinds.get(k, 0) + 1
    total = m.get("disclosure_count") or len(items)
    L.append(f"- 이날 수집된 공시 {total}건. 그중 {len(items)}건의 유형: " + ", ".join(f"{k} {n}건" for k, n in sorted(kinds.items(), key=lambda x: -x[1])[:6]))
    return m["date"], "\n".join(L)


def briefing(a, limiter, log):
    as_of, facts = market_facts(a.api, a.date)
    out_dir = OUT_DIR / "daily" / as_of
    out_dir.mkdir(parents=True, exist_ok=True)
    caller = None if a.dry_run else Mock(lambda u: {"lens": "모의", "text": "[모의] 지수와 업종 흐름을 이 관점에서 읽은 세 문장이에요. 두 번째 문장이에요. 세 번째 문장이에요.", "used_principles": []}) \
        if a.mock else Caller(cfg("GEMINI_MODEL", "gemini-3.5-flash-lite"), cfg("GEMINI_TEMPERATURE", 0.4, float), BRIEF_SCHEMA)
    res = []
    for p in FUNDAMENTAL:
        c = card(p)
        system = "\n".join([c["system"], "",
                            f"# 역할\n너는 '{c['name_ko']} 관점'으로 하루 시장 사실을 해석하는 데일리 브리핑을 쓴다. "
                            "입력된 시장 사실(지수·등락 종목 수·업종 등락·공시 유형)의 숫자만 근거로 쓴다. 교육용이며 투자 권유가 아니다.",
                            rules_block(c), "",
                            "# 출력", "JSON만: {\"lens\": 이 관점을 6~10자로, \"text\": 해요체 3~4문장, \"used_principles\": [원칙 id]}.",
                            "- text 첫 문장은 숫자 사실 1~2개를 요약한다. 나머지 문장은 이 관점이 그 사실에서 무엇을 더 확인하려 할지 '~라고 봐요'로 쓴다.",
                            "- 개별 종목 이름·내일 시장 방향·가격 예측은 쓰지 않는다. 기준일·'교육용' 문구는 프로그램이 붙이므로 쓰지 않는다."])
        user = facts + f"\n\n위 사실을 {c['name_ko']} 관점에서 3~4문장으로 해설해 줘."
        if a.dry_run:
            (out_dir / "prompts").mkdir(exist_ok=True)
            (out_dir / "prompts" / f"{p}.txt").write_text(f"=== SYSTEM ===\n{system}\n\n=== USER ===\n{user}", encoding="utf-8")
            continue
        print(f"[briefing {p}] 요청…")
        try:
            r = run_call(caller, system, user, limiter, log, lambda o: len(o.get("text", "")) > 40)
        except DailyQuotaExceeded as e:
            log["stopped"] = f"daily_quota {e}"; break
        if not r:
            log["failed"].append(p); continue
        text = _fix(r["text"]) + f" (기준일 {as_of} · 교육용 해설이며 투자 권유가 아니에요.)"
        res.append({"persona_id": p, "lens": r.get("lens", ""), "text": text,
                    "sources": merge_sources([{"title": f"네이버 금융 지수·일봉 {as_of}"}, {"title": f"OpenDART 공시 목록 {as_of}"}],
                                             principle_sources(c, r.get("used_principles", []))),
                    "generated_by": "gemini", "prompt_version": PROMPT_VERSION})
        log["ok"].append(p)
    if a.dry_run:
        print(f"프롬프트 저장: {out_dir / 'prompts'}"); return 0
    finish(log, out_dir)
    if not res:
        print("성공한 브리핑이 없어 briefing.json을 만들지 않았습니다(어제 게시본이 그대로 보입니다)."); return 2
    (out_dir / "briefing.json").write_text(json.dumps({"as_of": as_of, "briefings": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"완료: {out_dir / 'briefing.json'} ({len(res)}/4)")
    return 0 if len(res) == 4 else 1


# ------------------------------------------------------------------ 주간 논쟁
DEBATE_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"}, "description": {"type": "string"}, "background": {"type": "string"},
    "keywords": {"type": "array", "items": {"type": "string"}},
    "perspectives": {"type": "array", "items": {"type": "object", "properties": {
        "persona_id": {"type": "string"}, "criterion": {"type": "string"}, "text": {"type": "string"},
        "reasons": {"type": "array", "items": {"type": "string"}}, "target": {"type": "string"},
        "ask": {"type": "string"}, "reply": {"type": "string"},
        "used_principles": {"type": "array", "items": {"type": "string"}}},
        "required": ["persona_id", "criterion", "text", "reasons", "target", "ask", "reply"]}},
    "comparison": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
    "question": {"type": "string"}, "prompt": {"type": "string"}},
    "required": ["title", "description", "background", "keywords", "perspectives", "comparison", "question", "prompt"]}


def pick_topic(cards):
    """한 종목에 인물 카드가 가장 많이 모이고, 기준 충족 여부가 엇갈리는 종목을 고른다."""
    by = {}
    for c in cards:
        by.setdefault(c["code"], []).append(c)
    def score(cs):
        met = {c.get("meets_criteria") for c in cs}
        return (min(len(cs), 4), len(met - {None}) > 1, sum(c["persona_id"] in FUNDAMENTAL for c in cs))
    code = max(by, key=lambda k: score(by[k]))
    cs = sorted(by[code], key=lambda c: (c["persona_id"] not in FUNDAMENTAL, ALL.index(c["persona_id"])))[:4]
    return code, cs


def debate(a, limiter, log):
    wdir = Path(a.weekly)
    j = json.loads((wdir / "llm_weekly.json").read_text(encoding="utf-8"))
    as_of = j["as_of"]
    tables = {}
    for f in (Path(__file__).resolve().parent / "inputs").glob(f"*{as_of}*.json"):
        for it in json.loads(f.read_text(encoding="utf-8"))["items"]:
            tables[(it["persona"], it["code"])] = it["table"]
    # 기준일이 다른 과거 사례 표(예: 데니스 2015년 예시)는 같은 주 논쟁에 섞지 않는다
    fresh = [c for c in j["opinion_cards"] if as_of in tables.get((c["persona_id"], c["code"]), as_of)]
    code, cs = pick_topic(fresh)
    if len(cs) < 2:
        raise SystemExit("한 종목에 카드가 2개 이상 있어야 논쟁을 만들 수 있습니다.")
    name = cs[0].get("name") or code
    cards_ = {c["persona_id"]: card(c["persona_id"]) for c in cs}
    ids = [c["persona_id"] for c in cs]
    names = {p: cards_[p]["name_ko"] for p in ids}
    out_dir = OUT_DIR / f"{as_of}_debate"
    out_dir.mkdir(parents=True, exist_ok=True)

    common = cards_[ids[0]]
    L = ["너는 공개 자료로 재구성한 투자자 관점들을 나란히 놓고, 같은 종목을 서로 다른 기준으로 읽는 '교육용 논쟁'을 쓰는 해설자다. "
         "교육용이며 투자 권유가 아니다. 실제 인물의 발언이 아니므로 1인칭으로 인물인 척하지 않고 '○○ 관점에서는'으로 쓴다.",
         "\n# 공통 규칙",
         "- 해요체. 숫자는 입력된 기준 충족표·의견 카드에 있는 값만 쓴다. 없는 수치·뉴스·전망을 지어내지 않는다.",
         "- 누가 옳은지 결론 내리지 않는다. 각 기준이 무엇을 보고 무엇을 놓치는지 드러낸다.",
         "\n# 절대 쓰지 않는 표현"] + [f"- {b}" for b in common["banned"]]
    for p in ids:
        L += [f"\n# {names[p]} 원칙 (id: 내용 — 출처)"] + [f"- {x['id']}: {x['text']} — {x['source']}" for x in cards_[p]["principles"][:6]]
    L += ["\n# 출력 (JSON만)",
          f"- perspectives는 입력 순서({', '.join(ids)})대로 {len(ids)}개. persona_id는 그대로.",
          "- criterion: 이 인물이 보는 기준을 8~14자로. text: 핵심 주장 2문장. reasons: 근거 2~3줄(입력 숫자 인용).",
          "- target: 다른 persona_id 하나(서로 겹치지 않게 돌려 가며). ask: target에게 던지는 질문 1문장. reply: target 관점의 답 1~2문장.",
          f"- comparison: 3~4행, 각 행은 [비교 항목, {', '.join(names[p] for p in ids)} 순서의 값] (값은 10자 안팎).",
          "- title: 종목명이 들어간 질문형 제목. description: 목록용 한 문장. background: 2~3문장(입력 사실만).",
          "- keywords: 3~4개. question: 사용자가 스스로 답해 볼 질문 1개. prompt: 생각해 볼 방법 한 문장.",
          "- used_principles에 쓴 원칙 id를 넣는다."]
    system = "\n".join(L)
    U = [f"종목: {name}({code}) · 기준일 {as_of}. 아래 {len(ids)}개 관점의 기준 충족표와 의견 카드를 바탕으로 논쟁을 구성해 줘."]
    for c in cs:
        p = c["persona_id"]
        U += [f"\n## {names[p]} ({p}) · 기준 충족: {'충족' if c.get('meets_criteria') else '미충족' if c.get('meets_criteria') is False else '판단 보류'}"]
        if (p, code) in tables:
            U.append(tables[(p, code)])
        U += ["[의견 카드] " + c["text"].split("\n")[0]] + [f"- {x}" for x in c.get("points", [])]
    user = "\n".join(U)
    if a.dry_run:
        (out_dir / "prompts").mkdir(exist_ok=True)
        (out_dir / "prompts" / "debate.txt").write_text(f"=== SYSTEM ===\n{system}\n\n=== USER ===\n{user}", encoding="utf-8")
        print(f"프롬프트 저장: {out_dir / 'prompts'}"); return 0

    def ok(o):
        ps = o.get("perspectives", [])
        return [x.get("persona_id") for x in ps] == ids and all(x.get("target") in ids and x.get("target") != x.get("persona_id") for x in ps) \
            and all(len(r) == len(ids) + 1 for r in o.get("comparison", []))

    caller = Mock(lambda u: {"title": f"[모의] {name}, 같은 숫자를 다르게 읽으면?", "description": "[모의] 설명", "background": "[모의] 배경",
                             "keywords": ["모의"], "perspectives": [{"persona_id": p, "criterion": "모의 기준", "text": "모의 주장이에요.", "reasons": ["근거"],
                                                                    "target": ids[(i + 1) % len(ids)], "ask": "모의 질문인가요?", "reply": "모의 답이에요."} for i, p in enumerate(ids)],
                             "comparison": [["항목"] + ["값"] * len(ids)], "question": "모의 질문?", "prompt": "모의"}) if a.mock \
        else Caller(cfg("GEMINI_MODEL", "gemini-3.5-flash-lite"), cfg("GEMINI_TEMPERATURE", 0.5, float), DEBATE_SCHEMA)
    print(f"[debate] {name}({code}) · {', '.join(ids)} 요청…")
    r = run_call(caller, system, user, limiter, log, ok)
    finish(log, out_dir)
    if not r:
        print("논쟁 생성 실패(형식·금지 표현). run_log.json 확인. 지난 게시본이 유지됩니다."); return 2
    used = {p: [] for p in ids}
    for x in r["perspectives"]:
        used[x["persona_id"]] = x.pop("used_principles", []) or []
        for k in ("text", "ask", "reply"):
            x[k] = _fix(x[k])
        x["reasons"] = [_fix(s) for s in x["reasons"]]
    srcs = merge_sources([{"title": f"알파 팀 의견 카드 {as_of} ({name})"}],
                         *[s for c in cs for s in [c.get("sources", [])]],
                         *[principle_sources(cards_[p], used[p]) for p in ids])
    d = {"id": f"{as_of}-{code}", "title": r["title"], "topic": r["description"], "code": code, **{k: r[k] for k in
         ("description", "background", "keywords", "perspectives", "comparison", "question", "prompt")},
         "sources": srcs[:12], "generated_by": "gemini", "prompt_version": PROMPT_VERSION}
    d["background"] += f" (기준일 {as_of} · 교육용 해설이며 투자 권유가 아니에요.)"
    (out_dir / "llm_weekly.json").write_text(json.dumps({"as_of": as_of, "opinion_cards": [], "debates": [d], "faq": []},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"완료: {out_dir / 'llm_weekly.json'}")
    return 0


# ------------------------------------------------------------------ 과거 시뮬레이션용 시점별 입력
SIM_CODES = ["005930", "000660", "005380", "035420", "035720", "086520", "051910", "068270", "207940", "105560"]


def _pct(a, b):
    return None if not b else (a / b - 1) * 100


def _stats(xs):
    n = len(xs); m = sum(xs) / n
    return m, (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5


def _jo(v):
    return f"{v / 1e12:,.1f}조 원" if v is not None else "자료 없음"


CANDLES = {}


def build_tables(api, code, as_of, idx_rows):
    pr = get_json(api, f"/stocks/{code}/profile?as_of={as_of}")
    if code not in CANDLES:
        CANDLES[code] = get_json(api, f"/stocks/{code}/candles?years=5")["rows"]
    rows = [r for r in CANDLES[code] if r[0] <= as_of]
    # 1년(250거래일)이 안 되면 있는 기간만 쓰고 기간을 표에 적는다(최소 60거래일)
    if len(rows) < 60 or not pr.get("metric"):
        return None
    name, sector, market = pr["name"], pr.get("sector") or "-", pr.get("market") or "-"
    close = rows[-1][4]; y1 = rows[-250:]
    span = "1년" if len(y1) >= 250 else f"최근 {len(y1)}거래일"
    hi = max(r[4] for r in y1); dd = _pct(close, hi); ret1 = _pct(close, y1[0][4])
    peak, mdd = 0, 0
    for r in y1:
        peak = max(peak, r[4]); mdd = min(mdd, _pct(r[4], peak))
    kospi = {r["date"]: r["close"] for r in idx_rows if r["index"] == "KOSPI"}
    pairs = [(r[4], kospi[r[0]]) for r in y1 if r[0] in kospi]
    rs = [(b[0] / a[0] - 1, b[1] / a[1] - 1) for a, b in zip(pairs, pairs[1:])]
    sx, sy = [x for x, _ in rs], [y for _, y in rs]
    (mx, vx), (my, vy) = _stats(sx), _stats(sy)
    cov = sum((x - mx) * (y - my) for x, y in rs) / (len(rs) - 1)
    corr, beta = cov / (vx * vy), cov / vy ** 2
    volx, voly = vx * 252 ** .5 * 100, vy * 252 ** .5 * 100
    m = pr["metric"]; per, pbr = m.get("per"), m.get("pbr")
    roe_ap = pbr / per * 100 if per and per > 0 and pbr else None
    fin = sorted([f for f in pr.get("financials") or [] if f.get("revenue") and f.get("assets")], key=lambda f: f["year"])
    last = fin[-1] if fin else None
    book = (m.get("bps") or 0) * (m.get("shares") or 0)
    lev = last["assets"] / book if last and book else None
    fin_txt = ", ".join(f"{f['year']} {f['roe']:.1f}%" if f.get("roe") is not None else f"{f['year']} 자료 없음" for f in fin)
    head = f"[종목] {name}({code}) · {market} · 업종 {sector} · 시가총액 {_jo(m.get('marcap'))} · 기준일 {as_of}"
    src = [{"title": f"KRX 월말 지표(PER·PBR·시가총액) {m.get('date')}"}, {"title": "OpenDART 사업보고서 재무(기준일까지 공시분)"},
           {"title": f"네이버 금융 일봉·KOSPI 지수 ~{as_of}"}]
    ok = lambda c: "충족" if c else "미충족"
    out = {}
    # 버핏
    L = []
    if roe_ap is not None: L.append(f"- 최근 ROE(근사 PBR÷PER): {roe_ap:.1f}% (기준 ≥15%) → {ok(roe_ap >= 15)}")
    if fin:
        n10 = sum(1 for f in fin if (f.get("roe") or 0) >= 10)
        L.append(f"- 연말 ROE 10% 이상 횟수: {n10}/{len(fin)} ({fin_txt}) (기준: 5개 중 ≥4, 여기선 {len(fin)}개 연도만 있음) → {ok(n10 == len(fin))}")
        loss = sum(1 for f in fin if (f.get("net_income") or 0) < 0)
        L.append(f"- 적자 연도 수: {loss}회 (기준 0회) → {ok(loss == 0)}")
    if lev: L.append(f"- 자산÷자기자본({last['year']} 자산 기준): {lev:.2f}배 (기준 ≤2.0배) → {ok(lev <= 2)}")
    if per: L.append(f"- PER: {per:.1f}배 (기준 ≤20배) → {ok(0 < per <= 20)}")
    L.append("- ROIC·FCF 마진: 자료 없음(판단 보류)")
    met, tot = sum('→ 충족' in x for x in L), sum('→' in x for x in L)
    if last and len(fin) > 1: L.append(f"[참고] 매출 {fin[0]['year']} {_jo(fin[0]['revenue'])} → {last['year']} {_jo(last['revenue'])}")
    out["buffett"] = (f"{head}\n[버핏 기준 충족표 v1] {tot}개 중 {met}개 충족\n" + "\n".join(L), "이 충족표를 버핏 기준으로 해석해 줘. 무엇을 더 확인해야 할까?")
    # 달리오
    g = lambda v, a, b, rev=False: ("충족" if (v >= a if rev else v <= a) else "보통" if (v >= b if rev else v <= b) else "미충족")
    L = [f"- D1 분산 기여: KOSPI와 {span} 상관계수 {corr:.2f} → {g(corr, .5, .8)} (기준 ≤0.5)",
         f"- D2 시장 민감도: {span} 베타 {beta:.2f} → {g(beta, .8, 1.2)} (기준 ≤0.8)",
         f"- D3 위험 크기: {span} 기준 연변동성 {volx:.1f}% (KOSPI {voly:.1f}%의 {volx / voly:.2f}배) → {g(volx / voly, .9, 1.3)} (기준 ≤0.9배)",
         f"- D4 하락 내성: {span} 최대 낙폭 {mdd:.1f}% → {g(mdd, -30, -50, True)} (기준 ≥-30%)"]
    if lev: L.append(f"- D5 부채 부담: 자산÷자본 {lev:.2f}배({last['year']}년 자산 기준) → {g(lev, 2, 4)} (기준 ≤2.0배, 은행·보험·증권은 해석 주의)")
    L.append(f"- D6 이익 체력: PER {per}, PBR {pbr}, ROE 근사 {roe_ap:.1f}% → {'충족' if roe_ap >= 8 else '보통'} (기준 흑자·ROE≥8%)" if roe_ap is not None
             else "- D6 이익 체력: PER 미산출 → 미충족 (기준 흑자·ROE≥8%)")
    out["dalio"] = (f"{head}\n[달리오 기준 충족표 v1]\n" + "\n".join(L), "이 종목을 KOSPI 중심 포트폴리오에 더하면 분산에 도움이 될까요?")
    # 우드
    L = []; met = 0
    if len(fin) >= 2:
        g1 = _pct(fin[-1]["revenue"], fin[-2]["revenue"]); met += g1 >= 25
        L.append(f"- W-C1 최근 1년 매출 성장률: {g1:+.1f}% ({fin[-2]['year']}→{fin[-1]['year']}) | 기준 ≥25% → {ok(g1 >= 25)}")
    if len(fin) >= 3:
        n = fin[-1]["year"] - fin[0]["year"]; cg = ((fin[-1]["revenue"] / fin[0]["revenue"]) ** (1 / n) - 1) * 100; met += cg >= 15
        L.append(f"- W-C2 연평균 매출 성장률({fin[0]['year']}→{fin[-1]['year']}, {n}년): {cg:+.1f}% | 기준 ≥15% (원래 3년, 공시 자료 범위만) → {ok(cg >= 15)}")
    L.append("- W-C3 혁신 플랫폼 테마: 자료 없음(판단 보류)")
    if last and last.get("capex") and last.get("revenue"):
        cr = last["capex"] / last["revenue"] * 100; met += cr >= 5
        L.append(f"- W-C4 설비투자/매출({last['year']}): {cr:.1f}% | 기준 ≥5% → {ok(cr >= 5)}")
    L.append("- W-C5 우드 13F 업종 비중: 자료 없음(판단 보류)")
    L.append(f"- 충족 {met}/5 (자료 없음 2개)")
    out["wood"] = (f"[종목] {name} ({code}, {market}, 업종: {sector})\n[기준일] 재무 DART 공시분 · 시세 {as_of}\n[우드 기준 충족표]\n" + "\n".join(L)
                   + f"\n[참고 지표] PER {per} · PBR {pbr}" + (f" · ROE(근사) {roe_ap:.1f}%" if roe_ap is not None else ""), "우드 기준으로 이 회사를 설명해 줘.")
    # 버리
    c1, c2, c3 = dd <= -30, bool(pbr and pbr < 1), bool(per and per > 0)
    L = [f"- C1 52주 고점 대비 낙폭 ≤ -30%: {dd:.1f}% (종가 {close:,.0f}원 / {span} 최고 종가 {hi:,.0f}원) → {ok(c1)}",
         f"- C2 PBR < 1.0: {pbr} → {ok(c2)}", f"- C3 흑자(PER 산출): PER {per} → {ok(c3)}"]
    if roe_ap is not None: L.append(f"- S1 ROE 근사(PBR÷PER) ≥ 5%: {roe_ap:.1f}% → {ok(roe_ap >= 5)}")
    if lev: L.append(f"- S3 부채비율(근사) ≤ 200%: {(lev - 1) * 100:.0f}% ({last['year']}년 자산 기준) → {ok(lev - 1 <= 2)}")
    L.append("- S4 FCF 수익률: 데이터 없음")
    if pbr and pbr >= 3: L.append("- W1 PBR ≥ 3: 해당(과열 경계)")
    L += [f"- {span} 수익률 {ret1:+.1f}%", f"- 핵심 3조건 충족: {c1 + c2 + c3}/3"]
    out["burry"] = (f"[기준 충족표] {name}({code}, {market}, {sector}) · 기준일 {as_of} · 버리 기준 v1\n" + "\n".join(L), f"위 표로 {name}를 버리 관점에서 해설해 줘.")
    return name, src, out


def sim_inputs(a):
    dates = a.dates.split(",")
    idx = get_json(a.api, "/market/indices?days=1825")
    made = []
    for d in dates:
        items = []
        for code in (a.codes.split(",") if a.codes else SIM_CODES):
            r = build_tables(a.api, code, d, idx)
            if not r:
                print(f"  {code} {d}: 자료 부족, 건너뜀"); continue
            name, src, tabs = r
            items += [{"persona": p, "code": code, "name": name, "as_of": d, "table": t, "question": q, "data_sources": src}
                      for p, (t, q) in tabs.items()]
        f = Path(__file__).resolve().parent / "inputs" / f"sim_{d}.json"
        f.write_text(json.dumps({"as_of": d, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
        made.append(f); print(f"입력 저장: {f.name} ({len(items)}건)")
    print("다음: python run_weekly.py --input inputs\\sim_<날짜>.json --no-carry  (날짜마다, 각 8회 호출)")
    return 0


# ------------------------------------------------------------------ 투자자 FAQ (질문 선택형 챗봇)
FAQ_SCHEMA = {"type": "object", "properties": {"faq": {"type": "array", "items": {"type": "object", "properties": {
    "question": {"type": "string"}, "answer": {"type": "string"},
    "used_principles": {"type": "array", "items": {"type": "string"}}}, "required": ["question", "answer", "used_principles"]}}},
    "required": ["faq"]}


def faq(a, limiter, log):
    as_of = a.date or time.strftime("%Y-%m-%d")
    out_dir = OUT_DIR / f"{as_of}_faq"
    out_dir.mkdir(parents=True, exist_ok=True)
    caller = Mock(lambda u: {"faq": [{"question": f"[모의] 질문 {i}?", "answer": "[모의] 답이에요. 두 번째 문장이에요.", "used_principles": []} for i in range(a.n)]}) \
        if a.mock else Caller(cfg("GEMINI_MODEL", "gemini-3.5-flash-lite"), cfg("GEMINI_TEMPERATURE", 0.4, float), FAQ_SCHEMA)
    res = []
    for p in (a.personas.split(",") if a.personas else ALL):
        c = card(p)
        crit = [f"- {x.get('id')} {x.get('label', '')}: {x.get('metric', '')} | 기준 {x.get('rule', '')}" for x in c["criteria"]]
        system = "\n".join([c["system"], "",
                            f"# 역할\n투자 입문자가 '{c['name_ko']} 관점'에 대해 자주 묻는 질문과 답(FAQ)을 쓴다. 답은 아래 원칙·기준표에 있는 내용만 근거로 한다. 교육용이며 투자 권유가 아니다.",
                            rules_block(c), "\n# 이 서비스의 기준표 (" + c["criteria_version"] + ")", *crit, "",
                            "# 출력", f"JSON만: {{\"faq\": [{{question, answer, used_principles}}]}} {a.n}개.",
                            "- question: 입문자 말투의 짧은 질문. 철학, 보는 기준, 숫자를 읽는 법, 이 관점의 한계, 다른 관점과의 차이를 고르게 다룬다.",
                            "- answer: 해요체 3~4문장. '○○ 관점에서는'으로 쓰고 1인칭으로 인물인 척하지 않는다. 특정 종목 이름·가격 전망은 쓰지 않는다.",
                            "- '매수', '매도', '목표', '보장', '확실한', '무조건', '반드시' 같은 단어는 질문·답 어디에도 쓰지 않는다('꾸준한', '안정적인'으로 바꿔 쓴다)."])
        user = f"{c['name_ko']} 관점 FAQ {a.n}개를 만들어 줘."
        if a.dry_run:
            (out_dir / "prompts").mkdir(exist_ok=True)
            (out_dir / "prompts" / f"faq_{p}.txt").write_text(f"=== SYSTEM ===\n{system}\n\n=== USER ===\n{user}", encoding="utf-8")
            continue
        print(f"[faq {p}] 요청…")
        try:
            r = run_call(caller, system, user, limiter, log, lambda o: len(o.get("faq", [])) >= 3)
        except DailyQuotaExceeded as e:
            log["stopped"] = f"daily_quota {e}"; break
        if not r:
            log["failed"].append(p); continue
        for i, q in enumerate(r["faq"][:a.n], 1):
            res.append({"persona_id": p, "id": f"q{i}", "question": _fix(q["question"]),
                        "answer": _fix(q["answer"]) + " (교육용 해설이며 투자 권유가 아니에요.)",
                        "sources": merge_sources(principle_sources(c, q.get("used_principles", [])),
                                                 [{"title": f"알파 팀 설정 기준표 {c['criteria_version']}"}]),
                        "generated_by": "gemini", "prompt_version": PROMPT_VERSION})
        log["ok"].append(p)
    if a.dry_run:
        print(f"프롬프트 저장: {out_dir / 'prompts'}"); return 0
    finish(log, out_dir)
    if not res:
        print("FAQ 생성 실패. run_log.json 확인."); return 2
    (out_dir / "llm_weekly.json").write_text(json.dumps({"as_of": as_of, "opinion_cards": [], "debates": [], "faq": res},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"완료: {out_dir / 'llm_weekly.json'} ({len(res)}개)")
    return 0


def finish(log, out_dir):
    log["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    log["input_tokens"] = sum((u.get("input") or 0) for u in log["usage"])
    (out_dir / "run_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["briefing", "debate", "sim-inputs", "faq"])
    ap.add_argument("--date", help="briefing 기준일(비우면 최근 수집일)")
    ap.add_argument("--weekly", help="debate: 의견 카드가 있는 out/<기준일> 폴더")
    ap.add_argument("--api", default="http://localhost:8000", help="시장 사실을 받을 백엔드 주소")
    ap.add_argument("--dates", help="sim-inputs: 쉼표로 기준일들(거래일)")
    ap.add_argument("--codes", help="sim-inputs: 쉼표로 종목(기본: 일봉 있는 10종목)")
    ap.add_argument("--personas", help="faq: 쉼표로 일부 인물만")
    ap.add_argument("--n", type=int, default=5, help="faq: 인물당 질문 수")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    load_env()
    limiter = RateLimiter(cfg("GEMINI_RPM", 5, int), cfg("GEMINI_TPM", 200000, int))
    log = {"what": a.what, "model": "mock" if a.mock else cfg("GEMINI_MODEL", "gemini-3.5-flash-lite"),
           "prompt_version": PROMPT_VERSION, "calls": 0, "usage": [], "ok": [], "failed": [], "stopped": None,
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.what == "sim-inputs":
        return sim_inputs(a)
    if a.what == "debate" and not a.weekly:
        ap.error("--weekly 가 필요합니다")
    if a.what == "faq":
        return faq(a, limiter, log)
    return briefing(a, limiter, log) if a.what == "briefing" else debate(a, limiter, log)


if __name__ == "__main__":
    sys.exit(main())
