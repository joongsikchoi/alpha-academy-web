"""고객 화면용 답 형식(사용자 모드). 답 내용은 바꾸지 않고 보이는 모양만 다듬는다.

- '① 달리오의 판단 순서: …'처럼 번호 붙은 칸 → '■ 달리오의 판단 순서' 제목 줄 + 본문
- '(원칙) … — 출처: 문서 sum_xxx (요약)' → '• … (How the Economic Machine Works(2013) 요약)'
- 출처 줄의 내부 도구 이름·문서 ID → 읽을 수 있는 이름
- 충족 판정 뒤의 내부 설명 괄호('(업종 → 국면 분류표가 팀 기준에 없어 …)') 제거
- 뉴스 칸 머리말을 짧게

개발 모드(--dev)에서는 쓰지 않는다(원래 답을 그대로 보여 검증 로그와 맞춰 보게)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
from paths import SPECS_DIR  # noqa: E402

TOOL_SRC = {"kr_criteria_check": "정량 기준 점검", "kr_financials": "재무제표(DART)", "kr_stock_pattern_match": "투자자 근거 문장",
            "kr_similar_stocks": "비슷한 종목 목록", "kr_market_rules": "한국 시장 고려점", "macro_regime": "거시 지표(FRED·한국은행)",
            "dalio_13f_allocation": "Bridgewater 13F 공시", "dalio_holding_facts": "Bridgewater 13F 공시",
            "get_13f_changes": "13F 공시", "get_13f_top_holdings": "13F 공시", "get_buffett_behavior_facts": "버크셔 13F 공시",
            "get_principles": "투자 원칙 자료", "observed_action": "13F 공시", "meets_criteria": "정량 기준 점검",
            "rag_search": "투자자 원문 자료"}
CIRCLED = "①②③④⑤⑥⑦⑧⑨"


@lru_cache(maxsize=1)
def doc_titles() -> dict:
    """specs의 evidence에서 rag_doc_id → 원 자료 이름."""
    out = {}
    for p in (SPECS_DIR).glob("*.json"):
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stack = [s]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if x.get("rag_doc_id") and x.get("source"):
                    out.setdefault(x["rag_doc_id"], x["source"])
                stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)
    return out


_RAG_TITLES: dict = {}


def set_rag_titles(titles: dict) -> None:
    """이번 답의 RAG 원문 doc_id → 이름(bot.rag_titles). 출처 줄·본문 인용을 문서 이름으로 바꿀 때 쓴다."""
    _RAG_TITLES.clear()
    _RAG_TITLES.update(titles or {})


def _title(doc_id: str) -> str:
    doc_id = re.sub(r"\s*\((요약|원문)\)\s*$", "", doc_id.strip())
    if doc_id in _RAG_TITLES:
        return _RAG_TITLES[doc_id]
    m = re.fullmatch(r"brk_letter_(\d{4}(?:[·_]\d{4})*)", doc_id)
    if m:
        return "버크셔 주주서한 " + m.group(1).replace("_", "·")
    return doc_titles().get(doc_id, "")


def _inline_cite(m) -> str:
    """본문 속 '[brk_letter_1996]', '[sum_xxx (요약)]' → 읽을 수 있는 이름. 이름을 모르는 내부 ID('[holding_financials]')는 뺀다."""
    out = []
    for part in re.split(r"\s*[,，]\s*", m.group(1)):
        kind = re.search(r"\((요약|원문)\)\s*$", part)
        t = _title(part)
        if t:
            out.append(t + (f" {kind.group(1)}" if kind and kind.group(1) not in t else ""))
    return "[" + ", ".join(out) + "]" if out else ""


def _drop_inner_paren(text: str, after: str) -> str:
    """'확인 필요(… (…))'처럼 after 바로 뒤의 괄호 묶음(중첩 포함)을 지운다."""
    out, i = [], 0
    while True:
        j = text.find(after + "(", i)
        if j < 0:
            out.append(text[i:])
            return "".join(out)
        k, depth = j + len(after), 0
        while k < len(text):
            depth += {"(": 1, ")": -1}.get(text[k], 0)
            k += 1
            if depth == 0:
                break
        out.append(text[i:j + len(after)])
        i = k


def _principle(line: str) -> str:
    m = re.match(r"\s*\(원칙\)\s*(.*?)\s*—\s*출처:\s*문서\s+(\S+)\s*(\((요약|원문)\))?\s*$", line)
    if not m:
        return re.sub(r"^\s*\(원칙\)\s*", "• ", line)
    t = _title(m.group(2))
    kind = m.group(4) or ""
    tag = f" ({t}{' ' + kind if kind and kind not in t else ''})" if t else ""
    return f"• {m.group(1)}{tag}"


INTERNAL_CODE = re.compile(r"(?:PB|KR|TRAP|BH|RB)-[A-Z0-9-]+")
# 화면에 보이면 안 되는 내부 표기: 규칙 번호, 괄호 속 변수 이름(rev_g_sp·per_sector5), 괄호 속 도구 이름
_CODE_REF = re.compile(r"\s*[\(\[](?:PB|KR|TRAP|BH|RB)-[A-Z0-9-]+(?:\s*[,·]\s*(?:PB|KR|TRAP|BH|RB)-[A-Z0-9-]+)*[\)\]]")
_VAR_PAREN = re.compile(r"\s*\((?:[a-z][a-z0-9]*(?:_[a-z0-9]+)+|[a-z]+[0-9]+)(?:\s*[,·/]\s*(?:[a-z][a-z0-9]*(?:_[a-z0-9]+)+|[a-z]+[0-9]+))*\)")
TOOL_WORDS = ("정량 기준 충족표", "재무 수치표", "근거 문장 조회", "한국 시장 고려점 조회", "거시 국면 조회", "비슷한 종목 목록",
              "버크셔 행동 통계", "Bridgewater 보유 기업 특성", "관측된 행동", "기준 충족 여부")


def strip_internal(text: str, tool_words: tuple = TOOL_WORDS) -> str:
    """규칙 번호([PB-BUF-1]·[KR-01]), 괄호 속 변수 이름('백분위(rev_g_sp)'), 도구 이름이 든 괄호('(근거 문장 조회 …)')를 지운다."""
    text = _CODE_REF.sub("", text)
    text = _VAR_PAREN.sub("", text)
    words = "|".join(re.escape(w) for w in sorted(set(tool_words) | set(TOOL_WORDS), key=len, reverse=True) if w)
    if words:
        text = re.sub(rf"\s*\((?=[^()\n]*(?:{words}))[^()\n]*\)", "", text)
    return re.sub(r"[ \t]+([.,])", r"\1", text)


def _source(line: str) -> str:
    """출처 줄: 도구 이름·문서 ID → 읽을 수 있는 이름. 내부 규칙 번호와 이름을 모르는 ID는 빼고, 주주서한은 연도를 묶는다."""
    parts = [p.strip() for p in re.split(r"[/,&]", line.split(":", 1)[1]) if p.strip()]
    names, quarters, dates, years = [], [], [], []
    for p in parts:
        if re.fullmatch(r"\d{4}-Q\d", p):
            quarters.append(p)
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", p):
            dates.append(p)
        elif INTERNAL_CODE.fullmatch(p):
            continue
        elif p in TOOL_SRC:
            names.append(TOOL_SRC[p])
        elif _title(p):
            t = _title(p)
            if t.startswith("버크셔 주주서한 "):
                years += t.split(" ", 2)[2].split("·")
                names.append("버크셔 주주서한")  # 자리 표시(아래에서 연도를 붙인다)
            else:
                names.append(t)
        elif re.fullmatch(r"[a-z0-9_]+(\s*\((요약|원문)\))?", p):
            continue  # 이름을 모르는 내부 ID
        else:
            names.append(p)
    names = list(dict.fromkeys(names))
    if years:
        names = [f"버크셔 주주서한({'·'.join(sorted(set(years)))})" if n == "버크셔 주주서한" else n for n in names]
    q = f" · 기준 분기 {', '.join(sorted(set(quarters)))}" if quarters else ""
    q += f" · 기준일 {', '.join(sorted(set(dates)))}" if dates else ""
    return "출처: " + ", ".join(names) + q


def _fix_josa(m) -> str:
    """'에스케이하이닉스은(는)' → '에스케이하이닉스는'."""
    c, pair = m.group(1), m.group(2)
    a, b = pair[0], pair[2]
    final = "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28
    return c + (a if final else b)


STATUS_ORDER = ("충족", "부분 충족", "미충족", "확인 필요")


def _status_lines(m) -> str:
    """'기준별 충족 여부는 분산 기여 미충족, 부채 부담 충족, …로 나타났습니다.' → 상태별 줄."""
    groups: dict[str, list[str]] = {}
    for item in [x.strip() for x in m.group(1).split(",") if x.strip()]:
        st = next((s for s in ("부분 충족", "미충족", "확인 필요", "충족") if item.endswith(s)), None)
        if not st:
            return m.group(0)  # 모르는 모양이면 그대로 둔다
        groups.setdefault(st, []).append(item[: -len(st)].strip())
    lines = ["기준별 충족 여부:"] + [f"  - {st}: {', '.join(groups[st])}" for st in STATUS_ORDER if st in groups]
    return "\n" + "\n".join(lines)


# 답 칸 번호별 기본 제목(답이 제목 없이 본문부터 쓴 경우). 1번은 투자자 이름을 넣는다.
DEFAULT_TITLES = {1: "{inv}의 판단 순서", 2: "기준별 실제 수치", 3: "관련 원칙", 4: "한국 시장 고려점", 5: "이 기준에서의 강점과 약점"}
TITLE_WORDS = re.compile(r"순서|수치|원칙|고려점|강점|약점|정리|공시 행동|적용할 때|핵심|한계|비교")


def _section(no: int, rest: str, investor: str = "") -> tuple[str, str]:
    """'② 기준별 실제 수치: 본문' / '② 기준별 실제 수치' / '② 본문…'(제목 없음) → (제목, 본문)."""
    m = None if rest.startswith("(원칙)") else re.match(r"^([^:：]{2,40}?)\s*[:：]\s*(.*)$", rest)
    if m and TITLE_WORDS.search(m.group(1)) and TITLE_WORDS.search(m.group(2)) and len(m.group(2)) <= 30 and not re.match(r"\d\)", m.group(2)) and not re.search(r"[.。]$|니다|어요", m.group(2)):
        return rest, ""  # '⑤ 정리: 이 방식의 핵심과 한계'는 통째로 제목
    if m and TITLE_WORDS.search(m.group(1)):
        return m.group(1).strip(), m.group(2).strip()
    if rest and not rest.startswith("(원칙)") and len(rest) <= 40 and TITLE_WORDS.search(rest) and not re.search(r"[.。]$|니다|어요", rest):
        return rest, ""
    title = DEFAULT_TITLES.get(no, "")
    if "{inv}" in title:
        title = title.replace("{inv}", investor) if investor else "판단 순서"
    return title or "", rest


# 고객은 데이터가 어디서 어떻게 만들어졌는지(팀·도구·조회·검사)에 관심이 없다(2026-12-06 고객 화면 규칙).
# 그런 말이 든 괄호는 지우고, 그런 말이 든 문장은 통째로 뺀다. 안내문(※)은 문구만 바꾼다.
INTERNAL = r"팀이 정한|팀 기준|팀 데이터|팀 분석|팀의 |팀이 |투자자 본인이|본인이 제시|본인 숫자|충족 개수는|도구 결과|조회 결과만|분류표|서술 통계|0을 포함"
_INTERNAL_RX = re.compile(INTERNAL)
_SENT_END = re.compile(r"(?<=[다요음함임])\.\s*")  # '3.88%'의 점에서는 자르지 않는다
_PAREN = re.compile(r"\s*\([^()\n]*(?:" + INTERNAL + r")[^()\n]*\)")


def _plain(text: str) -> str:
    text = text.replace("공개 자료와 팀 분석 결과로", "공개 자료를 바탕으로")
    text = re.sub(r"거시 국면 조회 결과\s*", "거시 지표 ", text)
    text = re.sub(r"정량 기준 충족표에 따르면\s*", "기준별로 보면 ", text)
    text = re.sub(r"(재무 수치표|정량 기준 충족표|근거 문장 조회|한국 시장 고려점 조회)", lambda m: {"재무 수치표": "재무제표", "정량 기준 충족표": "기준 점검"}.get(m.group(1), ""), text)
    for _ in range(2):  # 괄호 안 괄호
        text = _PAREN.sub("", text)
    keep = []
    for ln in text.split("\n"):
        if ln.strip().startswith("※") or not _INTERNAL_RX.search(ln):
            keep.append(ln)
            continue
        parts = _SENT_END.split(ln)
        ends = _SENT_END.findall(ln)
        new = "".join(p + (ends[i] if i < len(ends) else "") for i, p in enumerate(parts) if not _INTERNAL_RX.search(p))
        if new.strip():
            keep.append(new.rstrip())
    return "\n".join(keep)


# 13F 보유 기업 비교의 차이 값은 비율의 차이(0.102 = 10.2%p)인데 단위 없이 나온다
RATIO_DIFF = re.compile(r"((?:ROIC|ROE|자기자본비율|영업이익률|FCF 마진|이익률|배당 성향)[^,.()\n]{0,15}?차이(?:가|는|이|도)?\s*)([+-]?\d*\.\d+)(?![\d%배])")


def _pct_point(m) -> str:
    v = float(m.group(2)) * 100
    return f"{m.group(1)}{'+' if m.group(2).startswith('+') else ''}{v:.1f}%p"


def customer_view(final: str, investor: str = "") -> str:
    """investor: 짧은 한국어 이름(버핏·달리오…). 1번 칸 제목이 빠졌을 때 쓴다."""
    # 문단 안에 이어 쓴 '(원칙) … — 출처: 문서 xxx (요약)'을 한 줄씩 떼어 아래에서 '• …'로 바꾼다
    final = re.sub(r"[ \t]*(\(원칙\)[^—\n]*?—\s*출처:\s*문서\s+[a-z0-9_]+(?:\s*\((?:요약|원문)\))?)[ \t]*",
                   r"\n\1\n", final)
    final = re.sub(r"\n{2,}(?=\(원칙\))|(?<=\(요약\))\n{2,}|(?<=\(원문\))\n{2,}", "\n", final)
    out = []
    for ln in final.split("\n"):
        s = ln.strip()
        m = re.match(rf"^([{CIRCLED}])\s*(.*)$", s)
        if m:
            title, body = _section(CIRCLED.index(m.group(1)) + 1, m.group(2).strip(), investor)
            if out and out[-1] != "":
                out.append("")
            out.append(f"■ {title.rstrip(':： ')}")
            if body:
                out.append(_principle(body) if body.startswith("(원칙)") else body)
            continue
        if s.startswith("(원칙)"):
            out.append(_principle(s))
            continue
        if s.startswith("출처:"):
            out.append(_source(s))
            continue
        if s.startswith("[최근 뉴스") or s.startswith("[최근 시황"):
            if out and out[-1] != "":
                out.append("")
            out.append("■ 최근 뉴스")
            continue
        out.append(ln)
    seen, kept = set(), []
    for ln in out:  # 같은 안내문(※)이 두 번 나오면 한 번만
        if ln.strip().startswith("※") and ln.strip() in seen:
            continue
        seen.add(ln.strip())
        kept.append(ln)
    text = "\n".join(kept)
    text = strip_internal(text)
    text = _drop_inner_paren(text, "확인 필요")
    text = re.sub(r"\s*\(설명용 항목\)", "", text)
    text = _plain(text)
    text = re.sub(r"(\S+?)\s*(\(주\)|㈜)", r"\1", text)
    text = re.sub(r"(?<![가-힣])에스케이(?=[가-힣])", "SK", text)
    text = re.sub(r"(?<![가-힣])엘지(?=[가-힣])", "LG", text)
    text = re.sub(r"([가-힣A-Za-z0-9])(은\(는\)|이\(가\)|을\(를\)|과\(와\))", _fix_josa, text)
    text = re.sub(r"기준별 충족 여부는 (.+?)(?:로|으로) 나타났습니다\.", _status_lines, text)
    text = re.sub(r"\[([a-z0-9_·]+(?:\s*\((?:요약|원문)\))?(?:\s*,\s*[a-z0-9_·]+(?:\s*\((?:요약|원문)\))?)*)\]", _inline_cite, text)
    text = re.sub(r"[ \t]+([.,])", r"\1", text)  # 지운 인용 자리
    text = re.sub(r"\s*\([^()\n]*90% 구간[^()\n]*\)", "", text)  # 통계 구간
    text = re.sub(RATIO_DIFF, _pct_point, text)
    text = re.sub(r"\s*[\(\[](?:PB|KR|TRAP)-[A-Z0-9-]+(?:\s*[,·]\s*(?:PB|KR|TRAP)-[A-Z0-9-]+)*[\)\]]", "", text)  # 내부 규칙 번호
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = _tidy(text)
    text = _plain_markdown(text)
    text = annotate(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _tidy(text: str) -> str:
    """남은 내부 표기(원 키 이름·수집 상태 메모)를 고객이 읽을 말로."""
    text = text.replace("미미충족", "미충족")
    text = re.sub(r",?\s*period:\s*([0-9~\-–]+)\s*연말", r", \1년 연말 기준", text)
    text = re.sub(r",?\s*period:\s*([^,)\n]+)", r", \1 기준", text)
    text = re.sub(r"영업현금흐름 미수집\(미보유\)", "현금흐름 자료가 부족해 판정 보류", text)
    text = re.sub(r"정성 질문\(사용자·사업보고서로 확인\)", "사업보고서로 직접 확인할 항목", text)
    text = re.sub(r"참고값:\s*(?:재무제표\s*)?", "참고: ", text)
    text = re.sub(r"([가-힣A-Za-z][가-힣A-Za-z0-9 ]*?)\(%\)\s*(-?\d+(?:\.\d+)?)", r"\1 \2%", text)
    text = re.sub(r"\(배\)\s*(-?\d+(?:\.\d+)?)", r" \1배", text)
    text = re.sub(r"이 자료는 아직 수집하지 않아\s*", "이 부분은 ", text)
    text = re.sub(r"아직 수집하지 않[은아]\s*", "", text)
    text = re.sub(r"\(미보유\)|미수집", "", text)
    text = text.replace("다만 실제 공시 행동은 ", "다만 실제 보유 내역을 보면, ")
    text = re.sub(r"\s*\((?:서술 통계|인과 아님)[^()\n]*\)", "", text)
    return text


# ---------------------------------------------------------------- 쉬운 말 풀이(고객 화면)
# 용어 → (지표 옆에 붙일 짧은 풀이, 용어 질문에 답할 긴 풀이). 긴 이름이 먼저 맞도록 annotate가 길이순으로 본다.
GLOSS = {
    "ROE": ("자기 돈으로 번 이익률", "회사가 주주의 돈(자기자본)으로 1년에 얼마를 벌었는지 비율이에요. 높을수록 돈을 잘 버는 회사예요."),
    "ROIC": ("사업에 넣은 돈 대비 이익률", "사업에 들어간 돈 전체로 1년에 얼마를 벌었는지 비율이에요. 높을수록 돈을 효율적으로 굴려요."),
    "PER": ("주가가 1년 이익의 몇 배인지", "주가가 회사 1년 이익의 몇 배인지예요. 낮을수록 이익에 비해 주가가 싸다는 뜻이에요."),
    "PBR": ("주가가 순자산의 몇 배인지", "주가가 회사가 가진 순자산의 몇 배인지예요. 1배보다 낮으면 장부상 자산보다 싸게 거래된다는 뜻이에요."),
    "FCF 마진": ("매출 중 손에 남는 현금 비율", "매출에서 운영비와 설비투자를 빼고 실제로 남는 현금이 몇 %인지예요. 높을수록 현금을 잘 남겨요."),
    "FCF 수익률": ("주가 대비 1년에 남는 현금", "회사 시가총액에 비해 1년에 남는 현금이 몇 %인지예요. 높을수록 현금에 비해 싸요."),
    "EBITDA": ("감가상각 전 영업이익", "설비 감가상각 같은 비용을 빼기 전의 영업이익이에요. 본업이 버는 현금 크기를 대략 볼 때 써요."),
    "자기자본비율": ("자산 중 빚이 아닌 돈의 비율", "회사 자산 가운데 빌린 돈이 아닌 자기 돈의 비율이에요. 높을수록 빚이 적어요."),
    "부채비율": ("자기 돈 대비 빚의 크기", "자기 돈에 비해 빚이 얼마나 되는지예요. 낮을수록 안전해요."),
    "영업이익률": ("매출 중 본업으로 남긴 이익", "매출에서 본업 비용을 빼고 남은 이익이 몇 %인지예요."),
    "낮은 부채": ("자산이 자기 돈의 몇 배인지", "회사 자산이 자기 돈의 몇 배인지예요. 낮을수록 빚을 적게 쓴다는 뜻이에요."),
    "부채 부담": ("자산이 자기 돈의 몇 배인지", "회사 자산이 자기 돈의 몇 배인지예요. 낮을수록 빚 부담이 작아요."),
    "합리적 가격": ("PER, 주가가 1년 이익의 몇 배인지", "PER로 봐요. 주가가 1년 이익의 몇 배인지이고, 낮을수록 이익에 비해 싸요."),
    "ROE 꾸준함": ("최근 5년 중 ROE 10% 이상인 해의 수", "최근 5년 가운데 자기 돈으로 번 이익률(ROE)이 10% 이상이었던 해가 몇 번인지예요. 많을수록 꾸준히 잘 번 회사예요."),
    "적자 없는 이익 이력": ("최근 5년 중 적자 난 해의 수", "최근 5년 가운데 손해(적자)를 본 해가 몇 번인지예요. 0회가 가장 좋아요."),
    "이익 체력": ("ROE, 자기 돈으로 번 이익률", "ROE로 봐요. 흑자이면서 자기 돈으로 번 이익률이 충분한지예요."),
    "분산 기여": ("코스피와 같이 움직이는 정도", "코스피와 얼마나 똑같이 움직이는지예요. 1에 가까울수록 시장과 같이 움직여 분산 효과가 작아요."),
    "시장 민감도": ("코스피가 움직일 때 따라 움직이는 크기", "코스피가 1만큼 움직일 때 이 주식이 얼마나 움직이는지예요. 1보다 크면 시장보다 크게 오르내려요."),
    "위험 크기": ("시장 대비 주가 출렁임", "주가가 시장 전체보다 얼마나 크게 출렁이는지예요. 1배보다 크면 시장보다 변동이 커요."),
    "하락 내성": ("최근 1년 고점 대비 최대 하락폭", "최근 1년 동안 고점에서 가장 크게 떨어진 폭이에요. 작을수록 하락에 잘 버텨요."),
    "52주 고점 대비 낙폭": ("1년 최고가에서 얼마나 내려왔는지", "최근 1년 최고가에 비해 지금 주가가 몇 % 내려와 있는지예요."),
}
_GLOSS_KEYS = sorted(GLOSS, key=len, reverse=True)


def term_rx(term: str) -> re.Pattern:
    """ASCII 용어는 앞뒤가 영문이 아닐 때만(대소문자 무시). 더 긴 용어('ROE 꾸준함')의 앞부분이면 제외."""
    longer = [k[len(term):] for k in _GLOSS_KEYS if k != term and k.startswith(term)]
    ahead = "".join(f"(?!{re.escape(x)})" for x in longer)
    if re.fullmatch(r"[A-Za-z ]+", term.split()[0]):
        return re.compile(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z]){ahead}", re.I)
    return re.compile(rf"{re.escape(term)}{ahead}")


def terms_in(text: str) -> list[str]:
    """text에 나온 용어(나온 순서)."""
    hits = []
    for k in _GLOSS_KEYS:
        m = term_rx(k).search(text)
        if m:
            hits.append((m.start(), k))
    return [k for _, k in sorted(hits)]


def annotate(text: str) -> str:
    """각 용어의 첫 등장 옆에 짧은 풀이를 붙인다(제목·출처·안내·판단 순서 줄 제외, 이미 괄호가 붙어 있으면 건너뜀)."""
    lines = text.split("\n")
    done = set()
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or s.startswith(("■", "출처", "※", "1)")) or s.startswith("- 20"):
            continue
        ins = []  # (끝 위치, 풀이): 원래 줄 기준으로 모은 뒤 뒤에서부터 넣는다(넣은 풀이 속 용어에 또 붙지 않게)
        for k in _GLOSS_KEYS:
            if k in done:
                continue
            m = term_rx(k).search(ln)
            if not m:
                continue
            done.add(k)  # 첫 등장에만(이미 괄호 풀이가 붙어 있으면 그대로 두고 뒤에서 다시 붙이지 않음)
            if ln[m.end():m.end() + 2].lstrip().startswith("(") or ln[max(0, m.start() - 1):m.start()] == "(":
                continue
            ins.append((m.end(), f"({GLOSS[k][0]})"))
        for pos, g in sorted(ins, reverse=True):
            ln = ln[:pos] + g + ln[pos:]
        lines[i] = ln
    return "\n".join(lines)


def _plain_markdown(text: str) -> str:
    """대화형 답의 마크다운을 터미널에서 읽기 좋게: '### 제목' → '■ 제목', '**굵게**' → 굵게, '* 항목' → '• 항목', '---' 줄 삭제."""
    out = []
    for ln in text.split("\n"):
        if re.fullmatch(r"\s*(-{3,}|\*{3,}|_{3,})\s*", ln):
            continue
        m = re.match(r"^\s*#{1,6}\s+(.*)$", ln)
        if m:
            if out and out[-1] != "":
                out.append("")
            ln = "■ " + m.group(1).strip()
        ln = re.sub(r"^(\s*)[*\-]\s+", lambda mm: mm.group(1) + "• ", ln) if not re.match(r"^\s*-\s+20\d\d-", ln) else ln
        ln = re.sub(r"\*\*(.+?)\*\*", r"\1", ln)
        out.append(ln)
    return "\n".join(out)
