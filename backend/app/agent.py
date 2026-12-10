"""搜索智能体：需求理解 → 检索 → 推荐/对比/问答。

原则：
- 大模型只负责“理解需求、挑选、解释”，所有价格、到手价、套餐参数都来自商品库和规则计算；
- 大模型挑选的商品 ID 必须在候选集里，推荐理由里的金额会被剔除，问答里的金额必须能在工具结果里找到；
- 没配置大模型或调用失败时，全部能力自动退回规则版，搜索不受影响。
"""
from __future__ import annotations

import json
import logging
import re

from . import deal, guard, llm, search as S
from .config import settings
from .parser import chips_of, is_need_query, parse_rules, plain_filters, sanitize
from .schemas import KINDS, SCENES, Filters

log = logging.getLogger("agent")


# ======================= 需求理解 =======================
def _vocab_text() -> str:
    from .parser import benefit_vocab, brand_aliases

    items, groups = benefit_vocab()
    brands = sorted({n for _, n in brand_aliases()})
    return json.dumps({
        "kinds": KINDS, "scenes": SCENES, "brands": brands, "benefits": list(items), "benefit_groups": list(groups),
    }, ensure_ascii=False)


PARSE_SYSTEM = """你是运营商手机商城的搜索需求解析器。把用户的一句话转成 JSON 筛选条件，只能使用给定词表里的取值。
字段：
- kinds: 商品大类 key 列表（phone 手机 / plan 套餐号卡 / broadband 宽带 / data_pack 流量包 / benefit 权益会员 / voucher 优惠券 / device 智能设备 / goods 百货）
- brands: 品牌（必须是词表里的名字）
- price_min / price_max: 商品价格区间（元）。“三千以内”→price_max=3000；“五千左右”→4250~5750
- storage_min_gb: 手机存储下限（64/128/256/512/1024）
- scenes: 手机使用场景偏好（拍照/大屏/长续航/小屏轻巧/游戏性能/性价比/适合长辈/折叠屏）
- benefits: 具体权益（如 腾讯视频）；benefit_groups: 权益大类（如 视频会员）
- monthly_fee_max: 套餐月费上限（元）；data_gb_min: 套餐/流量包流量下限（GB）
- keywords: 无法映射到上述字段、但对检索有用的词（如型号“Mate 70”），没有就空字符串
不确定的字段不要填。只输出 JSON。"""


def understand(q: str) -> tuple[str, Filters, str]:
    """返回 (模式 ai|plain, 条件, 解析来源 llm|rules)。短词/型号走普通搜索，不出 AI 卡片。"""
    q = (q or "").strip()
    rule = parse_rules(q)
    need = is_need_query(q) or bool(rule.price_max or rule.price_min or rule.scenes or rule.monthly_fee_max)
    if not need:
        return "plain", plain_filters(q), "rules"
    if llm.enabled():
        try:
            data = llm.chat_json(PARSE_SYSTEM, f"词表：{_vocab_text()}\n用户：{q}", max_tokens=500)
            f = sanitize(Filters(**{k: v for k, v in data.items() if k in Filters.model_fields and v not in (None, "")}))
            # 与规则解析交叉校验：类目明显冲突时以规则为准，规则识别出的价格/月费大模型漏掉时补上
            if rule.kinds and not set(f.kinds) & set(rule.kinds):
                f.kinds = rule.kinds
            for k in ("price_min", "price_max", "monthly_fee_max"):
                if getattr(f, k) is None and getattr(rule, k) is not None:
                    setattr(f, k, getattr(rule, k))
            if f.scenes and f.kinds and "phone" not in f.kinds:
                f.scenes = []
            if not f.is_empty():
                return "ai", f, "llm"
        except Exception as e:  # 失败退回规则
            log.warning("LLM parse failed: %s", e)
    return "ai", rule, "rules"


RELAX_ORDER = ["keywords", "data_gb_min", "storage_min_gb", "benefits", "benefit_groups", "monthly_fee_max", "brands", "kinds"]
RELAX_LABEL = {"keywords": "关键词", "data_gb_min": "流量要求", "storage_min_gb": "存储要求", "benefits": "具体权益",
               "benefit_groups": "权益类型", "monthly_fee_max": "月费上限", "brands": "品牌", "kinds": "商品类型"}


def run_search(q: str, filters: Filters | None = None, sort: str = "relevance", page: int = 1, size: int = 20) -> dict:
    if filters is not None:
        only_kw = filters.model_dump(exclude={"keywords"}) == Filters().model_dump(exclude={"keywords"})
        mode, f, source = ("plain" if only_kw else "ai"), sanitize(filters), "user"
    else:
        mode, f, source = understand(q)
    res = S.search(f, sort, page, size, semantic_text=q if mode == "ai" else "")
    relaxed: list[str] = []
    if res["total"] == 0 and mode == "ai":
        g = f.model_copy(deep=True)
        order = list(RELAX_ORDER)
        if f.benefits or f.benefit_groups:  # 先放宽类目：“含腾讯视频的套餐”没有时，给含腾讯视频的其它商品
            order.remove("kinds")
            order.insert(order.index("benefits"), "kinds")
        for k in order:
            v = getattr(g, k)
            if not v:
                continue
            setattr(g, k, Filters.model_fields[k].default_factory() if Filters.model_fields[k].default_factory else None)
            relaxed.append(RELAX_LABEL[k])
            res = S.search(g, sort, page, size, semantic_text=q)
            if res["total"]:
                break
    if res["total"] == 0 and mode == "plain" and q:
        # 型号没搜到时，试一下需求解析
        f2 = parse_rules(q)
        if not f2.is_empty():
            res = S.search(f2, sort, page, size, semantic_text=q)
    return {
        "q": q, "mode": mode, "parse_source": source, "filters": f.model_dump(), "chips": [c.model_dump() for c in chips_of(f)],
        "soft_scenes": [s for s in f.scenes if s not in S.HARD_SCENES], "relaxed": relaxed,
        "total": res["total"], "items": res["items"], "facets": res["facets"], "page": page, "size": size,
        "llm_enabled": llm.enabled(),
    }


# ======================= AI 推荐卡片 =======================
REC_SYSTEM = """你是运营商手机商城的导购。根据用户需求，从候选商品中挑选最合适的 2~3 款并说明理由。
规则：
1. 只能从候选列表里选，用候选的 id；
2. 理由 30 字以内，依据候选里给出的信息（版本、定位标签、权益、流量通话、卖点）；可以提及该机型公开的定位，但不要编造具体参数；
3. 理由和总结里不要出现任何价格、金额、优惠数字（价格由系统展示）；
4. 输出 JSON：{"summary": "一句话概括挑选思路（40字内）", "picks": [{"id": "...", "reason": "..."}]}"""


def _cand_view(i: dict) -> dict:
    v = {"id": i["id"], "名称": i["title"], "类型": i["kind_label"], "价格档": _band(i["price_min"])}
    if i["brand"]:
        v["品牌"] = i["brand"]
    if i["storages"]:
        v["可选版本"] = i["storages"]
    if i["scene_tags"]:
        v["定位标签"] = i["scene_tags"]
    if i["benefits"]:
        v["包含权益"] = i["benefits"]
    if i["data_gb"]:
        v["流量GB"] = i["data_gb"]
    if i["voice_min"]:
        v["通话分钟"] = i["voice_min"]
    if i["selling_point"]:
        v["卖点"] = i["selling_point"][:60]
    elif i["descrip"]:
        v["描述"] = i["descrip"][:60]
    return v


def _band(p: float | None) -> str:
    if p is None:
        return "未知"
    for lim, lab in [(1000, "千元内"), (2000, "1-2千"), (3000, "2-3千"), (4500, "3-4.5千"), (7000, "4.5-7千")]:
        if p < lim:
            return lab
    return "7千以上"


def recommend(q: str, f: Filters) -> dict:
    res = S.search(f, "relevance", 1, 12, semantic_text=q)
    cands = res["items"]
    if not cands:
        return {"summary": "按当前条件没有找到商品，试试删掉一个标签。", "recs": [], "source": "rules", "count": 0}
    by_id = {c["id"]: c for c in cands}
    if llm.enabled():
        try:
            data = llm.chat_json(
                REC_SYSTEM,
                f"用户需求：{q}\n已解析条件：{json.dumps([c.label for c in chips_of(f)], ensure_ascii=False)}\n"
                f"候选（已按条件过滤，共{res['total']}款，以下为前{len(cands)}款）：\n"
                + "\n".join(json.dumps(_cand_view(c), ensure_ascii=False) for c in cands),
                max_tokens=700,
            )
            picks = []
            for p in data.get("picks", [])[:3]:
                if p.get("id") in by_id and p["id"] not in [x["item"]["id"] for x in picks]:
                    picks.append({"item": by_id[p["id"]], "reason": guard.strip_money(str(p.get("reason", "")))[:60]})
            if picks:
                summary = guard.strip_money(str(data.get("summary", "")))[:80]
                return {"summary": summary or _rule_summary(f, res["total"], len(picks)), "recs": picks, "source": "llm", "count": res["total"]}
        except Exception as e:
            log.warning("LLM recommend failed: %s", e)
    picks = [{"item": c, "reason": _rule_reason(c, f, cands)} for c in cands[:3]]
    return {"summary": _rule_summary(f, res["total"], len(picks)), "recs": picks, "source": "rules", "count": res["total"]}


def _rule_summary(f: Filters, total: int, n: int) -> str:
    labels = [c.label for c in chips_of(f) if not c.key.startswith("keywords")]
    need = "、".join(labels) if labels else "你的需求"
    by = "场景匹配度" if f.scenes else "相关度"
    return f"按「{need}」从商品库 {total} 款里按{by}挑了 {n} 款。"


def _rule_reason(c: dict, f: Filters, cands: list[dict]) -> str:
    parts = []
    if c["matched_scenes"]:
        parts.append("定位" + "、".join(c["matched_scenes"]))
    if c["kind"] == "phone" and c["storages"]:
        parts.append(f"{len(c['storages'])} 个存储版本可选")
    if c["benefits"]:
        parts.append("含" + "、".join(c["benefits"][:3]))
    if c["data_gb"]:
        parts.append(f"{c['data_gb']:g}GB 流量" + (f"+{c['voice_min']}分钟" if c["voice_min"] else ""))
    priced = [x["price_min"] for x in cands if x["price_min"] is not None]
    if c["price_min"] and priced and c["price_min"] == min(priced) and priced.count(c["price_min"]) == 1:
        parts.append("同条件里起价最低")
    if not parts and c["selling_point"]:
        parts.append(c["selling_point"][:30])
    return "，".join(parts) or "与需求匹配度高"


# ======================= 对比 =======================
CMP_SYSTEM = """你是运营商商城导购。根据对比表给出差异总结和选购建议。
规则：只依据表中数据；不要写任何价格金额数字（表格里已展示）；输出 JSON {"summary": "差异集中在哪（50字内）", "advice": "看重A选X；看重B选Y（60字内）"}"""


def compare(ids: list[str]) -> dict:
    items = [S.group_item_by_id(i) for i in ids[:3]]
    items = [i for i in items if i]
    kinds = {i["kind"] for i in items}
    rows: list[dict] = []

    def row(label, vals, score=None):
        texts = [v if isinstance(v, str) else ("—" if v is None else str(v)) for v in vals]
        differs = len(set(texts)) > 1
        best = -1
        if differs and score:
            sc = [score(i) for i in items]
            valid = [s for s in sc if s is not None]
            if valid:
                mx = max(valid)
                if sc.count(mx) == 1:
                    best = sc.index(mx)
        rows.append({"label": label, "values": texts, "differs": differs, "best": best})

    money = lambda v: "—" if v is None else (f"¥{v:,.0f}" if v == int(v) else f"¥{v:,.2f}")  # noqa: E731
    row("价格", [i["price_text"] for i in items], lambda i: -i["price_min"] if i["price_min"] is not None else None)
    if kinds == {"phone"}:
        row("合约到手(示例规则)", [money(i.get("deal", {}).get("hand_price")) for i in items],
            lambda i: -i["deal"]["hand_price"] if i.get("deal") else None)
        row("品牌", [i["brand"] or "—" for i in items])
        row("可选存储", [" / ".join(i["storages"]) or "—" for i in items], lambda i: len(i["storages"]))
        row("颜色", [f"{len(i['colors'])} 种" if i["colors"] else "—" for i in items], lambda i: len(i["colors"]))
        row("机型定位", ["、".join(i["scene_tags"]) or "—" for i in items])
        specs = {i["id"]: (S.get_product(i["id"]) or {}).get("specs") for i in items}
        if any(specs.values()):
            for k, lab in [("main_camera", "主摄"), ("telephoto", "长焦"), ("battery_mah", "电池mAh"), ("screen_inch", "屏幕英寸"), ("weight_g", "重量g"), ("chip", "芯片")]:
                row(lab, [(specs[i["id"]] or {}).get(k) for i in items],
                    (lambda i, k=k: (specs[i["id"]] or {}).get(k) * (-1 if k == "weight_g" else 1) if isinstance((specs[i["id"]] or {}).get(k), (int, float)) else None))
        row("在售版本数", [str(i["sku_count"]) for i in items], lambda i: i["sku_count"])
    else:
        row("类型", [i["kind_label"] for i in items])
        if kinds & {"plan", "broadband", "data_pack"}:
            row("月费", [money(i["monthly_fee"]) for i in items], lambda i: -i["monthly_fee"] if i["monthly_fee"] else None)
            row("流量", [f"{i['data_gb']:g}GB" if i["data_gb"] else "—" for i in items], lambda i: i["data_gb"])
            row("通话", [f"{i['voice_min']}分钟" if i["voice_min"] else "—" for i in items], lambda i: i["voice_min"])
        row("包含权益", ["、".join(i["benefits"]) or "—" for i in items], lambda i: len(i["benefits"]) or None)
        row("支付方式", [i["pay_name"] or "—" for i in items])
        row("卖点", [(i["selling_point"] or i["descrip"] or "—")[:40] for i in items])
    summary, advice, source = _rule_compare_text(items, rows), "", "rules"
    if len(items) >= 2:
        advice = _rule_advice(items)
        if llm.enabled():
            try:
                table = {"商品": [i["title"] for i in items], "行": [{r["label"]: r["values"]} for r in rows]}
                data = llm.chat_json(CMP_SYSTEM, json.dumps(table, ensure_ascii=False), max_tokens=400)
                summary = guard.strip_money(str(data.get("summary") or summary))
                advice = guard.strip_money(str(data.get("advice") or advice))
                source = "llm"
            except Exception as e:
                log.warning("LLM compare failed: %s", e)
    return {"items": items, "rows": rows, "summary": summary, "advice": advice, "source": source}


def _rule_compare_text(items: list[dict], rows: list[dict]) -> str:
    if len(items) < 2:
        return ""
    diffs = [r["label"] for r in rows if r["differs"] and r["label"] not in ("价格",)]
    return "差异集中在：" + ("、".join(diffs[:4]) or "价格") + "。其余信息接近。"


def _rule_advice(items: list[dict]) -> str:
    priced = [i for i in items if i["price_min"] is not None]
    parts = []
    if priced:
        parts.append(f"预算优先选 {min(priced, key=lambda i: i['price_min'])['title']}")
    most = max(items, key=lambda i: len(i["storages"]) + len(i["benefits"]))
    if most["storages"]:
        parts.append(f"想要更多版本选择看 {most['title']}")
    elif most["benefits"]:
        parts.append(f"权益最多的是 {most['title']}")
    return "；".join(parts) + "。" if parts else ""


# ======================= 商品页“问一问”（工具调用智能体） =======================
ASK_SYSTEM = """你是运营商手机商城的商品顾问，回答用户关于当前商品的问题。
规则：
1. 价格、到手价、月费、补贴等数字只能来自工具结果，不能自己估算或编造；需要到手价时调用 calc_deal；
2. 商品库没有的参数（如像素、电池容量）如实说明“商品库暂无该参数”，可以给出一般性建议但不要编造数值；
3. 回答 80 字以内，口语化，直接给结论；
4. 最后一行以“依据：”开头，写明信息来源（如 商品库、合约规则示例、知识图谱）。"""

TOOLS = [
    {"type": "function", "function": {"name": "get_product_detail", "description": "查询商品详情：名称、价格、版本、颜色、权益、描述、支付方式",
                                      "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}},
    {"type": "function", "function": {"name": "calc_deal", "description": "按规则计算手机到手价。mode: bare 单买 / contract 合约购机 / deposit 存费送机；plan_fee 为合约档位月费",
                                      "parameters": {"type": "object", "properties": {"id": {"type": "string"}, "mode": {"type": "string", "enum": ["bare", "contract", "deposit"]},
                                                                                     "plan_fee": {"type": "integer"}}, "required": ["id", "mode"]}}},
    {"type": "function", "function": {"name": "list_contract_plans", "description": "列出可搭配手机的合约套餐档位（月费、流量、通话）",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "search_products", "description": "在商城里检索其它商品，用于回答“有没有更便宜的/同类推荐”",
                                      "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "graph_neighbors", "description": "查询知识图谱中该商品的关系：品牌、机型、适用场景、包含权益、合约档位",
                                      "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}},
]


def _tool(name: str, args: dict, pid: str) -> dict:
    tid = args.get("id") or pid
    if name == "get_product_detail":
        d = S.get_product(tid)
        if not d:
            return {"error": "not found"}
        p = d["product"]
        keep = ["id", "title", "kind_label", "brand", "model_name", "price_text", "price_min", "price_max", "storage", "color",
                "benefits", "scene_tags", "monthly_fee", "data_gb", "voice_min", "descrip", "selling_point", "pay_name"]
        return {"product": {k: p[k] for k in keep}, "variants": [{k: v[k] for k in ("storage", "color", "price_text")} for v in d["variants"][:20]],
                "specs": d["specs"] or "商品库暂无机型参数"}
    if name == "calc_deal":
        item = S.group_item_by_id(tid)
        if not item or item["price_min"] is None:
            return {"error": "该商品没有确定价格"}
        return deal.calc(item["price_min"], args.get("mode", "contract"), args.get("plan_fee"))
    if name == "list_contract_plans":
        return {"tiers": deal.contract_tiers(), "rule_note": deal.rules().get("_说明")}
    if name == "search_products":
        r = run_search(args.get("query", ""), size=5)
        return {"items": [{"id": i["id"], "title": i["title"], "price_text": i["price_text"], "price_min": i["price_min"]} for i in r["items"]]}
    if name == "graph_neighbors":
        from .db import conn

        rows = conn().execute(
            "SELECT r.rel, e.name, e.type FROM relations r JOIN entities e ON e.id = r.dst WHERE r.src = ? "
            "UNION SELECT r2.rel, e2.name, e2.type FROM relations r1 JOIN relations r2 ON r2.src = r1.src "
            "JOIN entities e2 ON e2.id = r2.dst WHERE r1.dst = ? AND r1.rel = 'variant' AND r2.rel = 'suited_for'",
            (f"sku:{tid}", f"sku:{tid}"),
        ).fetchall()
        return {"relations": [dict(r) for r in rows]}
    return {"error": f"unknown tool {name}"}


def suggested_questions(kind: str) -> list[str]:
    if kind == "phone":
        return ["合约买划算吗？", "有哪些版本和颜色？", "拍照怎么样？", "有没有更便宜的同类机型？"]
    if kind in ("plan", "broadband"):
        return ["每月多少流量和通话？", "包含哪些权益？", "怎么办理？", "有没有更便宜的？"]
    if kind in ("benefit", "data_pack"):
        return ["包含哪些内容？", "怎么生效和退订？", "有没有更划算的？"]
    return ["这个商品有什么特点？", "怎么支付？", "有没有类似的商品？"]


def ask(pid: str, question: str) -> dict:
    item = S.group_item_by_id(pid)
    if not item:
        return {"answer": "没有找到该商品。", "source": "rules", "basis": ""}
    if llm.enabled():
        try:
            return _ask_llm(pid, question, item)
        except Exception as e:
            log.warning("LLM ask failed: %s", e)
    return _ask_rules(pid, question, item)


def _ask_llm(pid: str, question: str, item: dict) -> dict:
    ctx = {"id": pid, "title": item["title"], "kind": item["kind_label"], "price_text": item["price_text"], "price_min": item["price_min"]}
    messages = [
        {"role": "system", "content": ASK_SYSTEM},
        {"role": "user", "content": f"当前商品：{json.dumps(ctx, ensure_ascii=False)}\n问题：{question}"},
    ]
    evidence: list = [ctx]
    trace = []
    use_tools = settings.llm.use_tools
    if not use_tools:
        # 不支持函数调用的模型：把常用工具结果直接放进上下文
        pre = {"detail": _tool("get_product_detail", {}, pid)}
        if item["kind"] == "phone":
            pre["deal"] = {m: _tool("calc_deal", {"mode": m}, pid) for m in ("bare", "contract", "deposit")}
        evidence.append(pre)
        messages[1]["content"] += f"\n可用数据：{json.dumps(pre, ensure_ascii=False, default=str)[:6000]}"
    for _ in range(5):
        msg = llm.chat(messages, tools=TOOLS if use_tools else None, max_tokens=600)
        calls = msg.get("tool_calls") or []
        if not calls:
            text = (msg.get("content") or "").strip()
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            fn = c["function"]["name"]
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            out = _tool(fn, args, pid)
            evidence.append(out)
            trace.append(fn)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out, ensure_ascii=False, default=str)[:6000]})
    else:
        text = "这个问题我暂时答不上来，建议咨询在线客服。"
    basis = ""
    m = re.search(r"\n?依据[:：](.*)$", text)
    if m:
        basis, text = m.group(1).strip(), text[: m.start()].strip()
    text, removed = guard.scrub(text, guard.amounts_in(evidence))
    return {"answer": text, "basis": basis or "商品库", "source": "llm", "tools_used": trace, "scrubbed": removed}


def _ask_rules(pid: str, q: str, item: dict) -> dict:
    d = S.get_product(pid) or {}
    p = d.get("product", {})
    note = "（未配置大模型，以下为规则回答）"
    if re.search(r"合约|到手|划算|补贴|存费|送机|分期", q) and item["kind"] == "phone" and item["price_min"]:
        c = deal.calc(item["price_min"], "contract")
        tier = c["tier"]
        ans = (f"选 {tier['fee']} 元档合约、在网 {c['term_months']} 个月，机价直降 ¥{item['price_min'] - c['hand_price']:,.0f}，"
               f"到手 ¥{c['hand_price']:,.0f}，月均 ¥{c['monthly_avg']:,.0f}（机+套餐）。月费本来就在 {tier['fee']} 元左右的话更划算。")
        return {"answer": ans, "basis": "商品库价格 + 合约规则示例", "source": "rules", "note": note}
    if re.search(r"版本|颜色|内存|存储|配置", q):
        vs = d.get("variants", [])
        st = "、".join(item["storages"]) or "以页面为准"
        co = "、".join(item["colors"]) or "以页面为准"
        return {"answer": f"在售 {len(vs) or item['sku_count']} 个版本。存储：{st}；颜色：{co}。", "basis": "商品库", "source": "rules", "note": note}
    if re.search(r"拍照|像素|电池|续航|屏幕|重量|芯片|参数", q):
        sp = d.get("specs")
        if sp:
            ans = "，".join(f"{k}:{v}" for k, v in sp.items() if v and k not in ("model_key", "source"))
            return {"answer": ans, "basis": sp.get("source") or "机型参数表", "source": "rules", "note": note}
        tags = "、".join(item["scene_tags"])
        return {"answer": "商品库暂无这款的详细参数。" + (f"机型定位：{tags}。" if tags else ""), "basis": "商品库、机型画像", "source": "rules", "note": note}
    if re.search(r"便宜|同类|类似|推荐|替代", q):
        f = Filters(kinds=[item["kind"]], price_max=item["price_min"] - 1 if item["price_min"] else None, brands=[])
        r = S.search(f, "relevance", 1, 3)
        names = "、".join(f"{i['title']}（{i['price_text']}）" for i in r["items"])
        return {"answer": f"同类更低价的有：{names}。" if names else "暂时没找到同类更便宜的商品。", "basis": "商品库检索", "source": "rules", "note": note}
    if re.search(r"权益|包含|内容|流量|通话", q):
        parts = []
        if item["data_gb"]:
            parts.append(f"{item['data_gb']:g}GB 流量")
        if item["voice_min"]:
            parts.append(f"{item['voice_min']} 分钟通话")
        if item["benefits"]:
            parts.append("权益：" + "、".join(item["benefits"]))
        desc = p.get("descrip") or p.get("selling_point") or ""
        return {"answer": ("，".join(parts) + "。" if parts else "") + (desc[:120] if desc else ""), "basis": "商品库描述", "source": "rules", "note": note}
    if re.search(r"支付|付款|怎么买|办理", q):
        return {"answer": f"支付方式：{p.get('pay_name') or '以页面为准'}。" + ("可在商品详情页办理。" if p.get("detail_url") else ""), "basis": "商品库", "source": "rules", "note": note}
    desc = p.get("selling_point") or p.get("descrip") or ""
    return {"answer": f"{item['title']}，{item['price_text']}。{desc[:100]}", "basis": "商品库", "source": "rules", "note": note}
