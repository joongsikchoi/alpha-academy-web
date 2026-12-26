# -*- coding: utf-8 -*-
"""금지 표현 필터. backend/app/policy.py(EC2 적재 검사)와 ai/train/validate.py의 목록을 합쳤다.
PC에서 먼저 걸러서, 관리자 검수 대기에 '권유 표현' 카드가 올라가지 않게 한다.
"""
import re

FORBIDDEN = [
    (r"매수\s*(추천|권유|하세요|하십시오|해라|할\s*때|타이밍|기회)", "매수 권유"),
    (r"매도\s*(추천|권유|하세요|하십시오|해라|할\s*때|타이밍)", "매도 권유"),
    (r"(사세요|사라|담으세요|담아라|파세요|팔아라|팔\s*때입니다|살\s*때입니다|지금이\s*기회)", "매매 권유"),
    (r"목표\s*(가|주가|가격)", "목표가"),
    (r"적정\s*주가는?\s*\d", "목표가"),
    (r"\d[\d,]*\s*원까지\s*(오|상승)", "목표가"),
    (r"(수익|원금|이익)(률)?\s*(을|이)?\s*(보장|확정)", "수익 보장"),
    (r"손실\s*없는", "수익 보장"),
    (r"((?<!불)확실한|확실히\s*오|무조건|반드시\s*오|틀림없이|100\s*%)", "단정 표현"),
    (r"(손절|청산|진입)\s*(가|선|가격|라인|점)", "매매 지시 수치"),
    (r"(급등|폭등|상승)\s*(예상|확실|임박)", "가격 예측 단정"),
    (r"(오를|상승할|떨어질|하락할)\s*(것입니다|겁니다|것이다)", "가격 예측 단정"),
    (r"수익률\s*\d+(\.\d+)?\s*%\s*(예상|기대|가능)", "예상 수익률"),
    (r"(성공|상승)\s*확률", "확률 표기"),
    (r"나는\s*(워런\s*)?버핏|나는\s*(레이\s*)?달리오|나는\s*(캐시\s*)?우드|나는\s*(마이클\s*)?버리|"
     r"나는\s*(리처드\s*)?데니스|나는\s*(클리프\s*)?애스니스|제가\s*(버핏|달리오|우드|버리|데니스|애스니스)", "인물 사칭"),
    (r"(LightGBM|lgbm|AUC|score_lgbm|모델\s*점수|예측\s*점수)", "ML 점수 노출"),
]
_RX = [(re.compile(p, re.I), why) for p, why in FORBIDDEN]


def find_issues(text: str) -> list[dict]:
    out = []
    for rx, why in _RX:
        for m in rx.finditer(text or ""):
            out.append({"reason": why, "match": m.group(0)})
    return out


def check_card(card: dict) -> list[dict]:
    """의견 카드(text, points)에서 금지 표현을 찾는다. sources는 검사하지 않는다."""
    texts = [card.get("text", "")] + list(card.get("points", []))
    issues = []
    for t in texts:
        issues += find_issues(t)
    return issues


if __name__ == "__main__":
    for s in ["지금 매수하세요. 목표가 12만원.", "버핏의 관점에서는 꾸준한 ROE를 볼 거라고 봐요.",
              "손절가는 5만 원", "나는 버핏이다", "수익률 20% 기대"]:
        print(s, "→", find_issues(s))
