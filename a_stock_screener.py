#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A股尾盘选股策略筛选器 (基于 akshare + baostock)
═══════════════════════════════════════════════════════
7条核心策略:
  ① 时间: 建议 14:30 后运行(尾盘)
  ② 范围: 中小板(002/003开头), 涨幅 3%-5%
  ③ 活性: 近20个交易日有过涨停(涨幅≥9.9%)
  ④ 量比: > 1
  ⑤ 换手: 5% ~ 10%
  ⑥ 市值: 流通市值 50亿 ~ 200亿
  ⑦ 分时: 股价稳站分时均价线上方, 走势强于大盘

数据源:
  - 实时行情: akshare (新浪源)
  - 历史K线/分钟线: baostock
  - 大盘指数: akshare (新浪源)

运行环境:
  pip install akshare baostock pandas

作者: Hermes Agent
日期: 2026-04-21
"""

import os
import sys
import time
import warnings
from datetime import datetime, timedelta
from typing import Optional, Tuple, List, Dict, Any

import pandas as pd

# ── 清理代理环境(防止Clash等代理干扰国内数据源) ──
for k in list(os.environ.keys()):
    if 'proxy' in k.lower():
        del os.environ[k]

import akshare as ak
import baostock as bs

warnings.filterwarnings('ignore')

# ═══════════════════════════════════════════════════
# 配置参数
# ═══════════════════════════════════════════════════
class Config:
    # 板块 & 涨幅
    SME_PREFIXES = ('002', '003')          # 中小板代码前缀
    GAIN_MIN = 3.0                         # 最小涨幅(%)
    GAIN_MAX = 5.0                         # 最大涨幅(%)

    # 量比 & 换手
    VOLUME_RATIO_MIN = 1.0                 # 量比下限
    TURNOVER_MIN = 5.0                     # 换手率下限(%)
    TURNOVER_MAX = 10.0                    # 换手率上限(%)

    # 市值
    MARKET_CAP_MIN = 50.0                  # 流通市值下限(亿元)
    MARKET_CAP_MAX = 200.0                 # 流通市值上限(亿元)

    # 涨停判定
    LIMIT_UP_THRESHOLD = 9.9               # 涨停涨幅阈值(%)
    LIMIT_UP_DAYS = 20                     # 检查涨停的历史天数

    # 分时
    VWAP_ABOVE_RATIO = 0.75                # 站在均价线上方的分钟比例阈值

    # 大盘对比
    INDEX_CODES = {
        '上证指数': 'sh000001',
        '深证成指': 'sz399001',
    }

    # 请求速率限制(秒)
    SLEEP_PER_STOCK = 0.25
    BAOSTOCK_RETRIES = 3


# ═══════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════
def now_str(fmt: str = '%Y-%m-%d %H:%M:%S') -> str:
    return datetime.now().strftime(fmt)


def log(msg: str, level: str = 'INFO'):
    prefix = {'INFO': 'ℹ️ ', 'OK': '✅', 'WARN': '⚠️ ', 'ERR': '❌', 'HIT': '🎯'}.get(level, '  ')
    print(f"[{now_str()}] {prefix} {msg}", flush=True)


def to_baostock_code(code: str) -> str:
    """新浪纯数字代码 -> baostock 格式代码"""
    code = str(code).strip()
    first = code[0]
    if first in ('0', '2', '3'):
        return f"sz.{code}"
    elif first == '6':
        return f"sh.{code}"
    elif first in ('4', '8'):
        return f"bj.{code}"
    return f"sz.{code}"


def get_trade_date(offset: int = 0) -> str:
    """获取最近交易日(YYYYMMDD)"""
    d = datetime.now() - timedelta(days=offset)
    # 简单跳过周末(更精确应查交易日历, 这里做近似)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime('%Y%m%d')


# ═══════════════════════════════════════════════════
# 数据获取层
# ═══════════════════════════════════════════════════
def fetch_sina_spot() -> pd.DataFrame:
    """获取新浪A股实时行情, 过滤出中小板"""
    log("正在获取 A股实时行情 (新浪源)...")
    df = ak.stock_zh_a_spot()

    df['code'] = df['代码'].astype(str).str.strip()
    # 新浪源代码带市场前缀(如 sz002001), 提取数字部分后筛选
    df['code_num'] = df['code'].str.replace(r'^[a-z]{2}', '', regex=True)
    df = df[df['code_num'].str.startswith(Config.SME_PREFIXES)].copy()

    numeric_cols = ['最新价', '涨跌额', '涨跌幅', '买入', '卖出',
                    '昨收', '今开', '最高', '最低', '成交量', '成交额']
    for c in numeric_cols:
        df[c] = pd.to_numeric(df[c], errors='coerce')

    log(f"中小板股票共 {len(df)} 只")
    return df


def fetch_index_change() -> float:
    """获取大盘平均涨跌幅(上证+深证平均)"""
    try:
        df = ak.stock_zh_index_spot_sina()
        df['code'] = df['代码'].astype(str).str.strip()
        df['涨跌幅'] = pd.to_numeric(df['涨跌幅'], errors='coerce')

        changes = []
        for name, code in Config.INDEX_CODES.items():
            row = df[df['code'] == code]
            if not row.empty:
                changes.append(row['涨跌幅'].values[0])

        if changes:
            avg = sum(changes) / len(changes)
            log(f"大盘平均涨跌幅: {avg:+.3f}%")
            return avg
    except Exception as e:
        log(f"获取大盘指数失败: {e}", 'WARN')
    return 0.0


def fetch_baostock_daily(bs_code: str, days: int = 25) -> Optional[pd.DataFrame]:
    """获取 baostock 历史日线K线"""
    end = datetime.now().strftime('%Y-%m-%d')
    start = (datetime.now() - timedelta(days=days + 10)).strftime('%Y-%m-%d')

    for attempt in range(Config.BAOSTOCK_RETRIES):
        rs = bs.query_history_k_data_plus(
            bs_code,
            'date,code,open,high,low,close,volume,amount,turn,pctChg',
            start_date=start, end_date=end,
            frequency='d', adjustflag='3'
        )
        if rs is None:
            time.sleep(0.5)
            continue

        data = []
        while (rs.error_code == '0') & rs.next():
            data.append(rs.get_row_data())

        if data:
            df = pd.DataFrame(data, columns=rs.fields)
            for c in ['open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']:
                df[c] = pd.to_numeric(df[c], errors='coerce')
            return df

        time.sleep(0.5)

    return None


def fetch_baostock_minute(bs_code: str, date_str: str) -> Optional[pd.DataFrame]:
    """
    获取 baostock 5分钟K线
    date_str: YYYYMMDD 格式, 内部转换为 baostock 要求的 YYYY-MM-DD
    """
    # baostock 要求 YYYY-MM-DD 格式
    if len(date_str) == 8:
        date_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"

    rs = bs.query_history_k_data_plus(
        bs_code,
        'date,time,code,open,high,low,close,volume,amount',
        start_date=date_str, end_date=date_str,
        frequency='5', adjustflag='3'
    )
    if rs is None:
        return None

    data = []
    while (rs.error_code == '0') & rs.next():
        data.append(rs.get_row_data())

    if not data:
        return None

    df = pd.DataFrame(data, columns=rs.fields)
    for c in ['open', 'high', 'low', 'close', 'volume', 'amount']:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    df['time_hm'] = df['time'].str[8:12]
    return df


# ═══════════════════════════════════════════════════
# 指标计算层
# ═══════════════════════════════════════════════════
def calc_float_shares(daily_df: pd.DataFrame) -> Optional[float]:
    """
    从最近一条K线推算流通股本(股)
    公式: 流通股本 = 成交量 / (换手率/100)
    """
    if daily_df is None or len(daily_df) < 1:
        return None
    latest = daily_df.iloc[-1]
    vol = latest.get('volume')
    turn = latest.get('turn')
    if pd.isna(vol) or pd.isna(turn) or turn <= 0:
        return None
    return vol / (turn / 100.0)


def check_limit_up(daily_df: pd.DataFrame, days: int = 20, threshold: float = 9.9) -> bool:
    """检查近N日是否有涨停"""
    if daily_df is None or len(daily_df) < 1:
        return False
    recent = daily_df.tail(days)
    return bool((recent['pctChg'] >= threshold).any())


def calc_volume_ratio(daily_df: pd.DataFrame, today_volume: float) -> Optional[float]:
    """
    计算量比 (简化版)
    量比 = 今日成交量 / 近5个交易日平均成交量
    注: 尾盘时分已交易约87.5%, 此简化版略偏保守, 实际量比会稍高
    """
    if daily_df is None or len(daily_df) < 5:
        return None
    avg_5d = daily_df.tail(5)['volume'].mean()
    if pd.isna(avg_5d) or avg_5d <= 0:
        return None
    return today_volume / avg_5d


def calc_turnover(today_volume: float, float_shares: Optional[float]) -> Optional[float]:
    """计算今日换手率(%)"""
    if float_shares is None or float_shares <= 0:
        return None
    return (today_volume / float_shares) * 100.0


def calc_market_cap(price: float, float_shares: Optional[float]) -> Optional[float]:
    """计算流通市值(亿元)"""
    if float_shares is None or float_shares <= 0 or pd.isna(price):
        return None
    return (price * float_shares) / 1e8


def analyze_vwap(minute_df: Optional[pd.DataFrame]) -> Tuple[bool, str]:
    """
    分析分时均价线(VWAP)走势
    返回: (是否满足, 描述信息)
    """
    if minute_df is None or len(minute_df) < 10:
        return False, "无分钟线数据"

    df = minute_df.copy()
    df['cum_amount'] = df['amount'].cumsum()
    df['cum_volume'] = df['volume'].cumsum()
    df['vwap'] = df['cum_amount'] / df['cum_volume']

    # 1. 收盘价/最后价在均价线上方
    last_close = df['close'].iloc[-1]
    last_vwap = df['vwap'].iloc[-1]
    close_above = last_close >= last_vwap

    # 2. 大部分时间在均价线上方
    above_count = (df['close'] >= df['vwap']).sum()
    above_ratio = above_count / len(df)

    # 3. 趋势: 后1/3时段是否持续在均价线上方
    third_idx = len(df) * 2 // 3
    late_above = (df['close'].iloc[third_idx:] >= df['vwap'].iloc[third_idx:]).all()

    ok = above_ratio >= Config.VWAP_ABOVE_RATIO and close_above and late_above
    info = (f"均价线上方{above_ratio:.0%}, "
            f"收盘{'在' if close_above else '不在'}均线上方, "
            f"尾盘{'站稳' if late_above else '未站稳'}")
    return ok, info


# ═══════════════════════════════════════════════════
# 核心筛选逻辑
# ═══════════════════════════════════════════════════
def screen() -> List[Dict[str, Any]]:
    """执行7条策略筛选"""
    print("\n" + "═" * 65)
    print("   A股尾盘选股策略筛选器")
    print("═" * 65)

    now = datetime.now()
    log(f"当前时间: {now.strftime('%H:%M')}")

    # ── ① 时间提醒 ──
    if now.hour < 14 or (now.hour == 14 and now.minute < 30):
        log("尚未到尾盘时间(14:30), 建议尾盘运行以获得更准确的实时数据", 'WARN')
    else:
        log("尾盘时间已至, 开始筛选", 'OK')

    # ── 获取大盘涨跌幅 ──
    index_change = fetch_index_change()

    # ── ② 获取实时行情 & 基础筛选 ──
    spot_df = fetch_sina_spot()
    filtered = spot_df[
        (spot_df['涨跌幅'] >= Config.GAIN_MIN) &
        (spot_df['涨跌幅'] <= Config.GAIN_MAX)
    ].copy()

    log(f"涨幅 {Config.GAIN_MIN}%~{Config.GAIN_MAX}% 筛选后: {len(filtered)} 只")
    if len(filtered) == 0:
        log("没有符合条件的股票, 筛选结束")
        return []

    # ── 登录 baostock ──
    lg = bs.login()
    log(f"baostock 登录: {lg.error_msg}", 'OK' if lg.error_code == '0' else 'ERR')

    today_str = now.strftime('%Y%m%d')
    yesterday_str = get_trade_date(offset=1)

    results: List[Dict[str, Any]] = []
    total = len(filtered)

    for idx, (_, row) in enumerate(filtered.iterrows(), 1):
        code = row['code_num']  # 使用纯数字代码
        name = row['名称']
        bs_code = to_baostock_code(code)

        print(f"\n  ┌─ [{idx:>3}/{total}] {code} {name}")

        try:
            # ── 获取历史K线 ──
            daily_df = fetch_baostock_daily(bs_code, days=Config.LIMIT_UP_DAYS + 5)
            if daily_df is None or len(daily_df) < 5:
                print(f"  │  ⚠️ 历史K线数据不足, 跳过")
                continue

            # ── 核心指标计算 ──
            float_shares = calc_float_shares(daily_df)
            has_limit_up = check_limit_up(
                daily_df, days=Config.LIMIT_UP_DAYS,
                threshold=Config.LIMIT_UP_THRESHOLD
            )
            today_volume = float(row['成交量']) if pd.notna(row['成交量']) else 0
            volume_ratio = calc_volume_ratio(daily_df, today_volume)
            turnover = calc_turnover(today_volume, float_shares)
            market_cap = calc_market_cap(row['最新价'], float_shares)

            # ── 获取分钟线(先尝试今天, 再试昨天) ──
            minute_df = fetch_baostock_minute(bs_code, today_str)
            minute_date = today_str
            if minute_df is None:
                minute_df = fetch_baostock_minute(bs_code, yesterday_str)
                minute_date = yesterday_str

            vwap_ok, vwap_info = analyze_vwap(minute_df)
            if minute_date != today_str:
                vwap_info = f"[{minute_date}] {vwap_info}"

            # ── 强于大盘 ──
            beat_market = row['涨跌幅'] > index_change

            # ── 汇总各条件 ──
            checks = {
                '中小板': True,
                f'涨幅{Config.GAIN_MIN}-{Config.GAIN_MAX}%': Config.GAIN_MIN <= row['涨跌幅'] <= Config.GAIN_MAX,
                f'{Config.LIMIT_UP_DAYS}日内涨停': has_limit_up,
                f'量比>{Config.VOLUME_RATIO_MIN}': volume_ratio is not None and volume_ratio > Config.VOLUME_RATIO_MIN,
                f'换手{Config.TURNOVER_MIN}-{Config.TURNOVER_MAX}%': turnover is not None and Config.TURNOVER_MIN <= turnover <= Config.TURNOVER_MAX,
                f'市值{Config.MARKET_CAP_MIN}-{Config.MARKET_CAP_MAX}亿': market_cap is not None and Config.MARKET_CAP_MIN <= market_cap <= Config.MARKET_CAP_MAX,
                '均价线上方': vwap_ok,
                '强于大盘': beat_market,
            }

            passed = sum(checks.values())
            total_c = len(checks)

            # ── 打印详情 ──
            print(f"  │  最新价: {row['最新价']:>7.2f}  涨跌幅: {row['涨跌幅']:>+6.2f}%  {'强于大盘' if beat_market else '弱于大盘'}")
            print(f"  │  涨停历史: {'✅' if has_limit_up else '❌'}  量比: {volume_ratio:>5.2f}" if volume_ratio else f"  │  涨停历史: {'✅' if has_limit_up else '❌'}  量比: N/A")
            print(f"  │  换手率: {turnover:>6.2f}%  流通市值: {market_cap:>7.1f}亿" if turnover else "  │  换手率: N/A  流通市值: N/A")
            print(f"  │  分时: {vwap_info}")
            print(f"  │  通过: {passed}/{total_c}  [{' '.join('✅' if v else '❌' for v in checks.values())}]")

            if passed == total_c:
                print(f"  └─ 🎯 全部满足!")
                results.append({
                    '代码': code,
                    '名称': name,
                    '最新价': round(row['最新价'], 2),
                    '涨跌幅%': round(row['涨跌幅'], 2),
                    '量比': round(volume_ratio, 2) if volume_ratio else None,
                    '换手率%': round(turnover, 2) if turnover else None,
                    '流通市值亿': round(market_cap, 1) if market_cap else None,
                    '分时状态': vwap_info,
                    '强于大盘': '是' if beat_market else '否',
                })
            else:
                print(f"  └─ 未满足全部条件")

        except Exception as e:
            print(f"  │  ❌ 处理异常: {e}")
            continue

        time.sleep(Config.SLEEP_PER_STOCK)

    bs.logout()

    # ═══════════════════════════════════════════════════
    # 结果输出
    # ═══════════════════════════════════════════════════
    print("\n" + "═" * 65)
    log(f"筛选完成! 共 {len(results)} 只股票满足全部 {len(checks)} 条策略")
    print("═" * 65)

    if results:
        result_df = pd.DataFrame(results)
        print("\n" + result_df.to_string(index=False))

        # 保存 CSV
        fname = f"screen_results_{now.strftime('%Y%m%d_%H%M%S')}.csv"
        result_df.to_csv(fname, index=False, encoding='utf-8-sig')
        log(f"结果已保存: {os.path.abspath(fname)}", 'OK')
    else:
        print("\n暂无股票满足全部条件, 建议放宽阈值或调整策略")

    return results


# ═══════════════════════════════════════════════════
# 入口
# ═══════════════════════════════════════════════════
if __name__ == '__main__':
    screen()
