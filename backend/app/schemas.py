from __future__ import annotations

from pydantic import BaseModel, Field

KINDS = {
    "phone": "手机", "device": "智能设备", "plan": "套餐", "broadband": "宽带", "data_pack": "流量包",
    "benefit": "权益会员", "voucher": "优惠券", "goods": "百货好物",
}
SCENES = ["拍照", "大屏", "长续航", "小屏轻巧", "游戏性能", "性价比", "适合长辈", "折叠屏"]


class Filters(BaseModel):
    """需求解析结果 = 可编辑的筛选标签。全部是对商品库字段的硬条件，价格条件只比对库里的价格。"""

    kinds: list[str] = Field(default_factory=list, description="商品大类，取值见 KINDS")
    brands: list[str] = Field(default_factory=list)
    price_min: float | None = None
    price_max: float | None = None
    storage_min_gb: int | None = None
    scenes: list[str] = Field(default_factory=list, description="手机使用场景/定位，取值见 SCENES")
    benefits: list[str] = Field(default_factory=list, description="包含的具体权益，如 腾讯视频")
    benefit_groups: list[str] = Field(default_factory=list, description="权益大类，如 视频会员")
    monthly_fee_max: float | None = None
    data_gb_min: float | None = None
    keywords: str = ""

    def is_empty(self) -> bool:
        return not any([self.kinds, self.brands, self.price_min, self.price_max, self.storage_min_gb, self.scenes,
                        self.benefits, self.benefit_groups, self.monthly_fee_max, self.data_gb_min, self.keywords])


class Chip(BaseModel):
    key: str  # 例如 price_max / brands:华为 / scenes:拍照
    label: str
    editable: bool = False  # 可修改数值（价格、月费、流量、存储）
    value: float | str | None = None


class SearchRequest(BaseModel):
    q: str = ""
    filters: Filters | None = None  # 传入则不再解析，直接按标签检索（用户编辑标签后）
    sort: str = "relevance"  # relevance | price_asc | price_desc
    page: int = 1
    size: int = 20


class AskRequest(BaseModel):
    question: str
    plan: str | None = None


class CompareRequest(BaseModel):
    ids: list[str]


class RecommendRequest(BaseModel):
    q: str
    filters: Filters
