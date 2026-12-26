"""주간 '대가들의 논쟁' 만들기: 이번 주 뉴스 이슈 1개 → 6인 입장 → 반박 → 정리 → content/debate/<주차>/ 에 저장.

    python -X utf8 scripts/debate/run_debate.py                       이번 주 이슈를 뉴스에서 자동으로 고름
    python -X utf8 scripts/debate/run_debate.py --topic "기준금리 동결"   이슈를 직접 정함(기사는 그 이슈로 검색해 붙임)
    python -X utf8 scripts/debate/run_debate.py --pick-only           이슈만 고르고 멈춤(Gemini 1회, 논쟁 전에 확인용)
    python -X utf8 scripts/debate/run_debate.py --issue content/debate/2026-W50/issue.json   고른 이슈 파일로 논쟁만
    python -X utf8 scripts/debate/run_debate.py --approve 2026-W50     사람이 확인한 뒤 게시 승인(status → approved)
    python -X utf8 scripts/debate/run_debate.py --report 2026-W50      이미 만든 결과의 품질 리포트만 다시 봄(Gemini 안 씀)
    python -X utf8 scripts/debate/run_debate.py --set-baseline 2026-W50   잘 나온 결과를 비교 기준본으로 저장

결과: issue.json(고른 이슈), debate_api.json(백엔드 전달용, docs/debate_api.md), debate.json(내부 기록 포함 전체),
debate.md(글), index.html(미리보기 페이지), quality.txt(품질 리포트, 기준본과 비교). 같은 주차에 다시 돌리면 덮어쓰고 status는 다시 draft가 된다.
Gemini 약 14회(무료 한도 하루 500회). 키: GEMINI_API_KEY, NAVER_CLIENT_ID·NAVER_CLIENT_SECRET.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import debate  # noqa: E402
import debate_page  # noqa: E402
import debate_report  # noqa: E402
import news_topics  # noqa: E402
import paths as P  # noqa: E402


BASELINE = P.EVAL_DIR / "debate" / "baseline.json"  # 예전에 잘 나온 debate_api.json(프롬프트를 바꿀 때 비교 기준)


def _load(f: Path):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def history(out: Path) -> list:
    """이번 주차를 뺀 최근 주차들의 issue.json(겹치는 이슈 확인용)."""
    root = out.parent
    weeks = sorted([p for p in root.glob("*/issue.json") if p.parent.name != out.name and p.parent.name < out.name],
                   key=lambda p: p.parent.name)[-debate_report.HISTORY_WEEKS:]
    res = []
    for p in weeks:
        try:
            res.append({**json.loads(p.read_text(encoding="utf-8")), "_week": p.parent.name})
        except (OSError, ValueError):
            pass
    return res


def write_report(out: Path) -> dict:
    """out 폴더의 debate_api.json(+debate.json)으로 품질 리포트를 만들어 출력하고 quality.txt로 저장한다."""
    api = _load(out / "debate_api.json")
    if api is None:
        raise SystemExit(f"{out / 'debate_api.json'}가 없습니다.")
    base = _load(BASELINE)
    r = debate_report.report(api, run=_load(out / "debate.json"), baseline=base, history=history(out))
    txt = debate_report.render(r) + ("" if base else f"\n(기준본 없음: 잘 나온 주차를 --set-baseline <주차>로 저장하면 다음부터 비교)")
    (out / "quality.txt").write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return r


def main():
    ap = argparse.ArgumentParser(description="대가들의 논쟁(주간) 만들기")
    ap.add_argument("--topic", help="이슈를 직접 정함")
    ap.add_argument("--question", help="--topic과 함께: 논쟁 질문 문장")
    ap.add_argument("--stocks", default="", help="--topic과 함께: 관련 종목 이름(쉼표로, 최대 2개)")
    ap.add_argument("--issue", help="이미 고른 issue.json으로 논쟁만 만듦")
    ap.add_argument("--pick-only", action="store_true", help="이슈만 고르고 저장")
    ap.add_argument("--investors", default=",".join(debate.ORDER), help="참여자(기본 6인 모두)")
    ap.add_argument("--date", help="주차 기준 날짜 YYYY-MM-DD(기본 오늘)")
    ap.add_argument("--out", help="저장 폴더(기본 content/debate/<주차>)")
    ap.add_argument("--approve", metavar="주차", help="그 주차 debate_api.json을 게시 승인(예: 2026-W50)")
    ap.add_argument("--report", metavar="주차", help="그 주차 결과의 품질 리포트만 다시 만듦(Gemini 안 씀)")
    ap.add_argument("--set-baseline", metavar="주차", help="그 주차 debate_api.json을 비교 기준본으로 저장")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    log = None if a.quiet else (lambda m: print(m, file=sys.stderr, flush=True))
    if a.report or a.set_baseline:
        wk = a.report or a.set_baseline
        out = Path(a.out) if a.out else P.CONTENT_DIR / "debate" / wk
        if a.set_baseline:
            api = _load(out / "debate_api.json")
            if api is None:
                raise SystemExit(f"{out / 'debate_api.json'}가 없습니다.")
            BASELINE.parent.mkdir(parents=True, exist_ok=True)
            BASELINE.write_text(json.dumps(api, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"기준본 저장: {BASELINE} ({wk}, {api['issue']['title']})")
        else:
            write_report(out)
        return
    if a.approve:
        f = (Path(a.out) if a.out else P.CONTENT_DIR / "debate" / a.approve) / "debate_api.json"
        if not f.exists():
            raise SystemExit(f"{f}가 없습니다. 먼저 논쟁을 만드세요.")
        api = debate.approve(json.loads(f.read_text(encoding="utf-8")))
        errs = debate.check_api(api)
        if errs:
            raise SystemExit("형식 검사 실패라 승인하지 않았습니다:\n- " + "\n- ".join(errs[:10]))
        f.write_text(json.dumps(api, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"승인: {f} (status=approved, {api['approved_at']})")
        return
    today = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    out = Path(a.out) if a.out else P.CONTENT_DIR / "debate" / debate.week_id(today)
    out.mkdir(parents=True, exist_ok=True)

    if a.issue:
        issue = json.loads(Path(a.issue).read_text(encoding="utf-8"))
        issue["question"] = news_topics.safe_question(issue.get("question", ""), issue["title"])  # 손으로 고친 파일도 한 번 더 확인
    elif a.topic:
        issue = news_topics.manual(a.topic, a.question, today=today, log=log,
                                   stocks=[s.strip() for s in a.stocks.split(",") if s.strip()])
    else:
        issue = news_topics.pick(news_topics.collect(today=today, log=log), log=log)
    (out / "issue.json").write_text(json.dumps(issue, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"이슈: {issue['title']}\n질문: {issue['question']}\n관련 종목: "
          + (", ".join(s["name"] for s in issue["stocks"]) or "없음") + f"\n저장: {out / 'issue.json'}")
    print("이슈 체크:\n" + debate_report.render_issue(debate_report.issue_checks(issue, history(out))))
    if a.pick_only:
        return

    invs = [x.strip() for x in a.investors.split(",") if x.strip() in debate.ORDER]
    d = debate.run(issue, investors=invs, log=log, today=today)
    (out / "debate.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    api = debate.to_api(d)
    errs = debate.check_api(api)  # 형식이 틀린 파일은 백엔드로 나가지 않게 저장하지 않는다(debate.json은 원인 확인용으로 남김)
    if errs:
        raise SystemExit("debate_api.json 형식 검사 실패(data/config/debate_api.schema.json), 저장하지 않음:\n- "
                         + "\n- ".join(errs[:10]) + f"\n원인 확인: {out / 'debate.json'}")
    (out / "debate_api.json").write_text(json.dumps(api, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "debate.md").write_text(debate.to_markdown(d), encoding="utf-8")
    (out / "index.html").write_text(debate_page.render(d), encoding="utf-8")
    print(f"완료: {out / 'index.html'} 미리보기, {out / 'debate_api.json'} 전달용(status=draft) (Gemini {d['usage']['calls']}회, {d['seconds']}초, "
          + ("검사 모두 통과" if d["all_checks_passed"] else "일부 발언에서 문제 문장을 뺌: debate.json의 problems 확인") + ")")
    print()
    write_report(out)
    print(f"\n확인 후 게시 승인: run_debate.py --approve {out.name}")


if __name__ == "__main__":
    main()
