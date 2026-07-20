#!/bin/bash
# start-server.sh — 启动 Session Server
# 在 WSL 内执行: bash start-server.sh

set -euo pipefail

BRIDGE_ROOT="/srv/claude-bridge"
SERVER_DIR="$BRIDGE_ROOT/server"

# 检查 secrets 文件
if [ ! -f /etc/claude-bridge/secrets.env ]; then
    echo "[错误] /etc/claude-bridge/secrets.env 不存在"
    echo "请先创建配置文件，参考 config/secrets.env"
    exit 1
fi

# 加载环境变量
set -a
source /etc/claude-bridge/secrets.env
set +a

# 检查端口
if ss -tlnp | grep -q ':8787'; then
    echo "[警告] 端口 8787 已被占用:"
    ss -tlnp | grep ':8787'
    echo ""
    echo "停止旧进程: kill \$(ss -tlnp | grep ':8787' | grep -oP 'pid=\K[0-9]+')"
    exit 1
fi

# 检查 server 代码
if [ ! -f "$SERVER_DIR/main.py" ]; then
    echo "[错误] $SERVER_DIR/main.py 不存在"
    echo "请先部署 server 代码"
    exit 1
fi

cd "$SERVER_DIR"

# 激活虚拟环境
if [ -f "$BRIDGE_ROOT/.venv/bin/activate" ]; then
    source "$BRIDGE_ROOT/.venv/bin/activate"
else
    echo "[错误] Python venv 不存在: $BRIDGE_ROOT/.venv"
    echo "请先运行 setup-wsl.sh"
    exit 1
fi

echo "=== 启动 Session Server ==="
echo "监听: 127.0.0.1:8787"
echo "Web 查看器: http://127.0.0.1:8787/view"
echo "日志: stdout (tee → $BRIDGE_ROOT/server.log)"
echo ""

python3 main.py 2>&1 | tee -a "$BRIDGE_ROOT/server.log"
