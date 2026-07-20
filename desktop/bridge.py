"""
BridgeClient — 本地服务管理 + HTTP API + 配置文件直接读写。

不再依赖 WSL，所有操作直接在 Windows 上执行。
支持 PyInstaller --onefile 打包：通过 bridge.conf 或回退路径定位项目目录。
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests


def detect_project_root() -> str:
    """探测项目根目录，支持 PyInstaller frozen 和源码运行。

    三层策略：
    1. frozen 模式 → 读 exe 同目录的 bridge.conf
    2. bridge.conf 不存在 → 回退到 exe 同目录的 fsAgntSet/
    3. 源码运行 → 沿用 __file__ 相对路径
    """
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).parent
        conf_path = exe_dir / "bridge.conf"

        # Tier 1: read config file
        if conf_path.exists():
            try:
                data = json.loads(conf_path.read_text(encoding="utf-8"))
                root = data.get("project_root", "")
                if root and Path(root).is_dir():
                    return str(Path(root).resolve())
            except (json.JSONDecodeError, OSError):
                pass

        # Tier 2: fallback — exe 同目录下的 fsAgntSet
        fallback = exe_dir / "fsAgntSet"
        if fallback.is_dir():
            root_str = str(fallback.resolve())
            # Tier 3: auto-write config for next startup
            try:
                conf_path.write_text(
                    json.dumps({"project_root": root_str}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            except OSError:
                pass
            return root_str

        raise FileNotFoundError(
            f"找不到项目目录。\n\n"
            f"请在 {conf_path} 中设置 project_root：\n"
            f'{{"project_root": "C:\\\\Users\\\\administer\\\\Desktop\\\\fsAgntSet"}}'
        )

    # 源码运行：沿用 __file__ 相对路径
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write_bridge_config(project_root: str):
    """写入 bridge.conf（仅在 frozen 模式下有效）"""
    if not getattr(sys, 'frozen', False):
        return
    conf_path = Path(sys.executable).parent / "bridge.conf"
    try:
        conf_path.write_text(
            json.dumps({"project_root": str(Path(project_root).resolve())}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


class BridgeClient:

    def __init__(self):
        self.project_root = detect_project_root()
        self.server_dir = os.path.join(self.project_root, "server")
        self.secrets_path = os.path.join(self.project_root, "config", "secrets.env")
        self.allowed_users_path = os.path.join(self.project_root, "config", "allowed-users.json")
        self.log_path = os.path.join(self.project_root, "server.log")
        self.sessions_dir = os.path.join(self.project_root, "sessions")
        self.config_dir = os.path.join(self.project_root, "config")
        self.base_url = "http://127.0.0.1:8788"

    # ── 服务管理 ──────────────────────────────

    def get_service_status(self) -> str:
        health = self.health_check()
        if health:
            return "running"
        pid = self._find_server_pid()
        if pid:
            return "running"
        return "stopped"

    def get_service_detail(self) -> str:
        pid = self._find_server_pid()
        health = self.health_check()
        lines = []
        if health:
            lines.append(f"状态: 运行中")
            lines.append(f"版本: {health.get('version', '?')}")
            lines.append(f"端口: 8788")
        elif pid:
            lines.append(f"进程存在 (PID: {pid})，但 API 无响应")
        else:
            lines.append("状态: 未运行")
        if pid:
            lines.append(f"PID: {pid}")
        lines.append(f"项目目录: {self.project_root}")
        lines.append(f"配置文件: {self.secrets_path}")
        return "\n".join(lines)

    def start_service(self) -> tuple[bool, str]:
        if self.health_check():
            return True, "服务已在运行中"
        try:
            python = self._find_python()
            proc = subprocess.Popen(
                [python, "main.py"],
                cwd=self.server_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
            )
            return True, f"服务已启动 (PID: {proc.pid})"
        except FileNotFoundError as e:
            return False, f"启动失败: {e}"
        except Exception as e:
            return False, f"启动失败: {e}"

    def stop_service(self) -> tuple[bool, str]:
        pid = self._find_server_pid()
        if not pid:
            return True, "服务未在运行"
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True, timeout=10,
            )
            return True, "服务已停止"
        except Exception as e:
            return False, f"停止失败: {e}"

    def restart_service(self) -> tuple[bool, str]:
        self.stop_service()
        for _ in range(5):
            time.sleep(1)
            if not self._find_server_pid():
                break
        return self.start_service()

    def _find_server_pid(self) -> int | None:
        try:
            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True, timeout=10,
            )
            for line in result.stdout.splitlines():
                if ":8788" in line and "LISTENING" in line:
                    parts = line.split()
                    if parts:
                        return int(parts[-1])
        except Exception:
            pass
        return None

    def _find_python(self) -> str:
        """获取 Python 解释器路径。打包为 EXE 时从 PATH 中查找。"""
        if not getattr(sys, 'frozen', False):
            return sys.executable
        for name in ("python", "python3", "py"):
            path = shutil.which(name)
            if path:
                return path
        raise FileNotFoundError(
            "找不到 Python 解释器，请确保 Python 已安装并添加到 PATH"
        )

    # ── HTTP API ──────────────────────────────

    def health_check(self) -> dict | None:
        try:
            resp = requests.get(f"{self.base_url}/health", timeout=3)
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            pass
        return None

    def list_sessions(self) -> list[dict]:
        try:
            resp = requests.get(f"{self.base_url}/sessions", timeout=5)
            if resp.status_code == 200:
                return resp.json().get("sessions", [])
        except Exception:
            pass
        return []

    def get_session(self, session_id: str) -> dict | None:
        try:
            resp = requests.get(f"{self.base_url}/sessions/{session_id}", timeout=5)
            if resp.status_code == 200:
                return resp.json()
        except Exception:
            pass
        return None

    # ── 配置文件读写（直接本地文件 I/O）──────

    def read_secrets(self) -> dict[str, str]:
        if not os.path.exists(self.secrets_path):
            return {}
        data = {}
        with open(self.secrets_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                data[key.strip()] = value.strip().strip('"').strip("'")
        return data

    def write_secrets(self, data: dict[str, str]) -> tuple[bool, str]:
        try:
            lines = []
            for key, value in data.items():
                if not key.strip():
                    continue
                lines.append(f"{key}={value}")
            os.makedirs(os.path.dirname(self.secrets_path), exist_ok=True)
            with open(self.secrets_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            return True, "配置已保存"
        except Exception as e:
            return False, f"写入失败: {e}"

    def read_allowed_users(self) -> dict:
        if not os.path.exists(self.allowed_users_path):
            return {"users": [], "allowed_chats": []}
        try:
            with open(self.allowed_users_path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {"users": [], "allowed_chats": []}

    def write_allowed_users(self, data: dict) -> tuple[bool, str]:
        try:
            os.makedirs(os.path.dirname(self.allowed_users_path), exist_ok=True)
            with open(self.allowed_users_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True, "用户白名单已保存"
        except Exception as e:
            return False, f"写入失败: {e}"

    # ── 日志 ──────────────────────────────────

    def get_logs(self, lines: int = 50) -> str:
        if not os.path.exists(self.log_path):
            return "日志文件不存在"
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                all_lines = f.readlines()
            tail = all_lines[-lines:] if len(all_lines) > lines else all_lines
            return "".join(tail)
        except Exception as e:
            return f"读取日志失败: {e}"
