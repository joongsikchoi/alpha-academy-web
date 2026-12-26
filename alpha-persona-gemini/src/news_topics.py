"""'대가들의 논쟁'용 이번 주 이슈 고르기: 네이버 뉴스 제목을 모아 Gemini가 가장 많이 다뤄진 투자 이슈 1개를 고른다.

네이버 검색 API에는 '많이 본 뉴스' 순위가 없다. 그래서 시장 전반 검색어(SEEDS)마다 관련도순·최신순 기사를 모으고,
지난 7일 기사만 남겨 제목을 중복 없이 Gemini에 보낸다. Gemini는 같은 사건을 다룬 기사 번호를 묶어 가장 큰 묶음을 고르고,
코드는 그 묶음의 기사 수(coverage)가 MIN_COVERAGE보다 적으면 거절한다(한두 기사짜리 이슈를 '이번 주 이슈'로 쓰지 않게).

요약·논쟁 질문은 기사 '제목'만 근거로 쓴다(본문은 받지 않음). 요약에 제목에 없는 숫자가 들어가면 그 문장을 뺀다.
키: NAVER_CLIENT_ID·NAVER_CLIENT_SECRET(web_search.py와 같은 키·같은 주소 규칙), GEMINI_API_KEY.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks  # noqa: E402
import method_tools as M  # noqa: E402
import web_search  # noqa: E402

# 시장 전반 검색어. 특정 종목 이름은 넣지 않는다(종목 홍보성 기사가 이슈로 뽑히지 않게).
SEEDS = ["증시", "코스피", "코스닥", "금리", "환율", "반도체", "미국 증시", "유가", "수출", "외국인 투자자"]
DAYS = 7
MAX_TITLES = 220          # Gemini에 보낼 제목 수 상한(프롬프트 길이)
MIN_COVERAGE = 4          # 고른 이슈를 다룬 기사가 이보다 적으면 실패로 본다
QUESTION_MAX = 60         # 논쟁 질문 길이 상한(글자)
# 앞날(가격·지수·추세)을 묻는 질문. 2026-12-10 첫 실행에서 "반도체 상승세를 꺾을 변수가 될지"가 나왔다
PREDICTIVE_Q = re.compile(r"꺾|오를|오르|내릴|떨어질|상승할|하락할|상승세|하락세|반등할|급등|급락|전망|될지|될까|올까|갈까|"
                          r"이어질|지속될|계속될|향후|앞으로|목표|사야|팔아|살까|팔까|매수|매도|기회일까|타이밍")

PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "이슈 이름, 25자 이내 명사형"},
        "summary": {"type": "string", "description": "무슨 일이 있었는지 2~3문장. 기사 제목에 있는 사실만"},
        "question": {"type": "string", "description": "투자자들이 의견이 갈릴 만한 논쟁 질문 한 문장(권유·예측을 묻지 않음)"},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "related_stocks": {"type": "array", "items": {"type": "string"}, "description": "제목에 이름이 나온 한국 상장사(최대 2개)"},
        "article_ids": {"type": "array", "items": {"type": "integer"}, "description": "이 이슈를 다룬 기사 번호 전부"},
    },
    "required": ["title", "summary", "question", "keywords", "related_stocks", "article_ids"],
}

PICK_SYSTEM = """너는 한국 개인 투자자용 주간 콘텐츠 '대가들의 논쟁'의 편집자다. 아래 [기사 제목]은 지난 7일 경제 뉴스다.
할 일: 같은 사건·주제를 다룬 기사끼리 묶고, 기사 수가 가장 많은 묶음 하나를 이번 주 이슈로 고른다.
고를 때 지킬 것:
- 시장 전반이나 업종 전체에 영향을 주는 이슈(금리·환율·수출·정책·업황·대형 기업 실적 등)를 고른다. 한 종목의 주가 급등락, 테마주, 광고성 기사는 고르지 않는다.
- 투자 철학이 다른 사람들 사이에서 해석이 갈릴 수 있는 이슈면 더 좋다.
- summary는 제목에 적힌 사실만 쓴다. 제목에 없는 숫자·원인·전망을 만들지 않는다. '매수'·'매도' 대신 '사들임'·'팔아치움'처럼 쓴다.
- question은 "~을 어떻게 봐야 할까?"처럼 해석을 묻는 한 문장(60자 이내)으로 쓴다. 사라·팔라, 오를까·내릴까, 꺾일까·이어질까처럼 앞날을 묻지 않는다.
- related_stocks는 그 묶음 제목에 이름이 직접 나온 한국 상장사만, 최대 2개. 없으면 빈 배열.
- article_ids에는 그 묶음에 속한 기사 번호를 빠짐없이 넣는다.
JSON 하나로만 답한다."""


def _hdr_url() -> tuple[str, dict]:
    cid, sec = web_search._naver_keys()
    if not (cid and sec):
        raise RuntimeError("NAVER_CLIENT_ID·NAVER_CLIENT_SECRET 환경 변수가 없습니다(.env.example 참고).")
    if os.environ.get("NAVER_API_LEGACY") == "1":
        return web_search.NAVER_LEGACY, {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}
    return web_search.NAVER_HUB, {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec}


def _fetch(query: str, sort: str, get=requests.get) -> list[dict]:
    url, hdr = _hdr_url()
    r = get(url, headers=hdr, params={"query": query, "display": 100, "sort": sort}, timeout=10)
    if r.status_code != 200:
        raise RuntimeError(f"네이버 뉴스 검색 오류(HTTP {r.status_code}, 검색어 {query})")
    out = []
    for it in r.json().get("items") or []:
        try:
            d = email.utils.parsedate_to_datetime(it.get("pubDate", "")).date().isoformat()
        except (TypeError, ValueError):
            continue
        out.append({"title": web_search._clean(it.get("title")), "date": d,
                    "url": it.get("originallink") or it.get("link"), "seed": query})
    return out


def _norm_title(t: str) -> str:
    return re.sub(r"[\W_]+", "", re.sub(r"\[[^\]]*\]|\([^)]*\)", "", t))[:40]


def collect(today: dt.date | None = None, days: int = DAYS, seeds=SEEDS, get=requests.get, log=None) -> list[dict]:
    """지난 days일(오늘 포함) 기사 제목을 검색어별로 모아 중복을 지운다. 최신순으로 돌려준다."""
    today = today or dt.date.today()
    cut = (today - dt.timedelta(days=days - 1)).isoformat()
    seen, arts = set(), []
    for q in seeds:
        for sort in ("sim", "date"):
            try:
                items = _fetch(q, sort, get=get)
            except (requests.RequestException, RuntimeError) as e:
                if log:
                    log(f"  [뉴스] {q}/{sort} 실패: {e}")
                continue
            for a in items:
                k = _norm_title(a["title"])
                if a["date"] < cut or a["date"] > today.isoformat() or not k or k in seen:
                    continue
                seen.add(k)
                arts.append(a)
            time.sleep(0.1)
    arts.sort(key=lambda a: a["date"], reverse=True)
    if log:
        log(f"  [뉴스] 검색어 {len(seeds)}개, {cut}~{today.isoformat()} 기사 {len(arts)}건(중복 제거)")
    return arts


def _spread(arts: list[dict], n: int) -> list[dict]:
    """제목이 너무 많으면 검색어별로 고르게 n개를 남긴다(한 검색어가 프롬프트를 다 차지하지 않게)."""
    if len(arts) <= n:
        return arts
    by: dict[str, list[dict]] = {}
    for a in arts:
        by.setdefault(a["seed"], []).append(a)
    out, i = [], 0
    while len(out) < n:
        added = False
        for lst in by.values():
            if i < len(lst) and len(out) < n:
                out.append(lst[i])
                added = True
        if not added:
            break
        i += 1
    return out


def _resolve_stocks(names: list[str]) -> list[dict]:
    import tools as T
    out = []
    for nm in names[:2]:
        rs = T.resolve_stock(nm)
        if rs and rs["code"] not in {s["code"] for s in out}:
            out.append({"code": rs["code"], "name": rs["name"]})
    return out


def _clean_summary(summary: str, pool: str) -> str:
    """요약에서 제목에 없는 숫자가 든 문장과 금지 표현 문장을 뺀다."""
    s = M.sanitize(summary.strip())
    keep = []
    for sent in re.split(r"(?<=[.!?。])\s+", s):
        if not sent.strip():
            continue
        if checks.SA.numbers_ok(sent, pool) or checks.forbidden_hits(sent)[0]:
            continue
        keep.append(sent.strip())
    return " ".join(keep)


def pick(arts: list[dict], post=None, log=None) -> dict:
    """기사 목록에서 이번 주 이슈 1개를 고른다. post: Gemini 호출 함수(테스트에서 바꿔치기)."""
    if post is None:
        from chat import _post as post
    import chat as _chat
    sent = _spread(arts, MAX_TITLES)
    if len(sent) < MIN_COVERAGE:
        raise RuntimeError(f"지난 {DAYS}일 기사가 {len(sent)}건뿐이라 이슈를 고를 수 없습니다.")
    lines = [f"{i}. ({a['date']}) {a['title']}" for i, a in enumerate(sent)]
    _chat.STAGE["name"] = "이슈 고르기"
    resp = post({"model": "", "temperature": 0.2, "max_tokens": 1500, "reasoning_effort": "none",
                 "messages": [{"role": "system", "content": PICK_SYSTEM},
                              {"role": "user", "content": "[기사 제목]\n" + "\n".join(lines)}],
                 "response_format": {"type": "json_schema", "json_schema": {"name": "weekly_issue", "schema": PICK_SCHEMA}}})
    raw = (resp["choices"][0]["message"].get("content") or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    j = json.loads(raw)
    ids = sorted({i for i in j.get("article_ids") or [] if isinstance(i, int) and 0 <= i < len(sent)})
    if len(ids) < MIN_COVERAGE:
        raise RuntimeError(f"고른 이슈 '{j.get('title')}'를 다룬 기사가 {len(ids)}건뿐입니다(최소 {MIN_COVERAGE}건).")
    picked = [sent[i] for i in ids]
    pool = "\n".join(a["title"] for a in picked)
    issue = build_issue(j["title"], j["summary"], j["question"], picked, j.get("keywords") or [],
                        j.get("related_stocks") or [], pool)
    issue["source"] = {"mode": "auto", "titles_seen": len(arts), "titles_sent": len(sent), "coverage": len(ids)}
    if log:
        log(f"  [이슈] {issue['title']} (기사 {len(ids)}건 / {len(sent)}건 중)")
    return issue


def safe_question(question: str, title: str) -> str:
    """예측형이거나 너무 길거나 금지 표현이 든 질문은 '<이슈>, 투자자는 어떻게 봐야 할까?'로 바꾼다."""
    q = M.sanitize((question or "").strip())
    if not q or len(q) > QUESTION_MAX or PREDICTIVE_Q.search(q) or checks.forbidden_hits(q)[0]:
        return f"{title.strip()}, 투자자는 어떻게 봐야 할까?"
    return q


def build_issue(title: str, summary: str, question: str, articles: list[dict], keywords: list[str],
                stock_names: list[str], pool: str | None = None) -> dict:
    pool = pool if pool is not None else "\n".join(a["title"] for a in articles)
    arts = sorted(articles, key=lambda a: a["date"], reverse=True)
    title = M.sanitize(title.strip())
    return {"title": title, "summary": _clean_summary(summary, pool + "\n" + title),
            "question": safe_question(question, title), "keywords": keywords[:6],
            "stocks": _resolve_stocks(stock_names),
            "articles": [{"title": a["title"], "date": a["date"], "url": a["url"]} for a in arts[:8]],
            "coverage": len(articles)}


def manual(topic: str, question: str | None = None, today: dt.date | None = None, get=requests.get,
           stocks: list[str] | None = None, log=None) -> dict:
    """사람이 이슈를 정했을 때: 그 이슈로 지난 7일 기사를 찾아 붙인다(요약은 기사 제목을 이어 쓴 문장)."""
    arts = collect(today=today, seeds=[topic], get=get, log=log)
    if not arts and log:
        log(f"  [뉴스] '{topic}' 기사를 찾지 못했습니다. 이슈 이름만으로 진행합니다.")
    summary = " ".join(f"{a['title']}." for a in arts[:2])
    q = question or f"{topic}, 투자자는 어떻게 봐야 할까?"
    issue = build_issue(topic, summary, q, arts, [topic], stocks or [])
    issue["source"] = {"mode": "manual", "titles_seen": len(arts), "coverage": len(arts)}
    return issue


if __name__ == "__main__":
    a = collect(log=print)
    print(json.dumps(pick(a, log=print), ensure_ascii=False, indent=1))
