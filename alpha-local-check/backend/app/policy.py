"""투자 표현 기준 자동 검사 (EC2 적재 단계). 학과 서버 1차 필터 다음, 사람 검수 전 단계.

- 금칙 표현: 매수·매도 권유, 목표가, 수익 보장, 매매 지시성 수치(손절·청산·진입)
- 사용자용 데이터에 관리자 전용 필드가 섞이면 적재 단계에서 제거한다(USER_FIELDS 화이트리스트).
"""
import re

DISCLAIMER = "투자 권유가 아닌 교육용 정보이며, 투자 판단과 책임은 이용자에게 있습니다."
PAST_PERF = "과거 성과는 미래 수익을 보장하지 않습니다."
PERSONA_NOTE = "해당 인물·운용사와 무관한 공개 자료 기반 분석입니다."
PRACTICE_BADGE = "연습 체결"

FORBIDDEN = [
    (r"매수\s*(추천|권유|하세요|하십시오|해라|할\s*때|타이밍|기회)", "매수 권유"),
    (r"매도\s*(추천|권유|하세요|하십시오|해라|할\s*때|타이밍)", "매도 권유"),
    (r"(사세요|사라(?![지진질졌져])|담으세요|담아라|파세요|팔아라|팔\s*때입니다|살\s*때입니다)", "매매 권유"),
    (r"목표\s*(가|주가|가격)", "목표가"),
    (r"(수익|원금|이익)\s*(을|이)?\s*(보장|확정)", "수익 보장"),
    (r"((?<!불)확실한|무조건|반드시\s*오|틀림없이|100\s*%)", "단정 표현"),
    (r"(?!청산\s*가치)(손절|청산|진입)\s*(가|선|가격|라인|점)", "매매 지시 수치"),  # '청산가치'(자산 가치 용어)는 제외
    (r"(급등|폭등|상승)\s*(예상|확실|임박)", "가격 예측 단정"),
    (r"(오를|상승할|떨어질|하락할)\s*(것입니다|겁니다|것이다)", "가격 예측 단정"),
    (r"수익률\s*\d+(\.\d+)?\s*%\s*(예상|기대|가능)", "예상 수익률"),
    (r"(성공|상승)\s*확률", "확률 표기"),
]
_RX = [(re.compile(p), why) for p, why in FORBIDDEN]

# 사용자에게 내보내도 되는 필드만 (나머지는 admin_payload로)
USER_FIELDS = {
    "quant_dennis": {"code", "name", "date", "rule_condition_met", "data_check_ok", "past_n", "past_win_rate",
                     "past_payoff", "past_avg_net", "stats_asof"},
    "quant_asness": {"code", "name", "signal_date", "mom", "mom_pct100", "PBR", "value_pct100", "combo_score"},
}
ADMIN_ONLY_KEYS = {"breakout_level", "N", "ref_stop", "exit_level_10d", "stop", "exit", "entry", "score_lgbm",
                   "filter_pass", "prob", "rule_in_position", "close", "tv_rank_pct"}

MAX_BRIEFING_CHARS = 500


def find_issues(text: str) -> list[dict]:
    out = []
    for rx, why in _RX:
        for m in rx.finditer(text or ""):
            out.append({"reason": why, "match": m.group(0), "pos": m.start()})
    return out


def _texts(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [t for k, v in obj.items() if k not in ("sources",) for t in _texts(v)]
    if isinstance(obj, list):
        return [t for v in obj for t in _texts(v)]
    return []


def check_item(kind: str, payload: dict) -> dict:
    """반환: {status: pass|flag, issues:[...]}"""
    issues = []
    for t in _texts(payload):
        issues += find_issues(t)
    leaked = ADMIN_ONLY_KEYS & set(payload.keys())
    if leaked:
        issues.append({"reason": "관리자 전용 필드 포함", "match": ",".join(sorted(leaked))})
    if kind in ("briefing", "opinion_card", "debate", "faq"):
        if not payload.get("sources"):
            issues.append({"reason": "근거 출처 없음", "match": ""})
    if kind == "briefing":
        txt = payload.get("text", "")
        if len(txt) > MAX_BRIEFING_CHARS:
            issues.append({"reason": f"브리핑 길이 초과({len(txt)}자)", "match": ""})
        if not txt.strip():
            issues.append({"reason": "빈 브리핑", "match": ""})
    return {"status": "flag" if issues else "pass", "issues": issues}


def split_user_admin(kind: str, row: dict) -> tuple[dict, dict]:
    allow = USER_FIELDS.get(kind)
    if allow is None:
        return row, {}
    user = {k: v for k, v in row.items() if k in allow}
    admin = {k: v for k, v in row.items() if k not in allow}
    return user, admin
