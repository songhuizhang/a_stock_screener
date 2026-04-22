#!/bin/bash
# A股尾盘选股 - 定时运行脚本
# 由 crontab 在工作日 14:30 调度
# 运行完毕后自动发送飞书通知

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="/tmp/a_stock_cron.log"

# ── 选择 Python（优先虚拟环境）────────────────────────────────
if [ -f "$SCRIPT_DIR/venv/bin/python3" ]; then
    PYTHON="$SCRIPT_DIR/venv/bin/python3"
else
    PYTHON="python3"
fi

cd "$SCRIPT_DIR"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 开始运行选股筛选..." >> "$LOG_FILE"

# ── 运行选股 ──────────────────────────────────────────────────
$PYTHON screener.py >> "$LOG_FILE" 2>&1

# ── 获取最新结果 ──────────────────────────────────────────────
CSV_FILE=$(ls -t "$SCRIPT_DIR"/results/screen_*.csv 2>/dev/null | head -1 || true)

if [ -z "$CSV_FILE" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ❌ 未找到结果 CSV" >> "$LOG_FILE"
    CSV_FILE=""
fi

# ── 发送飞书通知（读取 config.yaml 中的 webhook）───────────────
$PYTHON - "$CSV_FILE" << 'PYEOF'
import sys, os, csv, json, urllib.request
import yaml

script_dir = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
# 当通过 heredoc 运行时，__file__ 不可用，用 sys.argv[0] 的目录代替
script_dir = os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv[0] != '-' else os.getcwd()

csv_file = sys.argv[1] if len(sys.argv) > 1 else ""

# 读取配置
config_path = os.path.join(os.getcwd(), "config.yaml")
with open(config_path) as f:
    cfg = yaml.safe_load(f)

webhook = cfg.get("notifications", {}).get("feishu_webhook", "")
if not webhook:
    print("未配置飞书 webhook，跳过通知")
    sys.exit(0)

from datetime import date
date_str = date.today().strftime("%Y-%m-%d")

if not csv_file or not os.path.exists(csv_file):
    text = f"❌ A股选股失败（{date_str}）：未生成结果文件"
else:
    with open(csv_file, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    stock_count = len(rows)

    if stock_count == 0:
        text = f"📈 A股尾盘选股 ({date_str})\n\n⚠️ 未命中任何股票"
    else:
        lines = [f"📈 A股尾盘选股结果 ({date_str})", f"🎯 命中 {stock_count} 只:\n"]
        for row in rows:
            lines.append(
                f"• {row['代码']} {row['名称']}  "
                f"涨幅:{row['涨幅%']}%  量比:{row['量比']}  "
                f"换手:{row['换手%']}%  市值:{row['市值亿']}亿"
            )
        lines.append(f"\n来源: {os.path.basename(csv_file)}")
        text = "\n".join(lines)

payload = json.dumps({"msg_type": "text", "content": {"text": text}}).encode()
req = urllib.request.Request(webhook, data=payload, headers={"Content-Type": "application/json"})
try:
    resp = urllib.request.urlopen(req, timeout=10)
    print("飞书通知发送成功:", resp.read().decode())
except Exception as e:
    print("飞书通知发送失败:", e)
PYEOF

# ── macOS 本地通知（可选）────────────────────────────────────
DATE_STR=$(date '+%Y-%m-%d')
STOCK_COUNT=$([ -n "$CSV_FILE" ] && tail -n +2 "$CSV_FILE" 2>/dev/null | wc -l | tr -d ' ' || echo 0)
osascript -e "display notification \"$DATE_STR 尾盘选股完成，命中 $STOCK_COUNT 只\" with title \"📈 A股选股\" sound name \"Glass\"" 2>/dev/null || true

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 完成" >> "$LOG_FILE"
