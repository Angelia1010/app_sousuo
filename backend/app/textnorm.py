"""中文检索用的分词：英文/数字按词，中文按单字+双字（bigram）。

不依赖第三方分词库，配合 SQLite FTS5 做 BM25 排序，对型号（Mate 70、K80）和短中文词都友好。
"""
from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?|[一-鿿]+")
FULLWIDTH = str.maketrans({chr(0xFF01 + i): chr(0x21 + i) for i in range(94)} | {"　": " "})


def normalize(text: str) -> str:
    return (text or "").translate(FULLWIDTH).lower()


def tokens(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN_RE.finditer(normalize(text)):
        t = m.group(0)
        if t[0].isascii():
            out.append(t)
            continue
        if len(t) == 1:
            out.append(t)
            continue
        out.extend(t)  # 单字：保证 1 个字的查询也能命中
        out.extend(t[i : i + 2] for i in range(len(t) - 1))
    return out


def index_text(*parts: str | None) -> str:
    return " ".join(tokens(" ".join(p for p in parts if p)))


def query_tokens(text: str) -> list[str]:
    """查询侧：中文只用 bigram（单字太泛），单个汉字时退回单字。"""
    out: list[str] = []
    for m in _TOKEN_RE.finditer(normalize(text)):
        t = m.group(0)
        if t[0].isascii() or len(t) == 1:
            out.append(t)
        else:
            out.extend(t[i : i + 2] for i in range(len(t) - 1))
    # 去重保序
    seen: set[str] = set()
    return [t for t in out if not (t in seen or seen.add(t))]


def fts_query(text: str, mode: str = "OR") -> str:
    toks = query_tokens(text)
    if not toks:
        return ""
    return f" {mode} ".join('"' + t.replace('"', "") + '"' for t in toks)
