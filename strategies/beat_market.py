"""
策略⑦：强于大盘
个股涨幅需超过大盘平均涨跌幅
"""
from .base import BaseStrategy, CheckResult


class BeatMarketStrategy(BaseStrategy):
    name = "强于大盘"

    def check(self, ctx):
        gain_pct = ctx.get("gain_pct", 0.0)
        index_change = ctx.get("index_change", 0.0)

        passed = gain_pct > index_change
        detail = f"个股 {gain_pct:+.2f}% vs 大盘 {index_change:+.2f}%"
        return CheckResult(self.name, passed, detail, value=gain_pct - index_change)
