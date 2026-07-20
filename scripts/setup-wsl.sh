#!/bin/bash
# setup-wsl.sh — WSL 2 Ubuntu 环境初始化
# 在 WSL 内以 root 执行: sudo bash setup-wsl.sh
#
# 前置条件: wsl -d Ubuntu 已可用

set -euo pipefail

BRIDGE_ROOT="/srv/claude-bridge"

echo "=== 阶段 1: 配置 WSL 安全策略 ==="
cat > /etc/wsl.conf <<'EOF'
[boot]
systemd=true

[user]
default=ethanliu

[automount]
enabled=false

[interop]
enabled=false
appendWindowsPath=false
EOF
echo "wsl.conf 已写入 (需要 wsl --shutdown 重启生效)"

echo "=== 阶段 2: 安装系统依赖 ==="
apt-get update
apt-get install -y bubblewrap socat python3-pip python3-venv nodejs npm git curl

echo "=== 阶段 3: 创建 claude-runner 低权限用户 ==="
if ! id -u claude-runner &>/dev/null; then
    useradd -r -s /bin/bash -m -d /home/claude-runner claude-runner
    echo "用户 claude-runner 已创建 (uid=$(id -u claude-runner))"
else
    echo "用户 claude-runner 已存在 (uid=$(id -u claude-runner))"
fi

echo "=== 阶段 4: 创建目录结构 ==="
mkdir -p "$BRIDGE_ROOT"/{server,workspaces,sessions,config,patches,scripts}
mkdir -p /etc/claude-bridge
chown -R ethanliu:ethanliu "$BRIDGE_ROOT"
chown ethanliu:claude-runner "$BRIDGE_ROOT/workspaces"
chmod 755 "$BRIDGE_ROOT"

echo "=== 阶段 5: 部署 secrets ==="
if [ ! -f /etc/claude-bridge/secrets.env ]; then
    echo "[警告] /etc/claude-bridge/secrets.env 不存在，请手动创建"
    echo "参考: config/secrets.env 模板"
else
    chown root:claude-runner /etc/claude-bridge/secrets.env
    chmod 640 /etc/claude-bridge/secrets.env
    echo "secrets.env 权限已设为 640 (root:claude-runner)"
fi

echo "=== 阶段 6: 创建 Python venv ==="
if [ ! -d "$BRIDGE_ROOT/.venv" ]; then
    python3 -m venv "$BRIDGE_ROOT/.venv"
    echo "venv 已创建"
fi
source "$BRIDGE_ROOT/.venv/bin/activate"
pip install --upgrade pip setuptools wheel
pip install fastapi uvicorn lark-oapi jinja2 requests pydantic httpx pycryptodome python-dotenv
echo "Python 依赖已安装"

echo "=== 阶段 7: 配置 git 安全目录（runner 用）==="
sudo -u claude-runner git config --global --add safe.directory '*'

echo "=== 阶段 8: 安装 Claude Code (claude-runner 用户) ==="
if ! sudo -u claude-runner which claude &>/dev/null; then
    sudo -u claude-runner npm install -g @anthropic-ai/claude-code
    echo "Claude Code 已安装"
else
    echo "Claude Code 已存在: $(sudo -u claude-runner claude --version 2>/dev/null)"
fi

echo "=== 阶段 9: 配置 sudoers ==="
cat > /etc/sudoers.d/claude-bridge <<'EOF'
# 允许 ethanliu 以 claude-runner 身份运行 runner 脚本
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-run-job *
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-prepare-workspace *
EOF
chmod 440 /etc/sudoers.d/claude-bridge
echo "sudoers 已配置"

echo ""
echo "=== 完成 ==="
echo "下一步:"
echo "  1. 编辑 /etc/claude-bridge/secrets.env 填入实际凭证"
echo "  2. 复制 server/ 代码到 $BRIDGE_ROOT/server/"
echo "  3. 复制 config/allowed-users.json 到 $BRIDGE_ROOT/config/"
echo "  4. wsl --shutdown 然后重新启动 WSL (使 wsl.conf 生效)"
echo "  5. bash $BRIDGE_ROOT/scripts/start-server.sh 启动服务"
