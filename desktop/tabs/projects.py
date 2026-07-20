"""项目管理标签页 — 白名单 + 默认项目"""

import os
import sys
import threading
from tkinter import filedialog
import customtkinter as ctk

from bridge import write_bridge_config


class ProjectsTab:

    def __init__(self, parent: ctk.CTkFrame, bridge):
        self.bridge = bridge

        # ── 允许项目列表 ──
        ctk.CTkLabel(
            parent, text="允许项目列表",
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(anchor="w", padx=16, pady=(16, 6))

        list_frame = ctk.CTkFrame(parent)
        list_frame.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self._project_list = ctk.CTkTextbox(list_frame, font=("Consolas", 13), height=160)
        self._project_list.pack(fill="both", expand=True, padx=8, pady=8)

        hint = ctk.CTkLabel(
            parent, text="每行一个项目名（如 demo-project）",
            font=("Microsoft YaHei UI", 11), text_color="gray",
        )
        hint.pack(anchor="w", padx=16)

        # ── 默认项目 ──
        default_frame = ctk.CTkFrame(parent, fg_color="transparent")
        default_frame.pack(fill="x", padx=16, pady=(16, 4))

        ctk.CTkLabel(
            default_frame, text="默认项目",
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(side="left")

        self._default_entry = ctk.CTkEntry(
            default_frame, width=240, font=("Consolas", 13),
            placeholder_text="如 demo-project",
        )
        self._default_entry.pack(side="left", padx=(16, 0))

        # ── Desktop 基础路径 ──
        desktop_frame = ctk.CTkFrame(parent, fg_color="transparent")
        desktop_frame.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkLabel(
            desktop_frame, text="桌面路径",
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(side="left")

        self._desktop_entry = ctk.CTkEntry(
            desktop_frame, width=400, font=("Consolas", 13),
        )
        self._desktop_entry.pack(side="left", padx=(16, 0))

        # ── 项目根目录（exe 打包模式可切换）──
        root_frame = ctk.CTkFrame(parent, fg_color="transparent")
        root_frame.pack(fill="x", padx=16, pady=(16, 4))

        ctk.CTkLabel(
            root_frame, text="项目根目录",
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(anchor="w")

        root_row = ctk.CTkFrame(parent, fg_color="transparent")
        root_row.pack(fill="x", padx=16, pady=(4, 0))

        self._root_entry = ctk.CTkEntry(
            root_row, width=500, font=("Consolas", 12),
            state="readonly",
        )
        self._root_entry.pack(side="left", padx=(0, 8))

        self._btn_browse = ctk.CTkButton(
            root_row, text="浏览...", width=80,
            fg_color="#555555", hover_color="#6c7086",
            command=self._on_browse,
        )
        self._btn_browse.pack(side="left", padx=(0, 8))

        self._btn_apply_root = ctk.CTkButton(
            root_row, text="应用", width=80,
            fg_color="#2980b9", hover_color="#3498db",
            command=self._on_apply_root,
        )
        self._btn_apply_root.pack(side="left")

        root_hint = ctk.CTkLabel(
            parent, text="切换项目根目录后需重启应用生效",
            font=("Microsoft YaHei UI", 11), text_color="gray",
        )
        root_hint.pack(anchor="w", padx=16, pady=(4, 0))

        # ── 按钮 ──
        btn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=16, pady=(16, 8))

        self._btn_save = ctk.CTkButton(
            btn_frame, text="保存并重启服务", width=180,
            fg_color="#27ae60", hover_color="#2ecc71",
            command=self._on_save,
        )
        self._btn_save.pack(side="left", padx=(0, 8))

        self._btn_reload = ctk.CTkButton(
            btn_frame, text="重新加载", width=140,
            command=self._on_load,
        )
        self._btn_reload.pack(side="left")

        self._msg_label = ctk.CTkLabel(
            parent, text="", font=("Microsoft YaHei UI", 12), text_color="gray",
        )
        self._msg_label.pack(anchor="w", padx=16, pady=(4, 0))

        self._on_load()

    def _on_load(self):
        self._msg_label.configure(text="正在加载...", text_color="gray")
        threading.Thread(target=self._do_load, daemon=True).start()

    def _do_load(self):
        secrets = self.bridge.read_secrets()
        self._msg_label.after(0, self._fill, secrets)

    def _fill(self, secrets: dict[str, str]):
        projects_str = secrets.get("ALLOWED_PROJECTS", "")
        projects = [p.strip() for p in projects_str.split(",") if p.strip()]

        self._project_list.delete("1.0", "end")
        self._project_list.insert("1.0", "\n".join(projects))

        self._default_entry.delete(0, "end")
        self._default_entry.insert(0, secrets.get("DEFAULT_PROJECT", ""))

        self._desktop_entry.delete(0, "end")
        self._desktop_entry.insert(0, secrets.get("DESKTOP_BASE", r"C:\Users\administer\Desktop"))

        self._root_entry.configure(state="normal")
        self._root_entry.delete(0, "end")
        self._root_entry.insert(0, self.bridge.project_root)
        self._root_entry.configure(state="readonly")

        if secrets:
            self._msg_label.configure(text="已加载", text_color="#2ecc71")
        else:
            self._msg_label.configure(text="无法读取配置", text_color="#e74c3c")

    def _on_browse(self):
        """打开文件夹选择对话框"""
        path = filedialog.askdirectory(
            title="选择项目根目录",
            initialdir=self.bridge.project_root,
        )
        if path:
            self._root_entry.configure(state="normal")
            self._root_entry.delete(0, "end")
            self._root_entry.insert(0, path)
            self._root_entry.configure(state="readonly")

    def _on_apply_root(self):
        """写入 bridge.conf 并提示重启"""
        write_bridge_config(self._root_entry.get())
        self._msg_label.configure(
            text="项目路径已更新，请重启应用生效", text_color="#f39c12"
        )
        self._btn_apply_root.configure(state="disabled")

    def _on_save(self):
        self._btn_save.configure(state="disabled")
        self._msg_label.configure(text="正在保存...", text_color="gray")

        text = self._project_list.get("1.0", "end").strip()
        projects = [p.strip() for p in text.splitlines() if p.strip()]

        patch = {
            "ALLOWED_PROJECTS": ",".join(projects),
            "DEFAULT_PROJECT": self._default_entry.get().strip(),
            "DESKTOP_BASE": self._desktop_entry.get().strip(),
        }
        threading.Thread(target=self._do_save, args=(patch,), daemon=True).start()

    def _do_save(self, patch: dict[str, str]):
        current = self.bridge.read_secrets()
        current.update(patch)
        ok, msg = self.bridge.write_secrets(current)
        if ok:
            self.bridge.restart_service()
            msg += "，服务已重启"
        color = "#2ecc71" if ok else "#e74c3c"
        self._msg_label.after(0, lambda: self._msg_label.configure(text=msg, text_color=color))
        self._btn_save.after(0, lambda: self._btn_save.configure(state="normal"))
