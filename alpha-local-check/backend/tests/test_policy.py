from app.policy import check_item, find_issues, split_user_admin


def test_forbidden_phrases():
    for t in ["지금 매수하세요", "목표가 9만원", "수익을 보장합니다", "손절선은 5만원", "무조건 오릅니다", "상승할 것입니다",
              "수익률 20% 예상", "성공 확률 70%"]:
        assert find_issues(t), t


def test_clean_text_passes():
    t = "버크셔의 과거 편입 패턴에 비추어 보면 이 기업은 꾸준한 현금 흐름이 눈에 띕니다. 기준일 2026-11-25."
    assert check_item("briefing", {"text": t, "sources": [{"title": "주주서한 2024"}]})["status"] == "pass"


def test_missing_sources_flag():
    r = check_item("opinion_card", {"text": "가치 기준에서 점수가 높은 편입니다."})
    assert r["status"] == "flag" and r["issues"][0]["reason"] == "근거 출처 없음"


def test_split_removes_stop_levels():
    row = {"code": "005930", "name": "삼성전자", "rule_condition_met": True, "data_check_ok": True,
           "ref_stop": 60000, "exit_level_10d": 61000, "score_lgbm": 0.7, "N": 1200}
    user, admin = split_user_admin("quant_dennis", row)
    assert not {"ref_stop", "exit_level_10d", "score_lgbm", "N"} & set(user)
    assert admin["ref_stop"] == 60000
    assert check_item("quant_dennis", user)["status"] == "pass"


def test_liquidation_value_is_not_a_trade_instruction():
    assert find_issues("순유동자산이나 청산가치에 비해 싼지, 청산 가치가 얼마인지 본다") == []
    for t in ("청산가는 5만원", "청산 가격", "손절가", "손절선", "진입가"):
        assert find_issues(t), t


def test_uncertain_is_not_a_certainty_claim():
    """'불확실한'은 단정 표현이 아니다. '확실한'은 계속 걸린다"""
    from app.policy import find_issues as f
    assert f("불확실한 사업의 가치") == []
    assert f("확실한 수익") and f("불확실한 시장에서도 확실한 종목")
