#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A股尾盘选股策略筛选器（重构版）
入口: python3 screener.py
配置: config.yaml
"""

import os
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import yaml

# ── 清理代理环境，防止干扰国内数据源 ─────────────────────────
for _k in list(os.environ.keys()):
    if "proxy" in _k.lower():
        del os.environ[_k]

import baostock as bs
from rich.console import Console
from rich.table import Table
from rich import box
from rich.panel import Panel
from rich.text import Text

from data import (
    fetch_spot, fetch_index_change,
    fetch_daily, fetch_minute,
    calc_float_shares, calc_volume_ratio, calc_turnover, calc_market_cap,
)
from data.historical import to_bs_code, get_trade_date
from strategies import build_strategies

warnings.filterwarnings("ignore")

console = Console()


# ═══════════════════════════════════════════════════════════════
# 配置加载
# ═══════════════════════════════════════════════════════════════
def load_config(path: str = "config.yaml") -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ═══════════════════════════════════════════════════════════════
# 上下文构建（每只股票运行一次）
# ═══════════════════════════════════════════════════════════════
def build_context(row: pd.Series, daily_df, minute_df, minute_date: str,
                  index_change: float) -> Dict[str, Any]:
    vol = float(row.get("成交量", 0) or 0)
    price = float(row.get("最新价", 0) or 0)
    float_shares = calc_float_shares(daily_df)

    return {
        "code":          row["code_num"],
        "name":          row["名称"],
        "price":         price,
        "gain_pct":      float(row.get("涨跌幅", 0) or 0),
        "volume":        vol,
        "daily_df":      daily_df,
        "minute_df":     minute_df,
        "minute_date":   minute_date,
        "float_shares":  float_shares,
        "volume_ratio":  calc_volume_ratio(daily_df, vol),
        "turnover_pct":  calc_turnover(vol, float_shares),
        "market_cap_yi": calc_market_cap(price, float_shares),
        "index_change":  index_change,
    }


# ═══════════════════════════════════════════════════════════════
# 进度行打印
# ═══════════════════════════════════════════════════════════════
def print_stock_progress(idx: int, total: int, ctx: Dict, results: List):
    code, name = ctx["code"], ctx["name"]
    gain = ctx["gain_pct"]
    vr = ctx["volume_ratio"]
    to = ctx["turnover_pct"]
    mc = ctx["market_cap_yi"]

    vr_str = f"{vr:.2f}" if vr is not None else "N/A"
    to_str = f"{to:.2f}%" if to is not None else "N/A"
    mc_str = f"{mc:.1f}亿" if mc is not None else "N/A"

    console.print(
        f"  [{idx:>3}/{total}] [bold]{code}[/bold] {name}  "
        f"涨幅 [{'green' if gain > 0 else 'red'}]{gain:+.2f}%[/]  "
        f"量比 {vr_str}  换手 {to_str}  市值 {mc_str}",
        highlight=False,
    )


def print_check_row(check_results, all_passed: bool):
    icons = []
    for r in check_results:
        icons.append("[green]✓[/green]" if r.passed else "[red]✗[/red]")
    icon_str = " ".join(icons)

    if all_passed:
        console.print(f"         {icon_str}  [bold green]全部通过 🎯[/bold green]")
    else:
        console.print(f"         {icon_str}", highlight=False)


# ═══════════════════════════════════════════════════════════════
# 结果保存
# ═══════════════════════════════════════════════════════════════
def save_csv(results: List[Dict], results_dir: str, timestamp: str) -> str:
    Path(results_dir).mkdir(parents=True, exist_ok=True)
    fname = Path(results_dir) / f"screen_{timestamp}.csv"
    pd.DataFrame(results).to_csv(fname, index=False, encoding="utf-8-sig")
    return str(fname)


def print_result_table(results: List[Dict], strategies):
    if not results:
        console.print("\n[yellow]暂无股票满足全部策略，建议调整 config.yaml 中的阈值[/yellow]")
        return

    table = Table(
        title=f"[bold]🎯 命中 {len(results)} 只股票[/bold]",
        box=box.ROUNDED,
        show_lines=True,
        style="bold",
    )

    # 列定义
    table.add_column("代码", style="cyan", no_wrap=True)
    table.add_column("名称", style="white")
    table.add_column("最新价", justify="right")
    table.add_column("涨幅%", justify="right", style="green")
    table.add_column("量比", justify="right")
    table.add_column("换手%", justify="right")
    table.add_column("市值亿", justify="right")
    table.add_column("分时状态", style="dim")

    for r in results:
        table.add_row(
            r["代码"],
            r["名称"],
            f"{r['最新价']:.2f}",
            f"+{r['涨幅%']:.2f}",
            str(r["量比"]) if r["量比"] else "-",
            str(r["换手%"]) if r["换手%"] else "-",
            str(r["市值亿"]) if r["市值亿"] else "-",
            r.get("分时状态", ""),
        )

    console.print()
    console.print(table)


# ═══════════════════════════════════════════════════════════════
# 主筛选流程
# ═══════════════════════════════════════════════════════════════
def screen(cfg: Dict[str, Any]) -> List[Dict]:
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    sys_cfg = cfg.get("system", {})
    sme_cfg = cfg.get("strategies", {}).get("sme_gain", {})
    beat_cfg = cfg.get("strategies", {}).get("beat_market", {})
    results_dir = sys_cfg.get("results_dir", "results")
    sleep_per = sys_cfg.get("sleep_per_stock", 0.25)
    retries = sys_cfg.get("baostock_retries", 3)

    prefixes = tuple(sme_cfg.get("prefixes", ["002", "003"]))
    gain_min = sme_cfg.get("gain_min", 3.0)
    gain_max = sme_cfg.get("gain_max", 5.0)
    index_codes = beat_cfg.get("index_codes", {"上证指数": "sh000001", "深证成指": "sz399001"})

    strategies = build_strategies(cfg.get("strategies", {}))

    # ── 标题 ────────────────────────────────────────────────
    console.print(Panel(
        f"[bold]A股尾盘选股  {now.strftime('%Y-%m-%d %H:%M')}[/bold]\n"
        f"板块: {'/'.join(prefixes)}  涨幅: {gain_min}%~{gain_max}%  "
        f"共 {len(strategies)} 条策略",
        style="blue",
    ))

    if now.hour < 14 or (now.hour == 14 and now.minute < 30):
        console.print("[yellow]⚠️  尚未到尾盘时间（14:30），数据可能不完整[/yellow]")

    # ── 获取大盘数据 ─────────────────────────────────────────
    console.print("[dim]正在获取大盘指数...[/dim]")
    index_change = fetch_index_change(index_codes)
    console.print(f"[dim]大盘均涨跌幅: {index_change:+.3f}%[/dim]")

    # ── 获取实时行情并预筛选 ─────────────────────────────────
    console.print("[dim]正在获取 A股实时行情（新浪源）...[/dim]")
    spot_df = fetch_spot(prefixes)
    console.print(f"[dim]{'/'.join(prefixes)} 板块共 {len(spot_df)} 只[/dim]")

    filtered = spot_df[
        (spot_df["涨跌幅"] >= gain_min) & (spot_df["涨跌幅"] <= gain_max)
    ].copy()
    console.print(f"涨幅 {gain_min}%~{gain_max}% 初筛：[bold]{len(filtered)}[/bold] 只")

    if len(filtered) == 0:
        console.print("[yellow]无符合条件股票，结束[/yellow]")
        return []

    # ── 登录 baostock ─────────────────────────────────────────
    lg = bs.login()
    if lg.error_code != "0":
        console.print(f"[red]baostock 登录失败: {lg.error_msg}[/red]")
        return []

    today_str = now.strftime("%Y%m%d")
    yesterday_str = get_trade_date(offset=1)
    results: List[Dict] = []
    total = len(filtered)

    console.print()

    for idx, (_, row) in enumerate(filtered.iterrows(), 1):
        code = row["code_num"]
        bs_code = to_bs_code(code)

        try:
            # 历史日线
            daily_df = fetch_daily(bs_code, days=25, retries=retries)
            if daily_df is None or len(daily_df) < 5:
                console.print(f"  [{idx:>3}/{total}] {code} {row['名称']}  [dim]历史数据不足，跳过[/dim]")
                continue

            # 分钟线（优先今天，回退昨天）
            minute_df = fetch_minute(bs_code, today_str)
            minute_date = today_str
            if minute_df is None:
                minute_df = fetch_minute(bs_code, yesterday_str)
                minute_date = yesterday_str

            # 构建上下文
            ctx = build_context(row, daily_df, minute_df, minute_date, index_change)

            # 打印进度行
            print_stock_progress(idx, total, ctx, results)

            # 逐策略检查
            check_results = [s.check(ctx) for s in strategies]
            all_passed = all(r.passed for r in check_results)

            print_check_row(check_results, all_passed)

            if all_passed:
                # 找 VWAP 策略的 detail 作为分时状态
                vwap_detail = next(
                    (r.detail for r in check_results if "分时" in r.name), ""
                )
                results.append({
                    "代码":   ctx["code"],
                    "名称":   ctx["name"],
                    "最新价": round(ctx["price"], 2),
                    "涨幅%":  round(ctx["gain_pct"], 2),
                    "量比":   round(ctx["volume_ratio"], 2) if ctx["volume_ratio"] else None,
                    "换手%":  round(ctx["turnover_pct"], 2) if ctx["turnover_pct"] else None,
                    "市值亿": round(ctx["market_cap_yi"], 1) if ctx["market_cap_yi"] else None,
                    "分时状态": vwap_detail,
                    "强于大盘": "是" if ctx["gain_pct"] > ctx["index_change"] else "否",
                })

        except Exception as e:
            console.print(f"  [{idx:>3}/{total}] {code}  [red]异常: {e}[/red]")

        time.sleep(sleep_per)

    bs.logout()

    # ── 输出结果 ────────────────────────────────────────────
    print_result_table(results, strategies)

    if results:
        csv_path = save_csv(results, results_dir, timestamp)
        console.print(f"\n[green]✅ 结果已保存: {os.path.abspath(csv_path)}[/green]")

    return results


# ═══════════════════════════════════════════════════════════════
# 入口
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    cfg = load_config(config_path)
    screen(cfg)
