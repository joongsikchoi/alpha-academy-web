"""'대가들의 논쟁' 흐름 시험(Gemini·네이버를 부르지 않음: 가짜 응답으로 바꿔치기).

    python -X utf8 -m pytest tests/test_debate.py -q
"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("GEMINI_API_KEY", "test-only")
os.environ.setdefault("PERSONA_QA_LOG", "0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import debate  # noqa: E402
import debate_page  # noqa: E402
import news_topics  # noqa: E402

TODAY = dt.date(2026, 12, 9)
STANCE = {"buffett": "중립", "burry": "위험 쪽", "wood": "기회 쪽", "dalio": "위험 쪽", "asness": "판단 보류", "dennis": "기회 쪽"}


def _resp(obj):
    return {"choices": [{"message": {"content": json.dumps(obj, ensure_ascii=False)}}], "usage": {}}


class FakeGemini:
    """response_format 이름으로 단계를 알아보고 그럴듯한 JSON을 돌려준다. bad_first: 첫 입장에 금지어·없는 숫자를 넣음."""

    def __init__(self, bad_first=("burry",)):
        self.calls = []
        self.bad_first = set(bad_first)

    def __call__(self, body):
        self.calls.append(body)
        kind = body["response_format"]["json_schema"]["name"]
        sysm = body["messages"][0]["content"]
        m = re.search(r"페르소나 ID: (\w+)", sysm)
        inv = m.group(1) if m else ""
        retry = "[직전 글에서 고칠 것]" in body["messages"][-1]["content"]
        if kind == "weekly_issue":
            return _resp({"title": "한국은행 기준금리 동결", "summary": "한국은행이 기준금리를 2.50%로 동결했다. 외국인 매도가 이어졌다.",
                          "question": "금리 동결, 투자자는 어떻게 봐야 할까?", "keywords": ["금리"],
                          "related_stocks": ["삼성전자"], "article_ids": [0, 1, 2, 3, 4]})
        if kind == "opening":
            body_txt = f"{debate.name(inv)}의 방식으로 보면 이 이슈는 판단 순서의 첫 단계에서 봅니다."
            if inv in self.bad_first and not retry:
                body_txt += " 지금이 매수 기회이고 PER은 7.77배입니다."
            return _resp({"stance": STANCE[inv], "one_line": f"{debate.name(inv)} 쪽 한 줄", "body": body_txt})
        if kind == "rebuttal":
            tgt = re.findall(r"\[(\S+) 쪽 1라운드 입장", body["messages"][-1]["content"])[-1]
            return _resp({"body": f"{tgt} 쪽은 성장에 무게를 둡니다. 그러나 {debate.name(inv)}의 기준에서는 다르게 봅니다."})
        if kind == "summary":
            return _resp({"headline": "동결을 두고 갈린 해석", "agree": ["모두 금리 수준보다 기업 체력을 먼저 봄"],
                          "disagree": ["우드·데니스는 기회 쪽, 버리·달리오는 위험 쪽"], "settle": ["다음 분기 실적"]})
        raise AssertionError(kind)


class FakeResp:
    def __init__(self, items):
        self.status_code = 200
        self._items = items

    def json(self):
        return {"items": self._items}


def fake_get(url, headers=None, params=None, timeout=None):
    q = params["query"]
    items = []
    for i in range(6):
        d = dt.datetime(2026, 12, 8 - i, 9, 0, tzinfo=dt.timezone.utc)
        items.append({"title": f"<b>{q}</b> 관련 기사 {i} 한국은행 금리 동결", "pubDate": email.utils.format_datetime(d),
                      "originallink": f"https://news.example/{q}/{i}", "link": ""})
    items.append({"title": f"{q} 옛 기사", "pubDate": email.utils.format_datetime(dt.datetime(2026, 11, 1, tzinfo=dt.timezone.utc)),
                  "originallink": "https://news.example/old", "link": ""})
    return FakeResp(items)


def test_collect_filters_week_and_dedupes(monkeypatch):
    monkeypatch.setenv("NAVER_CLIENT_ID", "x")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "y")
    arts = news_topics.collect(today=TODAY, seeds=["금리", "환율"], get=fake_get)
    assert arts and all(a["date"] >= "2026-12-03" for a in arts)
    assert len({a["title"] for a in arts}) == len(arts)
    assert "<b>" not in arts[0]["title"]
    # sim·date 두 번 받아도 같은 제목은 한 번
    assert len(arts) == 2 * 6  # 검색어 2개 × 12-03~12-08 기사 6건(11월 기사는 빠짐)


def test_pick_and_summary_cleanup(monkeypatch):
    monkeypatch.setenv("NAVER_CLIENT_ID", "x")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "y")
    arts = news_topics.collect(today=TODAY, seeds=["금리"], get=fake_get)
    issue = news_topics.pick(arts, post=FakeGemini())
    assert issue["title"] == "한국은행 기준금리 동결"
    assert "2.50" not in issue["summary"]           # 제목에 없는 숫자 문장은 빠짐
    assert "매도" not in issue["summary"]             # 금지 표현은 바꾸거나 빠짐
    assert issue["stocks"] and issue["stocks"][0]["code"] == "005930"
    assert issue["coverage"] == 5


def _issue():
    return news_topics.build_issue("한국은행 기준금리 동결", "한국은행이 기준금리를 동결했다.", "금리 동결, 투자자는 어떻게 봐야 할까?",
                                   [{"title": "한국은행 기준금리 동결", "date": "2026-12-08", "url": "https://news.example/1"}],
                                   ["금리"], ["삼성전자"])


def test_pair_up_prefers_opposite_stances():
    ops = [{"investor": k, "stance": v} for k, v in STANCE.items()]
    pairs = debate.pair_up(ops)
    assert len(pairs) == 3 and sorted(x for p in pairs for x in p) == sorted(STANCE)
    for a, b in pairs:
        assert debate.STANCE_VALUE[STANCE[a]] != debate.STANCE_VALUE[STANCE[b]] or {a, b} == {"buffett", "asness"}
    # 홀수면 한 명 남음
    assert len(debate.pair_up(ops[:5])) == 2


def test_full_run_with_fake_llm(tmp_path, monkeypatch):
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")  # 팀원 RAG 서버를 부르지 않음
    fake = FakeGemini()
    d = debate.run(_issue(), post=fake, today=TODAY)
    assert d["week"] == "2026-W50"
    assert [o["investor"] for o in d["openings"]] == debate.ORDER
    assert len(d["rebuttals"]) == 6 and d["summary"]["headline"]
    burry = next(o for o in d["openings"] if o["investor"] == "burry")
    assert burry["ok"] and "매수" not in burry["body"] and "7.77" not in burry["body"]  # 재작성으로 고쳐짐
    assert len(fake.calls) == 6 + 1 + 6 + 1  # 입장 6 + 버리 재작성 1 + 반박 6 + 정리 1
    for c in fake.calls:  # 고객 화면 규칙이 모든 페르소나 호출에 들어감
        if "페르소나 ID" in c["messages"][0]["content"]:
            assert "3인칭" in c["messages"][0]["content"] or "1인칭으로 말하지 않고" in c["messages"][0]["content"]
    dalio_tools = next(o for o in d["openings"] if o["investor"] == "dalio")["tools"]
    assert "macro_regime" in dalio_tools
    html = debate_page.render(d)
    assert "<script" not in html and "대가들의 논쟁" in html and "실제 인물의 발언이나 의견이 아닙니다" in html
    md = debate.to_markdown(d)
    assert "## 2라운드" in md
    (tmp_path / "index.html").write_text(html, encoding="utf-8")


def test_scrub_drops_only_bad_sentences():
    t = debate.scrub("버핏의 방식으로 보면 체력이 중요합니다. 지금 매수하세요. ROE는 12.3%입니다.", "ROE 10.0")
    assert "체력" in t and "매수" not in t and "12.3" not in t


def test_predictive_question_replaced():
    q = "매파적 연준의 추가 금리 인상 예고가 향후 글로벌 증시와 국내 반도체 상승세를 꺾을 변수가 될지 어떻게 봐야 할까?"
    assert news_topics.safe_question(q, "미 연준 금리 인상") == "미 연준 금리 인상, 투자자는 어떻게 봐야 할까?"
    assert news_topics.safe_question("금리 동결, 투자자는 어떻게 봐야 할까?", "x") == "금리 동결, 투자자는 어떻게 봐야 할까?"


def test_advice_phrases_caught_and_retried():
    # 2026-12-10 실제 우드 발언(검사를 통과했던 문장)
    assert debate.advice_hits("금리 인상으로 인한 단기 변동성은 혁신 기업을 담을 좋은 기회입니다.")
    assert debate.advice_hits("5년 투자 시계를 바탕으로 비중을 늘릴 기회로 삼습니다.")
    assert not debate.advice_hits("기존 해자 개념은 파괴적 혁신을 충분히 담아내지 못합니다.")
    assert not debate.advice_hits("비중을 늘리라는 권유는 드리지 않습니다.")
    assert not debate.advice_hits("버핏은 이 이슈를 중립으로 봅니다.")


def test_api_export_and_approve(monkeypatch):
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")
    d = debate.run(_issue(), post=FakeGemini(bad_first=()), today=TODAY)
    api = debate.to_api(d)
    assert api["schema_version"] == "1.1" and api["generator_version"] == debate.GENERATOR_VERSION and api["status"] == "draft" and api["approved_at"] is None
    assert api["id"] == "debate-2026-W50"
    assert [o["persona_id"] for o in api["opinions"]] == debate.ORDER
    assert {o["stance"] for o in api["opinions"]} <= {"opportunity", "risk", "neutral", "withhold"}
    assert len(api["matchups"]) == 3 and all(len(m["turns"]) == 2 for m in api["matchups"])
    s = json.dumps(api, ensure_ascii=False)
    for internal in ('"tools"', '"problems"', '"usage"', '"ok"', '"all_checks_passed"'):
        assert internal not in s
    ok = debate.approve(api)
    assert ok["status"] == "approved" and ok["approved_at"] and api["status"] == "draft"


def test_api_matches_schema(monkeypatch):
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")
    api = debate.to_api(debate.run(_issue(), post=FakeGemini(bad_first=()), today=TODAY))
    assert debate.check_api(api) == []
    assert debate.check_api(debate.approve(api)) == []
    bad = json.loads(json.dumps(api))
    bad["status"] = "published"
    bad["opinions"][0]["stance"] = "buy"
    bad["opinions"][1].pop("body")
    bad["extra"] = 1
    errs = debate.check_api(bad)
    assert any("status" in e for e in errs) and any("stance" in e for e in errs)
    assert any("body" in e for e in errs) and any("extra" in e for e in errs)
    try:  # 백엔드가 쓸 표준 검사기와도 같은 결과인지(설치돼 있을 때만)
        import jsonschema
    except ImportError:
        return
    import paths as P
    sch = json.loads(P.DEBATE_API_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(sch)
    jsonschema.validate(api, sch)
    assert list(jsonschema.Draft202012Validator(sch).iter_errors(bad))


def test_dismissive_opening_and_internal_source_retried(monkeypatch):
    """2026-12-10 실행: 6명 모두 '이 뉴스는 판단 근거가 아니다'로 시작, 요약 문서 제목이 출처로 노출 → 다시 쓰게 함."""
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")

    class Dismissive(FakeGemini):
        def __call__(self, body):
            r = super().__call__(body)
            kind = body["response_format"]["json_schema"]["name"]
            retry = "[직전 글에서 고칠 것]" in body["messages"][-1]["content"]
            if kind == "opening" and not retry:
                j = json.loads(r["choices"][0]["message"]["content"])
                j["body"] = "금리 인상 같은 뉴스는 판단 근거가 되지 않습니다. 우드의 연준 비판 관점 요약에서 보듯 비용 하락이 본질입니다."
                return _resp(j)
            return r

    fake = Dismissive(bad_first=())
    d = debate.run(_issue(), post=fake, today=TODAY)
    assert len([c for c in fake.calls if c["response_format"]["json_schema"]["name"] == "opening"]) == 12  # 6명 모두 재작성
    assert all("판단 근거가 되지" not in o["body"] and "요약" not in o["body"] for o in d["openings"])
    assert debate.scrub("우드의 관점 요약에서 보듯 비용이 내려갑니다. 금리는 할인율에 닿습니다.", "") == "금리는 할인율에 닿습니다."


def test_stance_body_mismatch_and_news_fact_agree_retried(monkeypatch):
    """2026-12-10 v1.3 실행: 애스니스 '기회 쪽' + '타이밍 잡지 말고 유지', agree에 뉴스 사실, '전략 요약' 출처."""
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")

    class Mixed(FakeGemini):
        def __call__(self, body):
            r = super().__call__(body)
            kind = body["response_format"]["json_schema"]["name"]
            retry = "[직전 글에서 고칠 것]" in body["messages"][-1]["content"]
            j = json.loads(r["choices"][0]["message"]["content"])
            if kind == "opening" and "애스니스" in body["messages"][0]["content"] and not retry:
                j["stance"] = "기회 쪽"
                j["body"] = "애스니스의 방식으로 보면 금리 뉴스로 타이밍을 잡지 않고 팩터 노출을 그대로 유지합니다."
                return _resp(j)
            if kind == "opening" and "달리오" in body["messages"][0]["content"] and not retry:
                j["body"] += " 올웨더 전략 요약(Bridgewater)에서처럼 국면을 나눠 봅니다."
                return _resp(j)
            if kind == "summary":
                j["agree"] = ["한국은행이 기준금리를 2.50%로 동결했다", "모두 금리 수준보다 기업 체력을 먼저 봄"]
                if retry:  # 다시 써도 사실 문장이 남는 경우 → 그 항목만 빠져야 함
                    j["agree"] = ["한국은행이 기준금리를 동결", "버핏·애스니스 모두 기업 체력을 먼저 봄"]
                return _resp(j)
            return r

    fake = Mixed(bad_first=())
    d = debate.run(_issue(), post=fake, today=TODAY)
    openings = {o["investor"]: o for o in d["openings"]}
    asks = [c for c in fake.calls if c["response_format"]["json_schema"]["name"] == "opening"]
    assert len(asks) == 8  # 애스니스·달리오만 다시 씀
    assert "전략 요약" not in openings["dalio"]["body"]
    assert d["summary"]["agree"] == ["버핏·애스니스 모두 기업 체력을 먼저 봄"]
    assert debate.INTERNAL_SRC.search("'팩터 타이밍에 대한 애스니스의 입장(2016·2017)'")
    assert not debate.INTERNAL_SRC.search("1996년 버크셔 주주서한에서 버핏은 이렇게 썼습니다.")
    assert debate._stance_check({"stance": "중립", "body": "타이밍을 잡지 않습니다."}) == []
    assert debate._stance_check({"stance": "위험 쪽", "body": "부채 부담이 커집니다."}) == []


def test_quality_report_flags_drift_and_compares_baseline(monkeypatch):
    """2026-12-10: 프롬프트 한 줄이 6명 모두를 '중립, 하던 대로 유지'로 바꿈 → 리포트가 잡아야 함."""
    monkeypatch.setenv("PERSONA_RAG_OFF", "1")
    import debate_report as R
    d = debate.run(_issue(), post=FakeGemini(bad_first=()), today=TODAY)
    base = debate.to_api(d)
    r0 = R.report(base, run=d)
    assert "calls" in r0["generation"] and sum(r0["stances"].values()) == 6
    drift = json.loads(json.dumps(base))
    for o in drift["opinions"]:
        o["stance"], o["stance_label"] = "neutral", "중립"
        o["body"] = "이번 금리 소식으로 방식을 바꾸지 않습니다. 기존의 방식을 그대로 유지합니다."
    drift["summary"]["agree"] = ["한국은행이 기준금리를 동결"]
    r = R.report(drift, baseline=base)
    text = R.render(r)
    assert any("모두 '중립'" in n for n in r["notes"])
    assert any("하던 대로 유지'로 수렴" in w for w in r["warnings"])
    assert any("뉴스 사실" in w for w in r["warnings"])
    assert any("기준본보다 입장이" in w for w in r["warnings"])
    wood = [o for o in r["opinions"] if o["persona_id"] == "wood"][0]
    assert any("방식과 맞지 않는 말" in w for w in wood["warnings"])
    assert any("본문 2문장" in w for w in wood["warnings"])
    assert "기준본 비교" in text and r["baseline"]["same_issue"]


def test_issue_checklist_and_stance_fallback(monkeypatch):
    """이슈 체크리스트(언론사 수·민감 주제·겹침), 재작성 후에도 입장·본문이 안 맞으면 중립, '관점 인터뷰' 문서 이름."""
    import debate_report as R
    iss = {"title": "삼성전자 급락", "summary": "삼성전자 주가가 떨어졌다.", "question": "삼성전자 급락, 투자자는 어떻게 봐야 할까?",
           "keywords": ["삼성전자"], "stocks": [{"code": "005930", "name": "삼성전자"}], "coverage": 5,
           "articles": [{"title": "삼성전자 급락", "url": "https://www.yna.co.kr/a"}, {"title": "전쟁 우려", "url": "https://news.yna.co.kr/b"}]}
    res = {n: ok for n, ok, _ in R.issue_checks(iss, [{"title": "삼성전자 반등", "keywords": ["삼성전자"], "_week": "2026-W49"}])}
    assert res["여러 언론사"] is False and res["시장 전체 이슈"] is False and res["민감 주제"] is False
    assert res["최근 4주와 겹침"] is False and res["기사 수"] is True
    assert {n: ok for n, ok, _ in R.issue_checks({**_issue(), "articles": []})}["민감 주제"] is True
    assert R._host("https://news.sbs.co.kr/x") == "sbs.co.kr" and R._host("https://www.hankyung.com/a") == "hankyung.com"
    assert debate.INTERNAL_SRC.search("'좋은 디플레이션'·연준 비판 관점 인터뷰 및 월간 시황 자료에서")

    monkeypatch.setenv("PERSONA_RAG_OFF", "1")

    class Stubborn(FakeGemini):  # 애스니스가 다시 써도 '기회 쪽 + 그대로 유지'
        def __call__(self, body):
            r = super().__call__(body)
            if body["response_format"]["json_schema"]["name"] == "opening" and "애스니스" in body["messages"][0]["content"]:
                return _resp({"stance": "기회 쪽", "one_line": "애스니스 쪽 한 줄",
                              "body": "애스니스의 방식으로 보면 팩터 노출을 그대로 유지합니다."})
            return r

    d = debate.run(_issue(), post=Stubborn(bad_first=()), today=TODAY)
    a = [o for o in d["openings"] if o["investor"] == "asness"][0]
    assert a["stance"] == "중립" and any("중립'으로 바꿈" in p for p in a["problems"])
    assert d["generator_version"] == debate.GENERATOR_VERSION
