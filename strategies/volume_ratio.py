"""
策略③：量比
量比 = 今日成交量 / 近 5 日均量，需 > min
"""
from .base import BaseStrategy, CheckResult


class VolumeRatioStrategy(BaseStrategy):
    name = "量比"

    def check(self, ctx):
        vr = ctx.get("volume_ratio")
        min_vr = self.cfg.get("min", 1.0)

        if vr is None:
            return CheckResult(self.name, False, "无法计算量比", value=None)

        passed = vr > min_vr
        detail = f"量比 {vr:.2f}（需 > {min_vr}）"
        return CheckResult(self.name, passed, detail, value=round(vr, 2))
