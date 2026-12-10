"""OpenAI 兼容的大模型客户端（/chat/completions）。base_url / api_key / model 全部来自配置。

适配：OpenAI、Azure 兼容网关、通义千问 DashScope 兼容模式、DeepSeek、智谱、Moonshot、vLLM/Ollama 等。
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from .config import settings

log = logging.getLogger("llm")


class LLMError(RuntimeError):
    pass


def enabled() -> bool:
    return settings.llm.enabled


def chat(messages: list[dict], tools: list[dict] | None = None, json_mode: bool = False, temperature: float | None = None,
         max_tokens: int = 1200) -> dict:
    cfg = settings.llm
    if not cfg.enabled:
        raise LLMError("未配置大模型（LLM_BASE_URL / LLM_MODEL）")
    body: dict[str, Any] = {
        "model": cfg.model, "messages": messages, "max_tokens": max_tokens,
        "temperature": cfg.temperature if temperature is None else temperature,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    url = cfg.base_url + ("/chat/completions" if not cfg.base_url.endswith("/chat/completions") else "")
    try:
        r = httpx.post(url, json=body, headers=headers, timeout=cfg.timeout)
        if r.status_code == 400 and json_mode:
            # 部分模型不支持 response_format，去掉重试
            body.pop("response_format", None)
            r = httpx.post(url, json=body, headers=headers, timeout=cfg.timeout)
        r.raise_for_status()
    except httpx.HTTPError as e:
        detail = getattr(getattr(e, "response", None), "text", "")[:300]
        raise LLMError(f"大模型调用失败：{e} {detail}") from e
    data = r.json()
    try:
        return data["choices"][0]["message"]
    except (KeyError, IndexError) as e:
        raise LLMError(f"大模型返回格式异常：{str(data)[:300]}") from e


def chat_json(system: str, user: str, max_tokens: int = 1200) -> dict:
    msg = chat([{"role": "system", "content": system}, {"role": "user", "content": user}], json_mode=True, max_tokens=max_tokens)
    return parse_json(msg.get("content") or "")


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    raise LLMError(f"大模型未返回合法 JSON：{text[:200]}")
