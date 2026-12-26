"""거래비용 (설계 3-3). 왕복 약 0.43%.
수수료 편도 0.015%, 증권거래세(농특세 포함) 매도 0.20%, 슬리피지 편도 0.10%.
"""
COMMISSION = 0.00015
SELL_TAX = 0.0020
SLIPPAGE = 0.0010


def net_return(entry_px: float, exit_px: float, mult: float = 1.0) -> float:
    """매수 진입·매도 청산 1건의 비용 차감 순수익률. mult=2 이면 비용 2배 민감도."""
    buy = entry_px * (1 + (COMMISSION + SLIPPAGE) * mult)
    sell = exit_px * (1 - (COMMISSION + SLIPPAGE + SELL_TAX) * mult)
    return sell / buy - 1


ROUND_TRIP = 2 * COMMISSION + SELL_TAX + 2 * SLIPPAGE  # 0.0043
