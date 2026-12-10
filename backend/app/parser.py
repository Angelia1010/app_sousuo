"""需求句 → 结构化筛选条件（规则版）。配置了大模型时由 agent 优先用大模型解析，这里做兜底和校验。"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .config import settings
from .schemas import KINDS, SCENES, Chip, Filters

CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5}

NEED_RE = re.compile(
    r"以内|以下|之内|左右|上下|预算|以上|适合|推荐|给我|给爸|给妈|给孩子|给老|想要|想买|想换|有没有|哪款|哪个|什么|好的|好用|"
    r"便宜|划算|性价比|拍照|摄影|续航|电池|大屏|小屏|老人|爸妈|父母|长辈|学生|游戏|女生|轻|流量多|大流量|会员|送|帮我|怎么选|元以|块以|"
    r"不超过|最多|最好|对比|还是"
)
KIND_WORDS = [
    ("phone", r"手机|机子|新机|iphone|苹果机|5g机"),
    ("plan", r"套餐|号卡|电话卡|手机卡|副卡|月租|畅享|全家享|宝藏卡|花卡|潮玩卡|芒果卡|联名卡"),
    ("broadband", r"宽带|千兆|光纤|wifi|组网"),
    ("data_pack", r"流量包|加油包|日包|月包|周包|定向流量"),
    ("benefit", r"会员|权益|月卡|周卡|年卡|视频卡"),
    ("voucher", r"券|代金|满减"),
    ("device", r"手表|平板|摄像头|摄像机|路由|智能家居|音箱|学习机"),
    ("goods", r"纸巾|洗衣|零食|礼包|礼盒|日用|百货|毛巾|杯子|调味"),
]
SCENE_WORDS = [
    ("拍照", r"拍照|摄影|影像|拍人|拍娃|自拍|拍风景|夜景|长焦|相机"),
    ("长续航", r"续航|电池|耐用|待机|电量|充电"),
    ("大屏", r"大屏|屏幕大|看视频|追剧|大字"),
    ("小屏轻巧", r"小屏|轻|小巧|单手|轻薄|mini"),
    ("游戏性能", r"游戏|打游戏|王者|原神|吃鸡|电竞|性能|流畅|不卡"),
    ("性价比", r"性价比|便宜|实惠|划算|入门|学生"),
    ("适合长辈", r"老人|爸妈|父母|长辈|老年|爷爷|奶奶|外公|外婆|妈妈|爸爸"),
    ("折叠屏", r"折叠"),
]
STOP_RE = re.compile(
    r"我想|我要|想要|想买|帮我|给我|推荐|一下|一款|一个|一台|有没有|哪款|哪个|什么|好的|好用|适合|的|吗|呢|吧|啊|请|找|买|看看|个|款|台|"
    r"以内|以下|之内|左右|上下|预算|以上|不超过|最多|元|块|钱|档|买个|有|送|给|久|好"
)


@lru_cache
def brand_aliases() -> list[tuple[str, str]]:
    data = json.loads((settings.knowledge_dir / "brands.json").read_text(encoding="utf-8"))["brands"]
    out = []
    for b in data:
        for a in b["alias"]:
            if a.strip() in ("mate", "pura", "nova", "畅享", "hi畅享", "reno", "find x", "galaxy", "mi", "moto"):
                continue  # 系列名不单独当品牌，留给关键词检索
            out.append((a.strip().lower(), b["name"]))
    return sorted(out, key=lambda x: -len(x[0]))


@lru_cache
def benefit_vocab() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    data = json.loads((settings.knowledge_dir / "benefit_contents.json").read_text(encoding="utf-8"))
    data.pop("_说明", None)
    items = {std: kws for grp in data.values() for std, kws in grp.items()}
    groups = {grp: list(v.keys()) for grp, v in data.items()}
    return items, groups


def cn_to_num(s: str) -> float | None:
    s = s.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    total, unit_val = 0.0, 0.0
    for ch in s:
        if ch in CN_NUM:
            unit_val = CN_NUM[ch] if CN_NUM[ch] != 10 else (unit_val or 1) * 10
        elif ch == "千":
            total += (unit_val or 1) * 1000
            unit_val = 0
        elif ch == "百":
            total += (unit_val or 1) * 100
            unit_val = 0
        elif ch in "万w":
            total = (total + unit_val) * 10000
            unit_val = 0
    total += unit_val
    return total or None


_AMT = r"(\d+(?:\.\d+)?\s*[kKwW千万]?|[一二两三四五六七八九十半]+[千百万]?[一二三四五六七八九]?)"


def _amount(s: str) -> float | None:
    s = s.strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kw千万])", s)
    if m:
        return float(m.group(1)) * (10000 if m.group(2) in "w万" else 1000)
    v = cn_to_num(s)
    # “三千五” 这类口语
    m = re.fullmatch(r"([一二两三四五六七八九])千([一二三四五六七八九])", s)
    if m:
        v = CN_NUM[m.group(1)] * 1000 + CN_NUM[m.group(2)] * 100
    return v


def is_need_query(q: str) -> bool:
    q = q.strip()
    if not q:
        return False
    return bool(NEED_RE.search(q)) or len(q) >= 12


def parse_rules(q: str) -> Filters:
    text = q.strip()
    low = text.lower()
    f = Filters()
    consumed: list[str] = []

    # ---- 价格 ----
    m = re.search(_AMT + r"\s*(?:元|块)?\s*(?:到|至|-|~)\s*" + _AMT + r"\s*(?:元|块)?", low)
    if m:
        a, b = _amount(m.group(1)), _amount(m.group(2))
        if a and b:
            f.price_min, f.price_max = min(a, b), max(a, b)
            consumed.append(m.group(0))
    if f.price_max is None:
        m = re.search(_AMT + r"\s*(?:元|块|块钱)?\s*(以内|以下|之内|内|左右|上下|以上|出头)", low) or re.search(r"(?:不超过|最多|预算)\s*" + _AMT, low)
        if m:
            v = _amount(m.group(1))
            word = m.group(2) if m.lastindex and m.lastindex >= 2 else "以内"
            if v:
                if word in ("左右", "上下", "出头"):
                    f.price_min, f.price_max = round(v * 0.85), round(v * 1.15)
                elif word == "以上":
                    f.price_min = v
                else:
                    f.price_max = v
                consumed.append(m.group(0))

    # ---- 类目 ----
    for k, pat in KIND_WORDS:
        if re.search(pat, low):
            f.kinds.append(k)
    # “手机套餐/手机卡”是套餐，不是手机
    if "plan" in f.kinds and re.search(r"手机(套餐|卡)", low) and not re.search(r"手机(?!套餐|卡)", low):
        f.kinds.remove("phone") if "phone" in f.kinds else None

    # ---- 品牌 ----
    for alias, name in brand_aliases():
        if alias in low and name not in f.brands:
            f.brands.append(name)
            consumed.append(alias)

    # ---- 存储 ----
    m = re.search(r"(64|128|256|512|1|2)\s*(g|gb|t|tb)(?![a-z])", low)
    if m:
        v = int(m.group(1)) * (1024 if m.group(2).startswith("t") else 1)
        f.storage_min_gb = v
        consumed.append(m.group(0))
        if "phone" not in f.kinds and not f.kinds:
            f.kinds.append("phone")

    # ---- 场景 ----
    for scene, pat in SCENE_WORDS:
        if re.search(pat, low):
            f.scenes.append(scene)
    if f.scenes and not f.kinds:
        f.kinds.append("phone")
    if f.kinds and "phone" not in f.kinds:
        f.scenes = []  # 场景标签只对手机有意义

    # ---- 权益 ----
    items, groups = benefit_vocab()
    for std, kws in items.items():
        if any(k.lower() in low for k in kws) and std not in ("宽带", "学习", "少儿教育") or std == "少儿教育" and "少儿" in low:
            f.benefits.append(std)
    if re.search(r"视频会员|追剧会员|影视会员", low):
        f.benefit_groups.append("视频会员")
    if re.search(r"音乐会员|听歌", low):
        f.benefit_groups.append("音乐会员")
    if (f.benefits or f.benefit_groups) and not f.kinds:
        f.kinds.append("benefit")
    if "benefit" in f.kinds and len(f.kinds) > 1 and not re.search(r"权益|月卡|周卡|年卡", low):
        f.kinds.remove("benefit")  # “含会员的套餐”主体是套餐
    if f.benefits:
        f.benefit_groups = [g for g in f.benefit_groups if not set(groups.get(g, [])) & set(f.benefits)]

    # ---- 套餐：月费/流量 ----
    if "plan" in f.kinds or "broadband" in f.kinds:
        if f.price_max and f.price_max < 1000:
            f.monthly_fee_max, f.price_max = f.price_max, None
            f.price_min = None
        m = re.search(r"(\d+)\s*(?:g|gb)\s*(?:以上)?(?:流量)?", low)
        if m and not f.storage_min_gb:
            f.data_gb_min = float(m.group(1))
        elif re.search(r"大流量|流量多|流量大", low):
            f.data_gb_min = 30
    f.storage_min_gb = None if "phone" not in f.kinds and f.kinds else f.storage_min_gb

    # ---- 剩余关键词（只参与排序，不做硬过滤）----
    rest = low
    for c in consumed:
        rest = rest.replace(c, " ")
    for _, pat in KIND_WORDS + SCENE_WORDS:
        rest = re.sub(pat, " ", rest)
    for b in f.benefits:
        for kw in items[b]:
            rest = rest.replace(kw.lower(), " ")
    rest = re.sub(r"视频|音乐|流量多|流量大|大流量|\d+\s*gb?", " ", rest)
    rest = STOP_RE.sub(" ", rest)
    rest = re.sub(r"[，,。.！!？?\s]+", " ", rest).strip()
    rest = " ".join(w for w in rest.split() if len(w) >= 2 and not re.fullmatch(r"[有送给买久好多大高长强]+", w))
    f.keywords = rest
    return f


def plain_filters(q: str) -> Filters:
    """短词/型号：不做需求解析，只做关键词检索。"""
    return Filters(keywords=q.strip())


def sanitize(f: Filters) -> Filters:
    """校验大模型给出的条件：只保留词表内的值，防止编造字段。"""
    items, groups = benefit_vocab()
    brands = {n for _, n in brand_aliases()}
    f.kinds = [k for k in f.kinds if k in KINDS]
    f.scenes = [s for s in f.scenes if s in SCENES]
    f.brands = [b for b in f.brands if b in brands]
    f.benefits = [b for b in f.benefits if b in items]
    f.benefit_groups = [g for g in f.benefit_groups if g in groups]
    for attr in ("price_min", "price_max", "monthly_fee_max", "data_gb_min"):
        v = getattr(f, attr)
        if v is not None and (v <= 0 or v > 200000):
            setattr(f, attr, None)
    if f.storage_min_gb not in (None, 64, 128, 256, 512, 1024, 2048):
        f.storage_min_gb = None
    return f


def fmt_money(v: float) -> str:
    return f"¥{v:,.0f}" if v == int(v) else f"¥{v:,.2f}"


def chips_of(f: Filters) -> list[Chip]:
    chips: list[Chip] = []
    for k in f.kinds:
        chips.append(Chip(key=f"kinds:{k}", label=KINDS[k]))
    for b in f.brands:
        chips.append(Chip(key=f"brands:{b}", label=b))
    if f.price_min and f.price_max:
        chips.append(Chip(key="price_range", label=f"{fmt_money(f.price_min)}–{fmt_money(f.price_max)}", editable=True, value=f.price_max))
    elif f.price_max:
        chips.append(Chip(key="price_max", label=f"{fmt_money(f.price_max)}以内", editable=True, value=f.price_max))
    elif f.price_min:
        chips.append(Chip(key="price_min", label=f"{fmt_money(f.price_min)}以上", editable=True, value=f.price_min))
    if f.storage_min_gb:
        lab = f"{f.storage_min_gb // 1024}TB" if f.storage_min_gb >= 1024 else f"{f.storage_min_gb}GB"
        chips.append(Chip(key="storage_min_gb", label=f"存储≥{lab}", editable=True, value=f.storage_min_gb))
    for s in f.scenes:
        chips.append(Chip(key=f"scenes:{s}", label=s if s != "适合长辈" else "适合长辈"))
    for b in f.benefits:
        chips.append(Chip(key=f"benefits:{b}", label=f"含{b}"))
    for g in f.benefit_groups:
        chips.append(Chip(key=f"benefit_groups:{g}", label=f"含{g}"))
    if f.monthly_fee_max:
        chips.append(Chip(key="monthly_fee_max", label=f"月费≤{fmt_money(f.monthly_fee_max)}", editable=True, value=f.monthly_fee_max))
    if f.data_gb_min:
        chips.append(Chip(key="data_gb_min", label=f"流量≥{f.data_gb_min:g}GB", editable=True, value=f.data_gb_min))
    if f.keywords:
        chips.append(Chip(key="keywords", label=f"“{f.keywords}”", value=f.keywords))
    return chips
