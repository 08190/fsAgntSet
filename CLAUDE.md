# fsAgntSet — 飞书 Agent 设置

飞书机器人 + Claude Code 联动项目。通过飞书私聊发送消息，直接驱动本机 Claude Code 执行任务，操作桌面上的文件和项目。

## 终极目标

在飞书上配置机器人，可以与其自由对话，飞书指令直接作用于本电脑——对本地文件（特别是桌面上的项目）进行操作、编辑、读写，结果通过飞书机器人发送给用户（文件通过飞书文件消息发送）。

## 架构概览

```text
飞书客户端 ─→ 飞书云 ─(WS长连接)─→ Windows (FastAPI :8788) ─→ Claude Code CLI
                                          │                         │
                                          │              C:\Users\administer\Desktop\ (读写)
桌面 EXE / VSCode ───────────────────────┘  (管理服务 / 查看日志 / Web 查看器)
```

- **Session Server**: FastAPI (uvicorn)，Windows 原生运行，接收飞书 WS 消息，管理 session 生命周期
- **Runner**: 直接调用 Claude Code CLI 子进程，在项目目录中原地执行，继承用户本机 Claude Code 配置
- **Session 同步**: 飞书对话 ⇄ Claude Code session JSONL，双向可追溯
- **Web 查看器**: `/view` 端点，浏览器查看 session 对话详情（密码保护）
- **桌面管理工具**: `Claude Bridge Manager.exe`，独立 EXE，管理服务/查看日志/打开文件夹
- **文件发送**: 用户在飞书要求"发送文件"时，通过飞书文件消息直接发送（而非贴文件内容）

## 环境

| 项目 | 说明 |
|------|------|
| 宿主 | Windows 11 Home |
| Python | 3.12.2 |
| Claude Code | v2.1.120+ |
| 模型 | 继承用户本机 Claude Code 配置（API key、模型等） |
| 飞书 SDK | lark-oapi 1.6.5 |
| FastAPI | 0.136.1 + uvicorn 0.47.0 |
| UI 框架 | customtkinter（桌面 EXE） |

## 模型配置

飞书机器人直接继承用户本机 Claude Code 的配置：Runner 启动 CLI 子进程时，清除 `secrets.env` 中可能残留的 `ANTHROPIC_*` 环境变量，让 CLI 使用用户 `~/.claude/` 下的 API key 和模型设置。无需额外配置模型——本机 Claude Code 用什么模型，飞书机器人就用什么模型。

## 项目结构

```text
fsAgntSet/
├── CLAUDE.md              # 本文件
├── config/                # 运行时配置
│   ├── settings.json      # Claude Code runner 权限 settings（备用）
│   ├── allowed-users.json # 飞书用户白名单
│   ├── secrets.env        # 飞书凭证、项目配置等（不含 Anthropic API 配置）
│   └── .gitignore
├── server/                # Session Server 源码
│   ├── main.py            # FastAPI 入口 + uvicorn + Web 查看器路由
│   ├── feishu.py          # 飞书 WS 长连接 + IM 消息处理 + 文件发送
│   ├── session.py         # Session 管理 (CRUD, JSONL 持久化, 幂等锁)
│   ├── runner.py          # Claude Code CLI 子进程管理 + system prompt 注入
│   ├── config.py          # 全局配置（secrets.env 加载 + 桌面路径解析）
│   ├── web_view.py        # Session 对话查看器 HTML 模板 + 消息提取
│   └── __init__.py
├── desktop/               # 桌面管理工具（打包为独立 EXE）
│   ├── app.py             # customtkinter 主窗口（5 标签页）
│   ├── bridge.py          # 服务管理 + API + 配置读写 + PyInstaller 路径探测
│   ├── build.bat           # PyInstaller 打包脚本
│   ├── requirements.txt   # customtkinter, requests, pyinstaller
│   └── tabs/              # 标签页模块
│       ├── dashboard.py   # 仪表盘：状态、启停、快捷打开文件夹
│       ├── settings.py    # 设置：API Key、模型、飞书凭证编辑
│       ├── projects.py    # 项目：白名单、默认项目、桌面路径、项目根目录切换
│       ├── sessions.py    # 会话：session 列表 + 详情弹窗
│       └── logs.py        # 日志：server.log 尾部查看
├── sessions/              # Session JSONL 日志（运行时生成）
├── tests/                 # 测试
├── .claude/               # Claude Code 项目级配置
│   └── settings.json
└── docs/                  # 参考文档
```

## 路径约定

| 用途 | 路径 |
|------|------|
| 项目根目录 | `C:\Users\administer\Desktop\fsAgntSet` |
| 配置文件 | `fsAgntSet\config\secrets.env` |
| 用户白名单 | `fsAgntSet\config\allowed-users.json` |
| Session 日志 | `fsAgntSet\sessions\` |
| 服务日志 | `fsAgntSet\server.log` |
| 桌面基础路径 | `C:\Users\administer\Desktop\`（项目直接位于桌面） |
| 桌面 EXE | `C:\Users\administer\Desktop\Claude Bridge Manager.exe` |
| EXE 配置 | `C:\Users\administer\Desktop\bridge.conf`（自动生成） |

## 飞书命令

| 命令 | 说明 |
|------|------|
| 直接发消息 | 自由对话，使用默认项目执行 |
| `/cc <项目> <任务>` | 指定项目执行任务 |
| `/status` | 查看最近 5 个 session |
| `/status <session_id>` | 查看指定 session 详情 |
| `/projects` | 列出可用项目和默认项目 |
| `/help` | 显示帮助 |

用户说"把某文件发给我"时，机器人通过飞书文件消息发送可下载文件（而非贴内容文本）。

## 关键命令

```bash
# 健康检查
curl http://127.0.0.1:8788/health

# Web 查看器（浏览器访问）
http://127.0.0.1:8788/view

# 手动启动服务
cd fsAgntSet\server && python main.py

# 或直接双击桌面 EXE 管理服务
```

## 桌面 EXE 管理工具

`Claude Bridge Manager.exe` 是独立可执行文件，双击即用，无需 Python 环境。

功能：
- **仪表盘**: 服务状态、启动/停止/重启、快捷打开（Sessions 文件夹、Config 文件夹、项目文件夹、日志文件、Web 查看器）
- **设置**: 编辑 API Key、模型、飞书凭证等（保存后自动重启服务）
- **项目**: 管理允许项目列表、默认项目、桌面路径、切换项目根目录
- **会话**: 查看 session 列表和详情
- **日志**: 实时查看 server.log

EXE 通过 `bridge.conf` 定位项目目录，首次运行自动检测并创建。

## 飞书配置

| 项目 | 值 |
|------|------|
| 飞书 App ID | `cli_aa86faf8b6f91bb5` |
| 事件订阅 | `im.message.receive_v1` (WS 长连接模式) |
| 白名单用户 | Ethan (`ou_a249e322b72a3c0f843d0bd3fe89f30a`) |
| 需要的权限 | `im:message`, `im:message:send_as_bot`, `im:resource`, `im:resource:upload` |
| 允许项目 | `demo-project`, `sysElePaper` |
| 默认项目 | `demo-project` |

## 安全设计

- **飞书白名单**: 仅允许 `allowed-users.json` 中的用户使用
- **Token 验证**: 本地 API 需要 `BRIDGE_LOCAL_TOKEN`
- **项目白名单**: 仅允许 `ALLOWED_PROJECTS` 中的项目
- **进程隔离**: runner.py 使用 `CREATE_NEW_PROCESS_GROUP` 隔离子进程
- **环境隔离**: Runner 清除 `ANTHROPIC_*` 环境变量，让 CLI 继承用户本机配置
- **超时保护**: 默认 600 秒自动终止任务
- **Web 查看器**: 密码保护，Cookie 认证

## 当前状态 (2026-06-06)

### 已完成

- Windows 原生运行（无 WSL 依赖）
- 自由对话模式（直接发消息，无需 `/cc` 前缀）
- `/status`、`/projects`、`/help` 命令
- 飞书文件发送（用户要求发文件时，通过飞书文件消息发送）
- Web 对话查看器（批量/单独删除 session）
- 桌面 EXE 管理工具（PyInstaller 打包，独立运行）
- 桌面路径自动解析（项目直接在 `C:\Users\administer\Desktop\` 下）
- 模型继承（Runner 自动继承用户本机 Claude Code 的 API key 和模型配置）
