"""웹 검색(Google 검색 연동, Gemini grounding) — 팀 데이터가 다루지 않는 테마·시황·최근 뉴스 질문용 참고 칸.

설계(2026-12-06)
- 본 답변(① ~ 출처)은 그대로 팀 데이터·검증 규칙으로 만든다. 웹 검색 결과는 본 답 프롬프트에 넣지 않고,
  답 아래에 '최근 시황 참고(웹 검색)' 칸으로 따로 붙인다. 수치 검증·기준 충족 판단에는 쓰지 않는다.
- 별도 Gemini 호출 하나(generateContent + tools google_search)로 짧은 요약과 출처 링크를 받는다.
  OpenAI 호환 엔드포인트는 google_search 도구를 받지 않아서 네이티브 엔드포인트를 쓴다.
- 과거 시점(as_of가 오늘보다 이전) 질문에는 쓰지 않는다(미래 정보 유출 방지).
- 무료 API 키에서는 Google 검색 연동 한도가 없어 429가 난다(2026-12-06 확인: 일반 호출 200, 검색 연동 429).
  한 번 429가 나면 이 실행 동안은 다시 부르지 않고 '사용 불가' 메모만 돌려준다. 결제 등록(유료 등급) 뒤에 동작한다.

환경 변수
  PERSONA_WEB_SEARCH=0     끄기(기본 켜짐)
  PERSONA_WEB_MODEL        검색 연동에 쓸 모델(기본: 챗봇과 같은 GEMINI_MODEL)
점검: python -X utf8 web_search.py "요즘 한국 증시 주목받는 테마"
"""
from __future__ import annotations

import datetime as dt
import email.utils
import html
import os
import re
import sys
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT_S = 30
_state = {"unavailable": None}

# 팀 데이터가 다루지 않는 '요즘·최근' 질문(테마·시황·뉴스). 종목 분석·투자법 질문에는 붙이지 않는다
WEB_Q = re.compile(r"테마|시황|뉴스|이슈|요즘|최근 (시장|증시|이슈|흐름|동향)|핫한|뜨는|급등|급락|왜 (올랐|떨어졌|빠졌|오르|떨어지)|"
                   r"증시 (분위기|동향)|지금 시장|"
                   r"(오른|떨어진|내린|빠진|급등한|급락한|상승|하락|급등|급락|폭등|폭락)\s*(이유|원인|까닭|배경)|왜\s*(이렇게\s*|갑자기\s*)?(올|오르|떨어|빠|내리|급등|급락|상승|하락)")

SYSTEM = ("너는 한국 투자 해설 챗봇의 '최근 시황 참고' 칸을 쓴다. Google 검색으로 찾은 최근 뉴스만 근거로, 한국어로 3~5개 항목을 쓴다. "
          "각 항목은 '- 날짜(가능하면): 사실 한 문장' 형식. 매수·매도 권유, 목표가, 주가 예측, '유망하다' 같은 평가는 쓰지 않는다. "
          "확인되지 않은 소문은 쓰지 않는다. 마지막에 다른 말을 덧붙이지 않는다.")


def _naver_keys() -> tuple[str, str]:
    return os.environ.get("NAVER_CLIENT_ID", ""), os.environ.get("NAVER_CLIENT_SECRET", "")


def provider() -> str:
    """naver(NAVER_CLIENT_ID·SECRET이 있으면) / google(Gemini 검색 연동, 결제 필요) / off."""
    if os.environ.get("PERSONA_WEB_SEARCH", "1") == "0":
        return "off"
    if all(_naver_keys()):
        return "naver"
    return "google" if os.environ.get("GEMINI_API_KEY") else "off"


def enabled() -> bool:
    return provider() != "off"


def wanted(question: str) -> bool:
    return enabled() and bool(WEB_Q.search(question))


def _key() -> str:
    return os.environ.get("GEMINI_API_KEY", "")


def _google(query: str, investor: str | None = None, past_as_of: str | None = None) -> dict:
    """{"ok", "summary", "sources": [{"title","url"}], "queries", "note"/"error"}. 예외를 내지 않는다.
    past_as_of: 과거 시점 질문의 기준일. 주면 검색하지 않는다(검색 결과는 오늘 기준이라 그 날짜 뒤 정보가 섞임)."""
    today = dt.date.today().isoformat()
    if past_as_of:
        return {"ok": False, "note": f"과거 시점({past_as_of}) 질문이라 웹 검색을 쓰지 않음"}
    if not enabled():
        return {"ok": False, "note": "웹 검색 꺼짐"}
    if _state["unavailable"]:
        return {"ok": False, "error": _state["unavailable"]}
    model = os.environ.get("PERSONA_WEB_MODEL") or os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    prompt = f"오늘은 {today}이다. 질문: {query}"
    t0 = time.time()
    try:
        r = requests.post(API.format(model=model), headers={"x-goog-api-key": _key()}, timeout=TIMEOUT_S,
                          json={"systemInstruction": {"parts": [{"text": SYSTEM}]},
                                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                "tools": [{"google_search": {}}],
                                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700}})
    except requests.RequestException as e:
        return {"ok": False, "error": f"웹 검색 연결 오류({type(e).__name__})"}
    if r.status_code == 429:
        _state["unavailable"] = ("웹 검색 사용 불가: 이 API 키에는 Google 검색 연동 한도가 없음"
                                 "(무료 등급). Google AI Studio에서 결제를 등록하면 켜짐")
        return {"ok": False, "error": _state["unavailable"]}
    if r.status_code != 200:
        return {"ok": False, "error": f"웹 검색 오류(HTTP {r.status_code})"}
    try:
        c = r.json()["candidates"][0]
        text = "".join(p.get("text", "") for p in c["content"]["parts"]).strip()
        gm = c.get("groundingMetadata") or {}
    except (KeyError, IndexError, ValueError):
        return {"ok": False, "error": "웹 검색 응답 형식 오류"}
    srcs, seen = [], set()
    for ch in gm.get("groundingChunks", []):
        w = ch.get("web") or {}
        if w.get("uri") and w["uri"] not in seen:
            seen.add(w["uri"])
            srcs.append({"title": w.get("title") or w["uri"], "url": w["uri"]})
    if not text or not srcs:  # 검색 근거 없이 쓴 문장은 내보내지 않는다
        return {"ok": False, "note": "웹 검색 근거를 찾지 못함"}
    return {"ok": True, "summary": text, "sources": srcs[:5], "queries": gm.get("webSearchQueries", []),
            "seconds": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- 네이버 뉴스 검색
# 네이버 검색 API 특약(2026-09-07 시행 보도)은 검색 결과를 AI 입력·답변 생성에 쓰는 것과 저장·캐싱을 금지하고,
# 결과를 '그대로 보여 주는' 용도만 허용한다. 그래서 제목·날짜·링크만 그대로 보여 주고 Gemini에 넘기지 않으며 저장하지 않는다.
# 새 키는 네이버클라우드 API 허브(naverapihub.apigw.ntruss.com, X-NCP-APIGW-API-KEY-ID/KEY). 개발자센터에서 받은 기존 키는
# NAVER_API_LEGACY=1이면 openapi.naver.com(X-Naver-Client-Id/Secret)으로 부른다(개발자센터 기존 이용자는 2027-06-30까지라고 보도됨).
NAVER_HUB = "https://naverapihub.apigw.ntruss.com/search/v1/news"
NAVER_LEGACY = "https://openapi.naver.com/v1/search/news.json"
# 검색어에서 빼는 낱말(낱말 단위로 비교: '하이닉스' 속 '이'를 지우지 않게)
_DROP = re.compile(r"^(워런|버핏|버크셔|레이|달리오|캐시|우드|캐시우드|마이클|버리|기준|기준으로|방식|방식으로|관점|관점에서|시선|요즘|최근|지금|"
                   r"가장|제일|비교|비교해|비교해줘|알려|알려줘|보여줘|어때|어때요|어떤가요|어떄|뭐야|뭐예요|해줘|좀|것|거|핫한|뜨는|핫한것|"
                   r"왜|올랐어|올랐나|올랐어요|떨어졌어|떨어졌나|빠졌어|급등했어|어떻게|돼|됐어|있어|봐|봐줘|대한|관한|대해|대해서|정보|내용|소식|궁금해|궁금해요|설명|설명해줘|"
                   r"오른|올랐던|떨어진|내린|빠진|급등한|급락한|폭등한|폭락한|상승한|하락한|이유|원인|까닭|배경|이렇게|갑자기|많이|오르는|떨어지는)$")
_PARTICLE = re.compile(r"(이랑|랑|에서|에게|에|으로|은|는|이|가|을|를|의|도|과|와)$")


def news_query(question: str) -> str:
    """질문에서 투자자 이름·말버릇을 빼 검색어를 만든다. 남는 게 없으면 '증시 테마'."""
    words = []
    for w in re.split(r"[\s?!.,~]+", question):
        if not w or _DROP.match(w):
            continue
        if re.search(r"(하는|되는|있는|없는|한|된)$", w) and len(w) > 2 and not re.search(r"(이유|원인)$", w):
            continue  # '유행하는 테마주'의 '유행하는' 같은 꾸밈말은 빼고(조사 '는'만 떼면 '유행하'가 된다)
        base = _PARTICLE.sub("", w) if len(w) > 2 else w
        if base and not _DROP.match(base):
            words.append(base)
    q = " ".join(words)
    if len(q) < 2:
        q = "증시 테마"
    return q if re.search(r"증시|주가|주식|코스피|코스닥|테마|종목|시황", q) else q + " 주가"


def _clean(s: str) -> str:
    return html.unescape(re.sub(r"</?b>", "", s or "")).strip()


def _naver(question: str) -> dict:
    cid, sec = _naver_keys()
    legacy = os.environ.get("NAVER_API_LEGACY") == "1"
    url = NAVER_LEGACY if legacy else NAVER_HUB
    hdr = ({"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec} if legacy
           else {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec})
    q = news_query(question)
    t0 = time.time()
    try:
        r = requests.get(url, headers=hdr, params={"query": q, "display": 20, "sort": "sim"}, timeout=10)
    except requests.RequestException as e:
        return {"ok": False, "error": f"네이버 뉴스 검색 연결 오류({type(e).__name__})"}
    if r.status_code in (401, 403):
        return {"ok": False, "error": f"네이버 뉴스 검색 인증 실패(HTTP {r.status_code}): 키 또는 NAVER_API_LEGACY 설정 확인"}
    if r.status_code != 200:
        return {"ok": False, "error": f"네이버 뉴스 검색 오류(HTTP {r.status_code})"}
    items = []
    raw = r.json().get("items") or []
    # 관련도순(sim) 20건 중 제목에 검색어 낱말이 모두 들어간 것 → 하나라도 들어간 것 → 나머지 순으로 5건, 보여 줄 때는 최신순
    # (최신순 date로 받으면 '반도체 시황'에 비트코인 기사가 섞였다. 2026-12-06 실측)
    ws = q.replace(" 주가", "").split() or [q]
    def _rank(it):
        t = _clean(it.get("title"))
        return 0 if all(w in t for w in ws) else 1 if any(w in t for w in ws) else 2
    for it in sorted(raw, key=_rank):
        try:
            d = email.utils.parsedate_to_datetime(it.get("pubDate", "")).strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            d = ""
        items.append({"title": _clean(it.get("title")), "date": d, "url": it.get("originallink") or it.get("link")})
    if not items:
        return {"ok": False, "note": f"네이버 뉴스 검색 결과 없음(검색어: {q})"}
    # 반년 안 기사가 있으면 그것만(관련도순이라 '핵융합 테마주'에 2008년 기사가 섞였다, 2026-12-06)
    cut = (dt.date.today() - dt.timedelta(days=180)).isoformat()
    items = ([x for x in items if x["date"] >= cut] or items)[:5]
    items.sort(key=lambda x: x["date"], reverse=True)
    return {"ok": True, "provider": "naver", "query": q, "items": items, "seconds": round(time.time() - t0, 1)}


def search(query: str, investor: str | None = None, past_as_of: str | None = None, question: str | None = None) -> dict:
    """provider()에 따라 네이버 뉴스(제목·링크 그대로) 또는 Gemini 검색 연동(요약+링크). 예외를 내지 않는다."""
    if past_as_of:
        return {"ok": False, "note": f"과거 시점({past_as_of}) 질문이라 웹 검색을 쓰지 않음"}
    pv = provider()
    if pv == "naver":
        return _naver(question or query)
    if pv == "google":
        return _google(query, investor)
    return {"ok": False, "note": "웹 검색 꺼짐"}


def render(w: dict, dev: bool = False) -> str:
    """답 아래에 붙일 칸. 실패면 개발 모드에서만 이유를 보인다."""
    if not w:
        return ""
    if not w.get("ok"):
        msg = w.get("error") or w.get("note")
        return f"\n\n[최근 시황 참고(웹 검색)] {msg}" if dev and msg else ""
    if w.get("provider") == "naver":
        L = ["", "", f"[최근 뉴스(네이버 뉴스 검색: {w['query']}) — 제목과 링크를 그대로 보여 드려요. 팀 데이터가 아니며 위 분석에 쓰지 않았어요]"]
        L += [f"- {it['date']} {it['title']}: {it['url']}".replace("-  ", "- ") for it in w["items"]]
        return "\n".join(L)
    L = ["", "", "[최근 시황 참고(웹 검색) — 팀 데이터가 아니며 위 분석·기준 판단에 쓰지 않았어요]", w["summary"], "링크:"]
    L += [f"- {s['title']}: {s['url']}" for s in w["sources"]]
    return "\n".join(L)


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else "요즘 한국 증시에서 주목받는 테마"
    w = search(q)
    print(w if not w.get("ok") else render(w))
