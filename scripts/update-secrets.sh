#!/bin/bash
# update-secrets.sh — 向 /etc/claude-bridge/secrets.env 追加新配置项（不覆盖已有）
# 用法: sudo bash update-secrets.sh

set -euo pipefail

SECRETS="/etc/claude-bridge/secrets.env"

if [ ! -f "$SECRETS" ]; then
    echo "[错误] $SECRETS 不存在"
    exit 1
fi

append_if_missing() {
    local key="$1"
    local value="$2"
    if grep -q "^${key}=" "$SECRETS" 2>/dev/null; then
        echo "  已存在: $key (跳过)"
    else
        echo "${key}=${value}" >> "$SECRETS"
        echo "  已添加: $key=$value"
    fi
}

echo "=== 更新 secrets.env ==="

append_if_missing "DEFAULT_PROJECT" "demo-project"
append_if_missing "DESKTOP_BASE" "/mnt/c/Users/administer/Desktop"
append_if_missing "FEISHU_ENCRYPT_KEY" "\$(grep FEISHU_ENCRYPT_KEY $SECRETS 2>/dev/null | cut -d= -f2 || echo '')"
append_if_missing "FEISHU_VERIFICATION_TOKEN" "\$(grep FEISHU_VERIFICATION_TOKEN $SECRETS 2>/dev/null | cut -d= -f2 || echo '')"

echo ""
echo "当前 secrets.env 内容 (脱敏):"
grep -v "^#" "$SECRETS" | grep -v "^$" | while IFS='=' read -r key value; do
    if echo "$key" | grep -qiE "secret|token|key|password"; then
        echo "  $key=****"
    else
        echo "  $key=$value"
    fi
done

echo ""
echo "完成。请确认配置正确后重启服务: sudo systemctl restart claude-bridge"
