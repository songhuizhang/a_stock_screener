"""
实时行情数据（akshare 新浪源）
"""
import warnings
from typing import List, Dict

import pandas as pd
import akshare as ak

warnings.filterwarnings("ignore")


def fetch_spot(prefixes: tuple) -> pd.DataFrame:
    """获取 A 股实时行情，过滤指定代码前缀的板块"""
    df = ak.stock_zh_a_spot()

    df["code"] = df["代码"].astype(str).str.strip()
    # 新浪源代码带市场前缀（如 sz002001），提取纯数字部分
    df["code_num"] = df["code"].str.replace(r"^[a-z]{2}", "", regex=True)
    df = df[df["code_num"].str.startswith(prefixes)].copy()

    numeric_cols = ["最新价", "涨跌额", "涨跌幅", "买入", "卖出",
                    "昨收", "今开", "最高", "最低", "成交量", "成交额"]
    for c in numeric_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    return df


def fetch_index_change(index_codes: Dict[str, str]) -> float:
    """获取大盘平均涨跌幅（多指数均值）"""
    try:
        df = ak.stock_zh_index_spot_sina()
        df["code"] = df["代码"].astype(str).str.strip()
        df["涨跌幅"] = pd.to_numeric(df["涨跌幅"], errors="coerce")

        changes = []
        for _name, code in index_codes.items():
            row = df[df["code"] == code]
            if not row.empty:
                changes.append(row["涨跌幅"].values[0])

        if changes:
            return sum(changes) / len(changes)
    except Exception:
        pass
    return 0.0
