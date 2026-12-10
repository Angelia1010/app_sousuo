"""可选的向量语义召回。配置 EMBEDDING_MODEL 并执行 `python -m app.ingest --embed` 后生效；否则返回空，检索退回 BM25。"""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

from .config import settings


def _embed(texts: list[str]) -> list[list[float]]:
    import httpx

    cfg = settings.embedding
    headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
    r = httpx.post(f"{cfg.base_url}/embeddings", json={"model": cfg.model, "input": texts}, headers=headers, timeout=60)
    r.raise_for_status()
    return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]


def build_embeddings(db_path: Path) -> int:
    import numpy as np

    if not settings.embedding.enabled:
        raise SystemExit("未配置 EMBEDDING_MODEL，跳过向量生成")
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE IF NOT EXISTS embeddings(id TEXT PRIMARY KEY, vec BLOB)")
    rows = con.execute(
        "SELECT id, title, COALESCE(model_name,''), kind_label, COALESCE(brand,''), COALESCE(selling_point,''), COALESCE(descrip,''), COALESCE(benefits,''), COALESCE(scene_tags,'') "
        "FROM products WHERE is_test = 0"
    ).fetchall()
    n = 0
    for i in range(0, len(rows), 64):
        batch = rows[i : i + 64]
        texts = [" ".join(x for x in r[1:] if x)[:500] for r in batch]
        vecs = _embed(texts)
        con.executemany(
            "INSERT OR REPLACE INTO embeddings VALUES(?,?)",
            [(r[0], np.asarray(v, dtype=np.float32).tobytes()) for r, v in zip(batch, vecs)],
        )
        n += len(batch)
    con.commit()
    return n


@lru_cache
def _matrix():
    import numpy as np

    try:
        con = sqlite3.connect(settings.db_path)
        rows = con.execute("SELECT id, vec FROM embeddings").fetchall()
    except sqlite3.Error:
        return None
    if not rows:
        return None
    ids = [r[0] for r in rows]
    m = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
    m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
    return ids, m


def available() -> bool:
    return settings.embedding.enabled and _matrix() is not None


def search(text: str, k: int = 100) -> dict[str, float]:
    if not text or not available():
        return {}
    import numpy as np

    try:
        q = np.asarray(_embed([text])[0], dtype=np.float32)
    except Exception:
        return {}
    ids, m = _matrix()
    q /= np.linalg.norm(q) + 1e-9
    sims = m @ q
    top = np.argsort(-sims)[:k]
    return {ids[i]: float(sims[i]) for i in top if sims[i] > 0.3}
