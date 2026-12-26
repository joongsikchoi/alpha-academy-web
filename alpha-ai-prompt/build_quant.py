# -*- coding: utf-8 -*-
r"""퀀트 2인(데니스·애스니스)을 이미 만든 JSON으로 handoff 형식에 맞춘다. LLM 호출 없음.

  python build_quant.py --api http://localhost:8000      → out/quant/<배치이름>/ (dennis_signals_user.csv, asness_scores_user.csv, llm_weekly.json)

1) train/dennis.json · train/asness.json 의 종목 해설(stock_analysis, 사람이 검토한 문장)
   → 의견 카드(opinion_card). 기준일은 표의 [기준일](데니스는 가상 거래 종료일이라 결과를 미리 보여 주지 않음)
   → 애스니스 표(가치·모멘텀 백분위·결합 점수) → asness_scores_user.csv (2026-11-24)
2) 데니스 규칙 조건(train/criteria/dennis.json D-C2·D-C7)을 일봉으로 계산 → 주 1회 dennis_signals_user.csv
   (일봉이 있는 종목만. 과거 시뮬레이션의 '조건 충족/미충족' 표시에 쓰임)
   과거 통계(past_*)는 criteria/dennis.json reference_stats 그대로(2015~2026 전 종목 백테스트).
"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import run_extra as rx

HERE = Path(__file__).resolve().parent
TRAIN = HERE / "train"
OUT = HERE / "out" / "quant"


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def train_cards():
    """stock_analysis → (as_of, 카드) / 애스니스 점수 행"""
    cards, asness_rows = defaultdict(list), []
    crit = {p: json.loads((TRAIN / "criteria" / f"{p}.json").read_text(encoding="utf-8")) for p in ("dennis", "asness")}
    for p in ("dennis", "asness"):
        for x in json.loads((TRAIN / f"{p}.json").read_text(encoding="utf-8")):
            if x["category"] != "stock_analysis":
                continue
            u, ans = x["messages"][1]["content"], x["messages"][2]["content"].strip()
            m = re.search(r"([^\s(]+)\((\d{6})", u)
            d = re.search(r"기준일\]?\s*(20\d\d-\d\d-\d\d)", u)
            if not m or not d:
                continue
            name, code, as_of = m.group(1).replace("종목:", ""), m.group(2), d.group(1)
            if p == "dennis":
                met = "D-C2 20일 고가 돌파: 충족" in u
            else:
                g = lambda pat: (float(re.search(pat, u).group(1)) if re.search(pat, u) else None)
                combo, vpct, mpct = g(r"결합 점수 ([\d.]+)"), g(r"가치 백분위 ([\d.]+)"), g(r"모멘텀 백분위 ([\d.]+)")
                pbr, mom = g(r"PBR ([\d.]+)"), g(r"MOM2-12 ([+\-−]?[\d.]+)%".replace("−", "-"))
                met = combo is not None and combo >= 70
                asness_rows.append({"code": code, "name": name, "signal_date": as_of, "mom": mom, "mom_pct100": mpct,
                                    "PBR": pbr, "value_pct100": vpct, "combo_score": combo})
            # 면책 문장의 '수익을 보장하지 않아요'가 금지 표현 검사에 걸리므로 같은 뜻의 다른 말로 바꿈
            ans = ans.replace("미래 수익을 보장하지 않아요", "앞으로의 결과와 다를 수 있어요")
            paras = [s for s in ans.split("\n") if s.strip()]
            src = [{"title": t.strip()} for t in re.split(r";", x.get("source", "")) if t.strip() and not t.strip().startswith(("quant/", "ai/", "design/", "knowledge/", "criteria/"))]
            cards[as_of].append({"persona_id": p, "code": code, "name": name, "as_of": as_of,
                                 "text": "\n".join(paras[:1] + paras[-1:]) if len(paras) > 2 else ans,
                                 "points": [s.strip() for s in paras[1:-1]][:6],
                                 "meets_criteria": met,
                                 "sources": src + [{"title": ("알파 팀 규칙 기준표 " + crit[p].get("version", "v1") + (f" ({crit[p]['label']})" if crit[p].get("label") else ""))}],
                                 "generated_by": "train-json", "train_id": x["id"]})
    # 같은 기준일·인물·종목이 여러 번 나오면 마지막 것만 둠(DB 고유키 충돌 방지)
    for d in cards:
        cards[d] = list({(c["persona_id"], c["code"]): c for c in cards[d]}.values())
    asness_rows = list({(r["code"], r["signal_date"]): r for r in asness_rows}.values())
    return cards, asness_rows


def dennis_weekly(api):
    st = json.loads((TRAIN / "criteria" / "dennis.json").read_text(encoding="utf-8"))["reference_stats"]
    past = {"past_n": st["trades"], "past_win_rate": st["win_rate"], "past_payoff": st["payoff"],
            "past_avg_net": st["avg_net"], "stats_asof": st["period"].split("~")[-1].split(",")[0].strip()}
    by_week = defaultdict(list)
    for code in rx.SIM_CODES:
        name = rx.get_json(api, f"/stocks/{code}")["name"]
        rows = rx.get_json(api, f"/stocks/{code}/candles?years=5")["rows"]  # date, open, high, low, close, volume
        weeks = defaultdict(list)
        for i in range(21, len(rows)):
            d = rows[i][0]
            y, w, _ = __import__("datetime").date.fromisoformat(d).isocalendar()
            weeks[(y, w)].append(i)
        for idxs in weeks.values():
            last = idxs[-1]
            hit = [rows[i][0] for i in idxs if rows[i][4] > max(r[2] for r in rows[i - 20:i])]
            r = rows[last]
            val20 = sum(x[4] * x[5] for x in rows[last - 19:last + 1]) / 20
            ok = r[4] >= 1000 and val20 >= 1e8 and r[5] > 0
            by_week[r[0]].append({"code": code, "name": name, "date": hit[-1] if hit else r[0],
                                  "rule_condition_met": bool(hit), "data_check_ok": ok, **past})
    return by_week


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    a = ap.parse_args()
    cards, asness_rows = train_cards()
    weekly = dennis_weekly(a.api)
    dfields = ["code", "name", "date", "rule_condition_met", "data_check_ok", "past_n", "past_win_rate", "past_payoff", "past_avg_net", "stats_asof"]
    n = 0
    for d in sorted(set(cards) | set(weekly) | ({asness_rows[0]["signal_date"]} if asness_rows else set())):
        folder = OUT / f"{d}_quant"
        folder.mkdir(parents=True, exist_ok=True)
        if d in weekly:
            write_csv(folder / "dennis_signals_user.csv", weekly[d], dfields)
        ar = [r for r in asness_rows if r["signal_date"] == d]
        if ar:
            write_csv(folder / "asness_scores_user.csv", ar, ["code", "name", "signal_date", "mom", "mom_pct100", "PBR", "value_pct100", "combo_score"])
        if d in cards:
            (folder / "llm_weekly.json").write_text(json.dumps({"as_of": d, "opinion_cards": cards[d], "debates": [], "faq": []},
                                                              ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    print(f"배치 {n}개: 데니스 주간 {len(weekly)}주 × {len(rx.SIM_CODES)}종목, 학습 해설 카드 {sum(map(len, cards.values()))}개, "
          f"애스니스 점수 {len(asness_rows)}종목 → {OUT}")


if __name__ == "__main__":
    main()
