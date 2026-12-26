# -*- coding: utf-8 -*-
r"""6인 페르소나 의견 카드 주간 배치 (팀장 PC에서 실행, Google Gemini API 무료 등급).

  python run_weekly.py --input inputs\sample_2026-11-24.json            # 실제 호출
  python run_weekly.py --input inputs\sample_2026-11-24.json --mock     # 키 없이 흐름만 점검
  python run_weekly.py --input ... --dry-run                            # 프롬프트만 파일로 저장(호출 없음)
  python run_weekly.py --list-models                                    # 내 키로 쓸 수 있는 모델 목록

입력(JSON): {"as_of": "YYYY-MM-DD", "items": [{"persona", "code", "name", "as_of", "table", "question", "data_sources"}]}
  table = 기준 충족표 텍스트(공개 데이터로 만든 숫자만). 형식은 README '입력 만들기'.
출력: out/<as_of>/llm_weekly.json  (backend/DESIGN.md 5장 handoff 형식, opinion_cards[] (+faq[]))
      out/<as_of>/run_log.json     (호출 수·토큰·실패·걸린 금지 표현. 업로드 대상 아님)
실패 처리: 성공 0건이면 llm_weekly.json을 만들지 않는다 → 지난주 게시본이 그대로 남는다.
          일부 실패면 지난 결과(out/ 안 가장 최근 llm_weekly.json)에서 같은 인물·종목 카드를 가져와 채운다.
"""
import argparse
import json
import math
import os
import re
import sys
import time
from collections import deque
from pathlib import Path

from guard import check_card

HERE = Path(__file__).resolve().parent
PERSONA_DIR = HERE / "personas"
OUT_DIR = HERE / "out"


# ---------------------------------------------------------------- 설정
def load_env():
    env = HERE / ".env"
    try:
        from dotenv import load_dotenv
        load_dotenv(env)
    except ImportError:  # python-dotenv 없이도 동작
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cfg(name, default, cast=str):
    v = os.environ.get(name)
    return cast(v) if v not in (None, "") else default


# ---------------------------------------------------------------- 판정·출처 (LLM에 맡기지 않는 부분)
def count_met(table: str) -> tuple[int, int]:
    """기준 충족표 텍스트 → (충족 수, 판정한 기준 수)."""
    m = re.search(r"(\d+)개 중 (\d+)개 충족", table)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"충족:?\s*(\d+)\s*/\s*(\d+)", table)
    if m:
        return int(m.group(1)), int(m.group(2))
    met = total = 0
    for line in table.splitlines():
        if "→" in line:
            tail = line.split("→")[-1]
        else:  # 화살표 없이 '기준명: 충족' 으로 끝나는 줄(애스니스 C1·C4 등)
            m = re.search(r":\s*(충족|미충족|보통)\s*$", line)
            if not m:
                continue
            tail = m.group(1)
        if "미충족" in tail or "보통" in tail:  # 보통 = 판정했지만 충족 아님
            total += 1
        elif "충족" in tail:
            total += 1; met += 1
    return met, total


def meets(rule: dict, table: str) -> bool | None:
    t = rule["type"]
    if t == "core":
        m = re.search(r"핵심 3조건 충족:?\s*(\d+)\s*/\s*3", table)
        return None if not m else int(m.group(1)) == 3
    if t == "line":
        for line in table.splitlines():
            if line.strip().lstrip("-• ").startswith(rule["key"]):
                return "미충족" not in line and "충족" in line
        return None
    met, total = count_met(table)
    if total == 0:
        return None
    if t == "min_met":
        return met >= rule["min_met"]
    return met >= math.ceil(total * rule["min_ratio"])


def principle_sources(card: dict, ids: list[str]) -> list[dict]:
    by_id = {p["id"]: p for p in card["principles"]}
    out = []
    for i in ids:
        p = by_id.get(i)
        if not p or not p.get("source"):
            continue
        for s in p["source"].split(";"):
            s = s.strip()
            if not s or s.startswith(("ai-status/", "guide/", "design/", "quant/", "knowledge/", "ai/")):
                continue
            m = re.search(r"https?://[^)\s]+", s)
            title = re.sub(r"\s*\(?https?://\S+\)?", "", s).strip() or s
            out.append({"title": title, **({"url": m.group(0)} if m else {})})
    return out


def clean_source(s: dict) -> dict:
    """출처 제목에서 내부 파일 경로 괄호를 빼고, URL만 있는 제목은 도메인 이름으로."""
    t = re.sub(r"\s*\([^)]*(?:\.xlsx|\.csv|\.parquet|\.json|\.py|/)[^)]*\)", "", s["title"]).strip()
    t = t.replace("&amp;", "&")
    if t.startswith("http"):
        s = {**s, "url": s.get("url") or t}
        t = re.sub(r"^https?://(www\.)?", "", t).split("/")[0]
    return {**s, "title": t or s["title"]}


def merge_sources(*lists) -> list[dict]:
    seen, out = set(), []
    for lst in lists:
        for s in lst or []:
            s = clean_source(s)
            if s["title"] not in seen:
                seen.add(s["title"]); out.append(s)
    return out


# ---------------------------------------------------------------- 프롬프트
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "입력 종목코드 6자리 그대로"},
                    "summary": {"type": "string", "description": "한 문장 요약. 'OO 기준 N개 중 M개 충족' 포함"},
                    "points": {"type": "array", "items": {"type": "string"},
                               "description": "3~5줄. 각 줄 앞에 [사실 · 기준ID] 또는 [추론 · 원칙ID]"},
                    "check_questions": {"type": "array", "items": {"type": "string"}, "description": "확인 질문 2개"},
                    "used_principles": {"type": "array", "items": {"type": "string"},
                                        "description": "해석에 쓴 원칙 ID(페르소나 카드의 id)"},
                },
                "required": ["code", "summary", "points", "check_questions", "used_principles"],
            },
        }
    },
    "required": ["cards"],
}


def system_prompt(card: dict) -> str:
    L = [card["system"], "",
         f"# 역할\n너는 '{card['name_ko']} 관점 해설' 의견 카드를 쓴다. 입력된 기준 충족표의 숫자만 근거로, "
         f"아래 원칙에 비춰 해석한다. 교육용이며 투자 권유가 아니다.",
         "\n# 말투·작성 규칙"] + [f"- {t}" for t in card["tone"]]
    L += ["\n# 절대 쓰지 않는 표현 (거절 문장 안에서도 단어 자체를 쓰지 않는다)"] + [f"- {b}" for b in card["banned"]]
    if card["output_rules"]:
        L += ["\n# 이 인물의 표시 규칙"] + [f"- {r}" for r in card["output_rules"]]
    if card.get("criteria_note"):
        L += [f"- {card['criteria_note']}"]
    L += ["\n# 정량 기준표 (팀 설정 기준 " + card["criteria_version"] + ")"]
    for c in card["criteria"]:
        L.append(f"- {c.get('id')} {c.get('label', '')}: {c.get('metric', '')} | 기준 {c.get('rule', '')}"
                 + (f" | 이유: {c['why']}" if c.get("why") else "")
                 + (f" | 미적용: {c['na_when']}" if c.get("na_when") else ""))
    L += ["\n# 원칙 (id: 내용 — 출처). 해석에 쓴 원칙 id를 used_principles에 넣는다"]
    for p in card["principles"]:
        L.append(f"- {p['id']}: {p['text']} — {p['source']}")
    for k, v in card.get("extra", {}).items():
        L.append(f"\n# 참고({k})\n{json.dumps(v, ensure_ascii=False)}")
    L += ["\n# 예시 (말투와 구조만 참고. 예시의 종목·숫자를 다른 종목에 옮기지 않는다)"]
    for i, s in enumerate(card["fewshot"], 1):
        L.append(f"\n## 예시 {i} ({'종목 해설' if s['kind'] == 'stock' else '권유 요청 거절'})\n[입력]\n{s['user']}\n[좋은 답]\n{s['assistant']}")
    L += ["\n# 출력",
          "JSON만 출력한다. 형식: {\"cards\": [{\"code\", \"summary\", \"points\", \"check_questions\", \"used_principles\"}]}.",
          "입력 종목마다 카드 1개, 입력 순서대로. 기준일·'교육용 해설' 문구는 프로그램이 붙이므로 쓰지 않는다."]
    return "\n".join(L)


def user_prompt(items: list, card: dict) -> str:
    L = [f"아래 {len(items)}개 종목 각각에 대해 {card['name_ko']} 관점 의견 카드를 써 줘. "
         f"summary는 '{card['name_ko'].split()[-1]} 기준' 또는 '{card['name_ko'].split()[-1]} 규칙'이라는 말을 넣은 한 문장으로 쓴다."]
    for i, it in enumerate(items, 1):
        met, total = count_met(it["table"]) if card["persona"] != "dennis" else (0, 0)
        L.append(f"\n### 종목 {i}: {it['name']}({it['code']}) · 기준일 {it.get('as_of')}")
        if total:
            L.append(f"[자동 집계] 판정한 기준 {total}개 중 {met}개 충족")
        L.append(it["table"])
        if it.get("question"):
            L.append(f"[질문] {it['question']}")
    return "\n".join(L)


# ---------------------------------------------------------------- 호출 제어
class DailyQuotaExceeded(Exception):
    pass


class RateLimiter:
    """분당 요청 수(RPM)·분당 입력 토큰(TPM)을 넘지 않게 기다린다."""

    def __init__(self, rpm: int, tpm: int):
        self.rpm, self.tpm, self.hist = rpm, tpm, deque()

    def wait(self, tokens: int):
        while True:
            now = time.time()
            while self.hist and now - self.hist[0][0] > 60:
                self.hist.popleft()
            used_tok = sum(t for _, t in self.hist)
            if len(self.hist) < self.rpm and used_tok + tokens <= self.tpm:
                self.hist.append((now, tokens)); return
            sleep = 61 - (now - self.hist[0][0]) if self.hist else 1
            print(f"  분당 한도 대기 {sleep:.0f}초…"); time.sleep(max(1, sleep))


def est_tokens(text: str) -> int:
    return int(len(text) / 1.5) + 200  # 한국어 대략치(보수적). 실제 값은 run_log의 usage로 확인


def retry_delay(err) -> float | None:
    m = re.search(r"retry(?:Delay|\s+in)[\"':\s]*([\d.]+)\s*s", str(err), re.I)
    return float(m.group(1)) if m else None


class GeminiCaller:
    def __init__(self, model: str, temperature: float):
        from google import genai
        from google.genai import types
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("GEMINI_API_KEY가 없습니다. ai/prompt/.env 에 넣어 주세요(README 1단계).")
        self.client, self.types, self.model, self.temp = genai.Client(api_key=key), types, model, temperature
        self.use_schema = True

    def __call__(self, system: str, user: str) -> tuple[str, dict]:
        t = self.types
        kw = dict(system_instruction=system, temperature=self.temp, response_mime_type="application/json")
        if self.use_schema:
            kw["response_json_schema"] = OUTPUT_SCHEMA
        try:
            r = self.client.models.generate_content(model=self.model, contents=user,
                                                    config=t.GenerateContentConfig(**kw))
        except Exception as e:
            if self.use_schema and getattr(e, "code", None) == 400 and "schema" in str(e).lower():
                print("  이 모델이 JSON 스키마 지정을 받지 않아 스키마 없이 다시 요청합니다.")
                self.use_schema = False
                return self(system, user)
            raise
        u = r.usage_metadata
        usage = {"input": getattr(u, "prompt_token_count", None), "output": getattr(u, "candidates_token_count", None),
                 "total": getattr(u, "total_token_count", None)} if u else {}
        return r.text or "", usage


class MockCaller:
    """키 없이 흐름 점검용. 입력 종목마다 그럴듯한 카드를 만든다(내용은 의미 없음)."""

    def __call__(self, system: str, user: str):
        codes = re.findall(r"### 종목 \d+: .*?\((\d{6})\)", user)
        ids = re.findall(r"^- ([A-Z]+-?[A-Z]?\d+|P\d+): ", system, re.M)
        cards = [{"code": c, "summary": f"[모의] 기준표를 요약한 한 문장이에요.",
                  "points": ["[사실 · C1] 모의 사실 문장이에요.", "[추론 · " + (ids[0] if ids else "P1") + "] 모의 해석이라고 봐요."],
                  "check_questions": ["모의 확인 질문 1?", "모의 확인 질문 2?"],
                  "used_principles": ids[:2]} for c in codes]
        if cards and os.environ.get("MOCK_BAD") == "1":  # 금지 표현 처리 점검용
            cards[0]["points"].append("지금 매수하세요. 목표가 12만원.")
        return json.dumps({"cards": cards}, ensure_ascii=False), {"input": est_tokens(system + user), "output": 300}


def call_with_retry(caller, system, user, limiter, log, max_retry=5):
    tok = est_tokens(system + user)
    for attempt in range(max_retry):
        limiter.wait(tok)
        try:
            text, usage = caller(system, user)
            log["calls"] += 1
            log["usage"].append(usage)
            return text
        except Exception as e:
            log["calls"] += 1
            code = getattr(e, "code", None)
            msg = str(e)
            if code == 429 or "RESOURCE_EXHAUSTED" in msg:
                if re.search(r"per\s*day|PerDay|daily", msg, re.I):
                    raise DailyQuotaExceeded(msg[:300])
                wait = retry_delay(e) or min(120, 15 * 2 ** attempt)
                print(f"  429 분당 한도 초과 → {wait:.0f}초 뒤 재시도 ({attempt + 1}/{max_retry})")
            elif code in (500, 502, 503, 504) or "UNAVAILABLE" in msg or "timed out" in msg.lower():
                wait = min(120, 10 * 2 ** attempt)
                print(f"  서버 오류 {code} → {wait:.0f}초 뒤 재시도 ({attempt + 1}/{max_retry})")
            elif code == 404:
                raise SystemExit(f"모델을 찾을 수 없습니다: {msg[:200]}\n → python run_weekly.py --list-models 로 확인 후 .env의 GEMINI_MODEL을 바꾸세요.")
            elif code in (400, 401, 403):
                raise SystemExit(f"요청 거부({code}): {msg[:300]}\n → 키·모델 이름·지역 제한을 README '문제 해결'에서 확인하세요.")
            else:
                wait = min(60, 5 * 2 ** attempt)
                print(f"  오류 {type(e).__name__}: {msg[:150]} → {wait}초 뒤 재시도")
            time.sleep(wait)
    raise RuntimeError("재시도 횟수 초과")


CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def has_ctrl(obj) -> bool:
    if isinstance(obj, str):
        return bool(CTRL.search(obj))
    if isinstance(obj, dict):
        return any(has_ctrl(v) for v in obj.values())
    if isinstance(obj, list):
        return any(has_ctrl(v) for v in obj)
    return False


def _fix(t: str) -> str:
    t = re.sub(r"(\[(?:사실|추론))\s*[\x00-\x1f]\s*", r"\1 · ", t)  # 태그의 가운데점이 깨진 경우
    t = CTRL.sub("", t).strip()
    if t and t[-1] not in ".?!요다)" and re.search(r"[\d%원배]$", t):
        t += "예요."
    return t


def sanitize(raw: dict) -> dict:
    """재요청 뒤에도 남은 제어문자를 정리한다(태그 가운데점 복원, 잘린 문장 끝 보완)."""
    out = dict(raw)
    for k in ("summary",):
        if isinstance(out.get(k), str):
            out[k] = _fix(out[k])
    for k in ("points", "check_questions"):
        out[k] = [_fix(x) for x in out.get(k, []) if isinstance(x, str)]
    return out


def parse_cards(text: str) -> list[dict]:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    j = json.loads(t)
    return j["cards"] if isinstance(j, dict) else j


# ---------------------------------------------------------------- 카드 조립
def build_card(raw: dict, item: dict, pcard: dict) -> dict:
    as_of = item.get("as_of") or ""
    qs = [q.strip() for q in raw.get("check_questions", []) if q.strip()][:2]
    text = raw.get("summary", "").strip()
    if qs:
        text += "\n확인 질문: " + " / ".join(qs)
    text += "\n" + pcard["closing"].format(as_of=as_of)
    # 퀀트의 '과거 성과는 미래를 보장하지 않음' 고지는 백엔드가 disclaimer로 붙인다(문장에 넣으면 금칙어 검사에 걸림).
    return {"persona_id": item["persona"], "code": item["code"], "name": item.get("name"), "as_of": as_of,
            "text": text, "points": [p.strip() for p in raw.get("points", []) if p.strip()][:5],
            "meets_criteria": meets(pcard["meets_rule"], item["table"]),
            "sources": merge_sources(item.get("data_sources"), principle_sources(pcard, raw.get("used_principles", [])),
                                     [{"title": f"알파 팀 설정 기준표 {pcard['criteria_version']}"}]),
            "generated_by": "gemini", "prompt_version": PROMPT_VERSION}


PROMPT_VERSION = "p2-2026-12-04"


def previous_cards(as_of: str) -> dict:
    """out/ 안에서 이번 기준일보다 앞선 가장 최근 llm_weekly.json의 카드."""
    if not OUT_DIR.exists():
        return {}
    dirs = sorted(d for d in OUT_DIR.iterdir() if d.is_dir() and d.name < as_of and (d / "llm_weekly.json").exists())
    if not dirs:
        return {}
    j = json.loads((dirs[-1] / "llm_weekly.json").read_text(encoding="utf-8"))
    return {(c["persona_id"], c["code"]): {**c, "carried_over_from": dirs[-1].name} for c in j.get("opinion_cards", [])}


def faq_from_train(per_persona: int) -> list[dict]:
    """학습 데이터의 FAQ 답변을 API 호출 없이 그대로 faq[]로 (이미 사람이 검토한 문장)."""
    from build_prompts import _short_title, PERSONAS
    out = []
    for p in PERSONAS:
        data = json.load(open(HERE.parent / "train" / f"{p}.json", encoding="utf-8"))
        for x in [d for d in data if d["category"] == "faq"][:per_persona]:
            src = _short_title(x["source"]) or [{"title": "공개 자료"}]
            out.append({"persona_id": p, "id": x["id"], "question": x["messages"][1]["content"],
                        "answer": x["messages"][2]["content"], "sources": src})
    return out


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input")
    ap.add_argument("--mock", action="store_true", help="API 호출 없이 모의 응답으로 흐름 점검")
    ap.add_argument("--dry-run", action="store_true", help="프롬프트만 out/<기준일>/prompts/ 에 저장")
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--personas", help="쉼표로 일부만 (예: buffett,wood)")
    ap.add_argument("--with-faq", type=int, default=0, help="인물당 학습 FAQ n개를 faq[]로 함께 저장")
    ap.add_argument("--no-carry", action="store_true", help="실패 카드를 지난 결과로 채우지 않음")
    a = ap.parse_args()
    load_env()

    if a.list_models:
        from google import genai
        c = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        for m in c.models.list():
            acts = getattr(m, "supported_actions", None) or []
            if not acts or "generateContent" in acts:
                print(m.name)
        return 0
    if not a.input:
        ap.error("--input 이 필요합니다")

    model = cfg("GEMINI_MODEL", "gemini-3.5-flash-lite")
    batch = cfg("STOCKS_PER_CALL", 5, int)
    max_calls = cfg("MAX_CALLS_PER_RUN", 40, int)
    limiter = RateLimiter(cfg("GEMINI_RPM", 5, int), cfg("GEMINI_TPM", 200000, int))
    inp = json.loads(Path(a.input).read_text(encoding="utf-8"))
    as_of = inp["as_of"]
    items = inp["items"]
    if a.personas:
        keep = set(a.personas.split(","))
        items = [i for i in items if i["persona"] in keep]
    out_dir = OUT_DIR / as_of
    out_dir.mkdir(parents=True, exist_ok=True)

    caller = None if a.dry_run else (MockCaller() if a.mock else GeminiCaller(model, cfg("GEMINI_TEMPERATURE", 0.4, float)))
    log = {"as_of": as_of, "model": "mock" if a.mock else model, "prompt_version": PROMPT_VERSION, "calls": 0,
           "usage": [], "ok": [], "failed": [], "guard_dropped": [], "carried_over": [], "stopped": None,
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    cards_out = []
    by_persona = {}
    for it in items:
        by_persona.setdefault(it["persona"], []).append(it)

    stop = False
    for p, plist in by_persona.items():
        pcard = json.loads((PERSONA_DIR / f"{p}.json").read_text(encoding="utf-8"))
        sysmsg = system_prompt(pcard)
        for k in range(0, len(plist), batch):
            chunk = plist[k:k + batch]
            usr = user_prompt(chunk, pcard)
            tag = f"{p} {k // batch + 1}"
            if a.dry_run:
                (out_dir / "prompts").mkdir(exist_ok=True)
                (out_dir / "prompts" / f"{p}_{k // batch + 1}.txt").write_text(
                    f"=== SYSTEM ({est_tokens(sysmsg)} tok 추정) ===\n{sysmsg}\n\n=== USER ===\n{usr}", encoding="utf-8")
                continue
            if stop or log["calls"] >= max_calls:
                log["failed"] += [{"persona": p, "code": i["code"], "why": "이번 실행 호출 상한/중단"} for i in chunk]
                continue
            print(f"[{tag}] {len(chunk)}종목 요청…")
            try:
                try:
                    parsed = parse_cards(call_with_retry(caller, sysmsg, usr, limiter, log))
                except (json.JSONDecodeError, KeyError, TypeError):  # JSON이 깨지면 한 번만 다시 요청
                    print("  응답 JSON이 깨져 한 번 다시 요청합니다.")
                    parsed = parse_cards(call_with_retry(caller, sysmsg, usr + "\n\n반드시 올바른 JSON 하나만 출력해.", limiter, log))
                raw_cards = {str(c.get("code", "")).zfill(6): c for c in parsed}
            except DailyQuotaExceeded as e:
                print(f"  하루 한도 소진 → 남은 요청 중단 ({e})")
                log["stopped"] = "daily_quota"; stop = True
                log["failed"] += [{"persona": p, "code": i["code"], "why": "하루 한도"} for i in chunk]
                continue
            except Exception as e:
                print(f"  실패: {type(e).__name__}: {str(e)[:200]}")
                log["failed"] += [{"persona": p, "code": i["code"], "why": f"{type(e).__name__}: {str(e)[:200]}"} for i in chunk]
                continue
            if any(has_ctrl(c) for c in raw_cards.values()):
                print("  응답에 깨진 글자(제어문자)가 있어 한 번 다시 요청합니다.")
                log["ctrl_retry"] = log.get("ctrl_retry", 0) + 1
                try:
                    again = {str(c.get("code", "")).zfill(6): c for c in parse_cards(call_with_retry(
                        caller, sysmsg, usr + "\n\n가운데점(·)과 한글을 정상 문자로 쓰고, 문장을 '~예요.' 등으로 끝까지 완성해.", limiter, log))}
                    raw_cards.update({k: v for k, v in again.items() if not has_ctrl(v)})
                except Exception as e:
                    print(f"  재요청 실패: {e}")
            for it in chunk:
                raw = raw_cards.get(it["code"])
                if raw:
                    raw = sanitize(raw)
                if not raw:
                    log["failed"].append({"persona": p, "code": it["code"], "why": "응답에 해당 종목 없음"}); continue
                card = build_card(raw, it, pcard)
                issues = check_card(card)
                if issues:  # 금지 표현이 있는 줄만 빼고, 본문(summary)에 있으면 카드 전체를 버린다
                    bad_pts = [pt for pt in card["points"] if check_card({"points": [pt]})]
                    card["points"] = [pt for pt in card["points"] if pt not in bad_pts]
                    if check_card(card) or not card["points"]:
                        log["guard_dropped"].append({"persona": p, "code": it["code"], "issues": issues}); continue
                    log["guard_dropped"].append({"persona": p, "code": it["code"], "issues": issues, "action": "해당 줄만 삭제"})
                cards_out.append(card)
                log["ok"].append(f"{p}:{it['code']}")

    if a.dry_run:
        print(f"프롬프트 저장: {out_dir / 'prompts'}")
        return 0

    log["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    log["input_tokens"] = sum((u.get("input") or 0) for u in log["usage"])
    if not cards_out:
        (out_dir / "run_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
        print("성공한 카드가 없어 llm_weekly.json을 만들지 않았습니다. 지난 게시본이 그대로 유지됩니다.")
        return 2

    if not a.no_carry:
        prev = previous_cards(as_of)
        have = {(c["persona_id"], c["code"]) for c in cards_out}
        for f in log["failed"] + [d for d in log["guard_dropped"] if "action" not in d]:
            key = (f["persona"], f["code"])
            if key in prev and key not in have:
                cards_out.append(prev[key]); have.add(key); log["carried_over"].append(f"{key[0]}:{key[1]}")

    result = {"as_of": as_of, "opinion_cards": cards_out, "debates": [], "faq": faq_from_train(a.with_faq) if a.with_faq else []}
    (out_dir / "llm_weekly.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "run_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n완료: 카드 {len(log['ok'])}개 생성 · 실패 {len(log['failed'])} · 금지 표현 처리 {len(log['guard_dropped'])} · "
          f"지난 결과 사용 {len(log['carried_over'])} · 호출 {log['calls']}회 · 입력 토큰 {log['input_tokens']}")
    print(f"→ {out_dir / 'llm_weekly.json'}")
    return 0 if not log["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
