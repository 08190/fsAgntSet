"""仪表盘标签页 — 状态总览 + 快捷操作"""

import os
import threading
import webbrowser
import customtkinter as ctk


class DashboardTab:

    def __init__(self, parent: ctk.CTkFrame, bridge, refresh_callback):
        self.bridge = bridge
        self._refresh = refresh_callback

        # ── 状态卡片 ──
        card = ctk.CTkFrame(parent, corner_radius=10)
        card.pack(fill="x", padx=16, pady=(16, 8))

        ctk.CTkLabel(card, text="服务状态", font=("Microsoft YaHei UI", 16, "bold")).pack(
            anchor="w", padx=16, pady=(12, 4),
        )

        self._detail_text = ctk.CTkTextbox(card, height=100, font=("Consolas", 12), state="disabled")
        self._detail_text.pack(fill="x", padx=16, pady=(4, 12))

        # ── 操作按钮 ──
        btn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=16, pady=8)

        self._btn_start = ctk.CTkButton(
            btn_frame, text="启动服务", width=120,
            fg_color="#27ae60", hover_color="#2ecc71",
            command=self._on_start,
        )
        self._btn_start.pack(side="left", padx=(0, 8))

        self._btn_restart = ctk.CTkButton(
            btn_frame, text="重启服务", width=120,
            command=self._on_restart,
        )
        self._btn_restart.pack(side="left", padx=(0, 8))

        self._btn_stop = ctk.CTkButton(
            btn_frame, text="停止服务", width=120,
            fg_color="#c0392b", hover_color="#e74c3c",
            command=self._on_stop,
        )
        self._btn_stop.pack(side="left", padx=(0, 8))

        self._btn_web = ctk.CTkButton(
            btn_frame, text="打开 Web 查看器", width=160,
            fg_color="#2980b9", hover_color="#3498db",
            command=lambda: webbrowser.open("http://127.0.0.1:8788/view"),
        )
        self._btn_web.pack(side="left")

        # ── 快捷操作按钮 ──
        quick_frame = ctk.CTkFrame(parent, fg_color="transparent")
        quick_frame.pack(fill="x", padx=16, pady=(12, 0))

        ctk.CTkLabel(
            quick_frame, text="快捷打开", font=("Microsoft YaHei UI", 12),
            text_color="gray",
        ).pack(side="left", padx=(0, 8))

        shortcuts = [
            ("Sessions 文件夹", self.bridge.sessions_dir),
            ("Config 文件夹", self.bridge.config_dir),
            ("项目文件夹", self.bridge.project_root),
            ("日志文件", self.bridge.log_path),
        ]
        for label, path in shortcuts:
            btn = ctk.CTkButton(
                quick_frame, text=label, width=110,
                fg_color="#555555", hover_color="#6c7086",
                font=("Microsoft YaHei UI", 11),
                command=lambda p=path: self._open_path(p),
            )
            btn.pack(side="left", padx=(0, 6))

        # ── 操作结果 ──
        self._result_label = ctk.CTkLabel(
            parent, text="", font=("Microsoft YaHei UI", 12),
            text_color="gray",
        )
        self._result_label.pack(anchor="w", padx=16, pady=(4, 0))

        # ── 连接信息 ──
        health_card = ctk.CTkFrame(parent, corner_radius=10)
        health_card.pack(fill="x", padx=16, pady=(16, 8))

        ctk.CTkLabel(health_card, text="连接信息", font=("Microsoft YaHei UI", 14, "bold")).pack(
            anchor="w", padx=16, pady=(12, 4),
        )

        self._health_label = ctk.CTkLabel(
            health_card, text="检测中...",
            font=("Microsoft YaHei UI", 12), text_color="gray",
            anchor="w", justify="left",
        )
        self._health_label.pack(anchor="w", padx=16, pady=(0, 12))

    def update_status(self, status: str, health: dict | None):
        threading.Thread(target=self._load_detail, daemon=True).start()

        if health:
            ver = health.get("version", "?")
            info = f"API: http://127.0.0.1:8788    版本: v{ver}    运行模式: Windows 原生"
            self._health_label.configure(text=info, text_color="#2ecc71")
        elif status == "running":
            self._health_label.configure(text="进程存在，但 API 暂无响应", text_color="#e67e22")
        else:
            self._health_label.configure(text="服务未运行", text_color="#e74c3c")

        if status == "running":
            self._btn_start.configure(state="disabled")
            self._btn_restart.configure(state="normal")
            self._btn_stop.configure(state="normal")
        else:
            self._btn_start.configure(state="normal")
            self._btn_restart.configure(state="disabled")
            self._btn_stop.configure(state="disabled")

    def _load_detail(self):
        detail = self.bridge.get_service_detail()
        self._detail_text.after(0, self._set_detail, detail)

    def _set_detail(self, text: str):
        self._detail_text.configure(state="normal")
        self._detail_text.delete("1.0", "end")
        self._detail_text.insert("1.0", text or "无法获取状态信息")
        self._detail_text.configure(state="disabled")

    def _open_path(self, path: str):
        """在资源管理器中打开文件夹，或用默认程序打开文件"""
        try:
            if os.path.exists(path):
                os.startfile(path)
            else:
                self._show_result(f"路径不存在: {path}", "#e74c3c")
        except Exception as e:
            self._show_result(f"打开失败: {e}", "#e74c3c")

    def _show_result(self, msg: str, color: str = "gray"):
        self._result_label.configure(text=msg, text_color=color)

    def _set_all_buttons(self, state: str):
        for btn in (self._btn_start, self._btn_restart, self._btn_stop):
            btn.configure(state=state)

    def _on_start(self):
        self._set_all_buttons("disabled")
        self._show_result("正在启动服务...")
        threading.Thread(target=self._do_action, args=(self.bridge.start_service,), daemon=True).start()

    def _on_restart(self):
        self._set_all_buttons("disabled")
        self._show_result("正在重启服务...")
        threading.Thread(target=self._do_action, args=(self.bridge.restart_service,), daemon=True).start()

    def _on_stop(self):
        self._set_all_buttons("disabled")
        self._show_result("正在停止服务...")
        threading.Thread(target=self._do_action, args=(self.bridge.stop_service,), daemon=True).start()

    def _do_action(self, action):
        ok, msg = action()
        color = "#2ecc71" if ok else "#e74c3c"
        self._result_label.after(0, self._show_result, msg, color)
        self._btn_start.after(1500, self._refresh)
