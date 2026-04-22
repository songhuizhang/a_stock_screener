"""
历史 K 线数据（baostock）+ 指标计算工具函数
"""
import time
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import baostock as bs


# ── 代码格式转换 ──────────────────────────────────────────────
def to_bs_code(code: str) -> str:
    """新浪纯数字代码 -> baostock 格式（sz.002001）"""
    code = str(code).strip()
    first = code[0]
    if first in ("0", "2", "3"):
        return f"sz.{code}"
    elif first == "6":
        return f"sh.{code}"
    elif first in ("4", "8"):
        return f"bj.{code}"
    return f"sz.{code}"


def get_trade_date(offset: int = 0) -> str:
    """近似获取交易日（YYYYMMDD），跳过周末"""
    d = datetime.now() - timedelta(days=offset)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime("%Y%m%d")


# ── 数据获取 ─────────────────────────────────────────────────
def fetch_daily(bs_code: str, days: int = 25, retries: int = 3) -> Optional[pd.DataFrame]:
    """获取历史日线 K 线"""
    end = datetime.now().strftime("%Y-%m-%d")
    start = (datetime.now() - timedelta(days=days + 10)).strftime("%Y-%m-%d")

    for _ in range(retries):
        rs = bs.query_history_k_data_plus(
            bs_code,
            "date,code,open,high,low,close,volume,amount,turn,pctChg",
            start_date=start, end_date=end,
            frequency="d", adjustflag="3",
        )
        if rs is None:
            time.sleep(0.5)
            continue

        data = []
        while (rs.error_code == "0") & rs.next():
            data.append(rs.get_row_data())

        if data:
            df = pd.DataFrame(data, columns=rs.fields)
            for c in ["open", "high", "low", "close", "volume", "amount", "turn", "pctChg"]:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            return df

        time.sleep(0.5)

    return None


def fetch_minute(bs_code: str, date_str: str) -> Optional[pd.DataFrame]:
    """获取 5 分钟 K 线（date_str: YYYYMMDD 或 YYYY-MM-DD）"""
    if len(date_str) == 8:
        date_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"

    rs = bs.query_history_k_data_plus(
        bs_code,
        "date,time,code,open,high,low,close,volume,amount",
        start_date=date_str, end_date=date_str,
        frequency="5", adjustflag="3",
    )
    if rs is None:
        return None

    data = []
    while (rs.error_code == "0") & rs.next():
        data.append(rs.get_row_data())

    if not data:
        return None

    df = pd.DataFrame(data, columns=rs.fields)
    for c in ["open", "high", "low", "close", "volume", "amount"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["time_hm"] = df["time"].str[8:12]
    return df


# ── 指标计算 ─────────────────────────────────────────────────
def calc_float_shares(daily_df: pd.DataFrame) -> Optional[float]:
    """从最近一条 K 线推算流通股本（股）"""
    if daily_df is None or len(daily_df) < 1:
        return None
    latest = daily_df.iloc[-1]
    vol, turn = latest.get("volume"), latest.get("turn")
    if pd.isna(vol) or pd.isna(turn) or turn <= 0:
        return None
    return vol / (turn / 100.0)


def calc_volume_ratio(daily_df: pd.DataFrame, today_volume: float) -> Optional[float]:
    """量比 = 今日成交量 / 近 5 日均量"""
    if daily_df is None or len(daily_df) < 5:
        return None
    avg_5d = daily_df.tail(5)["volume"].mean()
    if pd.isna(avg_5d) or avg_5d <= 0:
        return None
    return today_volume / avg_5d


def calc_turnover(today_volume: float, float_shares: Optional[float]) -> Optional[float]:
    """换手率（%）= 今日成交量 / 流通股本 × 100"""
    if float_shares is None or float_shares <= 0:
        return None
    return (today_volume / float_shares) * 100.0


def calc_market_cap(price: float, float_shares: Optional[float]) -> Optional[float]:
    """流通市值（亿元）= 股价 × 流通股本 / 1e8"""
    if float_shares is None or float_shares <= 0 or pd.isna(price):
        return None
    return (price * float_shares) / 1e8
