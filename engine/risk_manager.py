# engine/risk_manager.py
# ── Risk Manager ───────────────────────────────────────────────────────────────
# SOURCE: Extracted UNCHANGED from bot/risk_manager.py
# CHANGE: Removed broken import (TRADE_SIZE was missing from original config).
#         Now accepts balance/trade_size as constructor args with sensible defaults.
# ──────────────────────────────────────────────────────────────────────────────


class RiskManager:
    def __init__(self, balance: float = 1000.0, trade_size: float = 10.0):
        self.balance    = balance
        self.trade_size = trade_size

    def can_trade(self) -> bool:
        return self.balance >= self.trade_size

    def apply_result(self, win: bool, payout: float = 0.8) -> float:
        if win:
            self.balance += self.trade_size * payout
        else:
            self.balance -= self.trade_size
        return self.balance
