# Session Server - 核心模块

> 飞书消息 → Claude Code 执行的桥接服务器

所有模块已实现并部署到 `/srv/claude-bridge/server/`。

## 模块说明

### main.py

FastAPI 入口，负责启动服务、注册路由、初始化飞书 WS。

- FastAPI 应用 (title: "Claude Bridge Session Server", version: 1.2)
- WebSocketManager: 管理 VSCode 面板的 WebSocket 连接
- `execute_cc_task()`: 核心任务编排 — workspace 准备 → runner 执行 → 流式输出 → 文件同步
- 路由: `/health`, `/sessions`, `/sessions/{id}`, `/local/run`, `/vscode/ws`, `/view`
- 飞书 WS 线程在 `startup` 事件中启动

### feishu.py

飞书集成：WebSocket 长连接 + 消息收发。

- `run_feishu_sync()`: 独立线程 + 独立事件循环运行飞书 WS Client
- `handle_im_message()`: 解析 `/cc` 命令，用户/项目白名单检查，幂等锁
- `send_feishu_message()`: 通过 tenant_access_token + REST API 发送私聊消息
- 跨线程调度使用 `asyncio.run_coroutine_threadsafe()`

### session.py

Session 生命周期管理，JSONL 持久化。

- `SessionManager.create()`: 创建 session，生成 `YYYYMMDD-HHMMSS-project-uuid8` 格式 ID
- 状态机: `pending → running → done/failed`
- 幂等锁: 同一项目同时只允许一个 running session
- `_restore_from_disk()`: 启动时从 JSONL 文件恢复历史 sessions
- 日志: 每个 session 对应一个 `.jsonl` 文件

### runner.py

Claude Code 子进程管理，进程组隔离。

- `RunnerManager`: 管理 `sudo -u claude-runner claude-bridge-run-job` 子进程
- `os.setsid()` 创建独立进程组
- `os.killpg()` 确保子进程全量终止
- `max_runtime_seconds` (默认 600s) 超时自动 kill
- 异步生成器逐行产出 stdout

### sandbox.py

bubblewrap 沙箱配置（构建 bwrap 命令参数）。

- 网络白名单: `api.deepseek.com`, `pypi.org`, `registry.npmmirror.com` 等
- 文件系统: `/` 只读, workspace 读写, `/tmp` 私有 tmpfs
- `--unshare-all --share-net --die-with-parent`

### config.py

全局配置管理。

- 从 `/etc/claude-bridge/secrets.env` 加载敏感配置到环境变量
- 从 `allowed-users.json` 加载飞书用户白名单
- `ALLOWED_PROJECTS` 环境变量解析项目白名单
- 默认监听 `127.0.0.1:8787`

### web_view.py

Session 对话查看器。

- Catppuccin Mocha 主题的 HTML 模板
- `extract_messages()`: 从 `claude.stream.jsonl` 提取人类可读消息
- 支持 `runner_started`, `stream_event`, `runner_finished`, `security_error` 事件类型

## 依赖 (venv)

```text
fastapi==0.136.1, uvicorn==0.47.0, lark-oapi==1.6.5
jinja2==3.1.6, requests==2.34.2, pydantic==2.13.4
```
