from __future__ import annotations

import sqlite3
import threading

from .config import settings

_local = threading.local()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        if not settings.db_path.exists():
            from .ingest import build

            build()
        c = sqlite3.connect(settings.db_path, check_same_thread=False)
        c.row_factory = sqlite3.Row
        _local.conn = c
    return c


def scope_sql(alias: str = "p") -> tuple[str, list]:
    """默认展示范围：非测试、上架、指定省份在售（均可配置）。"""
    where, args = [], []
    if not settings.include_test:
        where.append(f"{alias}.is_test = 0")
    if settings.only_on_sale:
        where.append(f"{alias}.on_sale = 1")
    if settings.province:
        where.append(f"{alias}.provinces LIKE ?")
        args.append(f"%,{settings.province},%")
    return " AND ".join(where) or "1=1", args
