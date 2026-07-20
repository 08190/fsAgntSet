"""
Runner 管理器。

直接调用 Claude Code CLI 子进程，在项目目录中原地执行任务。
继承用户本机 Claude Code 配置（API key、模型等），不做 settings 隔离。
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from typing import AsyncIterator

from config import config


FILE_SEND_INSTRUCTION = (
    '当用户要求你"发送文件"、"把文件发给我"、"发一下某某文件"时，'
    "不要读取文件内容，而是输出以下标记：\n"
    "[SEND_FILE:文件的绝对路径]\n"
    "例如：[SEND_FILE:C:\\Users\\administer\\Desktop\\sysElePaper\\convert_inline_math.py]\n"
    "可以同时发送多个文件，每个一行标记。\n"
    '只在用户明确要求"发送/发给我"文件时使用此标记，普通的文件查看、编辑请求不要使用。'
)


class RunnerManager:
    """Claude Code 子进程管理器（Windows 原生）"""

    def __init__(self):
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._args: dict[str, tuple] = {}

    def start(self, session_id: str, project_key: str, project_root: str, task: str):
        self._args[session_id] = (project_key, project_root, task)

    async def read_output(self, session_id: str) -> AsyncIterator[str]:
        if session_id not in self._args:
            raise RuntimeError(f"missing runner args for session {session_id}")

        project_key, project_root, task = self._args[session_id]

        cmd = [
            "claude",
            "-p", task,
            "--output-format", "stream-json",
            "--verbose",
            "--dangerously-skip-permissions",
            "--bare",
            "--append-system-prompt", FILE_SEND_INSTRUCTION,
        ]

        env = os.environ.copy()
        # 清除 secrets.env 注入的 ANTHROPIC 覆盖，让 CLI 继承用户本机 Claude Code 配置
        for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL",
                     "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_DEFAULT_HAIKU_MODEL",
                     "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL"):
            env.pop(key, None)

        kwargs: dict = dict(
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=project_root,
            env=env,
        )
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        proc = await asyncio.create_subprocess_exec(*cmd, **kwargs)
        self._processes[session_id] = proc

        assert proc.stdout is not None

        try:
            async for raw in proc.stdout:
                yield raw.decode("utf-8", errors="replace").rstrip("\n")
        except asyncio.CancelledError:
            await self._kill_process(session_id)
            raise

    async def cancel(self, session_id: str):
        await self._kill_process(session_id)

    async def wait(self, session_id: str) -> int:
        proc = self._processes.get(session_id)
        if not proc:
            return -1

        try:
            return await asyncio.wait_for(proc.wait(), timeout=config.max_runtime_seconds)
        except asyncio.TimeoutError:
            await self._kill_process(session_id)
            return -9

    async def _kill_process(self, session_id: str):
        proc = self._processes.get(session_id)
        if proc is None:
            return

        if proc.returncode is None:
            try:
                proc.kill()
            except (ProcessLookupError, OSError):
                pass
            try:
                await asyncio.wait_for(proc.wait(), timeout=5)
            except (asyncio.TimeoutError, ProcessLookupError):
                pass

        self._processes.pop(session_id, None)
        self._args.pop(session_id, None)


runner_mgr = RunnerManager()
