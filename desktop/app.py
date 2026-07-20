"""
Claude Bridge Manager — 桌面管理工具主入口。
"""

import threading
import customtkinter as ctk

from bridge import BridgeClient
from tabs.dashboard import DashboardTab
from tabs.settings import SettingsTab
from tabs.projects import ProjectsTab
from tabs.sessions import SessionsTab
from tabs.logs import LogsTab


class App(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.bridge = BridgeClient()

        self.title(f"Claude Bridge Manager — {self.bridge.project_root}")
        self.geometry("900x650")
        self.minsize(800, 550)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._status = "unknown"

        # ── 顶部状态栏 ──
        self._status_frame = ctk.CTkFrame(self, height=36, corner_radius=0)
        self._status_frame.pack(fill="x", padx=0, pady=0)
        self._status_frame.pack_propagate(False)

        self._status_dot = ctk.CTkLabel(
            self._status_frame, text="⬤", font=("", 14),
            text_color="gray", width=24,
        )
        self._status_dot.pack(side="left", padx=(12, 4), pady=6)

        self._status_label = ctk.CTkLabel(
            self._status_frame, text="检测中...",
            font=("Microsoft YaHei UI", 13),
        )
        self._status_label.pack(side="left", pady=6)

        self._version_label = ctk.CTkLabel(
            self._status_frame, text="",
            font=("Microsoft YaHei UI", 11), text_color="gray",
        )
        self._version_label.pack(side="right", padx=12, pady=6)

        # ── 标签页 ──
        self._tabview = ctk.CTkTabview(self, anchor="nw")
        self._tabview.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        tab_dash = self._tabview.add("仪表盘")
        tab_settings = self._tabview.add("设置")
        tab_projects = self._tabview.add("项目")
        tab_sessions = self._tabview.add("会话")
        tab_logs = self._tabview.add("日志")

        self.tab_dashboard = DashboardTab(tab_dash, self.bridge, self._refresh_status)
        self.tab_settings = SettingsTab(tab_settings, self.bridge)
        self.tab_projects = ProjectsTab(tab_projects, self.bridge)
        self.tab_sessions = SessionsTab(tab_sessions, self.bridge)
        self.tab_logs = LogsTab(tab_logs, self.bridge)

        # 首次刷新 + 定时器
        self._refresh_status()
        self._auto_refresh()

    # ── 状态刷新 ──

    def _refresh_status(self):
        threading.Thread(target=self._do_refresh_status, daemon=True).start()

    def _do_refresh_status(self):
        status = self.bridge.get_service_status()
        health = self.bridge.health_check()
        self.after(0, self._update_status_ui, status, health)

    def _update_status_ui(self, status: str, health: dict | None):
        self._status = status
        color_map = {
            "running": "#2ecc71",
            "stopped": "#e74c3c",
            "not-installed": "#e67e22",
            "error": "#e74c3c",
        }
        label_map = {
            "running": "服务运行中",
            "stopped": "服务已停止",
            "not-installed": "服务未安装",
            "error": "状态异常",
            "unknown": "检测中...",
        }
        self._status_dot.configure(text_color=color_map.get(status, "gray"))
        self._status_label.configure(text=label_map.get(status, status))

        if health:
            ver = health.get("version", "?")
            self._version_label.configure(text=f"v{ver}")
        else:
            self._version_label.configure(text="")

        self.tab_dashboard.update_status(status, health)

    def _auto_refresh(self):
        self._refresh_status()
        self.after(15000, self._auto_refresh)


if __name__ == "__main__":
    app = App()
    app.mainloop()
