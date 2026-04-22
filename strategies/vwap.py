"""
策略⑥：分时均价线（VWAP）
股价需稳站分时均价线上方，且尾盘持续在线上
"""
from .base import BaseStrategy, CheckResult


class VwapStrategy(BaseStrategy):
    name = "分时均价线"

    def check(self, ctx):
        minute_df = ctx.get("minute_df")
        minute_date = ctx.get("minute_date", "")
        above_ratio_threshold = self.cfg.get("above_ratio", 0.75)

        if minute_df is None or len(minute_df) < 10:
            return CheckResult(self.name, False, "无分钟线数据")

        df = minute_df.copy()
        df["cum_amount"] = df["amount"].cumsum()
        df["cum_volume"] = df["volume"].cumsum()
        df["vwap"] = df["cum_amount"] / df["cum_volume"]

        # 1. 收盘价在均价线上方
        last_close = df["close"].iloc[-1]
        last_vwap = df["vwap"].iloc[-1]
        close_above = last_close >= last_vwap

        # 2. 大部分时间在均价线上方
        above_count = (df["close"] >= df["vwap"]).sum()
        above_ratio = above_count / len(df)

        # 3. 后 1/3 时段持续在均线上方
        third_idx = len(df) * 2 // 3
        late_above = (df["close"].iloc[third_idx:] >= df["vwap"].iloc[third_idx:]).all()

        passed = above_ratio >= above_ratio_threshold and close_above and late_above

        date_tag = f"[{minute_date}] " if minute_date else ""
        detail = (
            f"{date_tag}均价线上方 {above_ratio:.0%}，"
            f"收盘{'✓' if close_above else '✗'}，"
            f"尾盘{'站稳' if late_above else '未站稳'}"
        )
        return CheckResult(self.name, passed, detail, value=f"{above_ratio:.0%}")
