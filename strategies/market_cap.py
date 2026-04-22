"""
策略⑤：流通市值
流通市值需在 [min, max] 亿元之间
"""
from .base import BaseStrategy, CheckResult


class MarketCapStrategy(BaseStrategy):
    name = "流通市值"

    def check(self, ctx):
        mc = ctx.get("market_cap_yi")
        lo, hi = self.cfg.get("min", 50.0), self.cfg.get("max", 200.0)

        if mc is None:
            return CheckResult(self.name, False, "无法计算市值", value=None)

        passed = lo <= mc <= hi
        detail = f"流通市值 {mc:.1f}亿（需 {lo:.0f}~{hi:.0f}亿）"
        return CheckResult(self.name, passed, detail, value=round(mc, 1))
