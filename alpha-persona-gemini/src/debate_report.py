"""'대가들의 논쟁' 품질 리포트: 논쟁 전체를 한 번에 본다(Gemini를 부르지 않음).

발언 하나씩 보는 검사(금지어·권유·숫자·내부 문서 이름)는 debate.py가 생성 중에 한다.
여기서는 그 검사로는 안 보이는 것, 즉 논쟁 전체의 모양을 센다.
  - 입장 분포(모두 같은 입장인지: 막지 않고 참고로만 표시)
  - 대가별 특색: 그 사람의 핵심 개념이 본문에 나오는지, 우드처럼 맞지 않는 '하던 대로 유지'가 있는지
  - 여러 명이 같은 틀('하던 대로 유지', '뉴스는 근거가 아니다')로 수렴했는지
  - 본문 길이(검사에 걸려 문장이 빠지면 짧아짐), 이슈를 실제로 다루는지
  - 정리의 '같이 본 점'이 뉴스 사실의 되풀이인지
  - 생성 기록(debate.json이 있으면): Gemini 호출·재작성·오류, 검사 실패 발언
기준본(data/eval/debate/baseline.json, 예전에 잘 나온 debate_api.json)과 나란히 비교해 프롬프트를 바꾼 영향을 본다.

    from debate_report import report, render
    print(render(report(api, run=debate_json, baseline=baseline_api)))
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

import checks
import debate
import news_topics

# 대가별 핵심 개념(2개 이상 나와야 그 사람다운 글로 봄)
STYLE_WORDS = {
    "buffett": r"해자|내재가치|경쟁우위|자본배분|안전마진|능력 범위|자기자본이익률|ROE|사업의 질|장기 경제성",
    "burry": r"안전마진|내재가치|저평가|자산 가치|청산가치|현금흐름|부채|역발상|외면|싸게|거품|과열|하방|손실 위험",
    "wood": r"혁신|라이트의 법칙|비용 하락|5년|플랫폼|파괴적|기술|성장",
    "dalio": r"부채 사이클|사이클|국면|성장과 물가|위험 균형|올웨더|All Weather|분산|디레버리징",
    "asness": r"팩터|가치|모멘텀|퀄리티|분산|체계|장부가|저위험",
    "dennis": r"추세|돌파|변동성|\bN\b|규칙|손절|위험 관리|포지션",
}
# 그 사람 방식과 맞지 않는 말(나오면 경고)
OFF_STYLE = {
    "wood": r"그대로 유지|하던 대로|기존의? 방식[을를]? (그대로 )?(유지|지키)",
}
# ---------------------------------------------------------------- 이슈 체크리스트(코드로 보는 것)
# 사람이 볼 것(민감 주제의 맥락, 이번 주에 정말 중요한 이슈인지)은 docs/debate.md '이슈 확인 목록'에 적었다.
SENSITIVE = re.compile(r"선거|대선|총선|정당|탄핵|(?<![가-힣])전쟁|공습|테러|참사|사망|숨져|화재|추락|자살|살인|범죄|구속|기소|성범죄|마약|북한")
# 대가들이 자료로 연결할 수 있는 시장 변수
MARKET_LINK = re.compile(r"금리|기준금리|연준|한국은행|환율|달러|원화|물가|인플레|유가|원유|수출|무역|관세|반도체|코스피|코스닥|"
                         r"증시|지수|채권|국채|실적|이익|부채|신용|경기|고용|GDP|성장률|외국인|배당|밸류업|공매도")
MIN_OUTLETS = 3
HISTORY_WEEKS = 4


def _host(url: str) -> str:
    h = urlparse(url or "").netloc.lower()
    h = h[4:] if h.startswith("www.") else h
    parts = h.split(".")
    # news.sbs.co.kr → sbs.co.kr, yna.co.kr → yna.co.kr
    return ".".join(parts[-3:]) if len(parts) >= 3 and parts[-2] in ("co", "or", "go", "ne") else ".".join(parts[-2:])


def issue_checks(issue: dict, history: list | None = None) -> list:
    """이슈를 고른 뒤 보는 체크리스트. [(항목, 통과 여부, 설명)]. issue.json·debate_api.json의 issue 둘 다 받는다."""
    title, summary, question = issue.get("title", ""), issue.get("summary", ""), issue.get("question", "")
    arts = issue.get("articles") or []
    stocks = [x.get("name", "") for x in (issue.get("stocks") or issue.get("related_stocks") or [])]
    out = []
    cov = issue.get("coverage")
    if cov is not None:
        out.append(("기사 수", cov >= news_topics.MIN_COVERAGE, f"같은 사건 기사 {cov}건(기준 {news_topics.MIN_COVERAGE}건 이상)"))
    hosts = sorted({_host(a.get("url", "")) for a in arts if a.get("url")})
    out.append(("여러 언론사", len(hosts) >= MIN_OUTLETS, f"링크한 기사 {len(arts)}건, 언론사 {len(hosts)}곳(기준 {MIN_OUTLETS}곳 이상)"))
    single = len(stocks) == 1 and stocks[0] and stocks[0] in title
    out.append(("시장 전체 이슈", not single, f"제목이 한 종목({stocks[0]}) 이야기" if single else "한 종목 이슈 아님"))
    link = sorted({m.group() for m in MARKET_LINK.finditer(title + " " + summary)})
    out.append(("대가들이 연결할 자료", bool(stocks or link),
                "관련 종목 " + (", ".join(stocks) or "없음") + " · 시장 변수 " + (", ".join(link[:5]) or "없음")))
    sens = sorted({m.group() for m in SENSITIVE.finditer(title + " " + summary + " " + " ".join(a.get("title", "") for a in arts))})
    out.append(("민감 주제", not sens, "사람이 확인: " + ", ".join(sens) if sens else "해당 낱말 없음"))
    bad, _ = checks.forbidden_hits(summary)
    out.append(("요약 표현", not bad, "; ".join(bad[:2]) if bad else "금지 표현 없음"))
    qbad = bool(news_topics.PREDICTIVE_Q.search(question)) or len(question) > news_topics.QUESTION_MAX
    out.append(("중립적인 질문", not qbad, question))
    dup = []
    words = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", title)) | set(issue.get("keywords") or [])
    for h in history or []:
        hw = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", h.get("title", ""))) | set(h.get("keywords") or [])
        if words and len(words & hw) / max(min(len(words), len(hw)), 1) >= 0.5:
            dup.append(f"{h.get('_week', '')} '{h.get('title', '')}'")
    out.append((f"최근 {HISTORY_WEEKS}주와 겹침", not dup, "비슷한 이슈: " + ", ".join(dup) if dup else
                ("겹치는 이슈 없음" if history else "비교할 지난 주차 없음")))
    return out


def render_issue(items: list) -> str:
    return "\n".join(f"  {'✓' if ok else '⚠'} {name}: {desc}" for name, ok, desc in items)


SENT = re.compile(r"(?<=[.!?。])\s+")
MIN_SENTENCES = 3  # 1라운드 요청은 3~5문장


def _sentences(t: str) -> list[str]:
    return [s for s in SENT.split((t or "").strip()) if s.strip()]


def _title_words(title: str) -> list[str]:
    return [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", title or "")]


def _opinion(o: dict, issue: dict) -> dict:
    inv, body, head = o["persona_id"], o.get("body") or "", o.get("headline") or ""
    text = head + " " + body
    style = sorted({m.group() for m in re.finditer(STYLE_WORDS.get(inv, r"$^"), text)})
    off = [m.group() for m in re.finditer(OFF_STYLE.get(inv, r"$^"), text)]
    first = (_sentences(body) or [""])[0]
    tw = _title_words(issue.get("title", ""))
    warn = []
    n = len(_sentences(body))
    if n < MIN_SENTENCES:
        warn.append(f"본문 {n}문장(요청 3~5, 검사에 걸려 빠졌을 수 있음)")
    if len(style) < 2:
        warn.append("그 사람다운 핵심 개념이 거의 없음(" + (", ".join(style) or "없음") + ")")
    if off:
        warn.append("방식과 맞지 않는 말: " + ", ".join(off))
    if tw and not any(w in text for w in tw):
        warn.append("이슈 제목의 낱말이 한 번도 안 나옴(이슈를 비켜 갔을 수 있음)")
    if debate.DISMISS.search(head) or debate.DISMISS.search(first):
        warn.append("한 줄·첫 문장이 '뉴스는 근거가 아니다' 쪽")
    if o.get("stance") in ("opportunity", "risk") and debate.HOLD.search(text):
        warn.append(f"입장은 {o.get('stance_label')}인데 '하던 대로 유지' 문장이 있음")
    return {"persona_id": inv, "name": o.get("name", inv), "stance": o.get("stance_label") or o.get("stance"),
            "sentences": n, "style_words": style, "hold": bool(debate.HOLD.search(text)),
            "dismiss": bool(debate.DISMISS.search(head) or debate.DISMISS.search(first)), "warnings": warn}


def report(api: dict, run: dict | None = None, baseline: dict | None = None, history: list | None = None) -> dict:
    """api: debate_api.json 내용. run: debate.json(있으면 생성 기록도 봄). baseline: 비교할 예전 debate_api.json."""
    issue = api.get("issue") or {}
    full_issue = (run or {}).get("issue") or issue  # debate.json의 이슈에는 기사 수(coverage)도 있음
    ichk = issue_checks(full_issue, history)
    ops = [_opinion(o, issue) for o in api.get("opinions") or []]
    stances = {}
    for o in ops:
        stances[o["stance"]] = stances.get(o["stance"], 0) + 1
    warn, note = [], []
    bad_items = [n for n, ok, _ in ichk if not ok]
    if bad_items:
        warn.append("이슈 체크 걸림: " + ", ".join(bad_items) + " (위 '이슈 체크' 참고)")
    if len(stances) == 1 and len(ops) > 1:
        note.append(f"{len(ops)}명 모두 '{ops[0]['stance']}'(막지 않음, 페르소나대로 나온 것인지 본문으로 확인)")
    holds = [o["name"] for o in ops if o["hold"]]
    if len(holds) >= 4:
        warn.append(f"{len(holds)}명이 '하던 대로 유지'로 수렴: " + "·".join(holds) + " (프롬프트가 한쪽으로 미는지 확인)")
    dis = [o["name"] for o in ops if o["dismiss"]]
    if len(dis) >= 3:
        warn.append(f"{len(dis)}명이 '뉴스는 근거가 아니다'로 시작: " + "·".join(dis))
    summ = api.get("summary") or {}
    bad_agree = debate._agree_check({"title": issue.get("title", ""), "summary": issue.get("summary", "")})(summ)
    warn += ["정리: " + b for b in bad_agree]
    alltext = " ".join([o.get("headline", "") + " " + o.get("body", "") for o in api.get("opinions") or []]
                       + [t.get("body", "") for m in api.get("matchups") or [] for t in m.get("turns") or []])
    for m in debate.INTERNAL_SRC.finditer(alltext):
        warn.append(f"내부 문서 이름처럼 보이는 표현: '{alltext[max(0, m.start() - 15):m.end() + 5]}'")
    adv = debate.advice_hits(alltext)
    warn += adv[:3]
    for t in [t for m in api.get("matchups") or [] for t in m.get("turns") or []]:
        if len(_sentences(t.get("body"))) < 2:
            warn.append(f"반박 {t['from']}→{t['to']} 본문이 1문장 이하")
    gen = {}
    if run:
        u = run.get("usage") or {}
        gen = {"calls": u.get("calls"), "retries": u.get("retries"), "errors": u.get("errors"), "seconds": run.get("seconds"),
               "failed": [f"{o['name']}: {p}" for o in run.get("openings", []) if not o.get("ok") for p in o.get("problems") or []]
               + [f"{r['name']}→{r['target_name']}: {p}" for r in run.get("rebuttals", []) if not r.get("ok")
                  for p in r.get("problems") or []]}
        if u.get("errors"):
            note.append(f"Gemini 일시 오류 {u['errors']}회(분당 한도·서버 오류, 자동으로 다시 불러 내용에는 영향 없음)")
    out = {"week": api.get("week"), "generator_version": api.get("generator_version") or (run or {}).get("generator_version", ""),
           "issue": issue.get("title"), "issue_checks": [{"item": n, "ok": ok, "detail": d} for n, ok, d in ichk], "stances": stances, "opinions": ops,
           "agree": summ.get("agree") or [], "warnings": warn, "notes": note, "generation": gen}
    if baseline:
        out["baseline"] = compare(out, report(baseline))
        if out["baseline"]["stance_changed"] >= 3:
            warn.append(f"기준본보다 입장이 {out['baseline']['stance_changed']}명 바뀜(이슈가 같다면 프롬프트 변경 영향이 큼)")
    return out


def compare(now: dict, base: dict) -> dict:
    b = {o["persona_id"]: o for o in base["opinions"]}
    rows, changed = [], 0
    for o in now["opinions"]:
        x = b.get(o["persona_id"])
        if not x:
            continue
        changed += x["stance"] != o["stance"]
        rows.append({"name": o["name"], "stance": [x["stance"], o["stance"]], "sentences": [x["sentences"], o["sentences"]],
                     "style": [len(x["style_words"]), len(o["style_words"])], "warnings": [len(x["warnings"]), len(o["warnings"])]})
    return {"week": base.get("week"), "issue": base.get("issue"), "same_issue": base.get("issue") == now.get("issue"),
            "stance_changed": changed, "rows": rows,
            "warnings": [len(base["warnings"]), len(now["warnings"])]}


def render(r: dict) -> str:
    L = [f"[품질 리포트] {r['week']} · {r['issue']} · 생성기 v{r.get('generator_version') or '?'}",
         "이슈 체크:", render_issue([(x["item"], x["ok"], x["detail"]) for x in r.get("issue_checks", [])]),
         "입장: " + ", ".join(f"{k} {v}" for k, v in r["stances"].items())]
    for o in r["opinions"]:
        L.append(f"  {o['name']:<4} {o['stance']:<5} {o['sentences']}문장, 핵심 개념 {len(o['style_words'])}개"
                 + ("" if not o["warnings"] else "  ⚠ " + " / ".join(o["warnings"])))
    g = r.get("generation") or {}
    if g:
        L.append(f"생성: Gemini {g.get('calls')}회, 재작성 {g.get('retries')}, 오류 {g.get('errors')}, {g.get('seconds')}초"
                 + (f", 검사 실패 {len(g['failed'])}건" if g.get("failed") else ""))
        L += ["  - " + f for f in g.get("failed", [])[:6]]
    L.append("같이 본 점: " + (" / ".join(r["agree"]) or "(없음)"))
    for n in r["notes"]:
        L.append("참고: " + n)
    for w in r["warnings"]:
        L.append("⚠ " + w)
    c = r.get("baseline")
    if c:
        L.append(f"기준본 비교({c['week']}, " + ("같은 이슈" if c["same_issue"] else f"다른 이슈: {c['issue']}")
                 + f"): 입장 바뀐 사람 {c['stance_changed']}명, 경고 {c['warnings'][0]}→{c['warnings'][1]}")
        for x in c["rows"]:
            L.append(f"  {x['name']:<4} 입장 {x['stance'][0]}→{x['stance'][1]}, 문장 {x['sentences'][0]}→{x['sentences'][1]},"
                     f" 핵심 개념 {x['style'][0]}→{x['style'][1]}")
    if not r["warnings"]:
        L.append("경고 없음")
    return "\n".join(L)
