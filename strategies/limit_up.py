"""
策略②：近期涨停
检查过去 N 个交易日内是否有过涨停（涨幅 ≥ threshold%）
"""
from .base import BaseStrategy, CheckResult


class LimitUpStrategy(BaseStrategy):
    name = "近期涨停"

    def check(self, ctx):
        daily_df = ctx.get("daily_df")
        days = self.cfg.get("days", 20)
        threshold = self.cfg.get("threshold", 9.9)

        if daily_df is None or len(daily_df) < 1:
            return CheckResult(self.name, False, "无历史数据")

        recent = daily_df.tail(days)
        had_limit = bool((recent["pctChg"] >= threshold).any())

        if had_limit:
            max_pct = recent["pctChg"].max()
            detail = f"近{days}日最高涨幅 {max_pct:.1f}%，有涨停记录"
        else:
            detail = f"近{days}日无涨停记录"

        return CheckResult(self.name, had_limit, detail, value=had_limit)
