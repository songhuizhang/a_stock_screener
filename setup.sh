#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════
# A股尾盘选股 - 一键安装脚本
# 支持: macOS / Linux
# 用法: bash setup.sh
# ══════════════════════════════════════════════════════════════

set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo -e "${BLUE}${BOLD}"
echo "══════════════════════════════════════════════════════════════"
echo "  A股尾盘选股 - 环境安装"
echo "══════════════════════════════════════════════════════════════"
echo -e "${NC}"

# ── 1. 检查 Python ────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
    echo -e "${RED}❌ 未找到 python3，请先安装 Python 3.8+${NC}"
    exit 1
fi

PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PY_MAJOR=$(echo "$PY_VER" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VER" | cut -d. -f2)

if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 8 ]; }; then
    echo -e "${RED}❌ 需要 Python 3.8+，当前版本: $PY_VER${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Python $PY_VER${NC}"

# ── 2. 虚拟环境（可选）────────────────────────────────────────
USE_VENV=false
if [ ! -d "venv" ]; then
    echo ""
    echo -e "${YELLOW}是否创建虚拟环境 venv/ ？（推荐，隔离依赖）[Y/n]${NC}"
    read -r ans
    if [[ "${ans:-Y}" =~ ^[Yy]$ ]]; then
        python3 -m venv venv
        echo -e "${GREEN}✅ 虚拟环境已创建: $SCRIPT_DIR/venv/${NC}"
        USE_VENV=true
    fi
else
    USE_VENV=true
    echo -e "${GREEN}✅ 虚拟环境已存在: $SCRIPT_DIR/venv/${NC}"
fi

if $USE_VENV; then
    source "$SCRIPT_DIR/venv/bin/activate"
    PIP="pip"
else
    PIP="pip3"
fi

# ── 3. 安装依赖 ───────────────────────────────────────────────
echo ""
echo -e "${BLUE}⏳ 安装 Python 依赖...${NC}"
$PIP install -r requirements.txt -q --upgrade
echo -e "${GREEN}✅ 依赖安装完成${NC}"

# ── 4. 验证导入 ───────────────────────────────────────────────
echo ""
echo -e "${BLUE}🔍 验证关键模块...${NC}"
python3 -c "import akshare, baostock, pandas, yaml, rich; print('  ✅ akshare / baostock / pandas / pyyaml / rich 均已就绪')"

# ── 5. 飞书 Webhook 配置 ──────────────────────────────────────
echo ""
CURRENT_WEBHOOK=$(python3 -c "
import yaml
with open('config.yaml') as f:
    cfg = yaml.safe_load(f)
print(cfg.get('notifications', {}).get('feishu_webhook', ''))
" 2>/dev/null || echo "")

if [ -z "$CURRENT_WEBHOOK" ]; then
    echo -e "${YELLOW}飞书机器人 Webhook（留空跳过）:${NC}"
    read -r webhook
    if [ -n "$webhook" ]; then
        python3 -c "
import yaml, re
with open('config.yaml', 'r') as f:
    content = f.read()
content = re.sub(
    r'(feishu_webhook:\s*)\"[^\"]*\"',
    f'feishu_webhook: \"{webhook.strip()}\"',
    content
)
with open('config.yaml', 'w') as f:
    f.write(content)
print('  ✅ Webhook 已写入 config.yaml')
" webhook="$webhook"
    else
        echo "  跳过（后续可在 config.yaml 中 notifications.feishu_webhook 填入）"
    fi
else
    echo -e "${GREEN}✅ 飞书 Webhook 已配置${NC}"
fi

# ── 6. 定时任务说明 ───────────────────────────────────────────
echo ""
echo -e "${BOLD}── 定时任务（可选）────────────────────────────────────────────${NC}"
echo "在 crontab 中添加以下行（每个工作日 14:30 自动运行）:"
echo ""
echo -e "  ${YELLOW}crontab -e${NC}"
echo ""

if $USE_VENV; then
    echo "  30 14 * * 1-5 $SCRIPT_DIR/venv/bin/python3 $SCRIPT_DIR/screener.py >> /tmp/a_stock.log 2>&1"
else
    echo "  30 14 * * 1-5 bash $SCRIPT_DIR/cron_runner.sh"
fi

echo ""
echo -e "${BOLD}── 手动运行 ────────────────────────────────────────────────────${NC}"
if $USE_VENV; then
    echo -e "  ${GREEN}source venv/bin/activate && python3 screener.py${NC}"
else
    echo -e "  ${GREEN}bash run.sh${NC}"
fi

echo ""
echo -e "${BLUE}${BOLD}══════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  安装完成！修改 config.yaml 调整策略参数。${NC}"
echo -e "${BLUE}${BOLD}══════════════════════════════════════════════════════════════${NC}"
