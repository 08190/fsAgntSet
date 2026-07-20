# 下一步工作计划

> 更新于 2026-05-31，反映代码已实现、待用户执行 sudo 配置的状态。

---

## 唯一需要用户操作的步骤

所有代码改动和配置准备已完成。只需在 WSL 中运行一条 sudo 命令：

```bash
wsl -d Ubuntu
sudo bash /mnt/c/Users/administer/Desktop/fsAgntSet/scripts/setup-root.sh
```

此脚本自动完成以下 7 项配置：

| # | 操作 | 说明 |
| - | ---- | ---- |
| 1 | wsl.conf | automount 保留（桌面可访问）+ umask=077 + appendWindowsPath=false |
| 2 | sudoers | ethanliu 免密以 claude-runner 运行 4 个 runner 脚本 |
| 3 | systemd | 创建 claude-bridge.service，开机自启，崩溃重启 |
| 4 | cron | 每天 03:00 清理 >24h 的 session 和 workspace |
| 5 | secrets.env | 追加 DEFAULT_PROJECT / DESKTOP_BASE，修复权限 640 |
| 6 | 代码同步 | 从桌面 fsAgntSet/ 拷贝最新 server/*.py 和 scripts/*.sh |
| 7 | 启动服务 | systemctl start claude-bridge + 健康检查 |

脚本执行后，建议重启 WSL 使 wsl.conf 完全生效：

```bash
# 在 Windows PowerShell 中
wsl --shutdown
# 等 5 秒后重新进入
wsl -d Ubuntu
# 服务会因 systemd enabled 自动启动
```

---

## 已完成的代码改动（无需用户操作）

### 1. 自由对话模式 (feishu.py)

- 用户直接发消息 → 自动使用默认项目 (`DEFAULT_PROJECT`) 执行
- 新增 `/status`、`/projects`、`/help` 命令
- 保留 `/cc <项目> <任务>` 指定项目的原有方式

### 2. 飞书富文本输出 (feishu.py)

- `send_feishu_card()` — 卡片消息（蓝/绿/红/橙色状态）
- 任务提交 → 蓝色卡片；完成 → 绿色卡片；失败 → 红色卡片

### 3. 飞书文件发送 (feishu.py)

- `send_feishu_file()` — 上传文件到飞书并发送文件消息
- 任务完成后自动检查 `final.patch`，有变更则自动发送

### 4. 桌面路径支持 (config.py)

- `get_project_root()` 自动查找：先找 `/home/ethanliu/projects/<project>`，再找 `/mnt/c/.../Desktop/<project>`
- 新增 `DESKTOP_BASE`、`DEFAULT_PROJECT` 配置项

### 5. 一键配置脚本 (scripts/setup-root.sh)

- 合并了所有需要 root 权限的操作到一个脚本
- 包含代码同步、服务启动、健康检查

---

## 执行后验证清单

```bash
# 1. 服务状态
sudo systemctl status claude-bridge
# 应显示 active (running)

# 2. 端口监听
ss -tlnp | grep 8787
# 应显示 python3 监听 127.0.0.1:8787

# 3. 健康检查
curl http://127.0.0.1:8787/health
# 应返回 {"status":"ok","version":"1.2"}

# 4. Web 查看器
# 浏览器打开 http://127.0.0.1:8787/view

# 5. sudoers 验证
sudo -u claude-runner whoami
# 应输出 claude-runner（无密码提示）

# 6. 飞书测试
# 在飞书中给机器人发送: 你好
# 或: /cc demo-project 列出项目结构
# 或: /help
```

---

## 后续增强（可选）

| 优先级 | 功能 | 说明 |
| ------ | ---- | ---- |
| P1 | 长任务进度推送 | 每 30 秒推送一次中间状态到飞书 |
| P1 | 桌面项目白名单 | 将桌面上的项目也加入 ALLOWED_PROJECTS |
| P2 | 飞书群聊支持 | 扩展到群聊中 @机器人 触发 |
| P2 | 多用户并发 | 不同用户可同时运行不同项目的任务 |
| P3 | 内网穿透 | 配置 frp/cloudflared，外网也能访问 Web 查看器 |
