"""
全局配置管理。

从 config/secrets.env 加载敏感配置，
从 config/allowed-users.json 加载用户白名单。
"""

import json
import os
from dataclasses import dataclass, field

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Config:
    """Session Server 全局配置"""

    # 路径（自动从项目根目录派生）
    bridge_root: str = _PROJECT_ROOT
    secrets_file: str = ""
    allowed_users_file: str = ""

    # Session Server
    host: str = "0.0.0.0"
    port: int = 8788

    # 安全
    bridge_local_token: str = ""
    view_username: str = ""
    view_password: str = ""
    feishu_app_id: str = ""
    feishu_app_secret: str = ""
    feishu_encrypt_key: str = ""
    feishu_verification_token: str = ""

    # 项目
    allowed_projects: list[str] = field(default_factory=list)
    desktop_base: str = os.path.join(os.path.expanduser("~"), "Desktop")
    project_base: str = os.path.join(os.path.expanduser("~"), "Desktop")
    default_project: str = ""

    # 白名单
    allowed_feishu_users: list[dict] = field(default_factory=list)
    allowed_chats: list[str] = field(default_factory=list)

    # Runner
    max_runtime_seconds: int = 600

    def __post_init__(self):
        if not self.secrets_file:
            self.secrets_file = os.path.join(self.bridge_root, "config", "secrets.env")
        if not self.allowed_users_file:
            self.allowed_users_file = os.path.join(self.bridge_root, "config", "allowed-users.json")

    def is_project_allowed(self, project_key: str) -> bool:
        return project_key in self.allowed_projects

    def get_project_root(self, project_key: str) -> str:
        """解析项目根目录路径（桌面优先）。"""
        desktop = os.path.join(self.desktop_base, project_key)
        if os.path.isdir(desktop):
            return desktop
        return desktop

    def is_user_allowed(self, open_id: str) -> bool:
        for u in self.allowed_feishu_users:
            if u.get("feishu_user_id") == open_id and u.get("enabled", False):
                return True
        return False


def load_config() -> Config:
    """从 secrets 文件和用户白名单加载配置"""
    cfg = Config()

    if os.path.exists(cfg.secrets_file):
        with open(cfg.secrets_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ[key] = value

    cfg.bridge_local_token = os.environ.get("BRIDGE_LOCAL_TOKEN", "")
    cfg.feishu_app_id = os.environ.get("FEISHU_APP_ID", "")
    cfg.feishu_app_secret = os.environ.get("FEISHU_APP_SECRET", "")
    cfg.feishu_encrypt_key = os.environ.get("FEISHU_ENCRYPT_KEY", "")
    cfg.feishu_verification_token = os.environ.get("FEISHU_VERIFICATION_TOKEN", "")
    cfg.default_project = os.environ.get("DEFAULT_PROJECT", "")
    cfg.desktop_base = os.environ.get("DESKTOP_BASE", cfg.desktop_base)
    cfg.project_base = cfg.desktop_base
    cfg.view_username = os.environ.get("VIEW_USERNAME", "")
    cfg.view_password = os.environ.get("VIEW_PASSWORD", "")
    cfg.host = os.environ.get("BRIDGE_HOST", cfg.host)

    projects_env = os.environ.get("ALLOWED_PROJECTS", "")
    if projects_env:
        cfg.allowed_projects = [p.strip() for p in projects_env.split(",") if p.strip()]

    if os.path.exists(cfg.allowed_users_file):
        with open(cfg.allowed_users_file, encoding="utf-8") as f:
            data = json.load(f)
        cfg.allowed_feishu_users = data.get("users", [])
        cfg.allowed_chats = data.get("allowed_chats", [])

    return cfg


config = load_config()
