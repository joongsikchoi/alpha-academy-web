"""최소 챗봇 루프: 질문 → 도구 호출(thinking 끔) → 도구 결과 → 근거 인용 답변 → 검증(실패 시 재생성).

LLM은 Gemini API(OpenAI 호환 주소) 하나만 쓴다. 인증 키는 환경 변수 GEMINI_API_KEY(없으면 Windows 사용자 환경 변수)에서
읽으며 출력하거나 파일에 쓰지 않는다. 모델은 GEMINI_MODEL(기본 gemini-3.5-flash-lite)로 바꿀 수 있다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tools as T  # noqa: E402
from validate import validate  # noqa: E402

def _env(name: str) -> str | None:
    """프로세스 환경 변수 → 없으면 Windows 사용자 환경 변수(등록 직후 새 창을 안 열어도 읽히게). 값은 출력하지 않는다."""
    v = os.environ.get(name)
    if not v and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                v = winreg.QueryValueEx(h, name)[0]
        except OSError:
            v = None
    return v or None


# 제공자: Gemini API 하나(OpenAI 호환 /chat/completions). 키는 GEMINI_API_KEY만 읽는다.
PROVIDER = "gemini"
BASE_URL = _env("GEMINI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai"
MODEL = _env("GEMINI_MODEL") or "gemini-3.5-flash-lite"
# Gemini 3 이상은 thinking을 완전히 끌 수 없다(공식 문서). reasoning_effort "none"(thinking 끔) 요청은 이 값으로 바꾼다.
GEMINI_REASONING = _env("GEMINI_REASONING") or "minimal"
TODAY = "2026-12-01"
# 이 프로세스의 API 호출 수·토큰(비용 점검용). 키·내용은 담지 않는다.
USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "retries": 0, "errors": 0}
# 호출 기록(단계별 진단용): bot.py가 STAGE["name"]에 지금 단계를 적어 두면 호출마다 단계·토큰·시간·재시도 대기를 남긴다
STAGE = {"name": ""}
CALL_LOG: list[dict] = []

TOOL_SYSTEM = f"""너는 한국 주식을 분석하는 투자자 페르소나 AI의 도구 호출 담당이다. 오늘 날짜는 {TODAY}이다.
투자자 코드: buffett(워런 버핏), dalio(레이 달리오), wood(캐시 우드), burry(마이클 버리), asness(클리프 애스니스), dennis(리처드 데니스).
애스니스·데니스는 13F·공시 행동 자료가 없다: 13F·패턴·비슷한 종목 도구를 부르지 말고 kr_criteria_check·get_principles를 쓴다.
사실을 답하려면 반드시 알맞은 도구를 호출한다. 한 번에 여러 도구를 불러도 된다.
- 최근 분기 13F에서 새로 담은/늘린/줄인/처분한 종목 → get_13f_changes
- 13F 상위 보유 종목 → get_13f_top_holdings
- 우드·버리 관점에서 한국 종목 하나 → kr_stock_pattern_match / 비슷한 한국 종목 목록 → kr_similar_stocks
- 버핏의 행동 습관·패턴·보유 기업 특성 → get_buffett_behavior_facts
필요한 도구 결과가 이미 있으면 더 부르지 말고 '자료 준비 완료'라고만 답한다."""

ANSWER_SYSTEM = """너는 버핏·달리오·우드·버리·애스니스·데니스의 투자 원칙과 행동을 설명하는 한국어 투자 교육 챗봇이다.
규칙:
1. 아래 [도구 결과]에 있는 사실과 숫자만 쓴다. 계산하거나 새 숫자를 만들지 않는다. 숫자는 도구 결과에 적힌 값 그대로 쓴다.
2. 한국 종목(kr_ 도구) 결과는 예측이 아니라 '그 투자자의 과거 공시 행동 패턴과 닮은 점'으로 설명하고, reasons 문장을 인용한다.
   13F 결과는 그 분기에 실제로 공시된 보유 변화 사실로만 설명한다.
3. 행동 통계(get_buffett_behavior_facts)는 질문에 직접 해당하는 조건의 행을 먼저 인용하고, 표본 수(행/회사)와 통제 여부를 함께 밝힌다.
4. 점수·확률·순위 값은 말하지 않는다. 투자 권유, 가격 전망, '주목할 만하다' 같은 평가 표현을 쓰지 않는다.
   13F 변화는 '신규 편입', '보유 수량 늘림/줄임', '전량 처분'으로 표현한다.
5. 면책·주의 문구(예: '권유가 아닙니다')는 시스템이 자동으로 붙이므로 직접 쓰지 않는다.
6. 미국 종목은 도구 결과의 영문 이름이나 티커를 그대로 쓴다(한글 음역 금지).
7. 데이터 기준 분기를 'YYYY-QN' 형식(예: 2026-Q2) 그대로 본문에 밝힌다.
8. 도구 결과에 없거나 표본 밖이면 모른다고 말하고 한계를 짧게 적는다.
9. 마지막 줄은 '출처: ' 뒤에 파일 이름과 기준 분기를 적는다.
10. 5~10문장 정도로 간결하게, 한국어로만 쓴다."""

DISCLAIMER = "※ 과거 13F 공시와 모델 근거 문장을 정리한 교육용 설명이며, 투자 권유나 미래 행동 예측이 아닙니다."


def _keys() -> list[str]:
    """GEMINI_API_KEYS(쉼표·줄바꿈 구분, 여러 개) → 없으면 GEMINI_API_KEY 하나. 값은 출력하지 않는다."""
    many = [x.strip() for x in re.split(r"[,\s]+", _env("GEMINI_API_KEYS") or "") if x.strip()]
    one = _env("GEMINI_API_KEY")
    return many or ([one] if one else [])


_KEY = {"i": 0, "spent": {}}  # spent: 키 순번 → 하루 한도를 다 쓴 날(태평양 날짜)


def _pt_day() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - 8 * 3600))


def _rotate(daily: bool) -> bool:
    """지금 키를 건너뛰고 다음 키로. 하루 한도를 다 쓰지 않은 키가 남아 있으면 True."""
    ks = _keys()
    if daily:
        _KEY["spent"][_KEY["i"] % max(len(ks), 1)] = _pt_day()
    for step in range(1, len(ks) + 1):
        j = (_KEY["i"] + step) % len(ks)
        if _KEY["spent"].get(j) != _pt_day():
            _KEY["i"] = j
            return True
    return False


def _api_key() -> str:
    ks = _keys()
    k = ks[_KEY["i"] % len(ks)] if ks else None
    if not k:
        raise SystemExit("GEMINI_API_KEY 환경 변수가 없습니다. Google AI Studio에서 본인 키를 받아 등록하세요. "
                         "리눅스: export GEMINI_API_KEY=\"<키>\" (~/.bashrc에 넣으면 매번 안 해도 됨) / "
                         "Windows: 사용자 환경 변수 GEMINI_API_KEY")
    return k


_SESSION = requests.Session()


def _gemini_schema(s):
    """Gemini 구조화 출력용 스키마 정리: enum 안의 None은 빼고(형식 허용은 type 배열의 "null"이 맡음) 나머지는 그대로."""
    if isinstance(s, dict):
        out = {k: _gemini_schema(v) for k, v in s.items()}
        if isinstance(out.get("enum"), list):
            out["enum"] = [x for x in out["enum"] if x is not None]
        return out
    if isinstance(s, list):
        return [_gemini_schema(x) for x in s]
    return s


def adapt_body(body: dict) -> dict:
    """Gemini 요청 본문 맞춤: Gemini가 받지 않는 키(chat_template_kwargs·seed) 제거, model을 Gemini 모델로,
    reasoning_effort "none"(thinking 끔)은 GEMINI_REASONING(기본 minimal)으로, json_schema의 enum null 정리."""
    b = {k: v for k, v in body.items() if k not in ("chat_template_kwargs", "seed")}
    b["model"] = MODEL
    if b.get("reasoning_effort") in (None, "none"):
        b["reasoning_effort"] = GEMINI_REASONING
    rf = b.get("response_format")
    if isinstance(rf, dict) and rf.get("type") == "json_schema":
        js = dict(rf["json_schema"])
        js["schema"] = _gemini_schema(js.get("schema", {}))
        b["response_format"] = {"type": "json_schema", "json_schema": js}
    return b


class QuotaExhausted(RuntimeError):
    """하루 무료 한도(요청 수/일)를 다 씀. 다시 시도해도 소용없으므로 재시도하지 않는다."""


# 일시 오류(분당 한도 429·5xx·연결 오류) 재시도에 쓸 총 대기 시간(초). 대화형은 짧게, 평가 하네스는 run_agent.py에서 늘린다.
RETRY_BUDGET_S = float(_env("GEMINI_RETRY_BUDGET") or 20)
# 요청 하나의 최대 시간(초). 호출하는 쪽이 timeout을 더 짧게 주면 그 값을 쓴다.
REQUEST_TIMEOUT_S = float(_env("GEMINI_TIMEOUT") or 90)


def _notify(msg: str):
    """재시도 같은 진행 상황 한 줄(표준 오류로, 답변 출력과 섞이지 않게)."""
    print(msg, file=sys.stderr, flush=True)


def _quota_info(r) -> tuple[bool, str]:
    """429 본문에서 '하루 한도 소진'인지와 다시 시도까지 남은 시간 문구를 뽑는다."""
    txt = r.text or ""
    daily = bool(re.search(r"PerDay|per day", txt))
    m = re.search(r"retry in ([0-9hms.]+)", txt)
    wait = ""
    if m:
        h = re.search(r"(\d+)h", m.group(1))
        mi = re.search(r"(\d+)m(?!s)", m.group(1))
        mins = (int(h.group(1)) * 60 if h else 0) + (int(mi.group(1)) if mi else 0)
        wait = f" 약 {mins // 60}시간 {mins % 60}분 뒤에 다시 쓸 수 있습니다." if mins >= 60 else f" 약 {max(mins, 1)}분 뒤에 다시 쓸 수 있습니다."
    return daily, wait


def _retry_after(r) -> float | None:
    m = re.search(r"retry in ([0-9.]+)s", r.text or "")
    return float(m.group(1)) if m else None


def _post(body: dict, timeout=None) -> dict:
    """Gemini OpenAI 호환 /chat/completions 호출.
    - 하루 무료 한도 소진(429 RESOURCE_EXHAUSTED, PerDay): 재시도 없이 바로 QuotaExhausted.
    - 일시 오류(분당 한도 429·5xx·연결 오류·시간 초과): 총 RETRY_BUDGET_S 안에서 짧게 재시도하고 매번 한 줄 알림."""
    b = adapt_body(body)
    timeout = min(timeout or REQUEST_TIMEOUT_S, REQUEST_TIMEOUT_S)
    waited, k = 0.0, 0
    t_start = time.time()
    while True:
        k += 1
        USAGE["calls"] += 1
        try:
            r = _SESSION.post(f"{BASE_URL}/chat/completions", json=b, timeout=timeout,
                              headers={"Authorization": f"Bearer {_api_key()}"})
            err = None
        except requests.RequestException as e:
            r, err = None, f"연결 오류({type(e).__name__})"
        if r is not None and r.status_code == 200:
            j = r.json()
            u = j.get("usage") or {}
            USAGE["prompt_tokens"] += u.get("prompt_tokens") or 0
            USAGE["completion_tokens"] += u.get("completion_tokens") or 0
            CALL_LOG.append({"stage": STAGE["name"], "seconds": round(time.time() - t_start, 1), "retry_wait": round(waited, 1),
                             "attempts": k, "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                             "reasoning": b.get("reasoning_effort")})
            return j
        USAGE["errors"] += 1
        if r is not None and r.status_code == 429:
            daily, wait = _quota_info(r)
            if len(_keys()) > 1 and _rotate(daily):
                _notify(f"  (Gemini 429 — 다음 키로 바꿔 다시 시도)")
                continue
            if daily:
                raise QuotaExhausted("Gemini 하루 무료 한도를 다 썼습니다(모델별 하루 요청 수). 한국 시간 오후 5시쯤(태평양 자정) 풀립니다." + wait)
        if r is not None and r.status_code not in (429, 500, 502, 503, 504):
            raise RuntimeError(f"Gemini 오류 {r.status_code}: {r.text[:300]}")
        err = err or f"{r.status_code}"
        delay = min(max(_retry_after(r) or 0, 2.0 * k), 10.0) if r is not None else 2.0 * k
        if waited + delay > RETRY_BUDGET_S:
            raise RuntimeError(f"Gemini 일시 오류가 계속됩니다({err}, 재시도 {k - 1}회). 잠시 뒤 다시 시도하세요.")
        USAGE["retries"] += 1
        _notify(f"  (Gemini {err} — {delay:.0f}초 뒤 다시 시도 {k}회째)")
        time.sleep(delay)
        waited += delay


def _strip_think(s: str | None) -> str:
    """답 앞에 <think> 블록이 섞여 오면 지운다(Gemini는 보통 내보내지 않지만 안전장치로 둔다)."""
    return re.sub(r"<think>.*?</think>", "", s or "", flags=re.S).strip()


def gather(question: str, max_rounds: int = 3, log=None) -> list[dict]:
    """도구 호출 단계(thinking 끔). 실행한 도구 호출과 결과를 돌려준다."""
    msgs = [{"role": "system", "content": TOOL_SYSTEM}, {"role": "user", "content": question}]
    calls_done = []
    for _ in range(max_rounds):
        resp = _post({"model": MODEL, "messages": msgs, "tools": T.TOOLS, "temperature": 0,
                      "max_tokens": 1024, "reasoning_effort": "none"})
        m = resp["choices"][0]["message"]
        tcs = m.get("tool_calls") or []
        if not tcs:
            break
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tcs})
        for tc in tcs:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
            result = T.call_tool(name, args)
            if key not in {(c["name"], json.dumps(c["args"], sort_keys=True, ensure_ascii=False)) for c in calls_done}:
                calls_done.append({"name": name, "args": args, "result": result})
                if log:
                    log(f"  [도구] {name}({json.dumps(args, ensure_ascii=False)})")
            msgs.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
    return calls_done


def answer(question: str, calls: list[dict], think: bool = False, max_retries: int = 2, log=None) -> dict:
    """답변 단계 + 검증. 실패하면 문제 목록을 알려 주고 재생성한다."""
    results = [c["result"] for c in calls]
    data = "\n\n".join(f"### {c['name']}({json.dumps(c['args'], ensure_ascii=False)})\n"
                       f"{json.dumps(c['result'], ensure_ascii=False, indent=1)}" for c in calls) or "(도구 결과 없음)"
    msgs = [{"role": "system", "content": ANSWER_SYSTEM},
            {"role": "user", "content": f"[질문]\n{question}\n\n[도구 결과]\n{data}"}]
    attempts = []
    for i in range(max_retries + 1):
        body = {"model": MODEL, "messages": msgs, "temperature": 0.2 if i else 0, "max_tokens": 6000 if think else 1500,
                "reasoning_effort": "medium" if think else "none"}
        t0 = time.time()
        resp = _post(body)
        raw = _strip_think(resp["choices"][0]["message"].get("content"))
        text, removed = strip_disclaimers(raw)
        v = validate(text, results, question)
        attempts.append({"raw": raw, "text": text, "removed_disclaimers": removed, "validation": v,
                         "seconds": round(time.time() - t0, 1),
                         "completion_tokens": resp.get("usage", {}).get("completion_tokens")})
        if log:
            if removed:
                log(f"  [정리] 금지어가 든 면책 문장 {len(removed)}개 삭제")
            log(f"  [검증 {i + 1}] {'통과' if v['ok'] else '실패: ' + ' | '.join(v['problems'])}")
        if v["ok"]:
            return {"final": text + "\n\n" + DISCLAIMER, "ok": True, "attempts": attempts}
        msgs += [{"role": "assistant", "content": raw},
                 {"role": "user", "content": "답변이 검증을 통과하지 못했습니다. 아래 문제를 고쳐 처음부터 다시 쓰세요.\n- "
                  + "\n- ".join(v["problems"])
                  + "\n금지된 단어는 부정문이나 면책 문장 안에서도 쓰지 마세요. 숫자는 [도구 결과]에 적힌 값만 그대로 쓰세요."}]
    return {"final": fallback(question, calls), "ok": False, "attempts": attempts}


_NEG = re.compile(r"아니|아닌|않|없|불가|제시할 수 없")


def strip_disclaimers(text: str) -> tuple[str, list[str]]:
    """금지어를 부정형으로 언급하는 면책 문장(예: '매수 권유가 아닙니다')만 지운다.
    문장을 지우기만 하므로 새 사실이 생기지 않는다. 긍정형 금지 표현은 그대로 남겨 검증에서 걸리게 한다."""
    from validate import check_forbidden
    parts = re.split(r"(?<=[.!?。])\s+|\n", text)
    kept, removed = [], []
    for p in parts:
        if p.strip() and check_forbidden(p) and _NEG.search(p) and not p.strip().startswith("출처"):
            removed.append(p.strip())
        else:
            kept.append(p)
    out = re.sub(r"[ \t]+\n", "\n", " ".join(k for k in kept if k is not None)).strip()
    # 줄바꿈 보존: 원래 '출처:' 줄은 새 줄로
    out = re.sub(r"\s*출처:", "\n\n출처:", out)
    return out, removed


def fallback(question: str, calls: list[dict]) -> str:
    """재생성도 실패하면 도구 결과의 근거 문장만 그대로 보여준다(LLM 문장 없음)."""
    lines = ["(자동 생성 답변이 검증을 통과하지 못해 도구 결과의 근거만 그대로 보여드립니다.)"]
    srcs = []
    for c in calls:
        r = c["result"]
        q = r.get("as_of_quarter", "")
        if "reasons" in r:
            lines.append(f"- {r.get('name')} ({q} 기준): " + " / ".join(r["reasons"] or ["근거 문장 없음"]))
        elif "stocks" in r:
            for s in r["stocks"]:
                lines.append(f"- {s['name']} ({q} 기준): " + " / ".join(s["reasons"] or ["근거 문장 없음"]))
        elif "changes" in r:
            for k, g in r["changes"].items():
                names = ", ".join(f"{it['name']}" for it in g["items"])
                lines.append(f"- {q} {k} {g['count']}건: {names}")
        elif "holdings" in r:
            lines.append(f"- {q} 상위 보유: " + ", ".join(f"{h['name']} {h['weight_pct']}%" for h in r["holdings"]))
        elif "tables" in r:
            for t in r["tables"].values():
                lines += [f"- {n}" for n in t.get("notes", [])]
        elif "message" in r:
            lines.append(f"- {r['message']}")
        src = r.get("source", {})
        srcs.append(f"{src.get('file') or ', '.join(src.get('files', []))} ({q})")
    lines.append("출처: " + "; ".join(srcs))
    return "\n".join(lines)


def ask(question: str, think: bool = False, log=print) -> dict:
    t0 = time.time()
    calls = gather(question, log=log)
    out = answer(question, calls, think=think, log=log)
    out.update({"question": question, "calls": calls, "seconds": round(time.time() - t0, 1)})
    return out


def main():
    ap = argparse.ArgumentParser(description="투자자 페르소나 최소 챗봇 (Gemini API + 읽기 전용 도구)")
    ap.add_argument("question", nargs="*", help="질문. 생략하면 대화형")
    ap.add_argument("--think", action="store_true", help="최종 답변 단계에서 thinking 켜기")
    a = ap.parse_args()
    qs = [" ".join(a.question)] if a.question else None
    while True:
        q = qs.pop(0) if qs else (None if qs is not None else input("\n질문> ").strip())
        if not q:
            break
        r = ask(q, think=a.think)
        print("\n" + r["final"] + f"\n\n({r['seconds']}초, 검증 {'통과' if r['ok'] else '실패→근거만 표시'})")
        if qs is not None and not qs:
            break


if __name__ == "__main__":
    main()
