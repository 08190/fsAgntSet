#!/bin/bash
# setup-root.sh — 需要 root 权限的一键配置
# 用法: sudo bash /mnt/c/Users/administer/Desktop/fsAgntSet/scripts/setup-root.sh
#   或: sudo bash /srv/claude-bridge/scripts/setup-root.sh
#
# 此脚本完成以下操作:
#   1. 更新 /etc/wsl.conf（保留 automount，加 umask 限制）
#   2. 配置 sudoers（ethanliu 免密以 claude-runner 运行 runner 脚本）
#   3. 创建 systemd 服务（claude-bridge.service）
#   4. 配置 cron 清理任务
#   5. 修复 secrets.env（权限 + 追加新字段）
#   6. 修复目录权限 + 同步代码
#   7. 启动服务

set -euo pipefail

BRIDGE_ROOT="/srv/claude-bridge"
WIN_SRC="/mnt/c/Users/administer/Desktop/fsAgntSet"

echo "============================================"
echo "  Claude Bridge — Root 一键配置脚本"
echo "============================================"
echo ""

# ── 1. wsl.conf ──────────────────────────────
echo "[1/7] 更新 /etc/wsl.conf ..."

cat > /etc/wsl.conf <<'WSLCONF'
[boot]
systemd=true

[user]
default=ethanliu

[automount]
enabled=true
mountFsTab=true
options="metadata,umask=077"

[interop]
enabled=true
appendWindowsPath=false
WSLCONF

echo "  ✓ wsl.conf 已写入"
echo "  automount 保持开启（agent 需要访问桌面文件）"
echo "  umask=077 限制其他用户访问 /mnt/c"
echo "  appendWindowsPath=false（不污染 PATH）"
echo ""

# ── 2. sudoers ───────────────────────────────
echo "[2/7] 配置 sudoers ..."

cat > /etc/sudoers.d/claude-bridge <<'SUDOERS'
# Claude Bridge: ethanliu 可以以 claude-runner 身份运行指定脚本（免密）
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-run-job *
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-prepare-workspace *
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-apply-patch *
ethanliu ALL=(claude-runner) NOPASSWD: /usr/local/bin/claude-bridge-network-check *
SUDOERS

chmod 440 /etc/sudoers.d/claude-bridge

if visudo -cf /etc/sudoers.d/claude-bridge; then
    echo "  ✓ sudoers 语法正确"
else
    echo "  ✗ sudoers 语法错误！请手动检查"
    exit 1
fi
echo ""

# ── 3. systemd 服务 ──────────────────────────
echo "[3/7] 创建 systemd 服务 ..."

cat > /etc/systemd/system/claude-bridge.service <<'SERVICE'
[Unit]
Description=Claude Bridge Session Server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=ethanliu
Group=ethanliu
WorkingDirectory=/srv/claude-bridge/server

EnvironmentFile=/etc/claude-bridge/secrets.env

ExecStart=/srv/claude-bridge/.venv/bin/python3 main.py

Restart=on-failure
RestartSec=10

StandardOutput=journal
StandardError=journal
SyslogIdentifier=claude-bridge

NoNewPrivileges=false

[Install]
WantedBy=multi-user.target
SERVICE

systemctl daemon-reload
systemctl enable claude-bridge.service

echo "  ✓ claude-bridge.service 已创建并启用"
echo ""

# ── 4. cron 清理任务 ─────────────────────────
echo "[4/7] 配置 cron 清理任务 ..."

CRON_CMD="0 3 * * * $BRIDGE_ROOT/scripts/cleanup.sh >> /var/log/claude-bridge-cleanup.log 2>&1"

existing_cron=$(crontab -u ethanliu -l 2>/dev/null || true)
if echo "$existing_cron" | grep -qF "cleanup.sh"; then
    echo "  ✓ cron 任务已存在，跳过"
else
    (echo "$existing_cron"; echo "$CRON_CMD") | crontab -u ethanliu -
    echo "  ✓ cron 清理任务已添加（每天 03:00）"
fi
echo ""

# ── 5. secrets.env 修复 ─────────────────────
echo "[5/7] 修复 secrets.env ..."

SECRETS="/etc/claude-bridge/secrets.env"
if [ -f "$SECRETS" ]; then
    # 追加新字段（不覆盖已有）
    for kv in "DEFAULT_PROJECT=demo-project" "DESKTOP_BASE=/mnt/c/Users/administer/Desktop"; do
        key="${kv%%=*}"
        if ! grep -q "^${key}=" "$SECRETS" 2>/dev/null; then
            echo "$kv" >> "$SECRETS"
            echo "  已添加: $kv"
        else
            echo "  已存在: $key (跳过)"
        fi
    done

    chown root:claude-runner "$SECRETS"
    chmod 640 "$SECRETS"
    echo "  ✓ secrets.env 权限: 640 (root:claude-runner)"
else
    echo "  ✗ $SECRETS 不存在，请先创建"
fi
echo ""

# ── 6. 目录权限 + 代码同步 ───────────────────
echo "[6/7] 修复目录权限 + 同步代码 ..."

mkdir -p "$BRIDGE_ROOT"/{workspaces,sessions,patches,config,scripts}

# 从 Windows 桌面同步最新代码
if [ -d "$WIN_SRC/server" ]; then
    cp "$WIN_SRC"/server/*.py "$BRIDGE_ROOT/server/" 2>/dev/null && echo "  ✓ server/*.py 已同步" || true
    cp "$WIN_SRC"/server/README.md "$BRIDGE_ROOT/server/" 2>/dev/null || true
fi
if [ -d "$WIN_SRC/scripts" ]; then
    cp "$WIN_SRC"/scripts/*.sh "$BRIDGE_ROOT/scripts/" 2>/dev/null && echo "  ✓ scripts/*.sh 已同步" || true
    chmod +x "$BRIDGE_ROOT/scripts/"*.sh 2>/dev/null
fi
if [ -f "$WIN_SRC/config/allowed-users.json" ]; then
    cp "$WIN_SRC/config/allowed-users.json" "$BRIDGE_ROOT/config/" && echo "  ✓ allowed-users.json 已同步" || true
fi

# 修复所有权
chown -R ethanliu:ethanliu "$BRIDGE_ROOT"
chown ethanliu:claude-runner "$BRIDGE_ROOT/workspaces"
chmod 775 "$BRIDGE_ROOT/workspaces"

if [ -d "$BRIDGE_ROOT/config" ]; then
    chgrp -R claude-runner "$BRIDGE_ROOT/config"
    chmod 750 "$BRIDGE_ROOT/config"
fi

echo "  ✓ 目录权限已修复"
echo ""

# ── 7. 启动服务 ──────────────────────────────
echo "[7/7] 启动服务 ..."

# 先停止已有实例
systemctl stop claude-bridge 2>/dev/null || true

systemctl start claude-bridge

sleep 2

if systemctl is-active --quiet claude-bridge; then
    echo "  ✓ claude-bridge 服务已启动"
    echo ""
    echo "  验证:"
    curl -s http://127.0.0.1:8787/health 2>/dev/null && echo "" || echo "  ✗ 健康检查失败"
else
    echo "  ✗ 服务启动失败，查看日志:"
    journalctl -u claude-bridge --no-pager -n 20
fi
echo ""

echo "============================================"
echo "  全部完成！"
echo "============================================"
echo ""
echo "服务状态:"
systemctl status claude-bridge --no-pager -l 2>/dev/null | head -15
echo ""
echo "如果需要重启 WSL（使 wsl.conf 生效）:"
echo "  Windows 中执行: wsl --shutdown"
echo "  然后重新进入:   wsl -d Ubuntu"
echo "  服务会自动启动（systemd enabled）"
echo ""
echo "测试飞书:"
echo "  在飞书中给机器人发送: 你好"
echo "  或: /cc demo-project 列出项目结构"
echo ""
