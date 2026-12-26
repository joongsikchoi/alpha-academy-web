"""투자자 탐구 챗봇 연결 (12-12 최종 통합).

챗봇 본체는 저장소의 alpha-persona-gemini/(김은기, Gemini API)이고, 여기서는 그 Conversation을 불러 쓰기만 한다.
- 기본은 꺼짐. CHAT_ENABLED=1 이고 GEMINI_API_KEY 가 있을 때만 켠다(발표·로컬 PC용).
  2026-12-13부터 운영 api 서버에서도 켠다(이미지 alpha-debate, docker/compose.prod.yml).
- 챗봇 폴더 위치는 PERSONA_BOT_DIR(기본: 저장소 루트의 alpha-persona-gemini).
- RAG(persona_llm)는 챗봇이 따로 띄운 RAG 서버(127.0.0.1:8765)를 쓰고, 없으면 RAG 없이 답한다.
- 사용자별 대화는 메모리에만 둔다(서버를 다시 켜면 새 대화). 답은 backend policy 금지 표현 검사를 한 번 더 거친다.
  대화가 프로세스 메모리에 있으므로 운영에서는 WORKERS=1로 띄운다.
- 하루 상한(Gemini 무료 한도가 풀리는 태평양 자정 = 한국 오후 5시 기준): 챗봇이 부르는 Gemini 호출 CHAT_DAILY_CALLS(기본 250),
  한 사람의 질문 CHAT_USER_DAILY(기본 20). batch 서버의 해설·카드·논쟁이 같은 키를 쓰므로 그 몫을 남긴다.
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..policy import DISCLAIMER, find_issues

PERSONAS = {"buffett": "워런 버핏", "dalio": "레이 달리오", "wood": "캐시 우드", "burry": "마이클 버리",
            "asness": "클리프 애스니스", "dennis": "리처드 데니스"}
def _default_bot_dir() -> Path:
    # 저장소에서는 alpha-local-check/backend/app/services → 저장소 루트. 배포 이미지(/app/app/services)에는 위 폴더가 없다
    parents = Path(__file__).resolve().parents
    return (parents[4] if len(parents) > 4 else parents[-1]) / "alpha-persona-gemini"


BOT_DIR = Path(os.environ.get("PERSONA_BOT_DIR") or _default_bot_dir())
SESSION_TTL_S = int(os.environ.get("CHAT_SESSION_TTL", "1800"))
MAX_SESSIONS = int(os.environ.get("CHAT_MAX_SESSIONS", "200"))
PER_USER_PER_MIN = int(os.environ.get("CHAT_PER_MIN", "6"))
_NKEYS = max(1, len([x for x in __import__("re").split(r"[,\s]+", os.environ.get("GEMINI_API_KEYS", "")) if x.strip()]))
DAILY_CALLS = int(os.environ.get("CHAT_DAILY_CALLS") or 250 * _NKEYS)
USER_DAILY = int(os.environ.get("CHAT_USER_DAILY", "20"))
BLOCKED = "이 답변은 서비스 표현 기준(매매 권유·목표가·수익 보장 금지)에 걸려 보여 드리지 않아요. 질문을 조금 바꿔 다시 물어봐 주세요."


class ChatUnavailable(Exception):
    pass


class ChatBusy(Exception):
    pass


_bot = None
_bot_error = ""
_load_lock = threading.Lock()
_sessions: dict[tuple[int, str], dict] = {}
_sessions_lock = threading.Lock()
_calls: dict[int, list[float]] = {}
_day = {"key": "", "calls": 0, "users": {}}
_run = threading.Semaphore(int(os.environ.get("CHAT_CONCURRENCY", "2")))


def enabled() -> bool:
    return os.environ.get("CHAT_ENABLED") == "1" and bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEYS"))


def status() -> dict:
    # reason은 화면에 그대로 보이는 문구, setup은 실행하는 사람(개발자)용 안내
    setup = None
    if os.environ.get("CHAT_ENABLED") != "1":
        reason = "이 서버에서는 챗봇을 켜지 않았어요."
        setup = "백엔드를 켤 때 CHAT_ENABLED=1과 본인 GEMINI_API_KEY를 환경 변수로 넣으세요."
    elif not os.environ.get("GEMINI_API_KEY"):
        reason = "챗봇 설정이 끝나지 않았어요."
        setup = "GEMINI_API_KEY 환경 변수가 없어요."
    elif not (BOT_DIR / "src" / "bot.py").exists():
        reason = "챗봇 설정이 끝나지 않았어요."
        setup = f"챗봇 폴더를 찾을 수 없어요({BOT_DIR}). PERSONA_BOT_DIR로 지정하세요."
    else:
        reason = _bot_error
    return {"enabled": enabled() and not reason, "reason": reason or None, "setup": setup,
            "personas": PERSONAS, "disclaimer": DISCLAIMER}


def _load():
    """챗봇 모듈을 한 번만 불러온다. 질문별 로그는 기본으로 끈다(PERSONA_QA_LOG=0)."""
    global _bot, _bot_error
    with _load_lock:
        if _bot is not None:
            return _bot
        src = BOT_DIR / "src"
        if not (src / "bot.py").exists():
            raise ChatUnavailable(f"챗봇 폴더를 찾을 수 없어요({BOT_DIR.name}).")
        os.environ.setdefault("PERSONA_QA_LOG", "0")
        os.environ.setdefault("PERSONA_RAG_EXTERNAL_LLM", "all")
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        try:
            _bot = importlib.import_module("bot")
        except BaseException as e:  # 챗봇 쪽 SystemExit(키 없음 등)이 서버를 끄지 않게
            _bot_error = "챗봇을 불러오지 못했어요."
            raise ChatUnavailable(_bot_error) from e
        return _bot


def _quota_day() -> str:
    """Gemini 하루 한도가 풀리는 태평양 자정 기준의 날짜(서머타임 무시, UTC-8)."""
    return (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()


def _day_state() -> dict:
    k = _quota_day()
    if _day["key"] != k:
        _day.update(key=k, calls=0, users={})
    return _day


def _daily_check(uid: int):
    with _sessions_lock:
        d = _day_state()
        if d["calls"] >= DAILY_CALLS:
            raise ChatBusy("오늘 챗봇 사용량을 다 썼어요. 한국 시간 오후 5시 이후에 다시 물어봐 주세요.")
        if d["users"].get(uid, 0) >= USER_DAILY:
            raise ChatBusy(f"한 사람은 하루 {USER_DAILY}번까지 질문할 수 있어요. 한국 시간 오후 5시 이후에 다시 물어봐 주세요.")
        d["users"][uid] = d["users"].get(uid, 0) + 1


def _count_calls(n: int):
    with _sessions_lock:
        _day_state()["calls"] += max(n, 1)


def _rate_ok(uid: int) -> bool:
    now = time.time()
    with _sessions_lock:
        recent = [t for t in _calls.get(uid, []) if now - t < 60]
        if len(recent) >= PER_USER_PER_MIN:
            _calls[uid] = recent
            return False
        recent.append(now)
        _calls[uid] = recent
        return True


def _session(uid: int, persona: str, session_id: str, bot):
    now = time.time()
    with _sessions_lock:
        for k in [k for k, v in _sessions.items() if now - v["used"] > SESSION_TTL_S]:
            del _sessions[k]
        key = (uid, session_id)
        s = _sessions.get(key)
        if s is None or s["persona"] != persona:
            if len(_sessions) >= MAX_SESSIONS:
                oldest = min(_sessions, key=lambda k: _sessions[k]["used"])
                del _sessions[oldest]
            s = {"persona": persona, "conv": bot.Conversation(persona, free=True), "lock": threading.Lock(), "turns": 0}
            _sessions[key] = s
        s["used"] = now
        return s


def reset(uid: int, session_id: str):
    with _sessions_lock:
        _sessions.pop((uid, session_id), None)


def forget(uid: int):
    """탈퇴: 이 이용자의 대화를 모두 지운다."""
    with _sessions_lock:
        for k in [k for k in _sessions if k[0] == uid]:
            del _sessions[k]
        _calls.pop(uid, None)


def ask(uid: int, persona: str, question: str, session_id: str) -> dict:
    if not enabled():
        raise ChatUnavailable(status()["reason"] or "챗봇을 쓸 수 없어요.")
    if persona not in PERSONAS:
        raise ValueError("투자자를 고르세요")
    if not _rate_ok(uid):
        raise ChatBusy("질문이 너무 잦아요. 1분 뒤에 다시 물어봐 주세요.")
    _daily_check(uid)
    bot = _load()
    s = _session(uid, persona, session_id, bot)
    if not s["lock"].acquire(timeout=1):
        raise ChatBusy("앞 질문의 답을 준비하고 있어요. 잠시 뒤에 다시 물어봐 주세요.")
    try:
        if not _run.acquire(timeout=30):
            raise ChatBusy("지금 질문이 몰려 있어요. 잠시 뒤에 다시 물어봐 주세요.")
        log = getattr(sys.modules.get("chat"), "CALL_LOG", None)  # 챗봇 폴더 chat.py의 Gemini 호출 기록(없으면 0번으로 셈)
        n0 = len(log) if log is not None else 0
        try:
            r = s["conv"].ask(question)
            if find_issues(bot.customer_view(r.get("final") or "", persona)):  # 표현 기준에 걸리면 한 번만 다시 쓰게 한다
                r = s["conv"].ask(question + "\n(앞 답변은 서비스 표현 기준에 걸렸어요. 매매 권유·목표가·단정·확률 표현 없이 다시 설명해 주세요.)")
        finally:
            log = getattr(sys.modules.get("chat"), "CALL_LOG", None)
            _count_calls(len(log) - n0 if log is not None else 0)
            _run.release()
    except ChatBusy:
        raise
    except BaseException as e:  # QuotaExhausted·연결 오류·챗봇 쪽 SystemExit
        if type(e).__name__ == "QuotaExhausted":
            raise ChatBusy("오늘 Gemini 무료 한도를 다 썼어요. 내일 다시 시도해 주세요.") from e
        if isinstance(e, (KeyboardInterrupt,)):
            raise
        raise ChatUnavailable("답변을 만들지 못했어요. 잠시 뒤에 다시 시도해 주세요.") from e
    finally:
        s["lock"].release()
    text = bot.customer_view(r.get("final") or "", persona)
    issues = find_issues(text)
    s["turns"] += 1
    return {"persona_id": persona, "persona_name": PERSONAS[persona], "answer": BLOCKED if issues else text,
            "blocked": bool(issues), "checked": bool(r.get("ok")), "seconds": r.get("seconds"),
            "turn": s["turns"], "disclaimer": DISCLAIMER}
