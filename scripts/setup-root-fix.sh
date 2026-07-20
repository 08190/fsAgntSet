#!/bin/bash
# setup-root-fix.sh — 补救脚本，完成步骤 4-7
# 用法: sudo bash /mnt/c/Users/administer/Desktop/fsAgntSet/scripts/setup-root-fix.sh

set -euo pipefail

BRIDGE_ROOT="/srv/claude-bridge"
WIN_SRC="/mnt/c/Users/administer/Desktop/fsAgntSet"

echo "============================================"
echo "  补救脚本：完成步骤 4-7"
echo "============================================"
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

systemctl stop claude-bridge 2>/dev/null || true
systemctl start claude-bridge

sleep 3

if systemctl is-active --quiet claude-bridge; then
    echo "  ✓ claude-bridge 服务已启动"
    echo ""
    echo "  健康检查:"
    curl -s http://127.0.0.1:8787/health 2>/dev/null && echo "" || echo "  ✗ 健康检查失败（服务可能仍在初始化）"
else
    echo "  ✗ 服务启动失败，查看日志:"
    echo ""
    journalctl -u claude-bridge --no-pager -n 30
fi
echo ""

echo "============================================"
echo "  补救完成！"
echo "============================================"
echo ""
systemctl status claude-bridge --no-pager -l 2>/dev/null | head -15
echo ""
