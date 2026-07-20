#!/bin/bash
# cleanup.sh — 清理过期 session 和临时 workspace
# 建议 cron: 0 3 * * * /srv/claude-bridge/scripts/cleanup.sh >> /var/log/claude-bridge-cleanup.log 2>&1

set -euo pipefail

BRIDGE_ROOT="${BRIDGE_ROOT:-/srv/claude-bridge}"
MAX_AGE_HOURS="${MAX_AGE_HOURS:-24}"

echo "=== $(date) 开始清理 (>$MAX_AGE_HOURS 小时) ==="

# 清理过期 session 日志
if [ -d "$BRIDGE_ROOT/sessions" ]; then
    count=$(find "$BRIDGE_ROOT/sessions" -type f \( -name "*.jsonl" -o -name "*.json" \) -mmin +$((MAX_AGE_HOURS * 60)) | wc -l)
    if [ "$count" -gt 0 ]; then
        find "$BRIDGE_ROOT/sessions" -type f \( -name "*.jsonl" -o -name "*.json" \) -mmin +$((MAX_AGE_HOURS * 60)) -exec rm -v {} \;
        echo "已清理 $count 个过期 session 日志"
    else
        echo "无过期 session 日志"
    fi
fi

# 清理过期 workspace（注意：只清理 session 子目录，不删 project 目录）
if [ -d "$BRIDGE_ROOT/workspaces" ]; then
    count=0
    for project_dir in "$BRIDGE_ROOT/workspaces"/*/; do
        [ -d "$project_dir" ] || continue
        for session_dir in "$project_dir"*/; do
            [ -d "$session_dir" ] || continue
            if [ "$(find "$session_dir" -maxdepth 0 -mmin +$((MAX_AGE_HOURS * 60)) | wc -l)" -gt 0 ]; then
                rm -rf "$session_dir"
                echo "已清理 workspace: $session_dir"
                count=$((count + 1))
            fi
        done
    done
    echo "已清理 $count 个过期 workspace"
fi

# 清理 runner 僵尸进程
zombies=$(pgrep -u claude-runner 2>/dev/null | wc -l)
if [ "$zombies" -gt 0 ]; then
    pkill -u claude-runner 2>/dev/null || true
    echo "已清理 $zombies 个 claude-runner 进程"
else
    echo "无 claude-runner 僵尸进程"
fi

echo "=== 清理完成 ==="
