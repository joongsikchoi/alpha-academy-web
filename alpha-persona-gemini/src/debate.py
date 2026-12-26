"""'대가들의 논쟁': 이번 주 뉴스 이슈 1개를 6인 페르소나가 각자 기준으로 해석하고 서로 반박한다.

흐름(이슈 1개당 Gemini 약 14회: 이슈 고르기 1 + 입장 6 + 반박 6 + 정리 1, 검사 실패 시 재작성 1회씩 추가)
  1) 이슈: news_topics.pick(자동) 또는 news_topics.manual(사람이 정함)
  2) 자료: 페르소나마다 bot.gather(LLM 도구 선택 없이 코드가 정한 도구만) → bot.build_turn으로 줄인 조회 결과
           원칙(get_principles)은 모두, 달리오는 거시 국면, 관련 종목이 있으면 재무·충족표·패턴, RAG가 켜져 있으면 원문 검색
  3) 1라운드 입장: 입장 표시(기회 쪽/위험 쪽/중립/판단 보류) + 한 줄 + 본문 3~5문장
  4) 짝짓기: 입장 차이가 큰 두 사람끼리(같으면 투자 스타일이 먼 쪽) 3쌍 → 2라운드에서 서로 한 번씩 반박
  5) 정리: 합의점·쟁점·판단을 가를 자료
검사: 챗봇과 같은 금지 표현 검사(checks.forbidden_hits)와 숫자 검사(조회 결과·이슈 제목에 없는 숫자 금지).
      실패하면 고칠 점을 알려 한 번 다시 쓰고, 그래도 남으면 문제 문장만 뺀다.
말투: 챗봇 규칙과 같이 인물 본인처럼 말하지 않고 "버핏의 방식으로 보면"처럼 3인칭으로 쓴다(실제 인물 발언으로 오해되지 않게).
"""
from __future__ import annotations

import datetime as dt
import itertools
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bot  # noqa: E402
import checks  # noqa: E402
import method_tools as M  # noqa: E402

ORDER = ["buffett", "burry", "wood", "dalio", "asness", "dennis"]
# 결과를 만든 코드·프롬프트 버전. 프롬프트나 검사를 바꾸면 올린다(결과 파일·품질 리포트에 남음).
# 1.3 입장 프롬프트(이슈가 기준에 닿는 곳) · 1.4 입장·본문 검사, 같이 본 점, 내부 문서 이름 · 1.5 입장 불일치 남으면 중립, 품질 리포트·이슈 체크
GENERATOR_VERSION = "1.5"

STANCES = ["기회 쪽", "위험 쪽", "중립", "판단 보류"]
STANCE_VALUE = {"기회 쪽": 1, "위험 쪽": -1, "중립": 0, "판단 보류": 0}
# 입장이 같을 때 짝을 고르는 기준: 투자 스타일이 먼 쌍일수록 큼(가치 vs 성장, 거시 vs 추세 등)
STYLE_GAP = {frozenset(p): v for p, v in {
    ("buffett", "wood"): 3, ("burry", "wood"): 3, ("dalio", "dennis"): 2, ("buffett", "dennis"): 2,
    ("asness", "wood"): 2, ("burry", "dennis"): 2, ("dalio", "wood"): 1, ("asness", "buffett"): 1,
    ("asness", "dalio"): 1, ("burry", "dalio"): 1, ("asness", "dennis"): 1,
}.items()}

DEBATE_RULES = """[이번 글에서 지킬 것]
- 당신은 주간 콘텐츠 '대가들의 논쟁'에서 {inv}의 투자 방식을 대변하는 해설자입니다. {short} 본인처럼 1인칭으로 말하지 않고 "{short}의 방식으로 보면"처럼 씁니다.
- 이슈를 {short}의 판단 순서와 원칙으로 해석합니다. 다른 대가들과 구별되는 {short}만의 관점이 드러나야 합니다.
- 숫자는 아래 [이슈]와 [조회 결과]에 있는 값만 그대로 씁니다. 새로 계산하거나 기억에 의존한 숫자는 쓰지 않습니다.
- 사라·팔라는 권유, 목표가, 앞으로의 주가·지수·금리 예측, 비중 제시는 하지 않습니다. '매수'·'매도'라는 낱말도 쓰지 않습니다.
- '담을 기회', '비중을 늘릴', '사 모을', '지금이 적기'처럼 행동을 부추기는 말도 쓰지 않습니다. 입장이 '기회 쪽'이어도 "이 방식에서는 긍정적으로 해석할 근거가 있다"처럼 해석으로만 씁니다.
- 고객 화면입니다. 도구·함수 이름, 파일, '팀 데이터'·'조회 결과' 같은 내부 표현, 문서 ID는 쓰지 않습니다. 근거는 "1996년 버크셔 주주서한"처럼 자연스럽게 밝힙니다.
- 출처는 주주서한·책·인터뷰처럼 원래 자료 이름으로만 밝힙니다. '…관점 요약', '…전략 요약', '…에 대한 ○○의 입장'처럼 정리 문서의 제목이나 '요약에서 보듯'이라는 표현은 쓰지 않습니다.
- 뉴스는 제목만 알고 있습니다. 제목에 없는 사건의 원인이나 세부 내용을 짐작해 쓰지 않습니다.
- 존댓말, 쉬운 말로 씁니다. ROE·PER 같은 용어는 처음 한 번 괄호로 뜻을 붙입니다."""

STANCE_SCHEMA = {
    "type": "object",
    "properties": {
        "stance": {"type": "string", "enum": STANCES},
        "one_line": {"type": "string", "description": "입장을 담은 한 문장, 40자 이내"},
        "body": {"type": "string", "description": "3~5문장. 판단 순서의 어느 단계로 이 이슈를 보는지, 근거 원칙과 자료"},
    },
    "required": ["stance", "one_line", "body"],
}
TEXT_SCHEMA = {"type": "object", "properties": {"body": {"type": "string"}}, "required": ["body"]}
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "논쟁 구도를 담은 제목 한 줄, 35자 이내"},
        "agree": {"type": "array", "items": {"type": "string"},
                  "description": "대가들이 이 이슈를 두고 같이 내린 해석 1~2개(누가 같이 봤는지 이름이나 '모두'를 밝힘). 뉴스 사실 자체는 넣지 않음"},
        "disagree": {"type": "array", "items": {"type": "string"}, "description": "갈린 지점 2~3개, 누가 어느 쪽인지"},
        "settle": {"type": "array", "items": {"type": "string"}, "description": "앞으로 확인하면 판단이 갈릴 자료 1~3개(예측 아님)"},
    },
    "required": ["headline", "agree", "disagree", "settle"],
}
SUMMARY_SYSTEM = """너는 주간 콘텐츠 '대가들의 논쟁'의 진행자다. 아래 발언만 근거로 논쟁을 정리한다.
- 발언에 없는 주장·숫자를 더하지 않는다. 누가 어느 쪽인지 이름(버핏·버리·우드·달리오·애스니스·데니스)으로 밝힌다.
- 권유·예측을 하지 않고, '매수'·'매도'·'담을 기회'·'비중 확대' 같은 행동 권유 낱말을 쓰지 않는다. settle은 '무엇을 확인하면 누구의 해석이 맞는지 가려지는지'로 쓴다.
- agree에는 대가들이 이 이슈를 두고 공통으로 내린 해석만 쓴다(예: '버핏·애스니스 모두 금리보다 기업 체력과 가격을 먼저 봄'). '연준이 금리를 올렸다'처럼 뉴스에 나온 사실을 되풀이하지 않는다. 공통 해석이 없으면 빈 목록으로 둔다.
- 존댓말 대신 간결한 명사형·평서형 문장을 쓴다. JSON 하나로만 답한다."""


def name(inv: str) -> str:
    return M.SHORT_KO[inv]


def issue_text(issue: dict) -> str:
    L = [f"이슈: {issue['title']}", f"요약: {issue.get('summary') or '(요약 없음)'}", f"논쟁 질문: {issue['question']}"]
    if issue.get("stocks"):
        L.append("관련 종목: " + ", ".join(f"{s['name']}({s['code']})" for s in issue["stocks"]))
    if issue.get("articles"):
        L.append("관련 기사 제목:\n" + "\n".join(f"- ({a['date']}) {a['title']}" for a in issue["articles"]))
    return "\n".join(L)


# ---------------------------------------------------------------- 자료
def evidence(inv: str, issue: dict, as_of: str = bot.TODAY, log=None) -> dict:
    """페르소나 하나의 조회 결과(줄인 것). Gemini를 부르지 않는다(rag_search는 켜져 있을 때만, 팀원 서버)."""
    q = f"{issue['title']}: {issue['question']}"
    stocks = list(issue.get("stocks") or [])
    concept = not stocks
    calls, _ = bot.gather(inv, q, as_of=as_of, llm_rounds=0, stocks=stocks, concept=concept, log=log)
    bt = bot.build_turn(inv, q, calls, concept=concept)
    data = "\n\n".join(f"### {s['name']}\n{t}" for s, t in zip(bt["shown"], bt["tool_texts"]))
    return {"data": data.replace("earnings_yield", "per_check"), "tool_texts": bt["tool_texts"],
            "tools": [c["name"] for c in calls]}


# ---------------------------------------------------------------- LLM 호출 + 검사
def _json(resp) -> dict:
    raw = (resp["choices"][0]["message"].get("content") or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", bot._strip_think(raw))
    return json.loads(raw)


# 챗봇 금지 표현(checks)에 없는, 행동 권유로 읽히는 말. 2026-12-10 첫 실행에서 우드 발언의
# "혁신 기업을 담을 좋은 기회", "비중을 늘릴 기회로 삼습니다"가 검사를 통과했다.
ADVICE = re.compile(r"담을|담기\s|담아(?!내)|담는(?!다)|사\s*모을|사들일|사들이|모아\s*갈|비중을\s*(늘|줄|확대|축소|높|낮)|편입할|편입하기|"
                    r"저가\s*매집|싸게\s*살|살\s*(때|만한|기회)|팔\s*(때|만한|기회)|들어갈|진입할|좋은\s*기회|기회로\s*삼|"
                    r"놓치지\s*마|서둘러|지금이\s*(적기|기회)|적기")


def advice_hits(text: str) -> list[str]:
    out = []
    for sent in re.split(r"(?<=[.!?。])\s+", text or ""):
        m = ADVICE.search(sent)
        if m and not checks.SA.NEG.search(sent):
            out.append(f"권유처럼 읽히는 표현('{m.group()}'): {sent.strip()[:50]}")
    return out


# 팀이 정리한 요약 문서 제목이 출처처럼 노출된 것(2026-12-10: "캐시 우드의 '좋은 디플레이션'·연준 비판 관점 요약에서 보듯")
# 2026-12-10 v1.3 실행: "올웨더(All Weather) 전략 요약(Bridgewater…)", "'팩터 타이밍에 대한 애스니스의 입장(2016·2017)'"
INTERNAL_SRC = re.compile(r"(관점|개념|원칙|핵심|전략|입장|방법론|투자법|철학)\s*요약"
                          r"|요약(에서|에 따르면|을 보면|에서 보듯|에서 다루듯|에 나오듯|\s*\()"
                          r"|(관점|입장)\s*(인터뷰|자료|정리|문서)(?!를 보면)"
                          r"|에 대한 \S+의 (입장|견해|관점)['’\"]?\s*\(\s*\d{4}")
# 1라운드 첫 문장이 '이 뉴스는 판단 근거가 아니다'로 비켜 가는 것(2026-12-10 실행에서 6명 모두 이렇게 시작함)
DISMISS = re.compile(r"근거(가|로)?\s*(되지|아니|아닙|될 수 없|삼지)|(기준|대상)(이|으로)?\s*(아니|아닙|될 수 없|삼지)|일희일비|노이즈에 불과|소음(일 뿐|에 불과)")


def problems(text: str, pool: str) -> list[str]:
    bad, _ = checks.forbidden_hits(text)
    bad += advice_hits(text)
    m = INTERNAL_SRC.search(text or "")
    if m:
        bad.append(f"정리 문서 제목을 출처처럼 씀('{m.group()}'): 원래 자료 이름(주주서한·책·인터뷰)으로 밝히거나 출처 없이 쓰기")
    stray = checks.SA.numbers_ok(text, pool)
    return bad + ([f"자료에 없는 숫자: {', '.join(sorted(set(stray))[:8])}"] if stray else [])


def scrub(text: str, pool: str) -> str:
    """두 번 써도 남은 문제 문장만 뺀다(bot.free_answer와 같은 방식)."""
    text, _ = checks.strip_negated(text)
    text = bot._drop_sentences(text, checks.SA.numbers_ok(text, pool))
    out = []  # 발언은 한 문단이라 줄 단위가 아니라 문장 단위로 뺀다
    for ln in text.split("\n"):
        kept = [p for p in re.split(r"(?<=[.!?。])\s+", ln)
                if p.strip() and not checks.forbidden_hits(p)[0] and not advice_hits(p) and not INTERNAL_SRC.search(p)]
        if kept or not ln.strip():
            out.append(" ".join(kept))
    return "\n".join(out).strip()


def _dismiss_check(out: dict) -> list[str]:
    """1라운드: 한 줄이나 본문 첫 문장이 '뉴스는 판단 근거가 아니다'면 다시 쓰게 한다(지우지는 않음)."""
    first = re.split(r"(?<=[.!?。])\s+", (out.get("body") or "").strip())[0]
    if DISMISS.search(out.get("one_line") or "") or DISMISS.search(first):
        return ["한 줄·첫 문장이 '이 뉴스는 판단 근거가 아니다'로 비켜 감: 이 이슈가 판단 기준의 어디에 어떻게 닿는지부터 쓰기"]
    return []


# 입장은 기회/위험인데 본문은 '하던 대로 유지·타이밍 안 잡음'이 중심인 것(2026-12-10 애스니스: 기회 쪽 + "타이밍 잡지 말고 팩터 유지")
HOLD = re.compile(r"타이밍[을를]?\s*(잡|맞추|노리)지|타이밍[을를]?\s*(시도하|재)지|(타이밍|시점)\s*(판단|선택)[을를]?\s*(하지 않|피하)"
                  r"|(그대로|꾸준히|변함없이)\s*(유지|지키|따르)|(바꿀|바꿔야 할|조정할)\s*(이유|필요)[가는]\s*(없|크지 않)"
                  r"|하던 대로|기존\s*(전략|원칙|규칙|포트폴리오)[을를]?\s*(유지|지키|고수)")


def _stance_check(out: dict) -> list[str]:
    """1라운드: '기회 쪽'·'위험 쪽'인데 한 줄·본문이 '바꿀 것 없이 유지'라면 입장과 본문을 맞추게 한다."""
    st = out.get("stance")
    if st not in ("기회 쪽", "위험 쪽"):
        return []
    m = HOLD.search((out.get("one_line") or "") + " " + (out.get("body") or ""))
    if m:
        return [f"입장은 '{st}'인데 글의 중심이 '{m.group()}'(하던 대로 유지)임: 이 방식에서 이슈가 실제로 긍정·우려 근거가 되는지 "
                f"분명히 쓰거나, 아니라면 stance를 '중립'(또는 자료가 없으면 '판단 보류')로 고르기"]
    return []


def _opening_check(out: dict) -> list[str]:
    return _dismiss_check(out) + _stance_check(out)


def _fact_words(text: str) -> set:
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text or "")}


AGREE_WHO = re.compile(r"모두|모두가|공통|대부분|다수|함께|같이|여섯|대가")


def _agree_check(issue: dict):
    """정리의 agree가 대가들의 공통 해석이 아니라 뉴스 사실을 되풀이하면 다시 쓰게 한다."""
    fact = _fact_words(issue.get("title", "") + " " + issue.get("summary", ""))
    names = [name(i) for i in ORDER]

    def check(out: dict) -> list[str]:
        bad = []
        for a in out.get("agree") or []:
            a = str(a)
            who = AGREE_WHO.search(a) or any(n in a for n in names)
            words = _fact_words(a)
            overlap = len(words & fact) / max(len(words), 1)
            if not who or overlap >= 0.6:
                bad.append(f"agree '{a[:40]}'는 공통 해석이 아니라 뉴스 사실에 가까움: 누가 어떤 해석을 같이 했는지로 쓰거나 빼기")
        return bad
    return check


def _ask(post, system: str, user: str, schema: dict, schema_name: str, fields: list[str], pool: str,
         stage: str, log=None, temperature: float = 0.6, extra_check=None) -> dict:
    """JSON으로 쓰게 하고 fields 문자열을 검사한다. 실패하면 고칠 점을 붙여 한 번 다시 쓴다."""
    import chat as _chat
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    out, probs = {}, []
    for i in range(2):
        _chat.STAGE["name"] = stage + ("" if i == 0 else " 재작성")
        t0 = time.time()
        resp = post({"model": "", "messages": msgs, "temperature": temperature, "max_tokens": 1200,
                     "reasoning_effort": "none",
                     "response_format": {"type": "json_schema", "json_schema": {"name": schema_name, "schema": schema}}})
        try:
            out = _json(resp)
        except (json.JSONDecodeError, KeyError, TypeError):
            out, probs = {}, ["JSON 형식 오류"]
        else:
            probs = []
            for f in fields:
                v = out.get(f)
                for s in (v if isinstance(v, list) else [v or ""]):
                    probs += problems(M.sanitize(str(s)), pool)
            if extra_check and i == 0:  # 형식 권고는 첫 시도에서만 다시 쓰게 한다(두 번째에도 남으면 그대로 둠)
                probs += extra_check(out)
        if log:
            log(f"  [{stage} {i + 1}, {time.time() - t0:.1f}초] " + ("통과" if not probs else "실패: " + " | ".join(probs[:4])))
        if not probs:
            break
        msgs = [msgs[0], {"role": "user", "content": user + "\n\n[직전 글에서 고칠 것]\n- " + "\n- ".join(probs)
                          + "\n숫자는 주어진 자료에 있는 값만 쓰고, 권유·예측·'매수'·'매도'는 쓰지 마세요."}]
    for f in fields:  # 남은 문제는 문장째 뺀다
        v = out.get(f)
        if isinstance(v, list):
            out[f] = [x for x in (scrub(M.sanitize(str(s)), pool) for s in v) if x]
        elif v is not None:
            out[f] = scrub(M.sanitize(str(v)), pool)
    out["_ok"] = not probs
    out["_problems"] = probs
    return out


def system_for(inv: str) -> str:
    return (M.persona_prompts()[inv]["system"] + "\n\n" + DEBATE_RULES.format(inv=M.INVESTOR_KO[inv], short=name(inv))
            + f"\n- {name(inv)}의 판단 순서: {M.steps_line(inv)}")


# ---------------------------------------------------------------- 라운드
def opening(inv: str, issue: dict, ev: dict, post, log=None) -> dict:
    user = (f"[이슈]\n{issue_text(issue)}\n\n[조회 결과]\n{ev['data'] or '(조회한 자료 없음)'}\n\n"
            f"[요청] 이 이슈를 {name(inv)}의 방식으로 해석해 1라운드 입장을 쓰세요.\n"
            f"- 이 이슈가 {name(inv)}의 판단 순서에서 어느 단계·기준에 닿는지 구체적으로 짚으세요"
            f"(예: 금리라면 할인율과 가치평가, 부채 부담, 성장 기대, 가격 추세 중 무엇에 어떻게 닿는지).\n"
            f"- '이런 뉴스는 판단 근거가 아니다'로 시작하거나 그 말로 끝내지 마세요. 뉴스 자체로 판단하지 않는 방식이라도, "
            f"이 이슈가 그 기준에서 무엇을 바꾸거나 무엇을 다시 확인하게 만드는지 쓰세요.\n"
            f"- [조회 결과]에 이 이슈와 관련된 자료(거시 국면, 기준 충족표, 재무 수치 등)가 있으면 하나 이상 근거로 쓰세요.\n"
            f"- stance는 이 이슈를 {name(inv)}의 기준으로 볼 때 장기 투자자에게 '기회 쪽'(긍정적으로 해석할 근거가 더 큼)인지 "
            f"'위험 쪽'(우려할 근거가 더 큼)인지입니다. '중립'은 양쪽 근거가 실제로 비슷할 때만, '판단 보류'는 판단에 필요한 자료가 없을 때만 고르세요.\n"
            f"- stance와 본문이 맞아야 합니다. '기회 쪽'·'위험 쪽'이면 그렇게 보는 근거를 본문에 분명히 쓰세요.")
    pool = ev["data"] + "\n" + issue_text(issue)
    r = _ask(post, system_for(inv), user, STANCE_SCHEMA, "opening", ["one_line", "body"], pool, f"입장 {name(inv)}", log,
             extra_check=_opening_check)
    stance = r.get("stance") if r.get("stance") in STANCES else "판단 보류"
    probs = list(r["_problems"])
    if _stance_check({**r, "stance": stance}):  # 다시 써도 '기회/위험 + 하던 대로 유지'면 입장을 글에 맞춘다
        probs.append(f"입장 '{stance}'이 본문('하던 대로 유지')과 맞지 않아 '중립'으로 바꿈")
        stance = "중립"
    return {"investor": inv, "name": name(inv), "name_full": M.INVESTOR_KO[inv], "stance": stance,
            "one_line": r.get("one_line", ""), "body": r.get("body", ""), "ok": r["_ok"], "problems": probs,
            "tools": ev["tools"]}


def pair_up(openings: list[dict]) -> list[tuple[str, str]]:
    """입장 차이(×10) + 스타일 차이가 가장 큰 짝 묶음. 사람 수가 홀수면 한 명은 반박 없이 남는다."""
    invs = [o["investor"] for o in openings]
    sv = {o["investor"]: STANCE_VALUE[o["stance"]] for o in openings}

    def matchings(xs):
        if len(xs) < 2:
            yield []
            return
        a = xs[0]
        for i in range(1, len(xs)):
            rest = xs[1:i] + xs[i + 1:]
            for m in matchings(rest):
                yield [(a, xs[i])] + m
        if len(xs) % 2:  # 홀수면 a가 빠지는 경우도
            yield from matchings(xs[1:])

    def score(m):
        return sum(abs(sv[a] - sv[b]) * 10 + STYLE_GAP.get(frozenset((a, b)), 0) for a, b in m)

    best = max(matchings(invs), key=lambda m: (len(m), score(m)))
    return [tuple(sorted(p, key=ORDER.index)) for p in best]


def rebuttal(inv: str, other: dict, mine: dict, issue: dict, ev: dict, post, prior: dict | None = None, log=None) -> dict:
    o = name(other["investor"])
    user = (f"[이슈]\n{issue_text(issue)}\n\n[조회 결과]\n{ev['data'] or '(조회한 자료 없음)'}\n\n"
            f"[{name(inv)} 쪽 1라운드 입장: {mine['stance']}]\n{mine['one_line']}\n{mine['body']}\n\n"
            f"[{o} 쪽 1라운드 입장: {other['stance']}]\n{other['one_line']}\n{other['body']}\n\n"
            + (f"[{o} 쪽이 방금 {name(inv)} 쪽에 한 반박]\n{prior['body']}\n\n" if prior else "")
            + f"[요청] 2라운드 반박입니다. 이번 이슈({issue['title']})를 {o} 쪽이 해석한 방식 중 어느 부분이 {name(inv)}의 기준으로는 "
            f"받아들이기 어려운지 2~4문장으로 쓰세요. 두 방식이 이 이슈를 다르게 읽는 지점을 짚고, 이슈와 상관없는 투자 철학 전반의 "
            f"우열 논쟁으로 넘어가지 마세요. "
            f"상대 주장을 먼저 한 문장으로 공정하게 요약한 뒤, {name(inv)}의 원칙이나 자료로 반박하세요. "
            f"인정할 점이 있으면 한 번 인정해도 됩니다. 결과는 body 하나에 씁니다.")
    pool = "\n".join([ev["data"], issue_text(issue), mine["body"], other["body"], other["one_line"], (prior or {}).get("body", "")])
    r = _ask(post, system_for(inv), user, TEXT_SCHEMA, "rebuttal", ["body"], pool, f"반박 {name(inv)}→{o}", log)
    return {"investor": inv, "name": name(inv), "target": other["investor"], "target_name": o,
            "body": r.get("body", ""), "ok": r["_ok"], "problems": r["_problems"]}


def summarize(issue: dict, openings: list[dict], rebuttals: list[dict], post, log=None) -> dict:
    talk = "\n\n".join(f"[{o['name']} 1라운드, {o['stance']}] {o['one_line']} {o['body']}" for o in openings)
    talk += "\n\n" + "\n\n".join(f"[{r['name']} → {r['target_name']} 반박] {r['body']}" for r in rebuttals)
    user = f"[이슈]\n{issue_text(issue)}\n\n[발언]\n{talk}"
    r = _ask(post, SUMMARY_SYSTEM, user, SUMMARY_SCHEMA, "summary", ["headline", "agree", "disagree", "settle"],
             user, "정리", log, temperature=0.3, extra_check=_agree_check(issue))
    chk = _agree_check(issue)  # 다시 써도 뉴스 사실이면 그 항목만 뺀다
    r["agree"] = [a for a in (r.get("agree") or []) if not chk({"agree": [a]})]
    return {k: r.get(k, [] if k != "headline" else "") for k in ("headline", "agree", "disagree", "settle")} | {"ok": r["_ok"]}


def week_id(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def run(issue: dict, investors: list[str] | None = None, post=None, log=None, as_of: str = bot.TODAY,
        today: dt.date | None = None) -> dict:
    """이슈 하나로 논쟁 전체를 만든다. post: Gemini 호출 함수(테스트에서 바꿔치기)."""
    import chat as _chat
    post = post or _chat._post
    today = today or dt.date.today()
    invs = [i for i in ORDER if i in (investors or ORDER)]
    t0 = time.time()
    evs = {}
    for inv in invs:
        if log:
            log(f"[자료] {name(inv)}")
        evs[inv] = evidence(inv, issue, as_of=as_of, log=log)
    ops = []
    for inv in invs:
        ops.append(opening(inv, issue, evs[inv], post, log))
    by = {o["investor"]: o for o in ops}
    pairs = pair_up(ops)
    rbs = []
    for a, b in pairs:
        ra = rebuttal(a, by[b], by[a], issue, evs[a], post, log=log)
        rb = rebuttal(b, by[a], by[b], issue, evs[b], post, prior=ra, log=log)
        rbs += [ra, rb]
    summ = summarize(issue, ops, rbs, post, log)
    return {
        "format": "masters-debate/v1", "generator_version": GENERATOR_VERSION, "week": week_id(today), "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "data_as_of": as_of, "model": _chat.MODEL, "issue": issue, "openings": ops, "pairs": [list(p) for p in pairs],
        "rebuttals": rbs, "summary": summ,
        "disclaimer": ("이 콘텐츠는 각 투자자의 공개된 원칙과 자료를 바탕으로 AI가 재구성한 해석이며, 실제 인물의 발언이나 의견이 아닙니다. "
                       + M.template()["fixed_disclaimer"]),
        "all_checks_passed": all(o["ok"] for o in ops) and all(r["ok"] for r in rbs) and summ["ok"],
        "seconds": round(time.time() - t0, 1),
        "usage": dict(_chat.USAGE),
    }


def to_markdown(d: dict) -> str:
    iss = d["issue"]
    L = [f"# 대가들의 논쟁 ({d['week']}): {iss['title']}", "", f"**{d['summary'].get('headline') or iss['question']}**", "",
         iss.get("summary") or "", "", f"> 논쟁 질문: {iss['question']}", ""]
    if iss.get("articles"):
        L += ["관련 기사:"] + [f"- {a['date']} [{a['title']}]({a['url']})" for a in iss["articles"]] + [""]
    L += ["## 1라운드: 각자의 해석", ""]
    for o in d["openings"]:
        L += [f"### {o['name']} · {o['stance']}", f"**{o['one_line']}**", "", o["body"], ""]
    L += ["## 2라운드: 반박", ""]
    for r in d["rebuttals"]:
        L += [f"**{r['name']} → {r['target_name']}**: {r['body']}", ""]
    s = d["summary"]
    L += ["## 정리", ""]
    for title, key in (("같이 본 점", "agree"), ("갈린 점", "disagree"), ("판단을 가를 자료", "settle")):
        if s.get(key):
            L += [f"**{title}**"] + [f"- {x}" for x in s[key]] + [""]
    L += ["---", f"※ {d['disclaimer']}", f"자료 기준일 {d['data_as_of']} · 생성 {d['generated_at']}"]
    return "\n".join(L).strip() + "\n"


# ---------------------------------------------------------------- 백엔드 전달용(docs/debate_api.md가 형식 설명서)
API_SCHEMA_VERSION = "1.1"  # 1.1: generator_version 추가(선택 필드)
STYLE = {"buffett": "가치·해자", "burry": "역발상·안전마진", "wood": "혁신·성장", "dalio": "거시·사이클",
         "asness": "팩터·퀀트", "dennis": "추세·규칙"}
STANCE_CODE = {"기회 쪽": "opportunity", "위험 쪽": "risk", "중립": "neutral", "판단 보류": "withhold"}


def to_api(d: dict) -> dict:
    """debate.run 결과에서 내부 필드(사용 도구·검사 기록·호출 수)를 빼고 백엔드에 넘길 형식으로 바꾼다.
    status는 항상 'draft'로 시작한다. 사람이 확인한 뒤 run_debate.py --approve로 'approved'가 된다."""
    iss = d["issue"]
    return {
        "schema_version": API_SCHEMA_VERSION,
        "id": f"debate-{d['week']}",
        "week": d["week"],
        "status": "draft",
        "approved_at": None,
        "generated_at": d["generated_at"],
        "generator_version": d.get("generator_version", ""),
        "data_as_of": d["data_as_of"],
        "issue": {
            "title": iss["title"], "summary": iss.get("summary") or "", "question": iss["question"],
            "related_stocks": [{"code": s["code"], "name": s["name"]} for s in iss.get("stocks") or []],
            "articles": [{"title": a["title"], "date": a["date"], "url": a["url"]} for a in iss.get("articles") or []],
        },
        "stance_labels": [{"code": STANCE_CODE[s], "label": s} for s in STANCES],
        "opinions": [{"persona_id": o["investor"], "name": o["name"], "name_full": o["name_full"],
                      "style": STYLE.get(o["investor"], ""), "stance": STANCE_CODE[o["stance"]], "stance_label": o["stance"],
                      "headline": o["one_line"], "body": o["body"]} for o in d["openings"]],
        "matchups": [{"personas": list(p), "turns": [
            {"from": r["investor"], "to": r["target"], "body": r["body"]}
            for r in d["rebuttals"] if {r["investor"], r["target"]} == set(p)]} for p in d["pairs"]],
        "summary": {k: d["summary"].get(k) for k in ("headline", "agree", "disagree", "settle")},
        "disclaimer": d["disclaimer"],
    }


def approve(api: dict, when: dt.datetime | None = None) -> dict:
    return {**api, "status": "approved", "approved_at": (when or dt.datetime.now()).isoformat(timespec="seconds")}


def check_api(api: dict) -> list[str]:
    """백엔드와 약속한 형식(data/config/debate_api.schema.json)에 맞는지. 문제 목록(빈 목록이면 통과)."""
    import paths as P
    import schema_check
    sch = schema_check.load(P.DEBATE_API_SCHEMA)
    errs = schema_check.errors(api, sch)
    # 같은 앞자리(1.x)는 서로 호환: 1.1은 1.0에 선택 필드만 더함(docs/debate_api.md)
    if not errs and str(api.get("schema_version", "")).split(".")[0] != API_SCHEMA_VERSION.split(".")[0]:
        errs.append(f"schema_version {api.get('schema_version')}의 앞자리가 {API_SCHEMA_VERSION}과 다름")
    return errs
