"""核心链路测试（不需要大模型）：python -m pytest -q"""
from fastapi.testclient import TestClient

from app.guard import amounts_in, scrub, strip_money
from app.ingest import parse_phone, parse_price, parse_storage, split_glued
from app.main import app
from app.parser import parse_rules

client = TestClient(app)


def test_price_parsing():
    assert parse_price("3299.00-3999.00", "业务管理系统")[:2] == (3299.0, 3999.0)
    assert parse_price("29900", "江西省CRM系统")[0] == 299.0  # 单位为分
    assert parse_price("以页面显示为准", None)[3] is False


def test_phone_name_parsing():
    assert parse_storage(split_glued("华为Mate 7012GB+256GB"))[:2] == (12, 256)
    key, name, color = parse_phone("华为 Pura 80 Pro手机釉金12+256G", "华为")
    assert name == "华为 Pura 80 Pro" and color == "釉金"
    assert parse_phone("【直播专享】OPPO 一加 Ace 5 Pro 移动正品", "一加")[1] == "一加 Ace 5 Pro"


def test_query_parsing():
    f = parse_rules("三千以内拍照好的手机")
    assert f.kinds == ["phone"] and f.price_max == 3000 and "拍照" in f.scenes
    f = parse_rules("月租50以内流量多的套餐")
    assert f.kinds == ["plan"] and f.monthly_fee_max == 50


def test_plain_vs_ai_mode():
    assert client.post("/api/search", json={"q": "iPhone 17"}).json()["mode"] == "plain"
    r = client.post("/api/search", json={"q": "给爸妈买个续航久的大屏手机"}).json()
    assert r["mode"] == "ai" and r["total"] > 0


def test_prices_come_from_db():
    r = client.post("/api/search", json={"q": "两千到三千的手机"}).json()
    for it in r["items"]:
        assert it["price_min"] is None or it["price_min"] <= 3000
    rec = client.post("/api/recommend", json={"q": "两千到三千的手机", "filters": r["filters"]}).json()
    for x in rec["recs"]:
        assert x["item"]["price_text"]


def test_deal_and_compare():
    r = client.post("/api/search", json={"q": "华为"}).json()
    pid = r["items"][0]["id"]
    d = client.get(f"/api/products/{pid}/deal", params={"mode": "contract", "plan_fee": 198}).json()
    assert d["hand_price"] < d["phone_price"]
    c = client.post("/api/compare", json={"ids": [i["id"] for i in r["items"][:2]]}).json()
    assert c["rows"][0]["label"] == "价格"


def test_guard():
    allowed = amounts_in({"hand_price": 5129, "fee": 198})
    text, removed = scrub("到手5129元，再送8888元", allowed)
    assert "5129元" in text and removed == ["8888元"]
    assert strip_money("影像均衡，仅需2999元，入手划算") == "影像均衡，入手划算"
