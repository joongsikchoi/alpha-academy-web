"""질문 해석 보강: LLM 구조화 추출 + 종목 사전 확인(entity linking) + 규칙 리졸버 백업.

bot.Conversation.resolve(규칙)와 같은 모양의 dict를 만든다. bot.AGENT["llm_parse"]가 켜졌을 때만 쓰인다(기본 꺼짐).
- LLM: 직전 대화 요약 + 현재 질문 → 짧은 JSON(Gemini response_format json_schema로 형식 강제, thinking 최소, temperature 0)
- 종목 확인: LLM이 뽑은 이름 → tools.resolve_stock → 별칭 사전(data/config/kr_alias.json) → 유사 매칭(difflib, 임계값 이상이고 2등과 차이가 날 때만)
  투자자 이름과 겹치는 이름(예: '레이' = 레이 달리오, 종목 '레이(228670)')은 코드가 질문에 직접 나오지 않으면 종목으로 보지 않는다.
- 백업: 형식 오류·사전 확인 실패·지시 대상 없음·타임아웃·서버 오류면 규칙 결과를 쓴다. 고른 쪽과 이유는 conv.parse_log에 남긴다.
"""
from __future__ import annotations

import difflib
import json
import re
import time
from pathlib import Path

import tools as T

HERE = Path(__file__).resolve().parent
from paths import CONFIG_DIR  # noqa: E402
INTENTS = ["single", "candidates", "compare", "followup", "switch", "same"]
REFERS = ["none", "previous", "pair", "candidate"]
SECTORS = ["IT", "경기소비재", "금융", "부동산", "산업재", "소재", "에너지", "유틸리티", "커뮤니케이션", "필수소비재", "헬스케어"]
INVESTORS = ["buffett", "dalio", "wood", "burry", "asness", "dennis"]
FUZZY_MIN, FUZZY_MARGIN = 0.86, 0.05
TIMEOUT = 30

SCHEMA = {
    "type": "object",
    "properties": {
        "investor": {"type": ["string", "null"], "enum": INVESTORS + [None]},
        "stocks": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "intent": {"type": "string", "enum": INTENTS},
        "refers_to": {"type": "string", "enum": REFERS},
        "candidate_index": {"type": "array", "items": {"type": "integer"}, "maxItems": 3},
        "exclude_previous": {"type": "boolean"},
        "n_candidates": {"type": ["integer", "null"]},
        "sector": {"type": ["string", "null"], "enum": SECTORS + [None]},
        "compare_metric": {"type": ["string", "null"]},
    },
    "required": ["investor", "stocks", "intent", "refers_to", "candidate_index", "exclude_previous", "n_candidates", "sector",
                 "compare_metric"],
}

SYSTEM = """한국 주식 대화의 질문을 해석해 JSON만 출력한다. 설명 금지.
- stocks: 이번 질문에 이름이 직접 나온 회사만(질문에 쓴 그대로). 투자자 이름(버핏·달리오·레이·캐시 우드·버리·애스니스·데니스)은 넣지 않는다. 대명사는 넣지 않는다.
- intent: candidates=후보 N개를 골라 달라는 요청 / compare=두 회사를 견주는 질문(지표 우열 포함) / followup=직전 대상에 대한 추가 질문 / switch=직전과 다른 회사로 넘어감 / single=대화 첫 종목 분석 / same=비교를 요청했는데 두 대상이 같은 회사
- refers_to: 질문이 이름 대신 가리키는 대상. previous=그 회사·거기·아까 등 직전 대상 / pair=두 회사·둘 중·양쪽 / candidate=직전 후보 목록의 N번째 / none=없음
- candidate_index: refers_to가 candidate일 때 번호(1부터, '마지막'은 -1). 아니면 []
- exclude_previous: '말고·빼고·대신'으로 직전 대상을 뺐으면 true
- n_candidates: candidates일 때 개수. sector: 후보 업종이 있으면 목록 중 하나(없으면 null). compare_metric: 비교 지표(ROE·PBR 등, 없으면 null)
예) "그중 마지막 거는 어떤 위험이 있어?" → stocks [], intent followup, refers_to candidate, candidate_index [-1]
예) "A랑 견주면 어디가 ROE가 높아?"(직전 대상 B) → stocks ["A"], intent compare, refers_to previous
예) "두 회사 말고 C는?" → stocks ["C"], intent switch, refers_to none, exclude_previous true
예) "두 회사 가운데 PBR이 낮은 곳은?" → stocks [], intent compare, refers_to pair, compare_metric "PBR"
"""

_ALIAS = None


def _alias():
    global _ALIAS
    if _ALIAS is None:
        d = json.loads((CONFIG_DIR / "kr_alias.json").read_text(encoding="utf-8"))
        al = {}
        for k, v in d["aliases"].items():
            hit = T.resolve_stock(v)
            if hit:
                al[T._norm_name(k)] = hit
        _ALIAS = (al, {inv: {T._norm_name(x) for x in xs} for inv, xs in d["investor_names_by_investor"].items()})
    return _ALIAS


LETTER_KO = {"A": "에이", "B": "비", "C": "씨", "D": "디", "E": "이", "F": "에프", "G": "지", "H": "에이치", "I": "아이", "J": "제이",
             "K": "케이", "L": "엘", "M": "엠", "N": "엔", "O": "오", "P": "피", "Q": "큐", "R": "알", "S": "에스", "T": "티", "U": "유",
             "V": "브이", "W": "더블유", "X": "엑스", "Y": "와이", "Z": "지", "&": "앤"}
SECTOR_RX = re.compile(r"^(?:" + "|".join(SECTORS) + r"|반도체|전자|테크|소프트웨어|인터넷|플랫폼|은행|보험|증권|카드|바이오|제약|의료|식품|음식료|담배|"
                       r"생활용품|자동차|유통|백화점|화장품|의류|호텔|여행|화학|철강|비철|종이|조선|건설|기계|방산|운송|항공|해운|2차전지|배터리|통신|"
                       r"게임|미디어|엔터|전력|가스|정유|리츠)(?:주|업종|업|株|쪽)?$")


def _letters_ko(name: str) -> str | None:
    """영문 약칭의 한글 읽기(HPSP → 에이치피에스피). 라틴 문자가 없으면 None."""
    if not re.search(r"[A-Za-z]", name):
        return None
    return "".join(LETTER_KO.get(ch.upper(), ch) for ch in name.replace(" ", ""))


def investor_names(investor: str | None, q: str) -> set[str]:
    """종목으로 보지 않을 이름: 이 대화의 투자자 이름 + 질문에 투자자 전체 이름(예: '레이 달리오')이 나온 경우 그 이름 조각."""
    _, by = _alias()
    out = set(by.get(investor, set())) if investor else set()
    nq = T._norm_name(q)
    for inv, xs in by.items():
        full = [x for x in xs if len(x) >= 4 and x in nq]  # 예: 레이달리오, 캐시우드, 마이클버리, 워런버핏
        if full:
            out |= xs
    return out


def _fuzzy(name: str):
    import bot
    key = T._norm_name(name)
    best = {}
    for k, code, corp in bot._universe():
        r = difflib.SequenceMatcher(None, key, k).ratio()
        if r > best.get(code, (0,))[0]:
            best[code] = (r, corp)
    top = sorted(best.items(), key=lambda x: -x[1][0])[:2]
    if not top or top[0][1][0] < FUZZY_MIN or (len(top) > 1 and top[0][1][0] - top[1][1][0] < FUZZY_MARGIN):
        return None, (top[0][1][0] if top else 0)
    return T.resolve_stock(top[0][0]), top[0][1][0]


def link(name: str, q: str, investor: str | None = None) -> tuple[dict | None, str]:
    """종목명 → {code, name, sector}. (None, 이유)이면 확인 실패, ({}, 이유)이면 투자자 이름·업종 이름이라 버림.
    투자자 이름은 이 대화의 투자자 것(또는 질문에 전체 이름이 나온 투자자 것)만 버린다(예: 버핏 대화의 '레이'는 종목 레이)."""
    al, _ = _alias()
    inv_names = investor_names(investor, q)
    key = T._norm_name(name)
    if SECTOR_RX.match(name.replace(" ", "")):
        return {}, "업종 이름"
    code_in_q = re.search(r"\b(\d{6})\b", q)
    if key in inv_names and not (code_in_q and T.resolve_stock(code_in_q.group(1))
                                 and T._norm_name(T.resolve_stock(code_in_q.group(1))["name"]).endswith(key)):
        return {}, "투자자 이름"
    if key in al:
        return al[key], "별칭 사전"
    ko = _letters_ko(name)
    if ko and re.fullmatch(r"[A-Za-z&\s]+", name):  # 영문만으로 된 약칭은 한글 읽기 정확 일치를 먼저(ISC → WISCOM 같은 부분 일치 방지)
        import bot
        hit = next((T.resolve_stock(c) for k, c, _n in bot._universe() if k == T._norm_name(ko)), None)
        if hit:
            return hit, f"영문 약칭 한글 읽기({ko})"
    hit = T.resolve_stock(name)
    if hit:
        return hit, "종목 사전"
    hit, r = _fuzzy(name)
    if hit:
        return hit, f"유사 매칭 {r:.2f}"
    return None, f"사전에 없음(유사도 최고 {r:.2f})"


def _context(conv) -> str:
    import bot
    L = [f"투자자: {conv.investor}"]
    f = conv.focus()
    if f:
        L.append("직전 대상: " + ", ".join(bot._label(x) for x in f))
    rs = conv.recent_stocks(2)
    if len(rs) >= 2:
        L.append("최근 두 회사: " + ", ".join(bot._label(x) for x in rs))
    c = conv.last_candidates()
    if c:
        L.append("직전 후보 목록: " + " ".join(f"{i + 1}) {bot._label(x)}" for i, x in enumerate(c)))
    if not conv.turns:
        L.append("(대화 첫 질문)")
    return "\n".join(L)


def extract(conv, q: str, post) -> dict:
    body = {"model": "local", "temperature": 0, "max_tokens": 200,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"[이전 대화]\n{_context(conv)}\n\n[질문]\n{q}"}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "parse", "schema": SCHEMA, "strict": True}},
            "chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none"}
    resp = post(body)
    txt = resp["choices"][0]["message"].get("content") or ""
    out = json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
    for k in SCHEMA["required"]:
        if k not in out:
            raise ValueError(f"필드 없음: {k}")
    if out["intent"] not in INTENTS or out["refers_to"] not in REFERS:
        raise ValueError("enum 밖 값")
    return out


def to_resolution(conv, q: str, p: dict) -> dict:
    """LLM 결과 → 규칙 resolve와 같은 모양. 실패하면 ValueError."""
    import bot
    notes, targets, used_ref = [], [], False
    linked, link_notes = [], []
    nq = T._norm_name(q)
    for nm in p["stocks"]:
        if T._norm_name(nm) not in nq:  # 질문에 없는 이름(이전 대화에서 끌어온 것)은 버린다
            link_notes.append(f"'{nm}'은(는) 질문에 없어 뺌")
            continue
        hit, why = link(nm, q, conv.investor)
        if hit is None:
            raise ValueError(f"종목 확인 실패: {nm} ({why})")
        if hit:
            linked.append(hit)
            if why != "종목 사전":
                link_notes.append(f"'{nm}' → {bot._label(hit)} ({why})")
    if not linked and p["intent"] != "candidates":
        # LLM이 이름을 못 뽑은 경우(예: '대상은 어때?'의 '대상'을 일반 명사로 봄)만 규칙 감지 결과를 보탠다
        inv_names = investor_names(conv.investor, q)
        for e in bot.detect_stocks(q):
            if T._norm_name(bot._short(e["name"])) not in inv_names:
                linked.append(e)
                link_notes.append(f"LLM이 뽑지 않은 이름을 규칙 감지로 보탬: {bot._label(e)}")
    if p["intent"] == "candidates":
        n = p["n_candidates"]
        if not n or not 1 <= n <= 5:
            raise ValueError(f"후보 개수 이상: {n}")
        return {"targets": [], "explicit": linked, "n_cand": n, "sector": p["sector"], "notes": notes, "kind": "cand",
                "used_ref": False}
    cands = conv.last_candidates()
    ords = []
    # 서수('첫 번째', '마지막')는 규칙 정규식으로 읽는다(LLM 번호 오류 방지). 서수가 있으면 후보 지칭으로 본다.
    rx = [(-1 if m.group(1) == "마지막" else bot.ORD_WORD.get(m.group(1)) if m.group(1) else int(m.group(2)))
          for m in bot.ORD_RX.finditer(q)]
    if rx:
        p = {**p, "refers_to": "candidate", "candidate_index": rx}
    # 이름으로 말한 종목이 있으면 지시어(그거·두 회사)는 쓰지 않는다. 비교인데 이름이 1개면 아래에서 직전 대상 1개와 묶는다
    if p["refers_to"] in ("previous", "pair") and linked:
        p = {**p, "refers_to": "none"}
    if p["refers_to"] == "candidate":
        if not cands or not p["candidate_index"]:
            raise ValueError("후보 지칭인데 직전 후보 목록·번호 없음")
        for o in p["candidate_index"]:
            if not (o == -1 or 1 <= o <= len(cands)):
                raise ValueError(f"후보 번호 범위 밖: {o}")
            c = cands[o - 1] if o != -1 else cands[-1]
            ords.append(o)
            targets.append(c)
            notes.append(f"'{'마지막' if o == -1 else str(o) + '번째'}' → 직전 후보 {cands.index(c) + 1}) {bot._label(c)}")
        used_ref = True
    elif p["refers_to"] == "pair" and not p["exclude_previous"]:
        rs = conv.recent_stocks(2)
        if len(rs) < 2:
            raise ValueError("'두 회사' 지칭인데 최근 두 회사 없음")
        targets += rs
        used_ref = True
        notes.append("'둘/두 회사' → 최근 대화의 " + ", ".join(bot._label(x) for x in rs))
    elif p["refers_to"] == "previous" and not p["exclude_previous"]:
        if not conv.focus():
            raise ValueError("지시어인데 직전 대상 없음")
        targets += conv.focus()
        used_ref = True
        notes.append("지시어(그 회사·그거·아까) → 직전 대상 " + ", ".join(bot._label(x) for x in targets))
    same = []
    for e in linked:
        if all(e["code"] != t.get("code") for t in targets):
            targets.append(e)
        elif ords:
            same.append(e)
    if same:
        notes.append("주의: 지시어로 가리킨 후보와 이름으로 말한 " + ", ".join(bot._label(e) for e in same) + "이(가) 같은 종목임")
    if p["intent"] == "compare" and len(targets) == 1 and conv.focus() and not ords:
        prev = [x for x in conv.focus() if x.get("code") != targets[0].get("code")][:1]
        if prev:
            used_ref = True
            targets = prev + targets
            notes.append(f"비교 대상 하나만 말함 → 직전 대상 {bot._label(prev[0])}과(와) 비교")
    if not targets and p["intent"] in ("followup", "same", "compare") and conv.focus() and not p["exclude_previous"]:
        used_ref = True
        targets = list(conv.focus())
        notes.append("종목 이름 없는 후속 질문 → 직전 대상 " + ", ".join(bot._label(x) for x in targets) + " 이어받음")
    if not targets and not p["stocks"] and p["intent"] in ("single", "switch") and conv.focus():
        raise ValueError("새 종목 질문인데 종목 없음")
    if p["intent"] == "compare" and len(targets) < 2:
        raise ValueError("비교인데 대상 2개 미만")
    if same or p["intent"] == "same":
        kind = "same" if same else ("compare" if len(targets) >= 2 else "follow" if used_ref else "single")
    elif p["intent"] == "compare":
        kind = "compare"
    else:
        kind = "follow" if used_ref else "single"
    notes += [f"종목 확인: {x}" for x in link_notes]
    return {"targets": targets, "explicit": linked, "n_cand": None, "sector": None, "notes": notes, "kind": kind,
            "used_ref": used_ref}


def _sig(rs: dict) -> tuple:
    return (rs["kind"], tuple(sorted(t.get("code") or t.get("name") for t in rs["targets"])), rs.get("n_cand"), rs.get("sector"))


AMBIG_RX = re.compile(r"그\s*(?:회사|종목|기업|거|것|중|둘)|거기|그거|이 회사|해당 종목|아까|앞의|위의|번\s*째|마지막|말고|빼고|대신|"
                      r"둘|두\s*(?:회사|종목|개|곳|기업)|양쪽|가운데|견주|비교|나란히|대비|어느 쪽|어디가|더 (?:높|낮|크|작|싸|비싸|많|적)|"
                      r"후보|골라|고르|뽑아|꼽아|추려|찾아|챙겨|(?:\d|한|두|세|네|다섯)\s*(?:개|곳|종목|가지)")


def needs_llm(conv, q: str, rule_rs: dict) -> tuple[bool, str]:
    """규칙 해석이 확실하면 LLM을 부르지 않는다(속도). 확실한 경우:
    - 첫 턴이고 규칙이 단일 종목 하나를 잡음(지시어·비교·후보 단어 없음)
    - 규칙이 이름 1~2개를 그대로 잡았고 지시어·서수·'말고'·'두 회사'·비교·후보 요청 단어가 없음"""
    if AMBIG_RX.search(q):
        return True, "애매한 표현 있음"
    n = len(rule_rs.get("explicit") or [])
    if rule_rs["kind"] == "single" and not conv.turns and n == 1:
        return False, "첫 턴 단일 종목"
    if 1 <= n <= 2 and rule_rs["kind"] in ("single", "follow", "compare") and not rule_rs.get("used_ref"):
        return False, f"이름 {n}개 그대로 잡힘"
    return True, "이름 없음/규칙 불확실"


def resolve(conv, q: str, rule_rs: dict, post, gated: bool = False) -> dict:
    """LLM 해석을 시도하고, 실패하면 규칙 결과를 쓴다. gated면 규칙이 확실한 질문은 LLM을 부르지 않는다. 기록은 conv.parse_log."""
    t0 = time.time()
    rec = {"q": q, "rule": _sig(rule_rs)}
    if gated:
        need, why = needs_llm(conv, q, rule_rs)
        if not need:
            rec.update(llm=None, chosen="rule", reason=f"LLM 생략: {why}", seconds=0.0)
            getattr(conv, "parse_log", []).append(rec)
            rule_rs["parse"] = rec
            return rule_rs
    try:
        p = extract(conv, q, post)
        rec["llm_raw"] = p
        rs = to_resolution(conv, q, p)
        rec.update(llm=_sig(rs), chosen="llm", reason="같음" if _sig(rs) == _sig(rule_rs) else "다름 → LLM 채택")
    except Exception as e:  # noqa: BLE001  (형식·사전 확인·타임아웃·서버 오류 모두 규칙으로)
        if type(e).__name__ == "QuotaExhausted":  # 하루 한도 소진은 규칙으로 넘어가도 다음 호출이 또 막히므로 바로 올린다
            raise
        rs = rule_rs
        rec.update(llm=None, chosen="rule", reason=f"{type(e).__name__}: {str(e)[:160]}")
    rec["seconds"] = round(time.time() - t0, 2)
    getattr(conv, "parse_log", []).append(rec)
    rs["parse"] = rec
    return rs
