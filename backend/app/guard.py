"""价格护栏：大模型输出中的金额必须能在商品库/规则计算结果里找到，否则替换掉。"""
from __future__ import annotations

import re

MONEY_RE = re.compile(r"(?:¥|￥)\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:元|块)(?!档)")


def amounts_in(obj) -> set[float]:
    """收集一段上下文（dict/list/str/数字）里出现的所有数值，作为允许引用的金额白名单。"""
    out: set[float] = set()

    def walk(x):
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            out.add(round(float(x), 2))
        elif isinstance(x, str):
            for n in re.findall(r"\d[\d,]*(?:\.\d+)?", x):
                try:
                    out.add(round(float(n.replace(",", "")), 2))
                except ValueError:
                    pass
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple, set)):
            for v in x:
                walk(v)

    walk(obj)
    return out


def scrub(text: str, allowed: set[float], replacement: str = "（价格以页面为准）") -> tuple[str, list[str]]:
    """把不在白名单里的金额替换掉，返回 (新文本, 被替换的金额)。"""
    removed: list[str] = []

    def rep(m: re.Match) -> str:
        raw = (m.group(1) or m.group(2)).replace(",", "")
        try:
            v = round(float(raw), 2)
        except ValueError:
            return m.group(0)
        if v in allowed or any(abs(v - a) < 0.6 for a in allowed):
            return m.group(0)
        removed.append(m.group(0))
        return replacement

    return MONEY_RE.sub(rep, text or ""), removed


MONEY_PHRASE_RE = re.compile(
    r"(?:仅需|只需|只要|低至|最低|优惠了?|直降|到手价?|售价|价格)?\s*"
    r"(?:(?:¥|￥)\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:元|块)(?!档))\s*(?:起|的?优惠)?"
)


def strip_money(text: str) -> str:
    """推荐理由里不允许出现任何金额（价格由卡片上的数据字段展示）。"""
    t = MONEY_PHRASE_RE.sub("", text or "")
    t = re.sub(r"\s*[，,、；;]\s*(?=[，,、；;。]|$)", "", t)
    t = re.sub(r"^[，,、；;\s]+", "", t)
    return t.strip()
