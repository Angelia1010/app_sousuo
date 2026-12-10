"""把商城 Excel 清洗后写入 SQLite：商品主库 + 全文索引 + 本体（实体/关系）+ 机型聚合。

用法：
    python -m app.ingest                # 重建数据库
    python -m app.ingest --embed        # 另外调用配置的 Embedding 接口生成向量
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from .config import settings
from .textnorm import index_text, normalize

NULLS = {None, "", "\\N", "nan", "None"}
# 这些来源系统的价格单位是“分”
CENT_SOURCES = {"江西省CRM系统", "线上销售中心", "江西HUI买"}
TEST_RE = re.compile(r"测试|ceshi|test|勿动|^aa\d|yy\d{4}|lzz|lxy|wsj", re.I)

KIND_LABEL = {
    "phone": "手机", "device": "智能设备", "plan": "套餐", "broadband": "宽带",
    "data_pack": "流量包", "benefit": "权益会员", "voucher": "优惠券", "goods": "百货好物", "other": "其他",
}
DEVICE_CAT3 = {"智能手表", "插卡平板", "数据终端", "智能设备", "智能家居类", "智能WIFI组网", "电脑办公", "手机配件", "家庭类硬件"}


def clean(v):
    if v is None:
        return None
    s = str(v).strip()
    return None if s in NULLS else s


# ---------------- 价格 ----------------
_NUM = re.compile(r"\d+(?:\.\d+)?")


def parse_price(raw: str | None, source: str | None) -> tuple[float | None, float | None, str, bool]:
    """返回 (最低价, 最高价, 展示文本, 是否有确定价格)。"""
    raw = clean(raw) or ""
    nums = [float(x) for x in _NUM.findall(raw)]
    if not nums or "页面" in raw:
        return None, None, "以页面显示为准", False
    if source in CENT_SOURCES and re.fullmatch(r"\d+", raw):
        nums = [n / 100 for n in nums]
    if re.fullmatch(r"\s*\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?\s*", raw):
        lo, hi = min(nums), max(nums)
        return lo, hi, (f"¥{fmt(lo)}起" if lo != hi else f"¥{fmt(lo)}"), True
    if re.fullmatch(r"\s*\d+(?:\.\d+)?\s*元?\s*", raw):
        return nums[0], nums[0], f"¥{fmt(nums[0])}", True
    if "起" in raw:
        return nums[0], None, f"¥{fmt(nums[0])}起", True
    # “前3月15.90元/月 后续19.90元/月”之类：保留原文，取其中金额的最小/最大
    money = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)元", raw)] or nums
    return min(money), max(money), raw, True


def fmt(n: float | None) -> str:
    if n is None:
        return ""
    return f"{n:,.2f}".rstrip("0").rstrip(".")


# ---------------- 知识（本体）配置 ----------------
def load_knowledge(kdir: Path):
    brands = json.loads((kdir / "brands.json").read_text(encoding="utf-8"))["brands"]
    benefits = json.loads((kdir / "benefit_contents.json").read_text(encoding="utf-8"))
    benefits.pop("_说明", None)
    tags = json.loads((kdir / "model_tags.json").read_text(encoding="utf-8"))["rules"]
    for t in tags:
        t["re"] = re.compile(t["match"], re.I)
    return brands, benefits, tags


BRANDS_CACHE: list[dict] = []


def detect_brand(text: str, brands: list[dict]) -> tuple[str | None, str | None]:
    t = normalize(text)
    best = None
    # 子品牌优先（“OPPO 一加 Ace 5”应识别为一加）
    for b in sorted(brands, key=lambda b: 0 if b.get("parent") else 1):
        if best and not b.get("parent") and best[1].get("parent"):
            break
        for a in b["alias"]:
            i = t.find(a.lower())
            if i >= 0 and (best is None or i < best[0]):
                best = (i, b)
    if not best:
        return None, None
    b = best[1]
    return b["name"], b.get("parent")


# ---------------- 手机名称解析 ----------------
_PREFIX = re.compile(r"【[^】]*】|\[[^\]]*\]")
_PAREN = re.compile(r"[（(][^）)]*[）)]")
_STORAGE = re.compile(r"(\d{1,2})\s*(?:gb|g)?\s*\+\s*(\d{2,4}|1|2)\s*(tb|t|gb|g)?|(?<!\d)(64|128|256|512|1|2)\s*(tb|t|gb|g)(?![a-z])", re.I)
_NOISE = re.compile(
    r"移动正品|现货速发|5g手机|4g手机|全网通|权益版|官方|正品|ai版|鸿蒙next版本|鸿蒙版|鸿蒙|优享|典藏版|"
    r"折叠屏|新品开售|新品预购|新品预约|新品|5g金币|金币|农行专享|浦发专享|邮储专享|轻合约|直播专属|系列|首销|"
    r"移动|分期专享|直播专享|白名单|分期购机|免息分期|5g|手机|全新|国行|-|—|·",
    re.I,
)
COLOR_WORDS = "黑白灰银金红橙黄绿青蓝紫粉棕褐色岩雪星月曜釉霞玉冰海天空影夜墨云杉樱桃薄荷钛"


def split_glued(t: str) -> str:
    """型号数字与内存粘连（“Mate 7012GB+256GB”“iPhone16128G”“Find X812GB”）时拆开。"""
    t = re.sub(r"(\d)(8|12|16|24)(?=\s*GB?\s*\+)", r"\1 \2", t, flags=re.I)
    t = re.sub(r"(\d)(128|256|512)(?=\s*G)", r"\1 \2", t, flags=re.I)
    return t


def parse_storage(name: str) -> tuple[int | None, int | None, str | None]:
    t = name.replace("＋", "+")
    m = re.search(r"(\d{1,2})\s*(?:gb|g)?\s*\+\s*(\d{1,4})\s*(tb|t|gb|g)?", t, re.I)
    if m:
        ram, rom, unit = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower()
        if unit.startswith("t") or rom in (1, 2):
            rom *= 1024
        return ram, rom, f"{ram}+{rom_label(rom)}"
    m = re.search(r"(?<![\d.])(64|128|256|512|1|2)\s*(tb|t|gb|g)(?![a-z])", t, re.I)
    if m:
        rom = int(m.group(1))
        if m.group(2).lower().startswith("t"):
            rom *= 1024
        return None, rom, rom_label(rom)
    return None, None, None


def rom_label(rom: int) -> str:
    return f"{rom // 1024}TB" if rom >= 1024 else f"{rom}GB"


def parse_phone(name: str, brand: str | None) -> tuple[str, str, str | None]:
    """返回 (model_key, 机型展示名, 颜色)。"""
    t = _PREFIX.sub(" ", name)
    t = split_glued(t)
    t = re.sub(r"正品\d+", "正品", t)
    if brand == "华为":
        t = re.sub(r"(?i)huawei", " ", t)
    color = None
    # 形如 “XX手机<颜色><存储>” 的规范命名
    m = re.match(r"(.+?)\s*手机\s*([^\d\s+]{1,6}?)\s*(?:\d|$)", t)
    if m and any(ch in m.group(2) for ch in COLOR_WORDS) or (m and m.group(2) and not re.search(r"5g|移动|正品", m.group(2), re.I)):
        if m and m.group(2):
            color = m.group(2).strip()
    model = t.split("手机")[0] if "手机" in t else t
    model = _PAREN.sub(" ", model)
    model = _STORAGE.sub(" ", model)
    model = re.sub(r"\d{1,2}\s*gb\s*\+\s*\d+\s*gb", " ", model, flags=re.I)
    model = _NOISE.sub(" ", model)
    model = re.sub(r"\s+", " ", model).strip(" -_/")
    disp = model
    if brand:
        aliases = next((b["alias"] for b in BRANDS_CACHE if b["name"] == brand), []) + [brand, "oppo", "华为", "小米"]
        changed = True
        while changed:
            changed = False
            for a in sorted(aliases, key=len, reverse=True):
                if a.strip() in ("mate", "pura", "nova", "reno", "find x", "iphone", "ipad", "galaxy", "畅享", "hi畅享", "moto"):
                    continue
                al = a.strip().lower()
                if disp.lower().startswith(al) and len(disp) > len(al) and (not al.isascii() or not disp[len(al)].isalnum()):
                    disp = disp[len(al):].strip(" -_")
                    changed = True
    disp = re.sub(r"(?i)iphone", "iPhone", disp)
    disp = re.sub(r"(?i)^(mate|pura|nova|reno)\s*(\d)", lambda m: m.group(1).capitalize() + " " + m.group(2), disp)
    disp = re.sub(r"(?i)\bpro\b", "Pro", disp)
    disp = re.sub(r"(?<=\d)(?=Pro\b)", " ", disp)
    disp = re.sub(r"至尊版", "至尊", disp)
    disp = re.sub(r"\s+", " ", disp).strip()
    shown = {"苹果": ""}.get(brand or "", (brand or "") + " ")
    display = (shown + disp).strip()
    key = re.sub(r"[^0-9a-z一-鿿+]", "", normalize(display))
    return key, display, color


# ---------------- 套餐/权益属性 ----------------
def parse_plan(name: str, text: str, price_min: float | None) -> tuple[float | None, float | None, int | None]:
    fee = None
    m = re.search(r"(?<!\d)(\d{2,3})\s*元?\s*档", name) or re.search(r"[-－](\d{2,3})元?$", name) or re.search(r"(?<!\d)(\d{2,3})元(?!\d)", name)
    if m:
        fee = float(m.group(1))
    elif price_min:
        fee = price_min
    gb = None
    m = re.search(r"(\d+(?:\.\d+)?)\s*GB\s*(?:国内)?(?:通用)?流量", text, re.I) or re.search(r"(\d+(?:\.\d+)?)\s*GB", text, re.I)
    if m:
        gb = float(m.group(1))
    mins = None
    m = re.search(r"(\d+)\s*分钟", text)
    if m:
        mins = int(m.group(1))
    return fee, gb, mins


def detect_benefits(text: str, benefits: dict) -> list[tuple[str, str]]:
    t = normalize(text)
    found = []
    for group, items in benefits.items():
        for std, kws in items.items():
            if any(k.lower() in t for k in kws):
                found.append((group, std))
    return found


def classify(cat2: str | None, cat3: str | None, name: str) -> str:
    cat2, cat3 = cat2 or "", cat3 or ""
    if cat3 == "手机终端":
        return "phone"
    if cat3 in DEVICE_CAT3 or cat2 == "家庭类硬件":
        return "device"
    if cat3 in ("宽带产品", "单宽带套餐") or cat2 == "专线" or ("宽带" in name and cat2 != "实物类"):
        return "broadband"
    if cat2 in ("基础套餐", "基础业务套餐套卡"):
        return "plan"
    if cat3 in ("通用流量包", "定向流量包", "流量模组") or (cat2 == "可选包" and "流量" in name and "会员" not in name):
        return "data_pack"
    if cat3 == "抵扣券" or re.search(r"券|代金", name):
        return "voucher"
    if cat3 in ("行业类", "生活日用") or cat2 == "实物类":
        return "goods"
    if cat2 in ("可选包", "家庭可选包", "其它商品"):
        return "benefit"
    return "other"


# ---------------- 主流程 ----------------
SCHEMA = """
DROP TABLE IF EXISTS products; DROP TABLE IF EXISTS products_fts; DROP TABLE IF EXISTS entities;
DROP TABLE IF EXISTS relations; DROP TABLE IF EXISTS models; DROP TABLE IF EXISTS phone_specs; DROP TABLE IF EXISTS meta;
CREATE TABLE products(
  id TEXT PRIMARY KEY, name TEXT, title TEXT, kind TEXT, kind_label TEXT,
  cat1 TEXT, cat2 TEXT, cat3 TEXT, brand TEXT, parent_brand TEXT,
  model_key TEXT, model_name TEXT, color TEXT, ram_gb INT, rom_gb INT, storage TEXT,
  price_min REAL, price_max REAL, price_text TEXT, price_known INT, price_raw TEXT,
  monthly_fee REAL, data_gb REAL, voice_min INT, benefits TEXT, scene_tags TEXT,
  descrip TEXT, selling_point TEXT, alias TEXT, tags_raw TEXT, pay_name TEXT,
  status INT, on_sale INT, is_test INT, provinces TEXT, thumb TEXT, detail_url TEXT,
  source TEXT, start_time TEXT, end_time TEXT, group_key TEXT, updated_at TEXT
);
CREATE INDEX ix_p_kind ON products(kind, on_sale, is_test);
CREATE INDEX ix_p_model ON products(model_key);
CREATE INDEX ix_p_group ON products(group_key);
CREATE INDEX ix_p_brand ON products(brand);
CREATE VIRTUAL TABLE products_fts USING fts5(id UNINDEXED, title, body, tokenize='unicode61');
CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT, name TEXT, attrs TEXT);
CREATE TABLE relations(src TEXT, rel TEXT, dst TEXT, source TEXT, PRIMARY KEY(src, rel, dst));
CREATE INDEX ix_rel_dst ON relations(dst, rel);
CREATE TABLE models(model_key TEXT PRIMARY KEY, brand TEXT, name TEXT, sku_count INT, on_sale_count INT,
  price_min REAL, price_max REAL, colors TEXT, storages TEXT, scene_tags TEXT);
CREATE TABLE phone_specs(model_key TEXT PRIMARY KEY, main_camera TEXT, telephoto TEXT, battery_mah INT,
  screen_inch REAL, weight_g INT, chip TEXT, highlights TEXT, source TEXT);
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
"""


def read_rows(path: Path) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = list(next(it))
    # 表头有重复列名（id / update_time），第二个出现的加后缀
    seen: dict[str, int] = {}
    cols = []
    for h in header:
        seen[h] = seen.get(h, 0) + 1
        cols.append(h if seen[h] == 1 else f"{h}_{seen[h]}")
    return [dict(zip(cols, r)) for r in it]


def build(db_path: Path | None = None, xlsx: Path | None = None) -> dict:
    db_path = Path(db_path or settings.db_path)
    xlsx = Path(xlsx or settings.source_xlsx)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    brands, benefit_dict, tag_rules = load_knowledge(settings.knowledge_dir)
    BRANDS_CACHE[:] = brands
    rows = read_rows(xlsx)

    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    ents: dict[str, tuple] = {}
    rels: set[tuple] = set()

    def ent(eid, etype, name, **attrs):
        ents.setdefault(eid, (eid, etype, name, json.dumps(attrs, ensure_ascii=False)))
        return eid

    for b in brands:
        ent(f"brand:{b['name']}", "Brand", b["name"])
        if b.get("parent"):
            ent(f"brand:{b['parent']}", "Brand", b["parent"])
            rels.add((f"brand:{b['name']}", "sub_brand_of", f"brand:{b['parent']}", "brands.json"))
    for k, lab in KIND_LABEL.items():
        ent(f"kind:{k}", "Kind", lab)

    recs = []
    for r in rows:
        name = clean(r.get("name")) or ""
        pid = clean(r.get("id"))
        if not pid:
            continue
        source = clean(r.get("create_type_name"))
        cat1, cat2, cat3 = clean(r.get("first_category_name")), clean(r.get("second_category_name")), clean(r.get("third_category_name"))
        descrip, sp, alias, tag = clean(r.get("descrip")), clean(r.get("selling_point")), clean(r.get("item_alias")), clean(r.get("tag"))
        pmin, pmax, ptext, pknown = parse_price(r.get("price"), source)
        kind = classify(cat2, cat3, name)
        is_test = int(clean(r.get("test_flag")) == "2" or bool(TEST_RE.search(name)))
        status = int(clean(r.get("status")) or 0)
        title = re.sub(r"\s+", " ", name).strip()
        brand = parent = model_key = model_name = color = storage = None
        ram = rom = None
        fee = gb = mins = None
        if kind in ("phone", "device"):
            brand, parent = detect_brand(f"{name} {alias or ''}", brands)
            ram, rom, storage = parse_storage(split_glued(name))
        if kind == "phone" and not brand and "手机" not in name:
            kind = "device"  # 手机终端类目下的手表、摄像头等
        if kind == "phone":
            model_key, model_name, color = parse_phone(name, brand)
        elif kind == "goods" and alias:
            first = alias.split(",")[0].strip()
            if first and first not in ("家居百货", "3C数码", "测试"):
                brand = first[:20]
        full_text = " ".join(x for x in (name, descrip or "", sp or "") if x)
        if kind in ("plan", "data_pack", "broadband"):
            fee, gb, mins = parse_plan(name, full_text, pmin)
            if kind == "data_pack":
                fee = None  # 流量包按售价，不算月费档位
        found_benefits = detect_benefits(full_text, benefit_dict) if kind in ("plan", "benefit", "data_pack", "broadband", "voucher") else []
        scene = []
        if kind == "phone":
            for t in tag_rules:
                if t["re"].search(model_name or name):
                    scene.extend(x for x in t["tags"] if x not in scene)
        if kind == "phone":
            group_key = f"m:{model_key}"
        else:
            group_key = "n:" + re.sub(r"\s+", "", normalize(title)) + f"|{pmin}"
        provinces = "," + (clean(r.get("sale_province")) or "") + ","
        body = index_text(
            name, model_name, brand, parent, KIND_LABEL[kind], cat2, cat3, descrip, sp, alias, tag,
            " ".join(b for _, b in found_benefits), " ".join(g for g, _ in found_benefits), " ".join(scene), color,
        )
        recs.append(dict(
            id=pid, name=name, title=title, kind=kind, kind_label=KIND_LABEL[kind], cat1=cat1, cat2=cat2, cat3=cat3,
            brand=brand, parent_brand=parent, model_key=model_key, model_name=model_name, color=color, ram_gb=ram,
            rom_gb=rom, storage=storage, price_min=pmin, price_max=pmax, price_text=ptext, price_known=int(pknown),
            price_raw=clean(r.get("price")), monthly_fee=fee, data_gb=gb, voice_min=mins,
            benefits=",".join(b for _, b in found_benefits) or None, scene_tags=",".join(scene) or None,
            descrip=descrip, selling_point=sp, alias=alias, tags_raw=tag, pay_name=clean(r.get("pay_name")),
            status=status, on_sale=int(status == 5), is_test=is_test, provinces=provinces,
            thumb=clean(r.get("thumb_img")), detail_url=clean(r.get("shop_detail_url")), source=source,
            start_time=clean(r.get("start_time")), end_time=clean(r.get("end_time")), group_key=group_key,
            updated_at=str(clean(r.get("update_time")) or ""), _body=body,
        ))
        # ---- 本体关系 ----
        sku = f"sku:{pid}"
        rels.add((sku, "is_a", f"kind:{kind}", "rule"))
        if cat3:
            ent(f"cat:{cat3}", "Category", cat3)
            rels.add((sku, "in_category", f"cat:{cat3}", "excel"))
        if brand and kind in ("phone", "device"):
            ent(f"brand:{brand}", "Brand", brand)
            rels.add((sku, "has_brand", f"brand:{brand}", "name"))
        if model_key:
            mid = f"model:{model_key}"
            ent(mid, "PhoneModel", model_name, brand=brand)
            rels.add((mid, "variant", sku, "name"))
            if brand:
                rels.add((f"brand:{brand}", "has_model", mid, "name"))
            for s in scene:
                ent(f"scene:{s}", "Scene", s)
                rels.add((mid, "suited_for", f"scene:{s}", "model_tags.json"))
        for group, b in found_benefits:
            ent(f"benefit:{b}", "Benefit", b, group=group)
            ent(f"bgroup:{group}", "BenefitGroup", group)
            rels.add((f"benefit:{b}", "belongs_to", f"bgroup:{group}", "benefit_contents.json"))
            rels.add((sku, "includes_benefit", f"benefit:{b}", "text"))

    cols = [k for k in recs[0] if not k.startswith("_")]
    con.executemany(
        f"INSERT INTO products({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
        [tuple(r[c] for c in cols) for r in recs],
    )
    con.executemany(
        "INSERT INTO products_fts(id, title, body) VALUES(?,?,?)",
        [(r["id"], index_text(r["title"], r["model_name"]), r["_body"]) for r in recs],
    )

    # 合约套餐档位 → 与手机的“可搭配”关系通过 deal_rules.json 表达
    rules = json.loads((settings.knowledge_dir / "deal_rules.json").read_text(encoding="utf-8"))
    pat = re.compile(rules["contract_plan_name_pattern"])
    for r in recs:
        m = pat.search(r["name"])
        if m and not r["is_test"]:
            ent(f"tier:{m.group(1)}", "ContractTier", f"{m.group(1)}元档合约", fee=int(m.group(1)))
            rels.add((f"sku:{r['id']}", "is_contract_tier", f"tier:{m.group(1)}", "deal_rules.json"))
            rels.add(("kind:phone", "bundle_with", f"tier:{m.group(1)}", "deal_rules.json"))

    con.executemany("INSERT OR IGNORE INTO entities VALUES(?,?,?,?)", list(ents.values()))
    con.executemany("INSERT OR IGNORE INTO relations VALUES(?,?,?,?)", list(rels))

    # 机型聚合（SPU）
    agg: dict[str, dict] = defaultdict(lambda: {"skus": 0, "on": 0, "pmin": None, "pmax": None, "colors": [], "storages": [], "brand": None, "name": None, "scene": None})
    for r in recs:
        if r["kind"] != "phone" or r["is_test"]:
            continue
        a = agg[r["model_key"]]
        a["skus"] += 1
        a["on"] += r["on_sale"]
        a["brand"], a["name"], a["scene"] = r["brand"], a["name"] or r["model_name"], r["scene_tags"]
        if r["price_min"] is not None:
            a["pmin"] = r["price_min"] if a["pmin"] is None else min(a["pmin"], r["price_min"])
            hi = r["price_max"] or r["price_min"]
            a["pmax"] = hi if a["pmax"] is None else max(a["pmax"], hi)
        if r["color"] and r["color"] not in a["colors"]:
            a["colors"].append(r["color"])
        if r["storage"] and r["storage"] not in a["storages"]:
            a["storages"].append(r["storage"])
    con.executemany(
        "INSERT INTO models VALUES(?,?,?,?,?,?,?,?,?,?)",
        [(k, a["brand"], a["name"], a["skus"], a["on"], a["pmin"], a["pmax"], ",".join(a["colors"]), ",".join(a["storages"]), a["scene"]) for k, a in agg.items()],
    )

    specs_path = settings.knowledge_dir / "phone_specs.csv"
    if specs_path.exists():
        with specs_path.open(encoding="utf-8") as f:
            rows_s = [r for r in csv.DictReader(f) if r.get("model_key")]
        con.executemany(
            "INSERT OR REPLACE INTO phone_specs VALUES(?,?,?,?,?,?,?,?,?)",
            [(r["model_key"], r.get("main_camera"), r.get("telephoto"), int(r["battery_mah"]) if r.get("battery_mah") else None,
              float(r["screen_inch"]) if r.get("screen_inch") else None, int(r["weight_g"]) if r.get("weight_g") else None,
              r.get("chip"), r.get("highlights"), r.get("source")) for r in rows_s],
        )
    stats = {
        "rows": len(recs), "test": sum(r["is_test"] for r in recs), "on_sale": sum(r["on_sale"] for r in recs),
        "phone_models": len(agg), "entities": len(ents), "relations": len(rels),
        "by_kind": {k: sum(1 for r in recs if r["kind"] == k) for k in KIND_LABEL},
    }
    con.execute("INSERT INTO meta VALUES('stats', ?)", (json.dumps(stats, ensure_ascii=False),))
    con.commit()
    con.close()
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", type=Path)
    ap.add_argument("--db", type=Path)
    ap.add_argument("--embed", action="store_true", help="调用 Embedding 接口生成向量（需配置 EMBEDDING_MODEL）")
    a = ap.parse_args(argv)
    stats = build(a.db, a.xlsx)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    if a.embed:
        from .vectors import build_embeddings

        n = build_embeddings(a.db or settings.db_path)
        print(f"embeddings: {n}")


if __name__ == "__main__":
    sys.exit(main())
