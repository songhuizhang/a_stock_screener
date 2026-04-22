"""
策略基类
"""
from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    value: Any = field(default=None)   # 计算出的数值，用于结果展示


class BaseStrategy:
    name: str = "base"

    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.enabled: bool = cfg.get("enabled", True)

    def check(self, ctx: Dict[str, Any]) -> CheckResult:
        """
        ctx 包含:
          code, name, price, gain_pct, volume,
          daily_df, minute_df, minute_date,
          float_shares, volume_ratio, turnover_pct, market_cap_yi,
          index_change
        """
        raise NotImplementedError
