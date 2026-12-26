"""'대가들의 논쟁' 자동 생성 (EC2 batch, 주 1회). alpha-persona-gemini 의 논쟁 생성기(v1.5)를 그대로 쓴다.

  python batch/make_debate.py               # 끝난 주의 논쟁이 없을 때만 1편 만든다. 여러 번 실행해도 안전
  python batch/make_debate.py --issue-only  # 요청·저장 없이 이번 이슈(시장 사실)만 출력

alpha-debate 이미지 안에서만 돈다(pandas와 논쟁 생성기가 들어 있다. docker/Dockerfile.debate).
이슈 고르는 순서 (뉴스 기사는 저작권 조건 때문에 쓰지 않는다. 2026-12-13 결정)
  1. NAVER_CLIENT_ID·NAVER_CLIENT_SECRET(NAVER API Hub 키)이 있으면 지난 7일 뉴스
  2. 한 주 DART 공시를 주제(주주환원·자금 조달·대형 계약·합병·지배구조·실적)로 묶어, 시가총액 상위 200개사가
     가장 많이 참여한 주제(대형사 3곳 이상, 지난주와 같은 주제는 피함)
  3. 그것도 약하면 한 주 시장 사실(지수·업종 움직임)
.env 설정 (둘 다 기본은 꺼짐)
  DEBATE_AI=1 + GEMINI_API_KEY   논쟁을 자동으로 만든다(Gemini 약 14~20번) → 검수 대기
  DEBATE_AUTO_PUBLISH=1          자동 검사를 통과한 논쟁은 사람 승인 없이 바로 게시
"""
import argparse
import os
import sys
from datetime import date, timedelta
from statistics import median

from common import job
from sqlalchemy import func, select
from weekly import publish, target_day, week_id

import re

from app.models import AiContent, DailyPrice, Disclosure, IndexDaily, Stock, StockMetric
from app.policy import check_item
from app.services.ingest import Loader, debate_from_api

# 공시 주제: (주제 이름, 공시 제목에 들어가는 말, 논쟁 제목 앞말, 논쟁 질문). 질문은 해석을 묻고 앞날·매매를 묻지 않는다
THEMES = [
    ("주주환원", ("주식소각결정", "자기주식취득결정", "자기주식취득신탁계약체결결정", "현금ㆍ현물배당결정"),
     "자사주 소각·배당 공시", "회사가 번 돈을 주주에게 돌려줄 때, 투자자는 무엇을 확인해야 할까?"),
    ("자금 조달", ("유상증자결정", "전환사채권발행결정", "신주인수권부사채권발행결정", "교환사채권발행결정"),
     "유상증자·전환사채 발행 공시", "회사가 새로 돈을 모을 때, 기존 주주는 무엇을 따져 봐야 할까?"),
    ("대형 계약", ("단일판매ㆍ공급계약체결",),
     "대규모 공급계약 공시", "큰 계약 소식이 나왔을 때, 투자자는 무엇을 함께 봐야 할까?"),
    ("합병·인수", ("회사합병결정", "회사분할결정", "회사분할합병결정", "주식교환ㆍ이전결정", "타법인주식및출자증권취득결정",
                 "영업양수결정", "영업양도결정"),
     "합병·분할·인수 공시", "회사가 합치거나 나뉘거나 다른 회사를 살 때, 투자자는 무엇을 기준으로 봐야 할까?"),
    ("지배구조", ("최대주주변경", "대표이사변경"),
     "최대주주·대표이사 변경 공시", "회사의 주인이나 경영자가 바뀔 때, 투자자는 무엇을 확인해야 할까?"),
    ("실적", ("영업(잠정)실적", "매출액또는손익구조"),
     "실적 발표 공시", "실적 발표가 몰린 주에, 투자자는 숫자의 어떤 면을 봐야 할까?"),
]
BIG_N = 200       # 대형사 = 시가총액 상위 몇 개
MIN_BIG = 3       # 주제에 참여한 대형사가 이보다 적으면 공시 주제를 쓰지 않는다
INDEX_MOVE = 3.0  # 코스피가 한 주에 이만큼(%) 움직였으면 지수를, 아니면 업종 차이를 이슈로 삼는다


def market_issue(db, day: date, last_title: str = "") -> dict:
    """한 주 시장 사실로 만든 이슈. 숫자는 모두 DB에서 계산한 값이고 원인·전망은 쓰지 않는다."""
    monday = day - timedelta(days=day.weekday())
    prev = db.scalar(select(func.max(IndexDaily.date)).where(IndexDaily.index_code == "KOSPI", IndexDaily.date < monday))
    if prev is None:
        raise RuntimeError("지난주 지수가 없어 이슈를 만들 수 없습니다")
    close = {(r.index_code, r.date): r.close for r in db.scalars(select(IndexDaily).where(IndexDaily.date.in_((prev, day))))}
    move = {k: (close[k, day] / close[k, prev] - 1) * 100 for k in ("KOSPI", "KOSDAQ") if (k, day) in close and (k, prev) in close}
    ko = {"KOSPI": "코스피", "KOSDAQ": "코스닥"}
    way = lambda v: "올랐다" if v > 0 else "내렸다" if v < 0 else "제자리였다"  # noqa: E731
    idx = " ".join(f"{ko[k]}는 {close[k, prev]:,.2f}에서 {close[k, day]:,.2f}로 {abs(v):.1f}% {way(v)}.".replace("코스닥는", "코스닥은")
                   for k, v in move.items())
    px = {d: dict(db.execute(select(DailyPrice.code, DailyPrice.close).where(DailyPrice.date == d, DailyPrice.close > 0)).all())
          for d in (prev, day)}
    sec: dict[str, list] = {}
    for code, s in db.execute(select(Stock.code, Stock.sector).where(Stock.sector.is_not(None), Stock.sector != "기타")):
        if code in px[prev] and code in px[day]:
            sec.setdefault(s, []).append((px[day][code] / px[prev][code] - 1) * 100)
    rank = sorted(((median(v), k, len(v)) for k, v in sec.items() if len(v) >= 10), reverse=True)
    secs = ""
    if len(rank) >= 2:
        (a, an, ac), (b, bn, bc) = rank[0], rank[-1]
        secs = (f" 업종별 중간값은 {an}({ac}종목)이 {a:+.1f}%로 가장 높았고 {bn}({bc}종목)이 {b:+.1f}%로 가장 낮았다.")
    k = move.get("KOSPI", 0.0)
    if len(rank) < 2 or (abs(k) >= INDEX_MOVE and not last_title.startswith("코스피 한 주")):
        title = f"코스피 한 주 {abs(k):.1f}% {'상승' if k > 0 else '하락'}"
        question = f"지수가 한 주에 크게 {'올랐' if k > 0 else '내렸'}을 때, 투자자는 무엇부터 확인해야 할까?"
    else:
        title = f"업종마다 갈린 한 주: {rank[0][1]}와 {rank[-1][1]}"
        question = "업종마다 흐름이 갈릴 때, 투자자는 무엇을 기준으로 봐야 할까?"
    return {"title": title, "summary": f"{prev} 종가와 {day} 종가를 비교하면 {idx}{secs}", "question": question,
            "keywords": [], "stocks": [], "coverage": 0, "source": {"mode": "market"},
            "articles": [{"title": f"네이버 금융 코스피 일별 시세 {prev}~{day}", "date": str(day),
                          "url": "https://finance.naver.com/sise/sise_index.naver?code=KOSPI"}]}


def _kind(title: str) -> str:
    t = re.sub(r"^\[[^\]]*\]\s*", "", title)  # [기재정정] 같은 머리말
    m = re.match(r"주요사항보고서\s*\((.*?)\)", t)
    return re.sub(r"\s", "", m.group(1) if m else t)


LABEL = {"주식소각결정": "자사주 소각", "자기주식취득결정": "자사주 취득", "자기주식취득신탁계약체결결정": "자사주 신탁",
         "현금ㆍ현물배당결정": "배당", "유상증자결정": "유상증자", "전환사채권발행결정": "전환사채",
         "신주인수권부사채권발행결정": "신주인수권부사채", "교환사채권발행결정": "교환사채", "단일판매ㆍ공급계약체결": "공급계약",
         "회사합병결정": "합병", "회사분할결정": "분할", "회사분할합병결정": "분할합병", "주식교환ㆍ이전결정": "주식교환",
         "타법인주식및출자증권취득결정": "타법인 지분 취득", "영업양수결정": "영업 양수", "영업양도결정": "영업 양도",
         "최대주주변경": "최대주주 변경", "대표이사변경": "대표이사 변경", "영업(잠정)실적": "잠정 실적",
         "매출액또는손익구조": "손익 구조 변동"}


def _ga(word: str) -> str:
    """조사 이/가. 끝 글자가 한글이 아니면(영문·숫자) 읽는 법을 몰라 '이(가)'로 쓴다."""
    c = word[-1:]
    if "가" <= c <= "힣":
        return word + ("이" if (ord(c) - 0xAC00) % 28 else "가")
    return word + "이(가)"


def _big_codes(db, day: date) -> list[str]:
    mdate = db.scalar(select(func.max(StockMetric.date)).where(StockMetric.date <= day))
    if mdate is None:
        return []
    return list(db.scalars(select(StockMetric.code).where(StockMetric.date == mdate, StockMetric.marcap > 0)
                           .order_by(StockMetric.marcap.desc()).limit(BIG_N)))


def disclosure_issue(db, day: date, last_title: str = "") -> dict | None:
    """한 주(월~금) DART 공시를 주제별로 묶어 대형사가 가장 많이 참여한 주제를 이슈로 만든다. 약하면 None.
    숫자·회사 이름은 모두 DB 공시에서 센 값이고, 원인·전망은 쓰지 않는다. 관련 자료는 DART 원문 링크."""
    monday = day - timedelta(days=day.weekday())
    rows = db.execute(select(Disclosure.code, Disclosure.corp_name, Disclosure.title, Disclosure.rcept_date, Disclosure.url)
                      .where(Disclosure.rcept_date >= monday, Disclosure.rcept_date <= day)).all()
    if not rows:
        return None
    rank = {c: i for i, c in enumerate(_big_codes(db, day))}
    best = None
    for name, keys, head, question in THEMES:
        hits = [r for r in rows if any(k in _kind(r.title) for k in keys)]
        big = sorted({r.code for r in hits if r.code in rank}, key=rank.get)
        if len(big) < MIN_BIG or last_title.startswith(head):
            continue
        score = (len(big), len(hits))
        if best is None or score > best[0]:
            best = (score, name, keys, head, question, hits, big)
    if best is None:
        return None
    (_, nhits), name, keys, head, question, hits, big = best
    names = {r.code: r.corp_name for r in hits}
    by_kind: dict[str, int] = {}
    for r in hits:
        k = next(k for k in keys if k in _kind(r.title))
        by_kind[k] = by_kind.get(k, 0) + 1
    kinds = ", ".join(f"{LABEL.get(k, k)} {n}건"
                      for k, n in sorted(by_kind.items(), key=lambda x: -x[1]))
    shown = [names[c] for c in big[:5]]
    summary = (f"{monday.month}월 {monday.day}일부터 {day.month}월 {day.day}일까지 DART에 올라온 {name} 관련 공시는 "
               f"{nhits}건({kinds})이다. 시가총액 상위 {BIG_N}개 회사 가운데 {len(big)}곳이 포함됐고, "
               f"{_ga(', '.join(shown) + (' 등' if len(big) > len(shown) else ''))} 공시했다.")
    first = {}
    for r in sorted(hits, key=lambda r: r.rcept_date):
        if r.code in big[:6] and r.code not in first:
            first[r.code] = r
    arts = [{"title": f"{r.corp_name} · {re.sub(r'^\[[^\]]*\]\s*', '', r.title)}", "date": str(r.rcept_date), "url": r.url}
            for r in sorted(first.values(), key=lambda r: rank[r.code])]
    return {"title": f"{head} {nhits}건, 대형사 {len(big)}곳", "summary": summary, "question": question,
            "keywords": [name] + [LABEL.get(k, k) for k in sorted(by_kind, key=lambda k: -by_kind[k])][:4],
            "stocks": [{"code": c, "name": names[c]} for c in big[:2]], "coverage": nhits,
            "source": {"mode": "dart", "theme": name}, "articles": arts}


def pick_issue(db, day: date, log) -> dict:
    if os.environ.get("NAVER_CLIENT_ID") and os.environ.get("NAVER_CLIENT_SECRET"):
        import news_topics
        try:
            return news_topics.pick(news_topics.collect(log=log), log=log)
        except Exception as e:  # 뉴스가 안 되면 시장 사실로
            log(f"뉴스 이슈 실패({type(e).__name__}: {str(e)[:150]}) → 한 주 시장 사실로 진행")
    last = db.scalar(select(AiContent).where(AiContent.kind == "debate").order_by(AiContent.as_of.desc()).limit(1))
    last_title = (last.payload.get("title") or "") if last else ""
    try:
        issue = disclosure_issue(db, day, last_title)
    except Exception as e:  # noqa: BLE001  공시 주제가 안 되면 시장 사실로
        log(f"공시 이슈 실패({type(e).__name__}: {str(e)[:150]}) → 한 주 시장 사실로 진행")
        issue = None
    return issue or market_issue(db, day, last_title)


def complete(api: dict) -> str:
    """사람이 안 보고 내보내도 될 만큼 내용이 갖춰졌는지. 빈 문자열이면 통과."""
    short = [o["name"] for o in api["opinions"] if len(o["body"]) < 80 or not o["headline"]]
    if len(api["opinions"]) != 6 or short:
        return f"의견이 짧거나 빠짐 {short}"
    if any(len(t["body"]) < 40 for m in api["matchups"] for t in m["turns"]) or len(api["matchups"]) != 3:
        return "반박이 짧거나 빠짐"
    s = api["summary"]
    return "" if s.get("headline") and s.get("disagree") and s.get("settle") else "정리가 빠짐"


def make(db, auto: bool, today: date | None = None, log=print, run=None) -> tuple[str | None, str]:
    """반환: (만든 주차 또는 None, 설명). run은 시험할 때 바꿔 끼우는 논쟁 생성 함수."""
    day = target_day(db, today)
    if day is None:
        return None, "시장 자료 없음"
    week, key = week_id(day), f"debate-{week_id(day)}"
    if db.scalar(select(AiContent.id).where(AiContent.kind == "debate", AiContent.item_key == key)):
        return None, f"{week} 논쟁이 이미 있음"
    issue = pick_issue(db, day, log)
    log(f"이슈: {issue['title']} / {issue['question']}")
    for attempt in (1, 2):  # 자동 검사에 걸리거나 내용이 빠지면 한 번 더 새로 만든다(Gemini 약 13번 더)
        api = (run or generate)(issue, day, log)
        flagged = check_item("debate", debate_from_api(api))["status"] != "pass"
        why = complete(api)
        if not (flagged or why) or attempt == 2:
            break
        log(f"다시 만듦: {'자동 검사에 걸림' if flagged else why}")
    ld = Loader(db, f"handoff/weekly/{day}_{key}")
    ld.put("debate", debate_from_api(api), item_key=key)
    db.flush()
    row = db.scalar(select(AiContent).where(AiContent.kind == "debate", AiContent.item_key == key))
    live = auto and not why and publish(row)
    if why:
        row.review_note = f"자동 게시 안 함: {why}"
    db.commit()
    return week, f"{week} '{issue['title']}' " + ("게시" if live else f"검수 대기(검사 {row.check_status}{', ' + why if why else ''})")


def generate(issue: dict, day: date, log) -> dict:
    import debate
    import debate_report
    # 종목 자료는 생성기 안의 예전 시세 묶음이라 쓰지 않는다. 원칙·거시·공시 자료와 이슈의 사실만으로 쓴다
    d = debate.run(issue | {"stocks": []}, log=log, today=day)
    api = debate.to_api(d)
    api["issue"]["related_stocks"] = [{"code": s["code"], "name": s["name"]} for s in issue.get("stocks") or []]
    errs = debate.check_api(api)
    if errs:
        raise RuntimeError("논쟁 형식 검사 실패: " + "; ".join(errs[:5]))
    log(debate_report.render(debate_report.report(api, run=d)))
    log(f"Gemini {d['usage']['calls']}번, {d['seconds']}초")
    return api


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue-only", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(os.environ.get("DEBATE_HOME", "/persona"), "src"))
    if a.issue_only:
        from app.db import SessionLocal
        with SessionLocal() as db:
            day = target_day(db)
            print(week_id(day), pick_issue(db, day, print))
        return
    if os.environ.get("DEBATE_AI") != "1" or not os.environ.get("GEMINI_API_KEY"):
        print("논쟁 자동 생성 꺼짐 (.env 에 DEBATE_AI=1, GEMINI_API_KEY 필요)")
        return
    with job("make_debate") as (db, run):
        week, msg = make(db, os.environ.get("DEBATE_AUTO_PUBLISH") == "1")
        run.row_count, run.message = int(week is not None), msg
        print(msg)


if __name__ == "__main__":
    main()
