"""
策略包：从 config.yaml 的 strategies 配置构建启用的策略列表
"""
from typing import Dict, Any, List

from .base import BaseStrategy, CheckResult
from .limit_up import LimitUpStrategy
from .volume_ratio import VolumeRatioStrategy
from .turnover import TurnoverStrategy
from .market_cap import MarketCapStrategy
from .vwap import VwapStrategy
from .beat_market import BeatMarketStrategy

# 策略注册表（顺序即执行顺序）
_REGISTRY = [
    ("limit_up",      LimitUpStrategy),
    ("volume_ratio",  VolumeRatioStrategy),
    ("turnover",      TurnoverStrategy),
    ("market_cap",    MarketCapStrategy),
    ("vwap",          VwapStrategy),
    ("beat_market",   BeatMarketStrategy),
]


def build_strategies(cfg: Dict[str, Any]) -> List[BaseStrategy]:
    """根据 config.yaml strategies 节点，返回所有已启用的策略实例"""
    result = []
    for key, cls in _REGISTRY:
        strategy_cfg = cfg.get(key, {})
        strategy = cls(strategy_cfg)
        if strategy.enabled:
            result.append(strategy)
    return result


__all__ = [
    "BaseStrategy", "CheckResult",
    "build_strategies",
    "LimitUpStrategy", "VolumeRatioStrategy", "TurnoverStrategy",
    "MarketCapStrategy", "VwapStrategy", "BeatMarketStrategy",
]
