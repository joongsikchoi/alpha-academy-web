"""바구니 시뮬레이션 (단순 계산). 앱도 같은 식을 쓴다. 수익률 예측은 하지 않는다."""
from collections import defaultdict


def summarize(items: list[dict]) -> dict:
    """items: [{code, name, sector, weight}] (weight 합이 1이 아니어도 비율로 정규화)"""
    tot = sum(max(i["weight"], 0) for i in items)
    if tot <= 0:
        return {"count": 0, "top_weight": 0, "top3_weight": 0, "hhi": 0, "effective_n": 0, "sectors": [],
                "max_sector": None, "warnings": []}
    w = sorted(((i, max(i["weight"], 0) / tot) for i in items), key=lambda x: -x[1])
    sec = defaultdict(float)
    for i, x in w:
        sec[i.get("sector") or "기타"] += x
    sectors = sorted(({"sector": s, "weight": round(x, 4)} for s, x in sec.items()), key=lambda d: -d["weight"])
    hhi = sum(x * x for _, x in w)
    warnings = []
    if w[0][1] > 0.3:
        warnings.append(f"한 종목 비중이 {w[0][1]:.0%}로 큽니다. 한 종목의 변동이 바구니 전체에 크게 영향을 줍니다.")
    if sectors[0]["weight"] > 0.5:
        warnings.append(f"{sectors[0]['sector']} 업종 비중이 {sectors[0]['weight']:.0%}로 한 업종에 쏠려 있습니다.")
    if len(w) < 5:
        warnings.append("종목 수가 5개 미만이면 분산 효과가 작습니다.")
    return {"count": len(w), "top_weight": round(w[0][1], 4), "top3_weight": round(sum(x for _, x in w[:3]), 4),
            "hhi": round(hhi, 4), "effective_n": round(1 / hhi, 2), "sectors": sectors,
            "max_sector": sectors[0]["sector"], "warnings": warnings}
