# 架构概览

> 更新于 2026-05-31，反映实际部署状态。

## 整体架构

```text
┌────────────────────────────────────────────────────────────┐
│                       Windows 11 宿主                       │
│                                                            │
│  ┌──────────┐       ┌──────────────┐                       │
│  │ 飞书客户端 │       │  VSCode IDE   │                       │
│  │ 仅本人私聊 │       │ Remote WSL /  │                       │
│  │ /cc 命令  │       │ Bridge 面板    │                       │
│  └────┬─────┘       └──────┬───────┘                       │
│       │                    │ 127.0.0.1:8787                 │
│       ▼                    ▼                                │
│  飞书开放平台          Windows localhost                     │
│       │                                                     │
└───────┼─────────────────────────────────────────────────────┘
        │ WS 长连接 (lark-oapi SDK)
        ▼
┌────────────────────────────────────────────────────────────┐
│                 WSL 2 Ubuntu 24.04                         │
│                                                            │
│  /srv/claude-bridge/.venv (Python venv)                    │
│                                                            │
│  ┌────────────────────────────────────────────────────┐    │
│  │ Session Server (FastAPI, 127.0.0.1:8787)            │    │
│  │ - 飞书 WS 长连接（独立线程 + 独立事件循环）        │    │
│  │ - /local/run — 本地调试接口（token 认证）          │    │
│  │ - /sessions — session CRUD                         │    │
│  │ - /view — Web 对话查看器                           │    │
│  │ - /vscode/ws — WebSocket 推送 → VSCode 插件         │    │
│  │ - Runner 生命周期管理                               │    │
│  └───────────┬────────────────────────────────────────┘    │
│              │ subprocess (sudo -u claude-runner)          │
│              ▼                                             │
│  ┌────────────────────────────────────────────────────┐    │
│  │ Runner (claude-runner 用户, uid=999)                │    │
│  │ - claude-bridge-prepare-workspace (git 快照)        │    │
│  │ - claude-bridge-run-job (Claude Code 执行)          │    │
│  │ - Claude Code CLI → DeepSeek v4-pro                 │    │
│  │ - stream-json 输出 → claude.stream.jsonl            │    │
│  │ - git diff → final.patch                            │    │
│  │ - 文件变更自动同步回原项目目录                      │    │
│  └────────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────┘
```

## 数据流

```text
飞书消息 → 飞书云 → WS长连接 → Session Server (feishu.py)
  → handle_im_message() → 解析 /cc 命令
  → 用户白名单 + 项目白名单检查
  → session_mgr.create() → JSONL 日志
  → execute_cc_task():
    1. claude-bridge-prepare-workspace (git 快照到 workspace)
    2. claude-bridge-run-job (claude-runner 用户执行 Claude Code)
    3. stream-json 输出 → WebSocket 广播 → VSCode 面板
    4. git diff --name-status → 文件同步回原项目
    5. 飞书通知完成状态
```

## 核心模块

| 模块 | 文件 | 职责 |
| ---- | ---- | ---- |
| 入口 | `server/main.py` | FastAPI app, 路由, WebSocket 管理, 任务执行编排 |
| 飞书集成 | `server/feishu.py` | WS 长连接线程, IM 消息处理, 飞书消息发送 |
| Session 管理 | `server/session.py` | Session 生命周期, JSONL 持久化, 幂等锁 |
| Runner 管理 | `server/runner.py` | 子进程管理, 进程组隔离, 超时控制 |
| 沙箱配置 | `server/sandbox.py` | bubblewrap 命令参数构建 |
| 全局配置 | `server/config.py` | secrets.env 加载, 白名单管理 |
| Web 查看器 | `server/web_view.py` | Session 对话 HTML 页面, stream JSONL 解析 |

## Session 同步模型

飞书对话与 Claude Code session 的同步是这个项目的核心：

1. **飞书消息入站** → 创建 session_id → 写入 JSONL 日志
2. **Claude Code 执行** → stream-json 输出 → 追加 `claude.stream.jsonl`
3. **VSCode 面板** → WebSocket 实时推送 JSONL 增量
4. **Web 查看器** → `/view/{session_id}` 解析 stream JSONL 展示对话
5. **飞书回复** → 任务完成后发送摘要 + exit_code
6. **文件同步** → workspace 变更通过 git diff 同步回原项目目录
7. **session 可回溯** → JSONL 文件持久化于 `/srv/claude-bridge/sessions/`

## 安全层次

| 层次 | 机制 | 说明 |
| ---- | ---- | ---- |
| 1. 传输 | 飞书事件签名验证 | encrypt_key + verification_token |
| 2. 认证 | 用户白名单 | `allowed-users.json` 中的 open_id |
| 3. 授权 | 项目白名单 | `ALLOWED_PROJECTS` 环境变量 |
| 4. 隔离 | bubblewrap 沙箱 | 文件系统 + 网络白名单 (sandbox.py) |
| 5. 权限 | claude-runner (uid=999) | 低权限执行，独立进程组 |
| 6. 审计 | patch 人工审查 | `final.patch` 需人工确认 `git apply` |
| 7. 超时 | max_runtime_seconds | 默认 600 秒自动终止 |
