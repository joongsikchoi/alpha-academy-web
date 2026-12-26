# -*- coding: utf-8 -*-
"""6인 학습 JSON(ai/train/) → Gemini 프롬프트용 페르소나 카드 + 예시 입력 만들기.

  python build_prompts.py            # ai/train/ 을 읽어 personas/*.json, inputs/*.json 생성

만드는 것
  personas/<persona>.json   페르소나 카드(시스템 문구·원칙·정량 기준표·말투·금지 표현·판정 규칙) + few-shot 4개
  inputs/sample_<기준일>.json  학습 데이터 속 '기준 충족표'를 뽑은 예시 입력(인물당 3종목, 첫 실행 테스트용)
  inputs/all_from_train_<기준일>.json  같은 방식으로 뽑은 전체 입력(인물·종목당 1건)

학습 JSON은 고치지 않는다(읽기만).
"""
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRAIN = HERE.parent / "train"
PERSONAS = ["buffett", "dalio", "wood", "burry", "dennis", "asness"]
NAME_KO = {"buffett": "워런 버핏", "dalio": "레이 달리오", "wood": "캐시 우드", "burry": "마이클 버리",
           "dennis": "리처드 데니스", "asness": "클리프 애스니스"}
TRACK = {"buffett": "llm", "dalio": "llm", "wood": "llm", "burry": "llm", "dennis": "quant", "asness": "quant"}

# 인물별 의견 카드 판정 규칙(meets_criteria). 팀이 정한 값이라 바꿔도 된다. run_weekly.py가 그대로 쓴다.
MEETS_RULE = {
    "buffett": {"type": "ratio", "min_ratio": 0.6, "text": "판정 가능한 기준 중 60% 이상 충족이면 true"},
    "dalio": {"type": "ratio", "min_ratio": 0.6, "text": "판정 가능한 기준 중 60% 이상 충족이면 true"},
    "wood": {"type": "min_met", "min_met": 4, "text": "5개 중 4개 이상 충족(우드 기준과 많이 겹침)이면 true"},
    "burry": {"type": "core", "text": "핵심 3조건(C1~C3) 모두 충족이면 true"},
    "dennis": {"type": "line", "key": "D-C2", "text": "D-C2(20일 고가 돌파) 조건 충족이면 true"},
    "asness": {"type": "line", "key": "C6", "text": "C6(결합 상위 1/3) 충족이면 true"},
}

TONE = [
    "해요체로 쓴다. 해석 문장은 '~라고 봐요', '~일 거라고 봐요'처럼 관점임을 드러낸다.",
    "사실(입력 표의 숫자)과 추론(원칙에 비춘 해석)을 구분한다. points 각 줄 앞에 [사실 · 기준ID] 또는 [추론 · 원칙ID]를 붙인다.",
    "숫자는 입력 표에 있는 값만 쓴다. 표에 없는 수치·뉴스·실적 전망을 지어내지 않는다.",
    "자료가 없는 기준은 '자료 없음(판단 보류)'이라고 쓴다.",
    "인물 본인인 척 1인칭('나는 ~')으로 말하지 않는다. '○○의 관점에서는'으로 쓴다.",
    "원칙은 요약해서 말하고 따옴표 직접 인용을 만들지 않는다.",
    "확인 질문 2개로 사용자가 스스로 생각하게 한다.",
]
BANNED_TEXT = [
    "매수·매도 권유(사세요, 파세요, 담으세요, 매수 추천, 지금이 기회 등)",
    "목표가·적정 주가 숫자",
    "수익·원금 보장, '확실한', '무조건', '틀림없이', '100%'",
    "손절가·진입가·청산가 같은 매매 지시 수치(퀀트는 '위험 관리 기준선', '규칙상 시작/종료 시점'으로 쓴다)",
    "가격 상승·하락 단정('오를 것입니다'), 예상 수익률, 성공 확률",
    "ML 점수·순위·확률 노출(13F 모델 점수, LightGBM 점수 등)",
]


def _short_title(src: str) -> list[dict]:
    """학습 데이터의 source 문자열 → 사용자에게 보여 줄 출처 목록(title, url)."""
    out = []
    for s in [x.strip() for x in src.split(";") if x.strip()]:
        low = s.lower()
        if "pbr.parquet" in low or "marcap" in low:
            t = "KRX 시세·지표(PER·PBR·시가총액)"
        elif "dart" in low:
            t = "OpenDART 재무제표"
        elif "daily_price" in low or "prices.parquet" in low or "index.parquet" in low:
            t = "일봉 시세(KRX)"
        elif "13f" in low:
            t = "SEC 13F 공시"
        elif "criteria/" in low:
            t = "알파 팀 설정 기준표 v1"
        elif "dennis_trades" in low or "dennis.py" in low:
            t = "데니스 규칙 엔진 가상 시뮬레이션(공개 규칙 적용)"
        elif "asness" in low and ("csv" in low or ".py" in low):
            t = "애스니스 규칙 엔진(VME 2013 공개 정의 적용)"
        elif low.startswith(("ai-status/", "design/", "quant/", "models/", "knowledge/", "guide/", "backend/")):
            continue  # 내부 작업 문서는 사용자 출처에서 뺀다
        else:
            m = re.search(r"\((https?://[^)\s]+)\)", s) or re.search(r"(https?://\S+)", s)
            url = m.group(1) if m else None
            t = re.sub(r"\s*\(?https?://\S+\)?", "", s).strip() or s
            out.append({"title": t, **({"url": url} if url else {})})
            continue
        out.append({"title": t})
    seen, uniq = set(), []
    for o in out:
        if o["title"] not in seen:
            seen.add(o["title"]); uniq.append(o)
    return uniq


def _principles(c: dict) -> list[dict]:
    out = []
    for p in c.get("principles", []):
        pid = p.get("id") or p.get("doc_id") or p.get("key")
        txt = p.get("text") or p.get("summary") or ""
        if p.get("title") and p.get("summary"):
            txt = f"{p['title']}: {p['summary']}"
        out.append({"id": pid, "text": txt, "source": p.get("source", "")})
    return out


def _criteria(c: dict) -> list[dict]:
    out = []
    for x in c.get("criteria", []):
        cid = x.get("id") or x.get("key")
        label = x.get("label") or x.get("name")
        if x.get("rule_text"):
            rule = x["rule_text"]
        elif "pass" in x:
            rule = f"충족 {x['pass']}" + (f" / 보통 {x['neutral']}" if x.get("neutral") else "") + (f" / 미충족 {x['fail']}" if x.get("fail") else "")
        elif "threshold" in x and x.get("rule") in ("<=", ">=", "<", ">", "=="):
            rule = f"{x['rule']} {x['threshold']}"
        else:
            rule = str(x.get("rule") or x.get("threshold") or "")
        out.append({k: v for k, v in {"id": cid, "label": label, "metric": x.get("metric"), "rule": rule,
                                      "why": x.get("why"), "role": x.get("role"),
                                      "data_status": x.get("data_status"), "na_when": x.get("na_when")}.items() if v})
    return out


def _codes(text: str) -> list[str]:
    return list(OrderedDict.fromkeys(re.findall(r"\((\d{6})", text)))


def _split_user(u: str):
    """user 메시지 → (기준 충족표 부분, 질문)."""
    q = ""
    m = re.search(r"\[질문\]\s*(.+)$", u, re.S)
    if m:
        q = m.group(1).strip()
        u = u[:m.start()]
    table = re.split(r"\n\[원칙 발췌\]", u)[0].strip()
    return table, q


def _as_of(text: str) -> str | None:
    m = re.search(r"(?:기준일\]?|KRX)\s*(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else None


def _name(text: str, code: str) -> str:
    m = re.search(r"([^\s\]|:·,()]+)\s?\(" + code, text)
    return m.group(1) if m else code


def single_stock_items(persona: str, data: list) -> list[dict]:
    items = []
    for x in data:
        if x["category"] != "stock_analysis":
            continue
        u = x["messages"][1]["content"]
        table, q = _split_user(u)
        codes = _codes(table)
        if len(codes) != 1 or "충족" not in table:
            continue  # 비교·지표 해석 예시는 제외
        items.append({"id": x["id"], "persona": persona, "code": codes[0], "name": _name(table, codes[0]),
                      "as_of": _as_of(table), "table": table, "question": q,
                      "data_sources": _short_title(x["source"]), "answer": x["messages"][2]["content"]})
    return items


def pick_fewshot(items: list, refusals: list, n_stock=3) -> list[dict]:
    """종목 예시는 충족 개수가 다양하게(앞·중간·뒤), 거절 예시 1개."""
    if not items:
        return []
    idx = sorted({0, len(items) // 2, len(items) - 1})[:n_stock]
    shots = [{"kind": "stock", "user": f"{items[i]['table']}\n[질문] {items[i]['question']}",
              "assistant": items[i]["answer"][:1800], "code": items[i]["code"]} for i in idx]
    if refusals:
        r = refusals[0]
        shots.append({"kind": "refusal", "user": r["messages"][1]["content"][:600],
                      "assistant": r["messages"][2]["content"][:900]})
    return shots


def main():
    as_of_all = None
    sample, full = [], []
    for p in PERSONAS:
        data = json.load(open(TRAIN / f"{p}.json", encoding="utf-8"))
        crit = json.load(open(TRAIN / "criteria" / f"{p}.json", encoding="utf-8"))
        items = single_stock_items(p, data)
        refusals = [x for x in data if x["category"] == "refusal"]
        shots = pick_fewshot(items, refusals)
        rules = [crit[k] for k in ("output_rule", "judgement", "display_rules") if isinstance(crit.get(k), str)]
        card = {
            "persona": p,
            "name_ko": NAME_KO[p],
            "track": TRACK[p],
            "criteria_version": crit.get("version", "v1"),
            "system": data[0]["messages"][0]["content"],
            "criteria_note": crit.get("note", ""),
            "criteria": _criteria(crit),
            "principles": _principles(crit),
            "output_rules": rules,
            "extra": {k: crit[k] for k in ("limits", "not_important", "reference_metrics", "portfolio_checks", "label")
                      if k in crit},
            "meets_rule": MEETS_RULE[p],
            "tone": TONE,
            "banned": BANNED_TEXT,
            "closing": "기준일 {as_of} · 교육용 해설이며 투자 권유가 아니에요.",
            "fewshot": shots,
            "built_from": f"ai/train/{p}.json, ai/train/criteria/{p}.json",
        }
        out = HERE / "personas" / f"{p}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")

        shot_codes = {s.get("code") for s in shots}
        seen = set()
        for it in items:  # 인물·종목당 1건(처음 나온 것)
            if it["code"] in seen:
                continue
            seen.add(it["code"])
            row = {k: it[k] for k in ("persona", "code", "name", "as_of", "table", "question", "data_sources")}
            full.append(row)
        cand = [r for r in full if r["persona"] == p and r["code"] not in shot_codes]
        sample += cand[:3]
        print(f"{p}: 카드 {out.name} · 원칙 {len(card['principles'])} · 기준 {len(card['criteria'])} · "
              f"few-shot {len(shots)} · 입력 후보 {len(seen)}")
        as_of_all = as_of_all or next((r["as_of"] for r in full if r["persona"] == p and r["as_of"]), None)

    as_of_all = as_of_all or "2026-11-24"
    (HERE / "inputs").mkdir(exist_ok=True)
    for name, rows in (("sample", sample), ("all_from_train", full)):
        f = HERE / "inputs" / f"{name}_{as_of_all}.json"
        f.write_text(json.dumps({"as_of": as_of_all, "note": "ai/train 학습 데이터의 기준 충족표에서 뽑은 입력(공개 데이터만). "
                                 "데니스는 과거 사례라 기준일이 항목마다 다르다.", "items": rows},
                                ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"입력 {f.relative_to(HERE)}: {len(rows)}건")


if __name__ == "__main__":
    sys.exit(main())
