"""의견 카드의 계산 부분 (AI 없음): 시세·지표 읽기, 4인 기준 충족표, 데니스·애스니스 규칙 결과.

표는 alpha-ai-prompt/run_extra.py build_tables 와 같다. 애스니스 식은 11-24 검토본 63종목과 맞춰 확인했다.
"""
import math
import re
from datetime import date, timedelta

import common  # noqa: F401  (backend 폴더를 import 경로에 넣는다)
from sqlalchemy import select

from app.models import DailyPrice, Stock, StockMetric
from app.services.profile import profile

# 시뮬레이션에서 쓰는 10종목은 시가총액과 상관없이 항상 만든다
BASE_CODES = ["005930", "000660", "005380", "035420", "035720", "086520", "051910", "068270", "207940", "105560"]
UNIVERSE_SHARE = 0.90   # 애스니스 비교 대상: 시가총액 누적 90%
ASNESS_MET = 70.0       # 화면의 기준 충족(app/routers/content.py ASNESS_CRITERIA)과 같은 값
LIMIT = 0.305           # 가격제한폭 30%를 넘는 변화 = 분할·병합 등으로 가격이 이어지지 않음
METRIC_MAX_AGE = 400    # 월말 지표(주식 수·주당 순자산·이익)를 최근 종가로 환산해 쓰는 최대 일수
# 과거 통계: alpha-ai-prompt/train/criteria/dennis.json reference_stats (2015-01~2026-11, 보통주 3,068개)
DENNIS_STATS = {"past_n": 78319, "past_win_rate": 0.239, "past_payoff": 2.77, "past_avg_net": -0.0074, "stats_asof": "2026-11-20"}
CLOSING = "기준일 {} · 교육용 해설이며 투자 권유가 아니에요."


def _chg(a, b):
    return (a / b - 1) * 100


def load_prices(db, codes, start: date, end: date) -> dict[str, list]:
    """종목별 [(date, high, close, volume)] (날짜순)"""
    out: dict[str, list] = {}
    codes = list(codes)
    for i in range(0, len(codes), 200):
        for c, *r in db.execute(select(DailyPrice.code, DailyPrice.date, DailyPrice.high, DailyPrice.close, DailyPrice.volume)
                                .where(DailyPrice.code.in_(codes[i:i + 200]), DailyPrice.date >= start, DailyPrice.date <= end,
                                       DailyPrice.close > 0).order_by(DailyPrice.code, DailyPrice.date)):
            out.setdefault(c, []).append(tuple(r))
    return out


def continuous(rows) -> bool:
    return all(abs(b[2] / a[2] - 1) <= LIMIT for a, b in zip(rows, rows[1:]))


def load_universe(db, day: date, prices: bool = True):
    """월말 지표를 day 종가로 환산해 시가총액 큰 순으로 늘어놓는다.
    반환: (지표 날짜, 모든 종목 지표(시총순), 비교 대상 종목 코드, 일봉)"""
    mdate = db.scalar(select(StockMetric.date).where(StockMetric.date <= day, StockMetric.date >= day - timedelta(days=METRIC_MAX_AGE))
                      .order_by(StockMetric.date.desc()).limit(1))
    if mdate is None:
        raise RuntimeError(f"월말 지표(stock_metric)가 {METRIC_MAX_AGE}일 안에 없습니다. batch/load_fundamentals.py 로 넣어 주세요.")
    ms = db.execute(select(StockMetric, Stock).join(Stock, Stock.code == StockMetric.code)
                    .where(StockMetric.date == mdate, StockMetric.marcap > 0, Stock.market.in_(("KOSPI", "KOSDAQ")),
                           Stock.is_listed.is_(True))).all()

    def closes(d):  # d 또는 그 직전 10일 안의 마지막 종가
        return {c: cl for c, cl in db.execute(
            select(DailyPrice.code, DailyPrice.close).where(DailyPrice.date > d - timedelta(days=10), DailyPrice.date <= d,
                                                            DailyPrice.close > 0).order_by(DailyPrice.date))}
    now, then = closes(day), closes(mdate)
    items = []
    for m, s in ms:
        if s.code not in now or s.code not in then or not m.shares:
            continue
        # 지표에 쓰인 KRX 종가. 9월 이후 네이버 일봉 종가와 몇 % 다른 날이 있어 일봉끼리의 비율로 환산하지 않는다
        base = m.marcap / m.shares
        if abs(then[s.code] / base - 1) > 0.15:  # 그 뒤 분할·병합으로 일봉만 수정된 종목
            continue
        k = now[s.code] / base
        items.append({"code": s.code, "stock": s, "marcap": m.marcap * k, "shares": m.shares, "bps": m.bps,
                      "per": round(m.per * k, 2) if m.per else m.per, "pbr": round(m.pbr * k, 2) if m.pbr else m.pbr})
    items.sort(key=lambda x: -x["marcap"])
    total, cum, uni = sum(x["marcap"] for x in items), 0.0, []
    for x in items:
        if cum >= total * UNIVERSE_SHARE:
            break
        uni.append(x["code"])
        cum += x["marcap"]
    return mdate, items, uni, (load_prices(db, dict.fromkeys(uni + BASE_CODES), day - timedelta(days=430), day) if prices else {})


def pick_stocks(items, prices, day: date, n: int, base: bool = True) -> list[dict]:
    """시가총액 상위 n개(보통주) + 기본 10종목. 최근 1년 가격이 이어지고 당일 시세가 있는 종목만."""
    want = set([x["code"] for x in items if x["code"].endswith("0")][:n]) | (set(BASE_CODES) if base else set())
    out = []
    for x in items:
        rows = prices.get(x["code"]) or []
        if x["code"] in want and len(rows) >= 60 and rows[-1][0] == day and continuous(rows[-250:]):
            out.append(x)
    return out


# ---------------------------------------------------------------- 4인 기준 충족표
def _stats(xs):
    n, m = len(xs), sum(xs) / len(xs)
    return m, (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5


def _jo(v):
    if v is None:
        return "자료 없음"
    return f"{v / 1e12:,.1f}조 원" if abs(v) >= 1e12 else f"{v / 1e8:,.0f}억 원"  # 작은 회사가 0.0조 원으로 보이지 않게


def _ok(c):
    return "충족" if c else "미충족"


def _grade(v, a, b, high_good=False):
    if high_good:
        return "충족" if v >= a else "보통" if v >= b else "미충족"
    return "충족" if v <= a else "보통" if v <= b else "미충족"


def build_tables(db, x: dict, rows: list, kospi: dict, day: date, mdate: date):
    """한 종목의 4인 기준 충족표. 반환: (출처, {인물: 표}) 또는 자료가 모자라면 None"""
    s, code = x["stock"], x["code"]
    sector, market = s.sector or "-", s.market
    close, y1 = rows[-1][2], rows[-250:]
    span = "1년" if len(y1) >= 250 else f"최근 {len(y1)}거래일"
    hi = max(r[2] for r in y1)
    dd, ret1 = _chg(close, hi), _chg(close, y1[0][2])
    peak = mdd = 0
    for r in y1:
        peak = max(peak, r[2])
        mdd = min(mdd, _chg(r[2], peak))
    pairs = [(r[2], kospi[r[0]]) for r in y1 if r[0] in kospi]
    rs = [(b[0] / a[0] - 1, b[1] / a[1] - 1) for a, b in zip(pairs, pairs[1:])]
    if len(rs) < 40:
        return None
    (mx, vx), (my, vy) = _stats([a for a, _ in rs]), _stats([b for _, b in rs])
    if not vx or not vy:
        return None
    cov = sum((a - mx) * (b - my) for a, b in rs) / (len(rs) - 1)
    corr, beta = cov / (vx * vy), cov / vy ** 2
    volx, voly = vx * 252 ** .5 * 100, vy * 252 ** .5 * 100
    per, pbr = x["per"], x["pbr"]
    roe_ap = pbr / per * 100 if per and per > 0 and pbr else None
    fin = sorted([f for f in profile(db, s, day)["financials"] if f["revenue"] and f["assets"]], key=lambda f: f["year"])
    last = fin[-1] if fin else None
    book = (x["bps"] or 0) * (x["shares"] or 0)
    lev = last["assets"] / book if last and book > 0 else None
    fin_txt = ", ".join(f"{f['year']} {f['roe']:.1f}%" if f["roe"] is not None else f"{f['year']} 자료 없음" for f in fin)
    head = f"[종목] {s.name}({code}) · {market} · 업종 {sector} · 시가총액 {_jo(x['marcap'])} · 기준일 {day}"
    src = [{"title": f"KRX 월말 지표(PER·PBR·시가총액) {mdate}, {day} 종가로 환산"},
           {"title": "OpenDART 사업보고서 재무(기준일까지 공시분)"}, {"title": f"네이버 금융 일봉·KOSPI 지수 ~{day}"}]
    out = {}
    # 버핏
    L = []
    if roe_ap is not None:
        L.append(f"- 최근 ROE(근사 PBR÷PER): {roe_ap:.1f}% (기준 ≥15%) → {_ok(roe_ap >= 15)}")
    if fin:
        n10 = sum((f["roe"] or 0) >= 10 for f in fin)
        L.append(f"- 연말 ROE 10% 이상 횟수: {n10}/{len(fin)} ({fin_txt}) (기준: 5개 중 ≥4, 여기선 {len(fin)}개 연도만 있음) "
                 f"→ {_ok(n10 == len(fin))}")
        loss = sum((f["net_income"] or 0) < 0 for f in fin)
        L.append(f"- 적자 연도 수: {loss}회 (기준 0회) → {_ok(loss == 0)}")
    if lev:
        L.append(f"- 자산÷자기자본({last['year']} 자산 기준): {lev:.2f}배 (기준 ≤2.0배) → {_ok(lev <= 2)}")
    if per:
        L.append(f"- PER: {per:.1f}배 (기준 ≤20배) → {_ok(0 < per <= 20)}")
    L.append("- ROIC·FCF 마진: 자료 없음(판단 보류)")
    met, tot = sum("→ 충족" in t for t in L), sum("→" in t for t in L)
    if last and len(fin) > 1:
        L.append(f"[참고] 매출 {fin[0]['year']} {_jo(fin[0]['revenue'])} → {last['year']} {_jo(last['revenue'])}")
    out["buffett"] = f"{head}\n[버핏 기준 충족표 v1] {tot}개 중 {met}개 충족\n" + "\n".join(L)
    # 달리오
    L = [f"- D1 분산 기여: KOSPI와 {span} 상관계수 {corr:.2f} → {_grade(corr, .5, .8)} (기준 ≤0.5)",
         f"- D2 시장 민감도: {span} 베타 {beta:.2f} → {_grade(beta, .8, 1.2)} (기준 ≤0.8)",
         f"- D3 위험 크기: {span} 기준 연변동성 {volx:.1f}% (KOSPI {voly:.1f}%의 {volx / voly:.2f}배) → "
         f"{_grade(volx / voly, .9, 1.3)} (기준 ≤0.9배)",
         f"- D4 하락 내성: {span} 최대 낙폭 {mdd:.1f}% → {_grade(mdd, -30, -50, True)} (기준 ≥-30%)"]
    if lev:
        L.append(f"- D5 부채 부담: 자산÷자본 {lev:.2f}배({last['year']}년 자산 기준) → {_grade(lev, 2, 4)} (기준 ≤2.0배, 은행·보험·증권은 해석 주의)")
    if roe_ap is not None:
        L.append(f"- D6 이익 체력: PER {per}, PBR {pbr}, ROE 근사 {roe_ap:.1f}% → {'충족' if roe_ap >= 8 else '보통'} (기준 흑자·ROE≥8%)")
    else:
        L.append("- D6 이익 체력: PER 미산출 → 미충족 (기준 흑자·ROE≥8%)")
    out["dalio"] = f"{head}\n[달리오 기준 충족표 v1]\n" + "\n".join(L)
    # 우드
    L, met = [], 0
    if len(fin) >= 2:
        g1 = _chg(fin[-1]["revenue"], fin[-2]["revenue"])
        met += g1 >= 25
        L.append(f"- W-C1 최근 1년 매출 성장률: {g1:+.1f}% ({fin[-2]['year']}→{fin[-1]['year']}) | 기준 ≥25% → {_ok(g1 >= 25)}")
    if len(fin) >= 3:
        n = fin[-1]["year"] - fin[0]["year"]
        cg = ((fin[-1]["revenue"] / fin[0]["revenue"]) ** (1 / n) - 1) * 100
        met += cg >= 15
        L.append(f"- W-C2 연평균 매출 성장률({fin[0]['year']}→{fin[-1]['year']}, {n}년): {cg:+.1f}% | 기준 ≥15% "
                 f"(원래 3년, 공시 자료 범위만) → {_ok(cg >= 15)}")
    L.append("- W-C3 혁신 플랫폼 테마: 자료 없음(판단 보류)")
    if last and last["capex"]:
        cr = last["capex"] / last["revenue"] * 100
        met += cr >= 5
        L.append(f"- W-C4 설비투자/매출({last['year']}): {cr:.1f}% | 기준 ≥5% → {_ok(cr >= 5)}")
    L.append("- W-C5 우드 13F 업종 비중: 자료 없음(판단 보류)")
    L.append(f"- 충족 {met}/5 (자료 없음 2개)")
    out["wood"] = (f"[종목] {s.name} ({code}, {market}, 업종: {sector})\n[기준일] 재무 DART 공시분 · 시세 {day}\n[우드 기준 충족표]\n"
                   + "\n".join(L) + f"\n[참고 지표] PER {per} · PBR {pbr}" + (f" · ROE(근사) {roe_ap:.1f}%" if roe_ap is not None else ""))
    # 버리
    c1, c2, c3 = dd <= -30, bool(pbr and pbr < 1), bool(per and per > 0)
    L = [f"- C1 52주 고점 대비 낙폭 ≤ -30%: {dd:.1f}% (종가 {close:,.0f}원 / {span} 최고 종가 {hi:,.0f}원) → {_ok(c1)}",
         f"- C2 PBR < 1.0: {pbr} → {_ok(c2)}", f"- C3 흑자(PER 산출): PER {per} → {_ok(c3)}"]
    if roe_ap is not None:
        L.append(f"- S1 ROE 근사(PBR÷PER) ≥ 5%: {roe_ap:.1f}% → {_ok(roe_ap >= 5)}")
    if lev:
        L.append(f"- S3 부채비율(근사) ≤ 200%: {(lev - 1) * 100:.0f}% ({last['year']}년 자산 기준) → {_ok(lev - 1 <= 2)}")
    L.append("- S4 FCF 수익률: 데이터 없음")
    if pbr and pbr >= 3:
        L.append("- W1 PBR ≥ 3: 해당(과열 경계)")
    L += [f"- {span} 수익률 {ret1:+.1f}%", f"- 핵심 3조건 충족: {c1 + c2 + c3}/3"]
    out["burry"] = f"[기준 충족표] {s.name}({code}, {market}, {sector}) · 기준일 {day} · 버리 기준 v1\n" + "\n".join(L)
    return src, out


def count_met(table: str) -> tuple[int, int]:
    """기준 충족표 → (충족 수, 판정한 기준 수)."""
    m = re.search(r"(\d+)개 중 (\d+)개 충족", table)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"충족:?\s*(\d+)\s*/\s*(\d+)", table)
    if m:
        return int(m.group(1)), int(m.group(2))
    met = total = 0
    for line in table.splitlines():
        if "→" in line:
            tail = line.split("→")[-1]
            if "미충족" in tail or "보통" in tail:  # 보통 = 판정했지만 충족 아님
                total += 1
            elif "충족" in tail:
                total, met = total + 1, met + 1
    return met, total


def meets(rule: dict, table: str) -> bool | None:
    if rule["type"] == "core":
        m = re.search(r"핵심 3조건 충족:?\s*(\d+)\s*/\s*3", table)
        return int(m.group(1)) == 3 if m else None
    met, total = count_met(table)
    if not total:
        return None
    return met >= (rule["min_met"] if rule["type"] == "min_met" else math.ceil(total * rule["min_ratio"]))


# ---------------------------------------------------------------- 데니스·애스니스: 정해진 문장
def dennis(name: str, code: str, rows: list, day: date) -> tuple[dict, dict] | None:
    """그 주에 종가가 직전 20거래일 최고가를 넘은 날이 있었는지. 반환: (규칙 결과, 카드)"""
    if len(rows) < 60 or rows[-1][0] != day or not continuous(rows[-60:]):
        return None
    monday = day - timedelta(days=day.weekday())
    idx = [i for i in range(21, len(rows)) if rows[i][0] >= monday]
    if not idx:
        return None
    hits = [rows[i][0] for i in idx if rows[i][2] > max(r[1] for r in rows[i - 20:i])]
    last, hit = rows[-1], bool(hits)
    ok = last[2] >= 1000 and sum(r[2] * r[3] for r in rows[-20:]) / 20 >= 1e8 and last[3] > 0
    st = DENNIS_STATS
    quant = {"code": code, "name": name, "date": str(hits[-1] if hits else day), "rule_condition_met": hit, "data_check_ok": ok, **st}
    text = (f"데니스 규칙으로 보면 {rows[idx[0]][0]}~{day} 주간에 '20일 고가 돌파' 조건이 {'있었어요' if hit else '없었어요'}."
            "\n확인 질문: 추세가 꺾이면 어떤 규칙으로 멈출지 미리 정해 두었나요? / 작은 손실이 여러 번 이어져도 같은 규칙을 지킬 수 있을까요?\n"
            + CLOSING.format(day))
    points = [
        f"[사실 · D-C2] 종가가 직전 20거래일 최고가를 넘은 날이 {f'있었어요(가장 최근 {hits[-1]})' if hit else '하루도 없었어요'}.",
        "[사실 · D-C7] 종가 1,000원 이상, 20일 평균 거래대금 1억 원 이상이라는 조건을 "
        + ("만족해 규칙을 적용해 볼 수 있는 종목이에요." if ok else "만족하지 않아 규칙 적용 대상에서 빠져요."),
        f"[사실 · D-P4] 이 규칙을 한국 주식에 적용한 과거 가상 거래 {st['past_n']:,}건(2015-01~2026-11)에서 이익으로 끝난 비율은 "
        f"{st['past_win_rate'] * 100:.1f}%, 손익비는 {st['past_payoff']}, 비용을 뺀 거래당 평균은 {st['past_avg_net'] * 100:.2f}%였어요.",
        "[추론 · D-P2] " + ("조건 충족은 이미 생긴 가격 움직임을 확인했다는 뜻이고, 앞으로의 방향을 맞힌다는 뜻은 아니라고 봐요." if hit
                          else "추세추종은 움직임이 확인될 때까지 기다리는 방식이라, 이 주는 지켜보는 구간이라고 봐요.")]
    return quant, {"text": text, "points": points, "meets_criteria": hit and ok,
                   "sources": [{"title": f"네이버 금융 일봉 ~{day}"}, {"title": "알파 팀 규칙 기준표 v1 (한국 주식 각색판)"},
                               {"title": "tradingwithrayner.com", "url": "https://tradingwithrayner.com/turtle-trading-rules"}]}


def _rank(v: dict) -> dict:
    """0~100 백분위. 값이 같으면 같은 순위(평균)."""
    ks, n, out, i = sorted(v, key=v.get), len(v), {}, 0
    while i < n:
        j = i
        while j + 1 < n and v[ks[j + 1]] == v[ks[i]]:
            j += 1
        for k in ks[i:j + 1]:
            out[k] = round((i + j) / 2 / (n - 1) * 100, 1) if n > 1 else 50.0
        i = j + 1
    return out


def _third(p):
    return "상위 3분의 1" if p >= 66.7 else "하위 3분의 1" if p <= 33.3 else "중간"


def _asness_view(v, m):
    if v >= 66.7 and m >= 66.7:
        return "싼 편이면서 최근 1년 흐름도 강했던 드문 조합이라고 봐요."
    if v <= 33.3 and m <= 33.3:
        return "장부가 대비 비싼 편인데 최근 1년 흐름도 약했던 조합이라고 봐요."
    if (v >= 66.7 and m <= 33.3) or (v <= 33.3 and m >= 66.7):
        return "가치와 모멘텀이 반대 방향을 가리켜 서로 상쇄하는 종목이라고 봐요. 두 신호는 반대로 움직이는 경향이 있어 흔한 모습이에요."
    return "두 신호가 같은 쪽으로 뚜렷하게 겹치지는 않는 종목이라고 봐요."


def _asness_mom(rows: list, day: date) -> float | None:
    """최근 한 달을 뺀 12개월 수익률(지난달 말 ÷ 작년 이달 말). 계산할 수 없으면 None"""
    first = day.replace(day=1)
    e12 = date(day.year - 1 + day.month // 12, day.month % 12 + 1, 1)  # 작년 이달 말일의 다음 날
    a, b = [r for r in rows if r[0] < first], [r for r in rows if r[0] < e12]
    if a and b and (e12 - b[-1][0]).days <= 10 and rows[-1][0] == day and continuous(rows[len(b) - 1:]):
        return _chg(a[-1][2], b[-1][2])
    return None


def _pos(ref: list, x: float) -> float:
    """비교 대상 값들 사이에서 x의 백분위(같은 값은 절반으로 센다)"""
    lo, eq = sum(1 for r in ref if r < x), sum(1 for r in ref if r == x)
    return round((lo + eq / 2) / len(ref) * 100, 1) if ref else 50.0


def _asness_card(x: dict, v: float, m: float, mom: float, n: int, day: date, mdate: date, outside: bool) -> tuple[dict, dict]:
    combo = round((v + m) / 2, 1)
    met = combo >= ASNESS_MET
    where = (f"시가총액 상위 비교 대상 {n}종목 사이에 넣어 보면" if outside else f"비교 대상 {n}종목 가운데")
    quant = {"code": x["code"], "name": x["stock"].name, "signal_date": str(day), "mom": round(mom, 1), "mom_pct100": m,
             "PBR": x["pbr"], "value_pct100": v, "combo_score": combo, "outside_universe": outside}
    card = {
        "text": f"애스니스 규칙으로 보면 가치·모멘텀 결합 점수는 {combo}로, 이 서비스의 기준({ASNESS_MET:.0f} 이상)을 "
                f"{'충족해요' if met else '충족하지 않아요'}."
                + (" 이 종목은 비교 대상(시가총액 상위) 밖이라, 비교 대상 안에서의 위치로 환산한 값이에요." if outside else "")
                + "\n확인 질문: 싼 데에는 어떤 이유가 있을까요? / 한 종목이 아니라 여러 종목에 나누어 볼 때도 같은 결론일까요?\n" + CLOSING.format(day),
        "points": [f"[사실 · C3] PBR {x['pbr']}, 가치 백분위 {v}로 {where} {_third(v)}에 들어가요(높을수록 장부가 대비 싼 편).",
                   f"[사실 · C5] 최근 한 달을 뺀 12개월 수익률은 {mom:+.1f}%, 모멘텀 백분위 {m}로 {_third(m)}에 들어가요.",
                   f"[추론 · P1] {_asness_view(v, m)}",
                   "[추론 · P3] 백분위는 같은 날 종목끼리 견준 상대 순위예요. 넓게 나눈 묶음의 평균에서 관찰된 경향이라 한 종목의 앞날을 맞히는 값은 아니라고 봐요."
                   + (" 소형주는 원 연구의 비교 대상이 아니라 참고용으로만 봐 주세요." if outside else "")],
        "meets_criteria": met,
        "sources": [{"title": f"KRX 월말 지표(PBR·시가총액) {mdate}, {day} 종가로 환산"}, {"title": f"네이버 금융 일봉 ~{day}"},
                    {"title": "Asness, Moskowitz & Pedersen (2013) Value and Momentum Everywhere, Journal of Finance 68(3)"},
                    {"title": "알파 팀 규칙 기준표 v1"}]}
    return quant, card


def asness(items: list, uni: list, prices: dict, day: date, mdate: date) -> dict[str, tuple[dict, dict]]:
    """가치(1/PBR)·모멘텀(지난달 말 ÷ 작년 이달 말) 백분위와 그 평균. 비교 대상 안의 상대 순위."""
    by, mom = {x["code"]: x for x in items}, {}
    for c in uni:
        mv = _asness_mom(prices.get(c) or [], day)
        if mv is not None:
            mom[c] = mv
    vp, mp, out = _rank({c: 1 / by[c]["pbr"] for c in uni if (by[c]["pbr"] or 0) > 0}), _rank(mom), {}
    for c in uni:
        if c in vp and c in mp:
            out[c] = _asness_card(by[c], vp[c], mp[c], mom[c], len(uni), day, mdate, False)
    return out


def asness_outside(items: list, uni: list, prices: dict, extra: dict, day: date, mdate: date) -> dict[str, tuple[dict, dict]]:
    """12-14: 비교 대상 밖 종목. 비교 대상(상위 종목)의 순위는 바꾸지 않고, 그 분포 안에서의 위치로 백분위를 매긴다.
    extra: 비교 대상 밖 종목의 일봉 {code: rows}"""
    by = {x["code"]: x for x in items}
    vref = [1 / by[c]["pbr"] for c in uni if (by[c]["pbr"] or 0) > 0]
    mref = [m for m in (_asness_mom(prices.get(c) or [], day) for c in uni) if m is not None]
    out = {}
    for c, rows in extra.items():
        x = by.get(c)
        if c in uni or not x or not (x["pbr"] or 0) > 0:
            continue
        mv = _asness_mom(rows, day)
        if mv is None:
            continue
        out[c] = _asness_card(x, _pos(vref, 1 / x["pbr"]), _pos(mref, mv), mv, len(uni), day, mdate, True)
    return out
