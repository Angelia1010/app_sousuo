"""运行配置。全部来自环境变量或 .env，不在代码里写任何密钥。

两种运行方式：
- 源码运行：配置在 backend/.env，数据库在 backend/data/，前端读 frontend/dist（若已构建）。
- Windows 安装包（PyInstaller 打包）：程序文件只读，配置、数据库、知识词表放在用户目录
  %LOCALAPPDATA%/MallAISearch/ ，首次启动时从安装包里复制过去，用户可自行编辑 .env 配置大模型。
"""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
# 打包后的只读资源目录（PyInstaller 解包目录）；源码运行时就是 backend/
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BACKEND_DIR))


def _default_home() -> Path:
    if os.environ.get("APP_HOME"):
        return Path(os.environ["APP_HOME"])
    if FROZEN:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        return Path(base) / "MallAISearch"
    return BACKEND_DIR


APP_HOME = _default_home()  # 可写目录：.env、data/mall.db、knowledge/


def bootstrap_home() -> None:
    """安装包首次运行：把默认配置、知识词表、预建数据库复制到用户目录（已存在的不覆盖）。"""
    if not FROZEN and APP_HOME == BACKEND_DIR:
        return
    APP_HOME.mkdir(parents=True, exist_ok=True)
    env = APP_HOME / ".env"
    if not env.exists() and (BUNDLE_DIR / ".env.example").exists():
        shutil.copyfile(BUNDLE_DIR / ".env.example", env)
    if not (APP_HOME / "knowledge").exists() and (BUNDLE_DIR / "knowledge").exists():
        shutil.copytree(BUNDLE_DIR / "knowledge", APP_HOME / "knowledge")
    db = APP_HOME / "data" / "mall.db"
    if not db.exists() and (BUNDLE_DIR / "data" / "mall.db").exists():
        db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BUNDLE_DIR / "data" / "mall.db", db)


bootstrap_home()


def _default_xlsx() -> Path:
    for p in (BUNDLE_DIR / "source.xlsx", REPO_DIR / "北京商品数据-100.xlsx"):
        if p.exists():
            return p
    return REPO_DIR / "北京商品数据-100.xlsx"


def _default_static() -> Path:
    return BUNDLE_DIR / "web" if FROZEN else REPO_DIR / "frontend" / "dist"


def _load_dotenv(path: Path) -> None:
    """极简 .env 读取：KEY=VALUE，已存在的环境变量优先。"""
    if not path.exists():
        return
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():  # 兼容记事本保存的带 BOM 文件
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v or k.strip() not in values:
            values[k.strip()] = v  # 同名配置以后面的非空值为准
    for k, v in values.items():
        if not os.environ.get(k):
            os.environ[k] = v


_load_dotenv(APP_HOME / ".env")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_bool(name: str, default: bool) -> bool:
    v = _env(name)
    if not v:
        return default
    return v.lower() in ("1", "true", "yes", "on")


@dataclass
class LLMConfig:
    base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL").rstrip("/"))
    api_key: str = field(default_factory=lambda: _env("LLM_API_KEY"))
    model: str = field(default_factory=lambda: _env("LLM_MODEL"))
    timeout: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT", "30")))
    temperature: float = field(default_factory=lambda: float(_env("LLM_TEMPERATURE", "0.2")))
    # 不支持 function calling 的模型可关掉，智能体会退化为“上下文+单次调用”
    use_tools: bool = field(default_factory=lambda: _env_bool("LLM_USE_TOOLS", True))

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.model)


@dataclass
class EmbeddingConfig:
    base_url: str = field(default_factory=lambda: (_env("EMBEDDING_BASE_URL") or _env("LLM_BASE_URL")).rstrip("/"))
    api_key: str = field(default_factory=lambda: _env("EMBEDDING_API_KEY") or _env("LLM_API_KEY"))
    model: str = field(default_factory=lambda: _env("EMBEDDING_MODEL"))

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.model)


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: Path(_env("DB_PATH", str(APP_HOME / "data" / "mall.db"))))
    source_xlsx: Path = field(default_factory=lambda: Path(_env("SOURCE_XLSX", str(_default_xlsx()))))
    knowledge_dir: Path = field(default_factory=lambda: APP_HOME / "knowledge" if (APP_HOME / "knowledge").exists() else BUNDLE_DIR / "knowledge")
    static_dir: Path = field(default_factory=lambda: Path(_env("STATIC_DIR", str(_default_static()))))
    host: str = field(default_factory=lambda: _env("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("PORT", "8000")))
    open_browser: bool = field(default_factory=lambda: _env_bool("OPEN_BROWSER", True))
    # 默认展示范围：上架、非测试、指定省份在售
    province: str = field(default_factory=lambda: _env("SALE_PROVINCE", "100"))
    only_on_sale: bool = field(default_factory=lambda: _env_bool("ONLY_ON_SALE", True))
    include_test: bool = field(default_factory=lambda: _env_bool("INCLUDE_TEST", False))
    cors_origins: list[str] = field(default_factory=lambda: [o for o in _env("CORS_ORIGINS", "*").split(",") if o])
    llm: LLMConfig = field(default_factory=LLMConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)


settings = Settings()
