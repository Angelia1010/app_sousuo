"""运行配置。全部来自环境变量或 backend/.env，不在代码里写任何密钥。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def _load_dotenv(path: Path) -> None:
    """极简 .env 读取：KEY=VALUE，已存在的环境变量优先。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)


_load_dotenv(BACKEND_DIR / ".env")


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
    db_path: Path = field(default_factory=lambda: Path(_env("DB_PATH", str(BACKEND_DIR / "data" / "mall.db"))))
    source_xlsx: Path = field(default_factory=lambda: Path(_env("SOURCE_XLSX", str(REPO_DIR / "北京商品数据-100.xlsx"))))
    knowledge_dir: Path = BACKEND_DIR / "knowledge"
    # 默认展示范围：上架、非测试、指定省份在售
    province: str = field(default_factory=lambda: _env("SALE_PROVINCE", "100"))
    only_on_sale: bool = field(default_factory=lambda: _env_bool("ONLY_ON_SALE", True))
    include_test: bool = field(default_factory=lambda: _env_bool("INCLUDE_TEST", False))
    cors_origins: list[str] = field(default_factory=lambda: [o for o in _env("CORS_ORIGINS", "*").split(",") if o])
    llm: LLMConfig = field(default_factory=LLMConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)


settings = Settings()
