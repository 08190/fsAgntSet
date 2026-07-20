# 飞书机器人配置方案审计报告 v1.0

> 审计日期：2026-06-02
> 审计范围：`fsAgntSet` 项目全部源码、配置文件、部署脚本、运行时日志
> 审计模型：Claude Opus 4.6

---

## 目录

1. [项目概述](#1-项目概述)
2. [配置方法全景](#2-配置方法全景)
3. [当前配置状态](#3-当前配置状态)
4. [问题分析](#4-问题分析)
5. [改进建议](#5-改进建议)
6. [附录](#6-附录)

---

## 1. 项目概述

### 1.1 定位

飞书私聊机器人 → 本地 Session Server (FastAPI) → Claude Code CLI (DeepSeek v4-pro) → 操作本地项目文件 → 结果回传飞书。

### 1.2 双部署模式

项目支持两种部署模式，配置体系有所不同：

| 维度 | Windows 原生模式 | WSL 2 模式 |
|------|-----------------|------------|
| 端口 | 8788 | 8787 |
| 进程隔离 | `CREATE_NEW_PROCESS_GROUP` | `os.setsid()` + 进程组 |
| 用户隔离 | 无（当前进程用户） | `claude-runner` (uid=999) |
| 沙箱 | 无 | bubblewrap（代码未实现） |
| 服务管理 | `start.bat` / Desktop GUI | systemd `claude-bridge.service` |
| 配置来源 | `config/secrets.env`（项目内） | `/etc/claude-bridge/secrets.env` |
| 桌面路径 | `C:\Users\administer\Desktop` | `/mnt/c/Users/administer/Desktop` |

**当前实际运行模式：Windows 原生**（`config.py` 默认 port=8788, `server.log` 确认 8788 端口）。

---

## 2. 配置方法全景

### 2.1 配置文件清单

| 文件 | 用途 | 格式 | 敏感性 |
|------|------|------|--------|
| `config/secrets.env` | 核心凭证 + 运行参数 | `KEY=VALUE` 纯文本 | **高** |
| `config/secrets.env.example` | 配置模板（占位符） | 同上 | 无 |
| `config/allowed-users.json` | 飞书用户白名单 | JSON | 中 |
| `config/settings.json` | Claude Code 项目级设置 | JSON | 低 |
| `.claude/settings.json` | Claude Code 权限配置 | JSON | 低 |
| `.gitignore` | Git 忽略规则 | gitignore | 无 |

### 2.2 secrets.env 配置项详解

| 配置项 | 类别 | 当前值 | 说明 |
|--------|------|--------|------|
| `FEISHU_APP_ID` | 飞书认证 | `cli_aa86faf8b6f91bb5` | 飞书自建应用 ID |
| `FEISHU_APP_SECRET` | 飞书认证 | `53KHkiQ4co...` | 应用密钥 |
| `FEISHU_ENCRYPT_KEY` | 飞书安全 | `KWJ1oS0xc0...` | 事件加密密钥 |
| `FEISHU_VERIFICATION_TOKEN` | 飞书安全 | `4ymrM2HUey...` | 事件验证 token |
| `ANTHROPIC_API_KEY` | AI 模型 | `sk-f3dfc5c8...` | 实际为 DeepSeek API Key |
| `ANTHROPIC_BASE_URL` | AI 模型 | `https://api.deepseek.com/anthropic` | DeepSeek 兼容端点 |
| `ANTHROPIC_MODEL` | AI 模型 | `deepseek-v4-pro` | 模型标识 |
| `BRIDGE_LOCAL_TOKEN` | 内部认证 | `6gplENlaM0...` | `/local/run` 接口 token |
| `ALLOWED_PROJECTS` | 授权 | `demo-project,sysElePaper` | 允许操作的项目列表 |
| `DEFAULT_PROJECT` | 路由 | `sysElePaper` | 自由对话默认项目 |
| `DESKTOP_BASE` | 路径 | `C:\Users\administer\Desktop` | 项目查找根目录 |
| `VIEW_USERNAME` | Web 查看器 | `liuEthan` | 登录用户名 |
| `VIEW_PASSWORD` | Web 查看器 | `lyy020309` | 登录密码 |
| `PIP_INDEX_URL` | 镜像 | 清华源 | pip 下载加速 |

### 2.3 allowed-users.json 结构

```json
{
  "users": [
    {
      "name": "Ethan",
      "feishu_user_id": "ou_a249e322b72a3c0f843d0bd3fe89f30a",
      "enabled": true
    }
  ],
  "allowed_chats": []
}
```

- 仅一个白名单用户
- `allowed_chats` 为空（仅支持私聊）
- `enabled` 字段控制是否激活

### 2.4 配置加载链路

```text
secrets.env 文件
    ↓ config.py:load_config() 逐行解析
    ↓ os.environ[key] = value（注入进程环境变量）
    ↓ Config 数据类赋值
    ↓ module-level singleton: config = load_config()

allowed-users.json
    ↓ json.load() 读取
    ↓ config.allowed_feishu_users = data["users"]
```

### 2.5 飞书 SDK 初始化链路

```text
config.feishu_app_id / feishu_app_secret
    ↓ feishu.py:run_feishu_sync()
    ↓ EventDispatcherHandlerBuilder(encrypt_key, verification_token)
    ↓ builder.register_p2_im_message_receive_v1(_on_im_message)
    ↓ FeishuWSClient(app_id, app_secret, event_handler)
    ↓ client.start() → wss://msg-frontier.feishu.cn
```

### 2.6 飞书消息处理链路

```text
飞书 IM 消息 (P2ImMessageReceiveV1)
    ↓ _on_im_message() [飞书线程]
    ↓ asyncio.run_coroutine_threadsafe() [跨线程桥接]
    ↓ handle_im_message(data) [主线程 FastAPI event loop]
    ↓ 解析 open_id / chat_type / text
    ↓ 检查: chat_type == "p2p"?
    ↓ 检查: config.is_user_allowed(open_id)?
    ↓ 命令路由:
        /cc <project> <task> → _handle_cc_command()
        /status [id]        → _handle_status_command()
        /projects           → _handle_projects_command()
        /help               → _handle_help_command()
        其他文本            → _handle_free_chat() [默认项目]
    ↓ _start_task() → 幂等锁检查 → 创建 session → asyncio.create_task()
    ↓ _execute_feishu_task() → execute_cc_task() → runner_mgr
    ↓ 结果截断 4000 字 → send_feishu_message()
    ↓ 检查 final.patch → send_feishu_file()
```

---

## 3. 当前配置状态

### 3.1 飞书应用配置

| 项目 | 状态 | 说明 |
|------|------|------|
| App ID / App Secret | ✅ 已配置 | `cli_aa86faf8b6f91bb5` |
| 事件订阅 | ✅ 已启用 | `im.message.receive_v1` (WS 模式) |
| Encrypt Key | ✅ 已配置 | 事件加密验证 |
| Verification Token | ✅ 已配置 | 事件签名验证 |
| 用户白名单 | ✅ 已配置 | 1 人 (Ethan) |
| 项目白名单 | ✅ 已配置 | 2 个项目 |
| WS 长连接 | ✅ 运行正常 | `server.log` 确认连接成功 |

### 3.2 功能实现状态

| 功能 | 状态 | 实现位置 |
|------|------|----------|
| 私聊文本消息接收 | ✅ 已实现 | `feishu.py:handle_im_message()` |
| 自由对话（无需 /cc） | ✅ 已实现 | `feishu.py:_handle_free_chat()` |
| `/cc` 项目指令 | ✅ 已实现 | `feishu.py:_handle_cc_command()` |
| `/status` 查询 | ✅ 已实现 | `feishu.py:_handle_status_command()` |
| `/projects` 列表 | ✅ 已实现 | `feishu.py:_handle_projects_command()` |
| `/help` 帮助 | ✅ 已实现 | `feishu.py:_handle_help_command()` |
| 文本消息回复 | ✅ 已实现 | `feishu.py:send_feishu_message()` |
| 卡片消息（富文本） | ✅ 已实现 | `feishu.py:send_feishu_card()` |
| 文件上传 + 发送 | ✅ 已实现 | `feishu.py:send_feishu_file()` |
| Patch 自动发送 | ✅ 已实现 | `feishu.py:_execute_feishu_task()` |
| Session JSONL 持久化 | ✅ 已实现 | `session.py:SessionManager` |
| 幂等锁（同项目串行） | ✅ 已实现 | `session.py:acquire()/release()` |
| Web 对话查看器 | ✅ 已实现 | `main.py` + `web_view.py` |
| VSCode WebSocket 推送 | ✅ 已实现 | `main.py:WebSocketManager` |
| Desktop GUI 管理器 | ✅ 已实现 | `desktop/` 目录 |
| 群聊支持 | ❌ 未实现 | 仅 `p2p` 类型 |
| 长任务进度推送 | ❌ 未实现 | 仅完成后一次性通知 |
| 多用户并发 | ❌ 未实现 | 同项目串行锁 |
| bubblewrap 沙箱 | ❌ 未实现 | `sandbox.py` 文件不存在 |

### 3.3 运行时状态（来自 server.log）

- 服务启动正常，监听 `0.0.0.0:8788`
- 飞书 WS 连接成功建立至 `wss://msg-frontier.feishu.cn`
- 已产生 9 个 session（2026-06-02）
- `demo-project` 目录不存在导致 1 个 session 失败
- `sysElePaper` 执行有成功 (exit_code=0) 也有失败 (exit_code=1)
- 首次启动缺少 `python-multipart` 包（已修复）

---

## 4. 问题分析

### 4.1 安全问题 — 严重

#### P0: `--dangerously-skip-permissions` 无沙箱运行

**位置**: [runner.py:39](server/runner.py#L39)

```python
cmd = [
    "claude", "-p", task,
    "--output-format", "stream-json",
    "--verbose",
    "--dangerously-skip-permissions",  # ← 危险
    "--bare",
]
```

**影响**: Claude Code 以当前用户权限运行，可读写系统任何文件、执行任意命令、访问网络。在 Windows 原生模式下没有任何隔离。

**风险场景**:
- 飞书用户发送 "删除桌面所有文件" → Claude Code 可能执行 `rm -rf`
- 任务触发意外的文件修改 → 无法回滚
- 模型幻觉导致执行危险操作

#### P0: secrets.env 明文存储生产凭证

**位置**: [config/secrets.env](config/secrets.env)

所有凭证以明文存储在项目目录中：
- 飞书 App Secret
- DeepSeek API Key
- Web 查看器密码
- Bridge Token

虽然 `.gitignore` 排除了该文件，但项目目录本身不在版本控制下（无 `.git`），且桌面上的文件可被任何有权限的进程读取。

#### P1: 测试文件中硬编码生产凭证

**位置**: [tests/feishu_check.py](tests/feishu_check.py)

```python
APP_ID = "cli_aa86faf8b6f91bb5"
APP_SECRET = "your_secret_here"
```

这些是真实的生产 App Secret，如果代码被推送到公开仓库，凭证即泄露。

#### P1: 服务绑定 0.0.0.0

**位置**: [config.py:25](server/config.py#L25)

```python
host: str = "0.0.0.0"
```

服务监听所有网络接口，局域网内其他设备可直接访问 API（包括 `/local/run`、`/view` 等），扩大了攻击面。

#### P2: Web 查看器认证薄弱

**位置**: [main.py:209-217](server/main.py#L209-L217)

- SHA256 截断 16 字符作为 cookie token
- 无 CSRF 保护
- 7 天有效期
- 密码 `lyy020309` 强度不足（纯字母+数字，无特殊字符）

#### P2: tenant_access_token 未缓存

**位置**: [feishu.py:27-48](server/feishu.py#L27-L48)

每次发送消息都重新获取 `tenant_access_token`。飞书 token 有效期通常为 2 小时，频繁请求会：
- 增加延迟
- 可能触发飞书限流
- 浪费网络请求

### 4.2 架构问题 — 中等

#### sandbox.py 缺失

文档（`CLAUDE.md`、`architecture.md`、`server/README.md`）均引用 `server/sandbox.py`，但该文件实际**不存在**。bubblewrap 沙箱是安全架构中的第 4 层防御，当前完全缺失。

#### 双模式配置不一致

| 配置项 | Windows 模式 | WSL 模式 | 冲突 |
|--------|-------------|----------|------|
| 端口 | 8788 | 8787 | ⚠️ 脚本/文档引用 8787 |
| DESKTOP_BASE | `C:\Users\...` | `/mnt/c/Users/...` | ⚠️ 路径格式不同 |
| 沙箱 | 无 | bubblewrap（未实现） | ⚠️ 安全等级不同 |
| 进程隔离 | CREATE_NEW_PROCESS_GROUP | os.setsid() | ✅ 已处理 |

`config.py:get_project_root()` 只查找 `desktop_base + project_key`，不再回退到 `/home/ethanliu/projects/`（文档称有双路径查找，实际代码无此逻辑）:

```python
def get_project_root(self, project_key: str) -> str:
    desktop = os.path.join(self.desktop_base, project_key)
    if os.path.isdir(desktop):
        return desktop
    return desktop  # ← 无论是否存在都返回 desktop 路径
```

#### 版本控制缺失

Windows 端项目目录无 `.git`。代码变更依赖手动 `setup-root.sh` 同步到 WSL。无法追踪变更历史、无法回滚。

#### 文档与代码不同步

| 文档声明 | 实际代码 |
|----------|----------|
| `get_project_root()` 先查 `/home/ethanliu/projects/` 再查桌面 | 只查桌面路径 |
| `sandbox.py` 存在 | 文件不存在 |
| 健康检查返回 `{"status":"ok","version":"1.2"}` | 实际返回 `"version":"2.0"` |
| WSL 模式端口 8787 | Windows 模式实际使用 8788 |
| `deployment-plan.md` Day 4/5 标记"待开始" | 代码已实现自由对话、文件发送等 |

### 4.3 功能问题 — 一般

#### 无消息去重

飞书可能因网络抖动重发消息。当前无 `message_id` 去重机制，可能导致同一任务重复执行。

#### 结果截断无结构化处理

`_execute_feishu_task()` 中 4000 字截断是简单的字符串切割：

```python
if len(display_text) > MAX_RESULT_LEN:
    display_text = display_text[:MAX_RESULT_LEN] + "\n\n...(内容过长，已截断)"
```

可能在代码块/Markdown 中间截断，导致格式错乱。

#### 卡片消息未实际使用

`send_feishu_card()` 已实现但在 `_execute_feishu_task()` 中未被调用。任务结果仍以纯文本发送。

#### 错误信息暴露内部细节

用户白名单失败返回 "你没有权限使用此机器人"，但 `open_id` 和错误详情写入日志。如果日志可被未授权访问，可能泄露用户身份信息。

#### 进度感知缺失

长任务（最长 600 秒）执行期间，用户在飞书侧无任何反馈，体验差。无法取消正在执行的任务（仅 VSCode WebSocket 支持 cancel）。

---

## 5. 改进建议

### 5.1 安全加固 — 紧急

| 优先级 | 建议 | 说明 |
|--------|------|------|
| **P0** | 移除 `--dangerously-skip-permissions` | 使用 `.claude/settings.json` 的 `permissions.allow` 精细控制可执行的工具和命令范围 |
| **P0** | 实现沙箱隔离 | Windows 模式下至少限制 `cwd` 到项目目录；WSL 模式补全 `sandbox.py` 实现 bubblewrap 封装 |
| **P0** | 清理硬编码凭证 | 从 `tests/feishu_check.py` 移除真实 App Secret，改为读取环境变量或 secrets.env |
| **P1** | 绑定 127.0.0.1 | `config.py` 默认 host 改为 `127.0.0.1`，仅允许本机访问 |
| **P1** | 加密或外置密钥存储 | 使用 Windows Credential Manager / WSL keyring 存储敏感凭证，secrets.env 仅保留非敏感配置 |
| **P2** | Web 查看器安全增强 | 增加 CSRF token；cookie 加 `Secure`+`SameSite=Strict`；密码换用高强度随机字符串 |
| **P2** | 审计日志 | 记录所有飞书命令的完整审计轨迹（who/when/what），持久化到独立文件 |

### 5.2 架构优化 — 重要

| 优先级 | 建议 | 说明 |
|--------|------|------|
| **P1** | 统一部署模式 | 确定主力模式（Windows 原生 OR WSL），清理另一模式的冗余配置和文档 |
| **P1** | 初始化版本控制 | `git init` + 首次提交，追踪所有代码变更 |
| **P1** | 修复 `get_project_root()` | 实现文档中描述的双路径回退逻辑 |
| **P1** | 同步文档与代码 | 更新 `deployment-plan.md`、`architecture.md` 反映实际实现状态 |
| **P2** | tenant_access_token 缓存 | 实现带 TTL 的 token 缓存（有效期内复用，过期前自动刷新） |
| **P2** | 消息去重 | 基于飞书 `message_id` 实现幂等处理，避免重复任务 |
| **P2** | 补充自动化测试 | `tests/__init__.py` 中已规划但未实现任何测试 |

### 5.3 功能增强 — 建议

| 优先级 | 建议 | 说明 |
|--------|------|------|
| **P1** | 任务进度推送 | 执行中每 30-60 秒向飞书推送中间状态，避免用户长时间无反馈 |
| **P1** | 飞书侧取消任务 | 新增 `/cancel` 命令，允许用户中断正在执行的任务 |
| **P2** | 使用卡片消息 | 在 `_execute_feishu_task()` 中用已实现的 `send_feishu_card()` 替代纯文本 |
| **P2** | 智能截断 | 结果截断时尊重 Markdown 结构，避免切割代码块 |
| **P2** | 群聊 @机器人 | 扩展 `chat_type` 检查，支持群聊中 @机器人 触发 |
| **P3** | 任务队列 | 同项目多任务排队而非直接拒绝 |
| **P3** | 历史上下文 | 自由对话模式支持多轮会话（当前每次消息独立执行，无上下文关联） |

### 5.4 运维优化

| 建议 | 说明 |
|------|------|
| 健康检查增强 | `/health` 端点增加飞书 WS 连接状态、最近 session 执行情况 |
| 结构化日志 | `server.log` 改为 JSON Lines 格式，方便机器解析和告警 |
| Session 清理 | Windows 模式下也实现定期清理（当前 `cleanup.sh` 仅 WSL cron） |
| 监控告警 | 飞书 WS 断线自动告警 + 自动重连确认 |

---

## 6. 附录

### 6.1 关键文件索引

| 文件 | 行数 | 职责 |
|------|------|------|
| [server/config.py](server/config.py) | 114 | 配置加载 + 项目路径解析 |
| [server/feishu.py](server/feishu.py) | 459 | 飞书 WS 集成 + 消息处理 + 发送 |
| [server/main.py](server/main.py) | 309 | FastAPI 入口 + 路由 + Web 查看器 |
| [server/session.py](server/session.py) | 185 | Session 生命周期 + JSONL 持久化 |
| [server/runner.py](server/runner.py) | 106 | Claude Code 子进程管理 |
| [server/web_view.py](server/web_view.py) | 133 | HTML 模板 + 消息提取 |
| [config/secrets.env](config/secrets.env) | 13 | 全部运行时凭证和参数 |
| [config/allowed-users.json](config/allowed-users.json) | 11 | 飞书用户白名单 |
| [scripts/setup-root.sh](scripts/setup-root.sh) | 216 | WSL 一键部署脚本 |

### 6.2 飞书开放平台配置要点

| 配置项 | 位置 | 当前状态 |
|--------|------|----------|
| 应用类型 | 自建应用 | ✅ |
| 机器人能力 | 应用能力 → 机器人 | ✅ 已启用 |
| 事件订阅方式 | 事件订阅 → WebSocket 模式 | ✅ WS 长连接 |
| 事件列表 | `im.message.receive_v1` | ✅ 已订阅 |
| 权限范围 | `im:message` / `im:message:send_as_bot` / `im:file` | 需确认 |
| 应用发布 | 创建版本 → 审核发布 | 需确认 |
| 加密策略 | 安全设置 → 加密密钥 | ✅ 已配置 |

### 6.3 依赖版本

| 包 | 版本 | 用途 |
|-----|------|------|
| fastapi | 0.136.1 | Web 框架 |
| uvicorn | 0.47.0 | ASGI 服务器 |
| lark-oapi | 1.6.5 | 飞书 SDK |
| jinja2 | 3.1.6 | HTML 模板渲染 |
| requests | 2.34.2 | HTTP 请求 |
| pydantic | 2.13.4 | 数据校验 |
| python-multipart | (需安装) | Form 表单解析 |

### 6.4 问题严重度定义

| 级别 | 定义 |
|------|------|
| P0 | 存在直接安全风险或数据丢失可能，需立即修复 |
| P1 | 影响系统可靠性或存在潜在安全隐患，应在下个迭代修复 |
| P2 | 影响用户体验或代码质量，计划修复 |
| P3 | 增强性建议，可选实施 |

---

*报告生成工具：Claude Opus 4.6 via Claude Code*
*项目版本：Session Server v2.0*
