"""매일 브리핑 해설 자동 생성 (EC2 batch, 수집 직후). 이 서버에서 AI를 돌리지 않고 Gemini API에 요청만 보낸다(하루 4번, 무료 등급).

  python batch/make_briefing.py            # 가장 최근 시장 날짜에 아직 없는 인물만 만든다. 여러 번 실행해도 안전
  python batch/make_briefing.py --dry-run  # 요청 없이 시장 사실만 출력

.env 설정 (둘 다 기본은 꺼짐)
  BRIEFING_AI=1 + GEMINI_API_KEY   해설을 자동으로 만든다 → 검수 대기
  BRIEFING_AUTO_PUBLISH=1          자동 검사를 통과한 해설은 사람 승인 없이 바로 게시. 걸린 해설은 검수 대기로 남는다

자동 검사: 금지 표현(policy.py) + 해설에 나온 수치가 시장 사실·원칙에 실제로 있는지. 실패하면 한 번 다시 만들고,
그래도 안 되면 그 인물은 건너뛴다(화면은 지난 해설을 기준일 안내와 함께 보여 주고, 다음 실행 때 다시 시도).
프롬프트는 alpha-ai-prompt/run_extra.py briefing 과 같다. personas/*.json 은 alpha-ai-prompt/personas 사본.
"""
import argparse
import json
import os
import re
import time
from collections import Counter
from datetime import date
from pathlib import Path

import httpx
from common import job
from sqlalchemy import select

from app.models import AiContent, Disclosure
from app.policy import find_issues
from app.services.ingest import Loader
from app.services.market import latest_market_date, summary_for
from app.timeutil import utcnow

PERSONAS = ["buffett", "dalio", "wood", "burry"]  # 기업·시장 분석형 4인. 퀀트 2인은 주간 규칙 계산 결과로 보여 준다
CARDS = Path(__file__).resolve().parent / "personas"
PROMPT_VERSION = "x1-2026-12-04"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SCHEMA = {"type": "object", "properties": {"lens": {"type": "string"}, "text": {"type": "string"},
                                           "used_principles": {"type": "array", "items": {"type": "string"}}},
          "required": ["text", "used_principles"]}
CTRL = re.compile(r"[\x00-\x1f\x7f]")
NUM = r"\d[\d,]*(?:\.\d+)?"
MEASURED = re.compile(rf"({NUM})\s*(?:%|퍼센트|포인트|개|종목|건|원|배|조|억)|(\d[\d,]*\.\d+|\d{{1,3}}(?:,\d{{3}})+)")


def facts_text(m: dict, day: date, titles: list[str]) -> str:
    pct = lambda v: "—" if v is None else f"{v:+.2f}%"  # noqa: E731
    L = [f"[시장 사실] 기준일 {day} (자료: 네이버 금융 지수·일봉, OpenDART 공시)"]
    for k, v in (m.get("indices") or {}).items():
        L.append(f"- {k} 종가 {v['close']:,} ({pct(v.get('change_pct'))})")
    b = m.get("breadth")
    if b:
        L.append(f"- 전체 종목: 오른 종목 {b['up']:,}개, 내린 종목 {b['down']:,}개, 보합 {b['flat']:,}개")
    for k, v in (m.get("breadth_by_market") or {}).items():
        L.append(f"  · {k}: 상승 {v['up']} / 하락 {v['down']} / 보합 {v['flat']}")
    sec = [s for s in (m.get("sector_moves") or []) if s["sector"] != "기타" and s.get("count", 0) >= 5]
    for name, part in (("상위", sec[:5]), ("하위", sec[-5:])):
        if part:
            L.append(f"- 업종 평균 등락 {name}: " + ", ".join(f"{s['sector']} {pct(s['avg_change_pct'])}({s['count']}종목)" for s in part))
    if titles:
        kinds = Counter()
        for t in titles:
            t = t.replace("[기재정정]", "").strip()
            kinds[t.split("(")[1].rstrip(")") if t.startswith("주요사항보고서(") else t.split("(")[0].strip()] += 1
        L.append(f"- 이날 수집된 공시 {len(titles)}건. 많은 유형: " + ", ".join(f"{k} {n}건" for k, n in kinds.most_common(6)))
    return "\n".join(L)


def system_prompt(c: dict) -> str:
    L = [c["system"], "",
         f"# 역할\n너는 '{c['name_ko']} 관점'으로 하루 시장 사실을 해석하는 데일리 브리핑을 쓴다. "
         "입력된 시장 사실(지수·등락 종목 수·업종 등락·공시 유형)의 숫자만 근거로 쓴다. 교육용이며 투자 권유가 아니다.",
         "# 말투·작성 규칙"] + [f"- {t}" for t in c["tone"] if "points" not in t and "확인 질문" not in t]
    L += ["\n# 절대 쓰지 않는 표현 (거절 문장 안에서도 단어 자체를 쓰지 않는다)"] + [f"- {b}" for b in c["banned"]]
    L += ["\n# 원칙 (id: 내용 — 출처). 해석에 쓴 원칙 id를 used_principles에 넣는다"]
    L += [f"- {p['id']}: {p['text']} — {p['source']}" for p in c["principles"]]
    L += ["", "# 출력", 'JSON만: {"lens": 이 관점을 6~10자로, "text": 해요체 3~4문장, "used_principles": [원칙 id]}.',
          "- text 첫 문장은 숫자 사실 1~2개를 요약한다. 숫자는 입력에 적힌 그대로 쓰고 반올림하지 않는다. "
          "나머지 문장은 이 관점이 그 사실에서 무엇을 더 확인하려 할지 '~라고 봐요'로 쓴다.",
          "- 개별 종목 이름·내일 시장 방향·가격 예측은 쓰지 않는다. 기준일·'교육용' 문구는 프로그램이 붙이므로 쓰지 않는다."]
    return "\n".join(L)


def unknown_numbers(text: str, allowed: str) -> list[str]:
    """해설에 나온 수치 중 시장 사실·원칙 어디에도 없는 것."""
    norm = lambda s: s.replace(",", "")  # noqa: E731
    known = {norm(x) for x in re.findall(NUM, allowed)}
    return [n for a, b in MEASURED.findall(text) if norm(n := a or b) not in known]


def clean_title(s: str) -> str:
    """내부 파일 경로 괄호를 빼고, 주소만 있는 제목은 도메인 이름으로."""
    t = re.sub(r"\s*\([^)]*(?:\.xlsx|\.csv|\.parquet|\.json|\.py|/)[^)]*\)", "", re.sub(r"\s*\(?https?://\S+\)?", "", s))
    t = re.sub(r",?\s*\S+/\S+\.(?:xlsx|csv|parquet|json|py)", "", t).replace("&amp;", "&").strip()
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1]
    return t or re.sub(r"^https?://(www\.)?", "", s).split("/")[0]


def principle_sources(c: dict, ids: list[str]) -> list[dict]:
    out = []
    for p in c["principles"]:
        if p["id"] not in ids:
            continue
        for s in (x.strip() for x in (p.get("source") or "").split(";")):
            if not s or s.startswith(("ai-status/", "guide/", "design/", "quant/", "knowledge/", "ai/")):
                continue  # 팀 내부 문서 이름은 출처로 내보내지 않는다
            u = re.search(r"https?://[^)\s]+", s)
            src = {"title": clean_title(s), **({"url": u.group(0)} if u else {})}
            if src not in out:
                out.append(src)
    return out


def ask(client: httpx.Client, system: str, user: str, schema: dict = SCHEMA) -> dict:
    model = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json", "responseJsonSchema": schema}}
    for i in range(3):
        try:
            r = client.post(URL.format(model=model), json=body, timeout=90, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        except httpx.TransportError:  # 응답 지연·연결 끊김
            if i == 2:
                raise
            time.sleep(10)
            continue
        if r.status_code not in (429, 500, 502, 503, 504) or i == 2:
            break
        time.sleep(20 * (i + 1))
    if r.status_code != 200:
        raise RuntimeError(f"Gemini 응답 {r.status_code}: {r.text[:200]}")
    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])


def write_one(client, c: dict, facts: str) -> tuple[dict | None, str]:
    system, user = system_prompt(c), facts + f"\n\n위 사실을 {c['name_ko']} 관점에서 3~4문장으로 해설해 줘."
    allowed = facts + "\n" + "\n".join(p["text"] for p in c["principles"])
    why = extra = ""
    for _ in range(2):
        try:
            o = ask(client, system, user + extra)
            text = o["text"].strip()
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            why, extra = "형식 오류", "\n\n반드시 올바른 JSON 하나만 출력해."
            continue
        bad = [i["match"] for i in find_issues(text)]
        nums = unknown_numbers(text, allowed)
        if 40 < len(text) <= 440 and not bad and not nums and not CTRL.search(text):
            return o | {"text": text}, ""
        why = f"금지 표현 {bad}, 자료에 없는 수치 {nums}, 길이 {len(text)}"
        extra = "\n\n다시 써 줘. 400자 이내로, 입력에 있는 숫자만 그대로 써." + (f" 쓰면 안 되는 표현: {', '.join(bad)}" if bad else "")
    return None, why


def make(db, client, publish: bool) -> tuple[date | None, list[str], dict]:
    """반환: (기준일, 새로 만든 인물, {실패 인물: 이유})"""
    day = latest_market_date(db)
    if day is None:
        return None, [], {}
    have = set(db.scalars(select(AiContent.persona_id).where(AiContent.kind == "briefing", AiContent.as_of == day)).all())
    todo = [p for p in PERSONAS if p not in have]  # 이미 있으면(승인·반려·내림 포함) 건드리지 않는다
    if not todo:
        return day, [], {}
    facts = facts_text(summary_for(db, day), day, list(db.scalars(select(Disclosure.title).where(Disclosure.rcept_date == day))))
    ld = Loader(db, f"handoff/daily/{day}_auto")
    done, failed = [], {}
    for p in todo:
        c = json.loads((CARDS / f"{p}.json").read_text(encoding="utf-8"))
        try:
            o, why = write_one(client, c, facts)
        except (RuntimeError, httpx.HTTPError) as e:
            o, why = None, f"{type(e).__name__}: {e}"[:200]
        if not o:
            failed[p] = why
            continue
        ld.put("briefing", {"text": o["text"] + f" (기준일 {day} · 교육용 해설이며 투자 권유가 아니에요.)", "market_date": str(day),
                            "sources": [{"title": f"네이버 금융 지수·일봉 {day}"}, {"title": f"OpenDART 공시 목록 {day}"}]
                            + principle_sources(c, o.get("used_principles") or [])}, persona_id=p)
        db.flush()
        row = db.scalar(select(AiContent).where(AiContent.kind == "briefing", AiContent.persona_id == p, AiContent.as_of == day))
        if publish and row.check_status == "pass":
            row.status, row.published_at, row.reviewed_at = "published", utcnow(), utcnow()
            row.review_note = "자동 게시(자동 검사 통과, 사람 검수 없음)"
        db.commit()
        done.append(p)
    return day, done, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not a.dry_run and (os.environ.get("BRIEFING_AI") != "1" or not os.environ.get("GEMINI_API_KEY")):
        print("브리핑 자동 생성 꺼짐 (.env 에 BRIEFING_AI=1, GEMINI_API_KEY 필요)")
        return
    with job("make_briefing") as (db, run), httpx.Client() as client:
        if a.dry_run:
            day = latest_market_date(db)
            print(facts_text(summary_for(db, day), day, list(db.scalars(select(Disclosure.title).where(Disclosure.rcept_date == day)))))
            return
        day, done, failed = make(db, client, os.environ.get("BRIEFING_AUTO_PUBLISH") == "1")
        run.row_count = len(done)
        run.message = f"{day} 해설 {len(done)}건" + (f", 실패 {failed}" if failed else "")
        print(run.message)
        if failed:
            raise RuntimeError(run.message)


if __name__ == "__main__":
    main()
