"""检索服务：结构化过滤（价格/类目/品牌/存储/权益，唯一价格来源）+ BM25 全文 + 可选向量召回，按机型聚合。"""
from __future__ import annotations

import json
from collections import Counter

from . import deal, vectors
from .db import conn, scope_sql
from .schemas import Filters
from .textnorm import fts_query

HARD_SCENES = {"折叠屏"}  # 形态类是硬条件，其余场景是排序偏好
MAX_ROWS = 4000


def _benefit_items_of_groups(groups: list[str]) -> list[str]:
    from .parser import benefit_vocab

    _, g = benefit_vocab()
    return [b for grp in groups for b in g.get(grp, [])]


def build_where(f: Filters) -> tuple[str, list]:
    where, args = scope_sql("p")
    where = [where]
    if f.kinds:
        where.append(f"p.kind IN ({','.join('?' * len(f.kinds))})")
        args += f.kinds
    if f.brands:
        q = ",".join("?" * len(f.brands))
        where.append(f"(p.brand IN ({q}) OR p.parent_brand IN ({q}))")  # 选“小米”时包含子品牌 Redmi（本体 sub_brand_of）
        args += f.brands + f.brands
    if f.price_max is not None:
        where.append("p.price_known = 1 AND p.price_min <= ?")
        args.append(f.price_max)
    if f.price_min is not None:
        where.append("p.price_known = 1 AND COALESCE(p.price_max, p.price_min) >= ?")
        args.append(f.price_min)
    if f.storage_min_gb:
        where.append("p.rom_gb >= ?")
        args.append(f.storage_min_gb)
    for s in f.scenes:
        if s in HARD_SCENES:
            where.append("p.scene_tags LIKE ?")
            args.append(f"%{s}%")
    for b in f.benefits:
        where.append("(',' || p.benefits || ',') LIKE ?")
        args.append(f"%,{b},%")
    if f.benefit_groups:
        items = _benefit_items_of_groups(f.benefit_groups)
        if items:
            where.append("(" + " OR ".join("(',' || p.benefits || ',') LIKE ?" for _ in items) + ")")
            args += [f"%,{b},%" for b in items]
    if f.monthly_fee_max is not None:
        where.append("p.monthly_fee <= ?")
        args.append(f.monthly_fee_max)
    if f.data_gb_min is not None:
        where.append("p.data_gb >= ?")
        args.append(f.data_gb_min)
    return " AND ".join(where), args


def _fts_scores(text: str, mode: str) -> dict[str, float]:
    mq = fts_query(text, mode)
    if not mq:
        return {}
    rows = conn().execute(
        "SELECT id, bm25(products_fts, 8.0, 1.0) AS s FROM products_fts WHERE products_fts MATCH ? ORDER BY s LIMIT ?",
        (mq, MAX_ROWS),
    ).fetchall()
    return {r["id"]: -r["s"] for r in rows}  # bm25 越小越相关，取反


def search(f: Filters, sort: str = "relevance", page: int = 1, size: int = 20, semantic_text: str = "") -> dict:
    where, args = build_where(f)
    structured = any([f.kinds, f.brands, f.price_max, f.price_min, f.storage_min_gb, f.benefits, f.benefit_groups,
                      f.monthly_fee_max, f.data_gb_min, any(s in HARD_SCENES for s in f.scenes)])
    scores: dict[str, float] = {}
    if f.keywords:
        scores = _fts_scores(f.keywords, "AND") or _fts_scores(f.keywords, "OR")
    vec = vectors.search(semantic_text or f.keywords, k=200) if (semantic_text or f.keywords) else {}

    if f.keywords and not structured:
        ids = set(scores) | set(vec)
        if not ids:
            return _empty(f)
        where += f" AND p.id IN ({','.join('?' * len(ids))})"
        args += list(ids)
    rows = conn().execute(f"SELECT p.* FROM products p WHERE {where} LIMIT {MAX_ROWS}", args).fetchall()
    if not rows:
        return _empty(f)

    # ---- 按 group_key 聚合（手机按机型，其它按同名同价去重）----
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.get(r["group_key"])
        s = scores.get(r["id"], 0.0) + vec.get(r["id"], 0.0) * 10
        if g is None:
            g = groups[r["group_key"]] = {"rows": [], "score": s}
        g["rows"].append(r)
        g["score"] = max(g["score"], s)
    soft = [s for s in f.scenes if s not in HARD_SCENES]
    items = [_group_item(g["rows"], g["score"], soft) for g in groups.values()]

    if sort == "price_asc":
        items.sort(key=lambda x: (x["price_min"] is None, x["price_min"] or 0))
    elif sort == "price_desc":
        items.sort(key=lambda x: (x["price_min"] is None, -(x["price_min"] or 0)))
    else:
        items.sort(key=lambda x: (-x["_rank"], x["price_min"] is None, x["price_min"] or 0))
    facets = {
        "brands": [b for b, _ in Counter(i["brand"] for i in items if i["brand"]).most_common(8)],
        "kinds": [k for k, _ in Counter(i["kind"] for i in items).most_common()],
    }
    total = len(items)
    start = (max(page, 1) - 1) * size
    page_items = items[start : start + size]
    for i in page_items:
        i.pop("_rank", None)
    return {"total": total, "items": page_items, "facets": facets, "all_ranked_ids": [i["id"] for i in items[:40]]}


def _empty(f: Filters) -> dict:
    return {"total": 0, "items": [], "facets": {"brands": [], "kinds": []}, "all_ranked_ids": []}


def _split(v: str | None) -> list[str]:
    return [x for x in (v or "").split(",") if x]


def _storage_key(s: str) -> tuple:
    import re

    nums = [int(x) for x in re.findall(r"\d+", s)]
    rom = nums[-1] * (1024 if "TB" in s else 1) if nums else 0
    return (rom, nums[0] if len(nums) > 1 else 0)


def _group_item(rows: list, score: float, soft_scenes: list[str]) -> dict:
    priced = [r for r in rows if r["price_known"] and r["price_min"] is not None]
    rep = min(priced, key=lambda r: r["price_min"]) if priced else rows[0]
    pmin = min((r["price_min"] for r in priced), default=None)
    pmax = max(((r["price_max"] or r["price_min"]) for r in priced), default=None)
    kind = rep["kind"]
    scenes = _split(rep["scene_tags"])
    matched = [s for s in soft_scenes if s in scenes]
    storages, colors = [], []
    for r in rows:
        if r["storage"] and r["storage"] not in storages:
            storages.append(r["storage"])
        if r["color"] and r["color"] not in colors:
            colors.append(r["color"])
    storages.sort(key=_storage_key)
    title = rep["model_name"] if kind == "phone" and rep["model_name"] else rep["title"]
    if pmin is None:
        price_text = rep["price_text"]
    elif len(priced) == 1 and not (rep["price_max"] and rep["price_max"] != rep["price_min"]):
        price_text = rep["price_text"]
    else:
        price_text = f"¥{pmin:,.0f}起" if pmin == int(pmin) else f"¥{pmin:,.2f}起"
    item = {
        "id": rep["id"], "group_key": rep["group_key"], "kind": kind, "kind_label": rep["kind_label"], "title": title,
        "brand": rep["brand"], "price_min": pmin, "price_max": pmax, "price_text": price_text, "price_known": pmin is not None,
        "sku_count": len(rows), "storages": storages[:6], "colors": colors[:8], "scene_tags": scenes,
        "matched_scenes": matched, "benefits": _split(rep["benefits"]), "monthly_fee": rep["monthly_fee"],
        "data_gb": rep["data_gb"], "voice_min": rep["voice_min"], "thumb": rep["thumb"],
        "selling_point": rep["selling_point"] if rep["selling_point"] != rep["alias"] else None,
        "descrip": rep["descrip"], "pay_name": rep["pay_name"], "model_key": rep["model_key"],
    }
    if kind == "phone" and pmin:
        d = deal.calc(pmin, "contract")
        item["deal"] = {"hand_price": d["hand_price"], "plan_fee": d["tier"]["fee"] if d["tier"] else None}
    # 排序分：关键词相关度 + 场景命中 + 有确定价格 + 可选版本多（在售丰富度，作为热度的近似）
    # 0 元商品多为活动赠品/组合包子项，单独售卖意义小，略微靠后
    item["_rank"] = score + 3.0 * len(matched) + (0.5 if pmin else 0) + min(len(rows), 20) * 0.05
    return item


def get_product(pid: str) -> dict | None:
    r = conn().execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not r:
        return None
    p = dict(r)
    p["benefits"] = _split(p["benefits"])
    p["scene_tags"] = _split(p["scene_tags"])
    out = {"product": p, "variants": [], "model": None, "specs": None, "related": []}
    where, args = scope_sql("p")
    if p["kind"] == "phone" and p["model_key"]:
        vs = conn().execute(
            f"SELECT id, title, color, storage, price_min, price_max, price_text, on_sale, pay_name FROM products p "
            f"WHERE model_key = ? AND {where} ORDER BY price_min", [p["model_key"], *args],
        ).fetchall()
        out["variants"] = [dict(v) for v in vs]
        m = conn().execute("SELECT * FROM models WHERE model_key = ?", (p["model_key"],)).fetchone()
        out["model"] = dict(m) if m else None
        s = conn().execute("SELECT * FROM phone_specs WHERE model_key = ?", (p["model_key"],)).fetchone()
        out["specs"] = dict(s) if s else None
        out["contract_tiers"] = deal.contract_tiers()
    # 知识图谱邻居：同权益的其它商品、同品牌其它机型
    rel = conn().execute("SELECT rel, dst FROM relations WHERE src = ?", (f"sku:{pid}",)).fetchall()
    out["graph"] = [dict(x) for x in rel]
    return out


def products_by_ids(ids: list[str]) -> list[dict]:
    if not ids:
        return []
    rows = conn().execute(f"SELECT * FROM products WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
    by = {r["id"]: r for r in rows}
    return [dict(by[i]) for i in ids if i in by]


def group_item_by_id(pid: str, soft_scenes: list[str] | None = None) -> dict | None:
    """按某个 SKU 取它所在的聚合卡片（手机 → 同机型在售版本）。"""
    r = conn().execute("SELECT group_key FROM products WHERE id = ?", (pid,)).fetchone()
    if not r:
        return None
    where, args = scope_sql("p")
    rows = conn().execute(f"SELECT p.* FROM products p WHERE group_key = ? AND {where}", [r["group_key"], *args]).fetchall()
    if not rows:
        rows = conn().execute("SELECT p.* FROM products p WHERE id = ?", (pid,)).fetchall()
    item = _group_item(rows, 0, soft_scenes or [])
    item.pop("_rank", None)
    return item


def stats() -> dict:
    r = conn().execute("SELECT v FROM meta WHERE k='stats'").fetchone()
    return json.loads(r["v"]) if r else {}
