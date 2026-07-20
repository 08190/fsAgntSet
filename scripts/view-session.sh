#!/bin/bash
# view-session.sh — 查看 session 的 Claude Code 对话内容
# 用法: bash view-session.sh <session_id>
#       bash view-session.sh                    # 列出所有 session 供选择

BRIDGE_ROOT="${BRIDGE_ROOT:-/srv/claude-bridge}"

if [ -z "$1" ]; then
    echo "=== 可用的 Sessions ==="
    for f in "$BRIDGE_ROOT/sessions"/*.json; do
        sid=$(basename "$f" .json)
        # 提取第一行获取基本信息
        head -1 "$f" 2>/dev/null | python3 -c "
import sys, json
try:
    d = json.loads(sys.stdin.readline())
    print(f'  {d[\"session_id\"]}')
    print(f'    项目: {d[\"project_key\"]}  来源: {d[\"source\"]}  时间: {d[\"time\"][:19]}')
except: pass
" 2>/dev/null
    done
    echo ""
    echo "用法: bash view-session.sh <session_id>"
    exit 0
fi

SESSION_ID="$1"
STREAM_FILE="$BRIDGE_ROOT/workspaces/demo-project/$SESSION_ID/logs/claude.stream.jsonl"

if [ ! -f "$STREAM_FILE" ]; then
    # 尝试查找 workspace
    for dir in "$BRIDGE_ROOT/workspaces"/*/"$SESSION_ID"/logs/; do
        if [ -f "$dir/claude.stream.jsonl" ]; then
            STREAM_FILE="$dir/claude.stream.jsonl"
            break
        fi
    done
fi

if [ ! -f "$STREAM_FILE" ]; then
    echo "错误: 找不到 stream 文件"
    echo "尝试路径: $STREAM_FILE"
    exit 1
fi

echo "=== Session: $SESSION_ID ==="
echo ""

# 提取 assistant 的文本回复
python3 << PYEOF
import json, sys

with open("$STREAM_FILE") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except:
            continue

        tp = d.get("type", "")

        if tp == "assistant":
            msg = d.get("message", {})
            content = msg.get("content", [])
            for block in content:
                if block.get("type") == "text":
                    print(block.get("text", ""))
                    print("")

        elif tp == "stream_event":
            evt = d.get("event", {})
            if evt.get("type") == "content_block_delta":
                delta = evt.get("delta", {})
                if delta.get("type") == "text_delta":
                    print(delta.get("text", ""), end="", flush=True)
            elif evt.get("type") == "content_block_stop":
                print("")

        elif tp == "result":
            print(f"\n--- 完成: {d.get('num_turns', '?')} turns, {d.get('duration_ms', '?')}ms, \${d.get('total_cost_usd', '?'):.4f} ---")

        elif tp == "runner_started":
            print(f"--- 任务开始: session={d.get('session_id','')} project={d.get('project_key','')} ---\n")
PYEOF
