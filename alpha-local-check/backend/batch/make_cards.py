"""종목별 투자자 의견 카드 자동 생성 (EC2 batch, 매일). 보통주 전체를 7일 안에 한 번씩 새로 쓴다.

  python batch/make_cards.py               # 오늘 몫(전체 ÷ CARD_ROUND_DAYS)을 가장 오래된 종목부터. 여러 번 실행해도 하루 몫을 넘지 않음
  python batch/make_cards.py --rules-only  # Gemini 없이, 최근 7일 카드가 없는 종목에 기준 충족표 요약(규칙 카드)만 채운다
  python batch/make_cards.py --dry-run     # 요청·저장 없이 오늘 쓸 종목 목록만 출력

- 버핏·달리오·우드·버리: 매일 돌아가며(기준일 = 최근 거래일). 아직 AI 해설이 없는 종목은 규칙 카드가 먼저 보이고,
  AI 카드가 나오면 그것이 보인다(같은 기준일이면 나중 것). 카드 표 계산은 card_tables.py.
- 데니스·애스니스: 주 1회(끝난 주의 마지막 거래일), 지금과 같다.

- 버핏·달리오·우드·버리: 기준 충족표는 코드가 계산하고(card_tables.py), Gemini는 그 표를 설명만 한다
  (10종목씩 한 번에 묻는다. 보통주 약 2,500개 ÷ 6일 ≈ 하루 420종목 × 4명 ÷ 10 ≈ 170번, 무료 등급 하루 500번 안).
- 데니스·애스니스: AI 없이 규칙 계산 결과를 정해진 문장으로 쓴다. 시가총액 누적 90% 안의 모든 종목.
.env 설정 (둘 다 기본은 꺼짐)
  CARDS_AI=1 + GEMINI_API_KEY   카드를 자동으로 만든다 → 검수 대기
  CARDS_AUTO_PUBLISH=1          자동 검사를 통과한 카드는 사람 승인 없이 바로 게시
  CARD_DAILY_STOCKS=            한 번 실행에 4인 AI 카드를 쓸 종목 수(비우면 보통주 수 ÷ CARD_ROUND_DAYS)
  CARD_ROUND_DAYS=6, CARD_PER_CALL=10   전체를 며칠에 나눌지, 한 번에 묻는 종목 수
자동 검사: 금지 표현 + 그 종목 표에 없는 수치 + 충족 개수가 계산과 같은지. 걸린 종목만 한 번 다시 묻고, 그래도 안 되면 건너뛴다.
프롬프트는 alpha-ai-prompt/run_weekly.py 와 같다.
"""
import argparse
import json
import os
import re
import time
from datetime import date, timedelta

import httpx
from card_tables import BASE_CODES, CLOSING, asness, asness_outside, build_tables, count_met, dennis, load_prices, load_universe, meets, pick_stocks
from common import job
from make_briefing import CARDS, CTRL, ask, principle_sources, unknown_numbers
from sqlalchemy import func, select
from weekly import publish, target_day

from app.models import AiContent, BatchRun, IndexDaily
from app.policy import find_issues
from app.services.ingest import Loader
from app.services.market import latest_market_date
from app.timeutil import kst_cutoff_utc, kst_today, utcnow

PERSONAS = ["buffett", "dalio", "wood", "burry"]
PER_CALL = int(os.environ.get("CARD_PER_CALL") or 10)  # 한 번에 묻는 종목 수
CALL_GAP_S = 5  # 무료 등급 분당 15회 한도
ROUND_DAYS = int(os.environ.get("CARD_ROUND_DAYS") or 6)  # 전체 보통주를 며칠에 나눠 쓸지. 6이면 하루 실패분을 다음 날 메워도 7일 안
SCHEMA = {"type": "object", "properties": {"cards": {"type": "array", "items": {"type": "object", "properties": {
    "code": {"type": "string", "description": "입력 종목코드 6자리 그대로"},
    "summary": {"type": "string", "description": "한 문장 요약. 'OO 기준 N개 중 M개 충족' 포함"},
    "points": {"type": "array", "items": {"type": "string"}, "description": "3~5줄. 각 줄 앞에 [사실 · 기준ID] 또는 [추론 · 원칙ID]"},
    "check_questions": {"type": "array", "items": {"type": "string"}, "description": "확인 질문 2개"},
    "used_principles": {"type": "array", "items": {"type": "string"}, "description": "해석에 쓴 원칙 ID(페르소나 카드의 id)"}},
    "required": ["code", "summary", "points", "check_questions", "used_principles"]}}}, "required": ["cards"]}


def system_prompt(c: dict) -> str:
    L = [c["system"], "", f"# 역할\n너는 '{c['name_ko']} 관점 해설' 의견 카드를 쓴다. 입력된 기준 충족표의 숫자만 근거로, "
         "아래 원칙에 비춰 해석한다. 교육용이며 투자 권유가 아니다.", "\n# 말투·작성 규칙"] + [f"- {t}" for t in c["tone"]]
    L += ["\n# 절대 쓰지 않는 표현 (거절 문장 안에서도 단어 자체를 쓰지 않는다)"] + [f"- {b}" for b in c["banned"]]
    if c["output_rules"]:
        L += ["\n# 이 인물의 표시 규칙"] + [f"- {r}" for r in c["output_rules"]]
    if c.get("criteria_note"):
        L.append(f"- {c['criteria_note']}")
    L.append(f"\n# 정량 기준표 (팀 설정 기준 {c['criteria_version']})")
    for k in c["criteria"]:
        L.append(f"- {k.get('id')} {k.get('label', '')}: {k.get('metric', '')} | 기준 {k.get('rule', '')}"
                 + (f" | 이유: {k['why']}" if k.get("why") else "") + (f" | 미적용: {k['na_when']}" if k.get("na_when") else ""))
    L.append("\n# 원칙 (id: 내용 — 출처). 해석에 쓴 원칙 id를 used_principles에 넣는다")
    L += [f"- {p['id']}: {p['text']} — {p['source']}" for p in c["principles"]]
    for k, v in (c.get("extra") or {}).items():
        L.append(f"\n# 참고({k})\n{json.dumps(v, ensure_ascii=False)}")
    L.append("\n# 예시 (말투와 구조만 참고. 예시의 종목·숫자를 다른 종목에 옮기지 않는다)")
    for i, s in enumerate(c["fewshot"], 1):
        L.append(f"\n## 예시 {i} ({'종목 해설' if s['kind'] == 'stock' else '권유 요청 거절'})\n[입력]\n{s['user']}\n[좋은 답]\n{s['assistant']}")
    L += ["\n# 출력", 'JSON만 출력한다. 형식: {"cards": [{"code", "summary", "points", "check_questions", "used_principles"}]}.',
          "입력 종목마다 카드 1개, 입력 순서대로. 기준일·'교육용 해설' 문구는 프로그램이 붙이므로 쓰지 않는다.",
          "숫자는 그 종목의 표에 적힌 그대로 쓴다. 반올림하거나 다른 종목의 숫자를 옮기지 않는다."]
    return "\n".join(L)


def stock_block(name: str, code: str, day: date, table: str) -> str:
    met, total = count_met(table)
    return f"{name}({code}) · 기준일 {day}\n" + (f"[자동 집계] 판정한 기준 {total}개 중 {met}개 충족\n" if total else "") + table


KIND = {"fact": "사실", "inference": "추론"}
TAG = re.compile(r"^[-•*\s]*[\[│|]\s*(사실|추론|fact|inference)\s*(?:[^\w\s\[\]│|]+|ㆍ|[a-z](?=\s))?\s*([^\[\]│|]*[^\[\]│|\s])\s*[\]│|]\s*(?=\S)")
TAG_OK = re.compile(r"^\[(사실|추론) · [^\[\]]+\] \S")


def clean(raw: dict) -> dict:
    """줄머리 표시를 한 모양으로 맞춘다: [사실 p W-C1], - [사실 · W-C1], │ 사실 · W-C1 │ → [사실 · W-C1]"""
    if isinstance(raw.get("points"), list):
        raw["points"] = [TAG.sub(lambda m: f"[{KIND.get(m[1], m[1])} · {m[2]}] ", p.strip()) if isinstance(p, str) else p
                         for p in raw["points"]]
    return raw


def check_card(raw: dict, block: str, c: dict) -> str:
    """문제가 없으면 빈 문자열, 있으면 이유."""
    try:
        summary, points = raw["summary"].strip(), [p.strip() for p in raw["points"] if p.strip()]
        texts = [summary, *points, *(q.strip() for q in raw["check_questions"])]
    except (KeyError, TypeError, AttributeError):
        return "형식 오류"
    if not 10 <= len(summary) <= 300 or not 2 <= len(points) <= 6:
        return f"분량(요약 {len(summary)}자, 근거 {len(points)}줄)"
    if not all(TAG_OK.match(p) for p in points):
        return "줄머리 표시([사실 · 기준ID] 또는 [추론 · 원칙ID])가 없음"
    if any(CTRL.search(t) for t in texts):
        return "깨진 글자"
    bad = [i["match"] for t in texts for i in find_issues(t)]
    if bad:
        return f"쓰면 안 되는 표현 {bad}"
    joined = "\n".join(texts)
    allowed = "\n".join([block, *(p["text"] for p in c["principles"]), json.dumps(c["criteria"], ensure_ascii=False)])
    nums = unknown_numbers(joined, allowed)
    if nums:
        return f"표에 없는 수치 {nums}"
    met, total = count_met(block)
    if total and any(int(m) != met for m in re.findall(r"\d+개 중 (\d+)개", joined)):
        return f"충족 개수가 다름(맞는 값: {total}개 중 {met}개)"
    return ""


def write_cards(client, c: dict, todo: list[tuple[str, str]]) -> tuple[dict[str, dict], dict[str, str]]:
    """todo: [(code, 표)]. 반환: (통과한 카드, {걸린 종목: 이유}). 걸린 종목만 한 번 다시 묻는다."""
    who, system, good, why = c["name_ko"].split()[-1], system_prompt(c), {}, {}
    for _ in range(2):
        left = [t for t in todo if t[0] not in good]
        if not left:
            break
        user = [f"아래 {len(left)}개 종목 각각에 대해 {c['name_ko']} 관점 의견 카드를 써 줘. "
                f"summary는 '{who} 기준' 또는 '{who} 규칙'이라는 말을 넣은 한 문장으로 쓴다."]
        for i, (code, block) in enumerate(left, 1):
            user.append(f"\n### 종목 {i}: {block}" + (f"\n[직전 글에서 고칠 것] {why[code]}" if code in why else ""))
        time.sleep(CALL_GAP_S)
        try:
            cards = {str(r["code"]): clean(r) for r in ask(client, system, "\n".join(user), SCHEMA)["cards"]}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            cards = {}
        for code, block in left:
            w = check_card(cards[code], block, c) if code in cards else "응답에 카드가 없음"
            if w:
                why[code] = w
            else:
                good[code] = cards[code]
    return good, {k: v for k, v in why.items() if k not in good}


def ai_payload(raw: dict, c: dict, table: str, src: list, day: date) -> dict:
    qs = [q.strip() for q in raw["check_questions"] if q.strip()][:2]
    sources = {s["title"]: s for s in src + principle_sources(c, raw.get("used_principles") or [])
               + [{"title": f"알파 팀 설정 기준표 {c['criteria_version']}"}]}
    return {"text": raw["summary"].strip() + ("\n확인 질문: " + " / ".join(qs) if qs else "") + "\n" + CLOSING.format(day),
            "points": [p.strip() for p in raw["points"] if p.strip()][:5], "meets_criteria": meets(c["meets_rule"], table),
            "sources": list(sources.values()), "writer": raw.get("writer") or "gemini"}


def _quant(db, auto: bool, day: date, done: dict) -> None:
    """데니스·애스니스: 규칙 계산만, 주 1회(끝난 주의 마지막 거래일 기준). 이미 있으면 건너뛴다."""
    have = {tuple(r) for r in db.execute(select(AiContent.kind, AiContent.persona_id, AiContent.code).where(
        AiContent.as_of == day, AiContent.kind.in_(("opinion_card", "quant_dennis", "quant_asness")),
        AiContent.persona_id.in_(("dennis", "asness"))))}
    done_d = {c for k, p, c in have if k == "quant_dennis"}
    done_a = {c for k, p, c in have if k == "quant_asness"}
    has_asness = bool(done_a)
    mdate, items, uni, prices = load_universe(db, day)
    # 12-14: 데니스는 시세만 쓰는 규칙이라 보통주 전체로 넓힌다(애스니스는 비교 대상 안의 상대 순위라 상위 종목만)
    commons = [x["code"] for x in items if x["code"].endswith("0")]
    todo_d = [c for c in dict.fromkeys(uni + BASE_CODES + commons) if c not in done_d]
    todo_a = [c for c in commons if c not in uni and c not in done_a]  # 애스니스 비교 대상 밖(위치만 환산)
    scanned = db.scalar(select(BatchRun.id).where(BatchRun.job == "quant_full", BatchRun.message == str(day)).limit(1))
    if scanned:  # 그 주 전 종목 계산을 이미 마쳤다(계산할 수 없던 종목을 매번 다시 보지 않게)
        todo_d, todo_a = [c for c in todo_d if c in uni or c in BASE_CODES], []
    if not todo_d and not todo_a and has_asness:  # 그 주 것을 이미 다 만들었다
        return
    ld = Loader(db, f"handoff/weekly/{day}_auto")

    def put(kind, payload, pid, code):
        ld.put(kind, payload, persona_id=pid, code=code)
        db.flush()
        if auto:
            publish(db.scalar(select(AiContent).where(AiContent.kind == kind, AiContent.persona_id == pid, AiContent.code == code,
                                                      AiContent.as_of == day, AiContent.item_key == "")))
        if kind == "opinion_card":
            done[pid] = done.get(pid, 0) + 1

    names = {x["code"]: x["stock"].name for x in items}
    todo, set_d = list(dict.fromkeys(todo_d + todo_a)), set(todo_d)
    for i in range(0, len(todo), 200):
        part = todo[i:i + 200]
        px = {c: prices[c] for c in part if c in prices}
        rest = [c for c in part if c not in px]
        if rest:
            px |= load_prices(db, rest, day - timedelta(days=430), day)
        for code in part:
            r = dennis(names[code], code, px.get(code) or [], day) if code in names and code in set_d else None
            if r:
                put("quant_dennis", r[0], "dennis", code)
                put("opinion_card", r[1], "dennis", code)
        ta = [c for c in part if c in todo_a]
        if ta:
            for code, (q, card) in asness_outside(items, uni, prices, {c: px.get(c) or [] for c in ta}, day, mdate).items():
                put("quant_asness", q, "asness", code)
                put("opinion_card", card, "asness", code)
        db.commit()
    if not has_asness:
        for code, (q, card) in asness(items, uni, prices, day, mdate).items():
            put("quant_asness", q, "asness", code)
            put("opinion_card", card, "asness", code)
    if not scanned:
        db.add(BatchRun(job="quant_full", status="success", message=str(day), started_at=utcnow(), ended_at=utcnow()))
    db.commit()


def made_today(db, today: date) -> int:
    """오늘(한국 날짜) 새로 쓴 4인 카드의 종목 수. 하루에 여러 번 돌려도 하루 몫을 넘지 않게 한다."""
    return db.scalar(select(func.count(func.distinct(AiContent.code))).where(
        AiContent.kind == "opinion_card", AiContent.persona_id.in_(PERSONAS), AiContent.item_key == "",
        AiContent.created_at >= kst_cutoff_utc(today, "00:00"))) or 0


def rotation(db, items: list[dict]) -> list[dict]:
    """보통주 전체를 4인 카드가 가장 오래된 종목부터(없으면 맨 앞, 같으면 시가총액 큰 순) 늘어놓는다."""
    last: dict[str, dict[str, date]] = {}
    for pid, code, d in db.execute(select(AiContent.persona_id, AiContent.code, func.max(AiContent.as_of)).where(
            AiContent.kind == "opinion_card", AiContent.persona_id.in_(PERSONAS), AiContent.item_key == "")
            .group_by(AiContent.persona_id, AiContent.code)):
        last.setdefault(code, {})[pid] = d

    def age(x):
        got = last.get(x["code"], {})
        return min((got.get(p, date.min) for p in PERSONAS), default=date.min)
    common = [x for x in items if x["code"].endswith("0")]
    return sorted(common, key=lambda x: (age(x), -x["marcap"]))


def make(db, client, auto: bool, n: int | None = None, today: date | None = None) -> tuple[date | None, dict[str, int], dict[str, str]]:
    """데니스·애스니스는 주 1회, 버핏·달리오·우드·버리는 매일 보통주 전체를 돌아가며 쓴다(7일 안에 한 바퀴).
    n: 이번 실행에서 4인 카드를 쓸 종목 수. 없으면 '보통주 수 / ROUND_DAYS' 에서 오늘 이미 쓴 종목 수를 뺀 값.
    반환: (4인 카드 기준일, {인물: 새로 만든 카드 수}, {실패한 인물/종목: 이유})"""
    today = today or kst_today()
    day = latest_market_date(db)
    if day is None:
        return None, {}, {}
    done, failed = {}, {}
    wday = target_day(db, today)
    if wday:
        _quant(db, auto, wday, done)

    mdate, items, _uni, _p = load_universe(db, day, prices=False)
    order = rotation(db, items)
    if n is None:
        n = max(0, -(-len(order) // ROUND_DAYS) - made_today(db, today))
    have = {tuple(r) for r in db.execute(select(AiContent.persona_id, AiContent.code).where(
        AiContent.as_of == day, AiContent.kind == "opinion_card", AiContent.persona_id.in_(PERSONAS), AiContent.item_key == ""))}
    kospi = {d: c for d, c in db.execute(select(IndexDaily.date, IndexDaily.close).where(IndexDaily.index_code == "KOSPI",
                                                                                         IndexDaily.date <= day))}
    # 하루 몫(n종목)을 채울 때까지 오래된 순으로 시세를 읽어 표를 만든다. 시세가 모자란 종목은 건너뛴다.
    tabs, names = {}, {}
    order = [x for x in order if any((p, x["code"]) not in have for p in PERSONAS)]
    for i in range(0, len(order), 200):
        if len(tabs) >= n:
            break
        part = order[i:i + 200]
        prices = load_prices(db, [x["code"] for x in part], day - timedelta(days=430), day)
        for x in pick_stocks(part, prices, day, len(part), base=False):
            if len(tabs) >= n:
                break
            if t := build_tables(db, x, prices[x["code"]], kospi, day, mdate):
                tabs[x["code"]], names[x["code"]] = t, x["stock"].name
    ld, errors = Loader(db, f"handoff/daily/{day}_auto"), 0
    for pid in PERSONAS:
        c = json.loads((CARDS / f"{pid}.json").read_text(encoding="utf-8"))
        todo = [(code, stock_block(names[code], code, day, t[pid])) for code, (_s, t) in tabs.items() if (pid, code) not in have]
        for i in range(0, len(todo), PER_CALL):
            part = todo[i:i + PER_CALL]
            try:
                good, bad = write_cards(client, c, part)
                errors = 0
            except (RuntimeError, httpx.HTTPError) as e:
                good, bad, errors = {}, {code: f"{type(e).__name__}: {e}"[:150] for code, _ in part}, errors + 1
            for code, raw in good.items():
                ld.put("opinion_card", ai_payload(raw, c, tabs[code][1][pid], tabs[code][0], day), persona_id=pid, code=code)
                db.flush()
                if auto:
                    publish(db.scalar(select(AiContent).where(AiContent.kind == "opinion_card", AiContent.persona_id == pid,
                                                              AiContent.code == code, AiContent.as_of == day, AiContent.item_key == "")))
                done[pid] = done.get(pid, 0) + 1
            db.commit()
            failed |= {f"{pid}/{k}": v for k, v in bad.items()}
            if errors >= 2:  # 하루 한도 소진 등. 다음 실행 때 남은 것(가장 오래된 종목)부터 이어서 만든다
                break
        else:
            continue
        break
    done["rule"] = fill_rules(db, auto, day, items, mdate, kospi)
    return day, done, failed


RULE_KEY = "rule"
RULE_QS = ["판정하지 못한 기준(자료 없음)은 어떤 자료로 확인할 수 있을까요?",
           "충족하지 못한 기준은 일시적인 이유인가요, 사업 구조 때문인가요?"]


def rule_card(c: dict, table: str, src: list, day: date) -> dict:
    """AI 없이 기준 충족표만으로 쓰는 카드. 그 종목의 AI 해설이 나오기 전까지 보인다."""
    who = c["name_ko"].split()[-1]
    met, total = count_met(table)
    head = f"{who} 기준 {total}개 중 {met}개 충족이에요." if total else f"{who} 기준으로 판정할 자료가 아직 부족해요."
    points = [f"[사실 · 기준 충족표] {ln[2:].strip()}" for ln in table.splitlines() if ln.startswith("- ")][:5]
    return {"text": head + " 기준 충족표를 그대로 옮긴 요약이며, AI 해설은 종목별로 차례대로 채워져요.\n확인 질문: "
                    + " / ".join(RULE_QS) + "\n" + CLOSING.format(day),
            "points": points, "meets_criteria": meets(c["meets_rule"], table), "rule_only": True, "writer": "rule",
            "sources": src + [{"title": f"알파 팀 설정 기준표 {c['criteria_version']}"}]}


def fill_rules(db, auto: bool, day: date, items: list[dict], mdate: date, kospi: dict, fresh_days: int = 7) -> int:
    """최근 fresh_days일 안에 4인 카드(AI든 규칙이든)가 없는 보통주에 규칙 카드를 넣는다. 반환: 넣은 카드 수"""
    since = day - timedelta(days=fresh_days)
    recent = {tuple(r) for r in db.execute(select(AiContent.persona_id, AiContent.code).where(
        AiContent.kind == "opinion_card", AiContent.persona_id.in_(PERSONAS), AiContent.as_of > since))}
    todo = [x for x in items if x["code"].endswith("0") and any((p, x["code"]) not in recent for p in PERSONAS)]
    if not todo:
        return 0
    cards = {pid: json.loads((CARDS / f"{pid}.json").read_text(encoding="utf-8")) for pid in PERSONAS}
    ld, n = Loader(db, f"handoff/rule/{day}_auto"), 0
    for i in range(0, len(todo), 200):
        part = todo[i:i + 200]
        prices = load_prices(db, [x["code"] for x in part], day - timedelta(days=430), day)
        for x in pick_stocks(part, prices, day, len(part), base=False):
            t = build_tables(db, x, prices[x["code"]], kospi, day, mdate)
            if not t:
                continue
            for pid in PERSONAS:
                if (pid, x["code"]) in recent:
                    continue
                ld.put("opinion_card", rule_card(cards[pid], t[1][pid], t[0], day), persona_id=pid, code=x["code"], item_key=RULE_KEY)
                db.flush()
                if auto:
                    publish(db.scalar(select(AiContent).where(AiContent.kind == "opinion_card", AiContent.persona_id == pid,
                                                              AiContent.code == x["code"], AiContent.as_of == day,
                                                              AiContent.item_key == RULE_KEY)))
                n += 1
        db.commit()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rules-only", action="store_true", help="AI 없이 규칙 카드만 채운다(Gemini 호출 없음)")
    a = ap.parse_args()
    n = int(os.environ["CARD_DAILY_STOCKS"]) if os.environ.get("CARD_DAILY_STOCKS") else None
    if a.dry_run:
        from app.db import SessionLocal
        with SessionLocal() as db:
            day = latest_market_date(db)
            mdate, items, _u, _p = load_universe(db, day, prices=False)
            order = rotation(db, items)
            k = n if n is not None else max(0, -(-len(order) // ROUND_DAYS) - made_today(db, kst_today()))
            print(f"기준일 {day}, 월말 지표 {mdate}, 보통주 {len(order)}종목, 이번 실행 4인 카드 {k}종목:",
                  ", ".join(x["stock"].name for x in order[:k][:30]), "…" if k > 30 else "")
        return
    auto = os.environ.get("CARDS_AUTO_PUBLISH") == "1"
    if a.rules_only or os.environ.get("CARDS_AI") != "1" or not os.environ.get("GEMINI_API_KEY"):
        if not a.rules_only:
            print("AI 카드 꺼짐 (.env 에 CARDS_AI=1, GEMINI_API_KEY 필요) → 규칙 카드만 채운다")
        with job("make_cards") as (db, run):
            day, done, _ = make(db, None, auto, 0)
            run.row_count = sum(done.values())
            run.message = f"{day} 규칙 카드 {done}"
            print(run.message)
        return
    with job("make_cards") as (db, run), httpx.Client() as client:
        day, done, failed = make(db, client, auto, n)
        run.row_count = sum(done.values())
        run.message = f"{day} 의견 카드 {run.row_count}건 {done}" + (f", 실패 {len(failed)}건 {dict(list(failed.items())[:5])}" if failed else "")
        print(run.message)
        if len(failed) > 40:  # 몇 종목 빠진 것은 정상(다음 실행 때 가장 오래된 종목부터 다시 쓴다)
            raise RuntimeError(run.message)


if __name__ == "__main__":
    main()
