#!/usr/bin/env bash
# A股尾盘选股策略筛选器 - 一键运行脚本
# 支持: macOS / Linux

set -euo pipefail

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 脚本路径
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo -e "${BLUE}"
echo "════════════════════════════════════════════════════════════════════════════════════"
echo "  A股尾盘选股策略筛选器"
echo "════════════════════════════════════════════════════════════════════════════════════"
echo -e "${NC}"

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}❌ 错误: 未找到 python3${NC}"
    echo "请先安装 Python 3.8+"
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1 | grep -oE '[0-9]+\.[0-9]+' | head -1)
echo -e "${GREEN}✅ Python: $PYTHON_VERSION${NC}"

# 检查是否需要安装依赖
check_and_install_deps() {
    local missing=()
    
    echo -e "${BLUE}⌛ 检查依赖...${NC}"
    
    if ! python3 -c "import akshare" 2>/dev/null; then
        missing+=("akshare")
    fi
    if ! python3 -c "import baostock" 2>/dev/null; then
        missing+=("baostock")
    fi
    if ! python3 -c "import pandas" 2>/dev/null; then
        missing+=("pandas")
    fi
    
    if [ ${#missing[@]} -eq 0 ]; then
        echo -e "${GREEN}✅ 所有依赖已安装${NC}"
        return 0
    fi
    
    echo -e "${YELLOW}⚠️ 缺失依赖: ${missing[*]}${NC}"
    
    # 检查是否有 requirements.txt
    if [ ! -f "requirements.txt" ]; then
        echo -e "${RED}❌ 错误: 未找到 requirements.txt${NC}"
        exit 1
    fi
    
    # 安装依赖
    echo -e "${BLUE}⏳ 正在安装依赖...${NC}"
    pip3 install -r requirements.txt --quiet
    echo -e "${GREEN}✅ 依赖安装完成${NC}"
}

# 检查并安装依赖
check_and_install_deps

echo ""
echo -e "${BLUE}🚀 开始执行筛选...${NC}"
echo ""

# 运行主脚本
python3 a_stock_screener.py

# 检查是否生成了结果文件
RESULT_FILE=$(ls -t screen_results_*.csv 2>/dev/null | head -1)
if [ -n "$RESULT_FILE" ]; then
    echo ""
    echo -e "${GREEN}✅ 结果已保存至: $SCRIPT_DIR/$RESULT_FILE${NC}"
    echo ""
    # 显示简要结果
    echo -e "${BLUE}📊 筛选结果摘要:${NC}"
    python3 -c "
import pandas as pd
import sys
try:
    df = pd.read_csv('$RESULT_FILE', encoding='utf-8-sig')
    if len(df) > 0:
        print(f'共 {len(df)} 只股票满足全部策略')
        print(df[['代码', '名称', '最新价', '涨跌幅%']].to_string(index=False))
    else:
        print('暂无股票满足全部策略')
except Exception as e:
    print(f'读取结果失败: {e}')
"
else
    echo ""
    echo -e "${YELLOW}⚠️ 未找到结果文件${NC}"
fi

echo ""
echo -e "${BLUE}════════════════════════════════════════════════════════════════════════════════════${NC}"
echo -e "完成！建议每天 14:30 之后运行以获得最佳筛选结果。"
echo -e "${BLUE}════════════════════════════════════════════════════════════════════════════════════${NC}"
