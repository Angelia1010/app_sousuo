"""FastAPI 入口。前端通过 /api/* 调用；前后端分离部署。"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import agent, deal, llm, search as S, vectors
from .config import settings
from .schemas import AskRequest, CompareRequest, Filters, RecommendRequest, SearchRequest

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="运营商商城 AI 搜索", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "llm": {"enabled": llm.enabled(), "model": settings.llm.model or None, "base_url": settings.llm.base_url or None, "use_tools": settings.llm.use_tools},
        "embedding": {"enabled": settings.embedding.enabled, "index_ready": vectors.available()},
        "scope": {"province": settings.province, "only_on_sale": settings.only_on_sale, "include_test": settings.include_test},
        "data": S.stats(),
    }


@app.get("/api/home")
def home():
    return {
        "examples": ["三千以内拍照好的手机", "给爸妈买个续航久的大屏手机", "月租50以内流量多的套餐", "有腾讯视频会员的流量包"],
        "hot": ["iPhone 17", "华为 Mate 70", "小米15", "5G畅享套餐", "视频会员", "宽带"],
        "categories": [{"key": k, "label": v} for k, v in agent.KINDS.items()],
    }


@app.post("/api/search")
def search(req: SearchRequest):
    return agent.run_search(req.q, req.filters, req.sort, req.page, min(req.size, 50))


@app.post("/api/recommend")
def recommend(req: RecommendRequest):
    out = agent.recommend(req.q, req.filters)
    return out


@app.get("/api/products/{pid}")
def product(pid: str):
    d = S.get_product(pid)
    if not d:
        raise HTTPException(404, "商品不存在")
    item = S.group_item_by_id(pid)
    d["item"] = item
    d["questions"] = agent.suggested_questions(item["kind"] if item else "")
    return d


@app.get("/api/products/{pid}/deal")
def product_deal(pid: str, mode: str = "contract", plan_fee: int | None = None, points: int = 0, use_points: bool = False):
    item = S.group_item_by_id(pid)
    if not item or item["price_min"] is None:
        raise HTTPException(400, "该商品没有确定价格，无法计算到手价")
    out = deal.calc(item["price_min"], mode, plan_fee, use_points, points)
    out["phone_price"] = item["price_min"]
    out["tiers"] = deal.contract_tiers()
    return out


@app.post("/api/products/{pid}/ask")
def product_ask(pid: str, req: AskRequest):
    return agent.ask(pid, req.question)


@app.post("/api/compare")
def compare(req: CompareRequest):
    if len(req.ids) < 2:
        raise HTTPException(400, "至少选 2 款")
    return agent.compare(req.ids)


@app.post("/api/parse")
def parse(q: str):
    mode, f, source = agent.understand(q)
    from .parser import chips_of

    return {"mode": mode, "filters": f.model_dump(), "chips": [c.model_dump() for c in chips_of(f)], "source": source}


# 前端静态页面（npm run build 产物）。存在时由后端一起托管，安装包就是这种模式；
# 前后端分开部署时不需要它。必须放在所有 /api 路由之后挂载。
if settings.static_dir.is_dir() and (settings.static_dir / "index.html").exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="web")
