"""一个假的 OpenAI 兼容服务，用来在没有真实大模型时测试智能体链路（解析/推荐/对比/工具调用/价格护栏）。

    python -m uvicorn tests.mock_llm:app --port 9999
    LLM_BASE_URL=http://127.0.0.1:9999/v1 LLM_MODEL=mock python -m uvicorn app.main:app
"""
import json
import re

from fastapi import FastAPI, Request

app = FastAPI()


def reply(content=None, tool_calls=None):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    return {"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}]}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    msgs = body["messages"]
    system = msgs[0]["content"]
    user = msgs[1]["content"]
    if "搜索需求解析器" in system:
        q = user.split("用户：", 1)[1]
        f = {"kinds": ["phone"], "keywords": ""}
        m = re.search(r"(\d{4})", q)
        if m:
            f["price_max"] = int(m.group(1))
        if "三千" in q:
            f["price_max"] = 3000
        if "拍照" in q:
            f["scenes"] = ["拍照", "不存在的场景"]
        f["brands"] = ["编造品牌"]
        return reply(json.dumps(f, ensure_ascii=False))
    if "导购" in system and "候选" in user:
        ids = re.findall(r'"id": "(\d+)"', user)
        picks = [{"id": ids[0], "reason": "影像均衡，仅需2999元，入手划算"}, {"id": "9999999", "reason": "编造的商品"}]
        if len(ids) > 1:
            picks.append({"id": ids[1], "reason": "版本多，¥100 优惠"})
        return reply(json.dumps({"summary": "按拍照优先挑了几款，最低1999元起", "picks": picks}, ensure_ascii=False))
    if "对比表" in system:
        return reply(json.dumps({"summary": "差异在价格和版本，A便宜500元", "advice": "预算优先选第一款"}, ensure_ascii=False))
    if "商品顾问" in system:
        tool_msgs = [m for m in msgs if m["role"] == "tool"]
        if body.get("tools") and not tool_msgs:
            pid = re.search(r'"id": "(\d+)"', user).group(1)
            return reply("", [{"id": "call_1", "type": "function", "function": {"name": "calc_deal", "arguments": json.dumps({"id": pid, "mode": "contract", "plan_fee": 198})}}])
        data = json.loads(tool_msgs[-1]["content"]) if tool_msgs else {}
        hand = data.get("hand_price", 0)
        return reply(f"选198元档合约，到手{hand:.0f}元，比单买省不少；另外送你8888元红包。\n依据：商品库、合约规则示例")
    return reply("{}")
