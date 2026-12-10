"""机卡合一到手价计算。所有金额来自商品库（机价、套餐月费）和 deal_rules.json（补贴规则），不经过大模型。"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .config import settings
from .db import conn


@lru_cache
def rules() -> dict:
    return json.loads((settings.knowledge_dir / "deal_rules.json").read_text(encoding="utf-8"))


def contract_tiers() -> list[dict]:
    """合约档位取自商品库里的合约套餐商品（如“5G畅享套餐承诺合约方案-198元档”）。"""
    pat = re.compile(rules()["contract_plan_name_pattern"])
    seen: dict[int, dict] = {}
    for r in conn().execute("SELECT id, name, price_min FROM products WHERE kind='plan' AND is_test=0 AND name LIKE '%承诺合约%'"):
        m = pat.search(r["name"])
        if not m:
            continue
        fee = int(m.group(1))
        # 同档位套餐内容（流量/通话）从普通档位商品补充
        spec = conn().execute(
            "SELECT data_gb, voice_min FROM products WHERE kind='plan' AND is_test=0 AND monthly_fee=? AND data_gb IS NOT NULL AND name LIKE '5G畅享套餐%' LIMIT 1",
            (fee,),
        ).fetchone()
        seen.setdefault(fee, {"fee": fee, "plan_id": r["id"], "plan_name": r["name"],
                              "data_gb": spec["data_gb"] if spec else None, "voice_min": spec["voice_min"] if spec else None})
    sub = {s["plan_fee"]: s for s in rules()["contract_subsidy"]}
    return [dict(t, rate=sub[f]["rate"], cap=sub[f]["cap"]) for f, t in sorted(seen.items()) if f in sub]


def _r(v: float) -> float:
    return float(round(v))


def calc(phone_price: float, mode: str = "contract", plan_fee: int | None = None, use_points: bool = False, points: int = 0) -> dict:
    R = rules()
    term = R["contract_term_months"]
    lines = [{"label": "机价", "amount": phone_price, "sign": ""}]
    plan_note, monthly_plan, upfront_extra = "", 0.0, 0.0
    subsidy = 0.0
    tier = None
    if mode == "contract":
        tiers = contract_tiers()
        plan_fee = plan_fee or R["default_contract_fee"]
        tier = next((t for t in tiers if t["fee"] == plan_fee), tiers[0] if tiers else None)
        if tier:
            subsidy = _r(min(phone_price * tier["rate"], tier["cap"]))
            monthly_plan = tier["fee"]
            extra = f" · {tier['data_gb']:g}GB+{tier['voice_min']}分钟" if tier.get("data_gb") else ""
            plan_note = f"{tier['fee']}元档 5G 合约套餐{extra} · 在网 {term} 个月"
            lines.append({"label": "合约直降", "amount": subsidy, "sign": "-"})
    elif mode == "deposit":
        d = R["deposit"]
        subsidy = _r(min(phone_price * d["subsidy_rate"], d["cap"]))
        monthly_plan = d["plan_fee"] - d["deposit"] / term
        upfront_extra = d["deposit"]
        plan_note = f"{d['plan_fee']}元档套餐 · 预存话费 ¥{d['deposit']:,}，分 {term} 个月返还"
        lines.append({"label": "存费送机直降", "amount": subsidy, "sign": "-"})
    else:
        plan_note = "只买手机，不绑定套餐"
    pts_amt = 0.0
    if use_points and points:
        p = R["points"]
        pts_amt = min(points / p["rate"], phone_price * p["max_ratio"])
        pts_amt = float(int(pts_amt))
        lines.append({"label": "积分抵扣", "amount": pts_amt, "sign": "-"})
    hand = phone_price - subsidy - pts_amt
    if upfront_extra:
        lines.append({"label": "今日另付预存话费", "amount": upfront_extra, "sign": "+"})
    monthly = hand / term + monthly_plan if mode != "bare" else None
    return {
        "mode": mode, "hand_price": hand, "monthly_avg": monthly, "term_months": term, "plan_note": plan_note,
        "tier": tier, "lines": lines, "is_example_rule": bool(R.get("is_example")),
        "rule_note": "补贴规则为示例，请按实际政策维护 deal_rules.json" if R.get("is_example") else "",
    }
