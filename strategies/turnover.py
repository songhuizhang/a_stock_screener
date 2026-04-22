"""
策略④：换手率
日换手率需在 [min, max]% 之间
"""
from .base import BaseStrategy, CheckResult


class TurnoverStrategy(BaseStrategy):
    name = "换手率"

    def check(self, ctx):
        to = ctx.get("turnover_pct")
        lo, hi = self.cfg.get("min", 5.0), self.cfg.get("max", 10.0)

        if to is None:
            return CheckResult(self.name, False, "无法计算换手率", value=None)

        passed = lo <= to <= hi
        detail = f"换手率 {to:.2f}%（需 {lo}%~{hi}%）"
        return CheckResult(self.name, passed, detail, value=round(to, 2))
