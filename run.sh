#!/usr/bin/env bash
# A股尾盘选股策略筛选器 - 一键运行
# 用法: bash run.sh

set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ── 选择 Python（优先虚拟环境）────────────────────────────────
if [ -f "$SCRIPT_DIR/venv/bin/python3" ]; then
    PYTHON="$SCRIPT_DIR/venv/bin/python3"
elif command -v python3 &>/dev/null; then
    PYTHON="python3"
else
    echo -e "${RED}❌ 未找到 python3，请先运行 bash setup.sh${NC}"
    exit 1
fi

# ── 检查依赖 ──────────────────────────────────────────────────
if ! $PYTHON -c "import akshare, baostock, pandas, yaml, rich" 2>/dev/null; then
    echo -e "${YELLOW}⚠️  依赖未安装，正在安装...${NC}"
    if [ -f "$SCRIPT_DIR/venv/bin/pip" ]; then
        "$SCRIPT_DIR/venv/bin/pip" install -r requirements.txt -q
    else
        pip3 install -r requirements.txt -q
    fi
fi

echo -e "${BLUE}🚀 开始执行筛选...${NC}"
echo ""

# ── 运行主程序 ────────────────────────────────────────────────
$PYTHON screener.py

# ── 显示最新结果文件 ──────────────────────────────────────────
RESULT=$(ls -t "$SCRIPT_DIR"/results/screen_*.csv 2>/dev/null | head -1 || true)
if [ -n "$RESULT" ]; then
    echo ""
    echo -e "${GREEN}📄 最新结果: $RESULT${NC}"
fi
