# 运营商商城 AI 搜索

基于 `北京商品数据-100.xlsx`（11,203 条商品）的商城搜索，前后端分离：

- **backend/**：Python FastAPI。数据入库、检索、搜索智能体（大模型可配置，OpenAI 兼容接口）。
- **frontend/**：Vue 3 + Vite 移动端 H5。

产品形态：AI 是叠在原搜索结果上的加速层。需求句（“三千以内拍照好的手机”）会被解析成可编辑的筛选标签，顶部出 AI 推荐卡片（2~3 款 + 理由）；短词、型号（“iPhone 17”）只走普通搜索，不出卡片。另有对比、商品页“问一问”、机卡合一到手价。**价格只来自商品库，不由大模型生成。**

## 快速开始

```bash
# 后端
cd backend
pip install -r requirements.txt
cp .env.example .env          # 填写 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL；不填也能跑（规则模式）
python -m app.ingest          # Excel → SQLite（约 5 秒），启动时若没有数据库也会自动构建
python -m uvicorn app.main:app --port 8000

# 前端（另开终端）
cd frontend
npm install
npm run dev                   # http://localhost:5173 ，/api 代理到 8000
```

**Windows 安装包**：双击 `packaging\windows\build_windows.bat` 一键打包成 `setup.exe`，也可以由 GitHub Actions 自动打包，详见 [docs/WINDOWS_PACKAGE.md](docs/WINDOWS_PACKAGE.md)；安装和使用步骤见 [docs/安装使用说明.md](docs/安装使用说明.md)。

生产部署：`npm run build` 产出 `frontend/dist` 静态文件，放到任意静态服务器；构建后后端也会直接托管 `frontend/dist`（访问 `http://127.0.0.1:8000/` 即可，不需要单独起前端）；前后端不同域时在构建前设置 `VITE_API_BASE=https://你的后端地址`，后端用 `CORS_ORIGINS` 放行前端域名。

### 配置大模型

在 `backend/.env` 里填写（或用同名环境变量），代码里没有任何密钥：

| 变量 | 说明 |
|---|---|
| `LLM_BASE_URL` | OpenAI 兼容地址，如 `https://dashscope.aliyuncs.com/compatible-mode/v1`、`https://api.deepseek.com/v1`、本地 vLLM/Ollama |
| `LLM_API_KEY` | 密钥 |
| `LLM_MODEL` | 模型名 |
| `LLM_USE_TOOLS` | 模型不支持 function calling 时设 `false` |
| `EMBEDDING_MODEL` | 可选，配置后执行 `python -m app.ingest --embed` 生成向量，开启语义召回 |

`GET /api/health` 可查看当前是否启用大模型、向量索引、数据统计。没配大模型或调用失败时，需求解析、推荐理由、对比总结、问一问全部自动退回规则版，搜索不受影响。

## 数据情况（决定了存储选型）

| 项 | 情况 |
|---|---|
| 规模 | 1 张表，11,203 行，52 列 |
| 构成 | 手机终端 1,342；套餐 559；流量包 814；权益会员 3,154；优惠券 1,769；百货实物 3,451；其它设备/宽带少量 |
| 手机参数 | **没有结构化参数**（像素、电池、屏幕都没有），只有名称里的品牌/型号/内存/颜色 |
| 关系 | **机型、套餐、权益之间没有关联字段**；合约套餐（“5G畅享套餐承诺合约方案-128~398元档”）是独立商品；没有补贴数据 |
| 价格 | 固定价、区间价（`3299.00-3999.00`）、文字（`以页面显示为准`）三种；**江西CRM、线上销售中心来源单位是“分”** |
| 脏数据 | 约 780 条测试商品；4,671 条待上架 |

## 存储选型

**结论：关系库为主 + 全文检索 + 可选向量；知识图谱（本体）用关系表存三元组，不单独上图数据库。**

| 组件 | 选择 | 作用 |
|---|---|---|
| 商品主库 | SQLite（开发）/ 可换 PostgreSQL | 价格、上下架、在售省份、筛选的**唯一来源** |
| 全文检索 | SQLite FTS5 + 中文 bigram 分词，BM25 排序 | 型号、短词、关键词；量大时可换 Elasticsearch，接口不变 |
| 向量召回 | 可选，Embedding 存库内，numpy 余弦 | 语义召回，没配置自动退回 BM25 |
| 本体/知识图谱 | `entities` + `relations` 两张表 | 品牌→机型→SKU、子品牌、场景画像、权益内容、合约档位 |

不上 Neo4j 的理由：现有数据几乎没有现成关系，1 万条规模下图库收益很小、多一套运维；关系都在入库时从名称/描述里抽取出来，存成三元组后用 SQL 即可多跳查询。等机型参数表、补贴政策、机型-套餐适配关系补齐、关系变多时，`relations` 表可直接导入图数据库。

### 本体（知识图谱）

入库时构建，约 300 个实体、2.6 万条关系：

```
Brand ──has_model──▶ PhoneModel ──variant──▶ SKU ──in_category──▶ Category
  │                       │                   ├──is_a──▶ Kind（手机/套餐/流量包/权益…）
  └─sub_brand_of─▶ Brand  └─suited_for─▶ Scene（拍照/长续航/大屏/适合长辈…）
                                              └──includes_benefit──▶ Benefit ──belongs_to──▶ BenefitGroup（视频会员/音乐会员…）
Kind:手机 ──bundle_with──▶ ContractTier（128~398元档） ◀──is_contract_tier── 合约套餐 SKU
```

- 手机终端类目中 1,198 条手机 SKU（其余是手表、摄像头等设备）聚合成 190 个机型（SPU），搜索结果按机型展示，不再刷屏同款不同色。
- 选“小米”时自动包含子品牌 Redmi（`sub_brand_of`）。
- 权益从套餐/权益包的名称、描述中识别（腾讯视频、爱奇艺、QQ音乐、加油券……），支撑“有腾讯视频会员的流量包”这类查询。

本体词表都在 `backend/knowledge/`，运营可直接维护：

| 文件 | 内容 |
|---|---|
| `brands.json` | 品牌别名、子品牌归属 |
| `benefit_contents.json` | 权益内容词表 |
| `model_tags.json` | 机型画像（拍照/长续航/适合长辈…）。**示例标注**，商品库没有参数，按运营口径维护 |
| `deal_rules.json` | 机卡合一补贴规则。**示例规则**，商品库没有补贴数据，按实际政策维护 |
| `phone_specs.csv` | 机型参数表（像素/电池/屏幕/重量…），目前为空模板；补齐后对比和问一问会直接使用 |

改完执行 `python -m app.ingest` 重建。

## 后端架构

```
请求 ─▶ 需求理解（大模型解析成 JSON 条件 → 词表校验 → 与规则解析交叉校验；无大模型用规则）
     ─▶ 检索（SQL 硬过滤：类目/品牌/价格/存储/权益/月费/流量 + BM25 + 可选向量 → 按机型聚合 → 排序）
     ─▶ 无结果时逐步放宽条件，并告知放宽了什么
     ─▶ AI 推荐卡片：大模型从候选里挑 2~3 个 ID 并写理由；ID 必须在候选集内，理由中的金额会被剔除
     ─▶ 问一问：工具调用智能体（get_product_detail / calc_deal / list_contract_plans / search_products / graph_neighbors），
        回答里的金额必须出现在工具结果中，否则替换为“价格以页面为准”
```

价格护栏：所有价格、到手价、月费都由后端从商品库读取或按 `deal_rules.json` 计算；大模型只返回商品 ID 和文字。

### 接口

| 接口 | 说明 |
|---|---|
| `GET /api/health` | 大模型/向量/数据状态 |
| `GET /api/home` | 首页示例、热搜、类目 |
| `POST /api/search` | `{q, filters?, sort, page, size}`；不传 `filters` 时自动解析；返回 `mode`(ai/plain)、`chips`、`items`、`relaxed` |
| `POST /api/recommend` | `{q, filters}` → AI 推荐卡片（前端在结果出来后异步调用，不阻塞列表） |
| `POST /api/compare` | `{ids}` → 对比表（标出最优项）+ 差异总结 |
| `GET /api/products/{id}` | 详情、在售版本、机型参数、推荐问题 |
| `GET /api/products/{id}/deal` | `mode=bare|contract|deposit&plan_fee=198&use_points=true&points=12800` → 到手价明细 |
| `POST /api/products/{id}/ask` | `{question}` → 回答 + 依据 |

默认展示范围：上架、非测试、北京在售（`SALE_PROVINCE=100`），均可配置。

## 测试

完整的测试说明（Linux / Windows 启动步骤、大模型配置、14 个手工测试场景、自动化测试）见 [docs/TESTING.md](docs/TESTING.md)。

```bash
cd backend
python -m pytest -q                                   # 不依赖大模型
# 用假的大模型服务测试智能体链路（解析/推荐/工具调用/价格护栏）
python -m uvicorn tests.mock_llm:app --port 9999 &
LLM_BASE_URL=http://127.0.0.1:9999/v1 LLM_MODEL=mock python -m uvicorn app.main:app --port 8000
```

## 已知限制 / 后续

- 商品图片来自原数据中的外链，部分地址可能无法访问，前端会显示品牌首字占位。
- 没有销量、库存、门店数据，所以排序没有“销量”，也没有“预约到店”。有数据后可在 `search._group_item` 的排序分里加入。
- 机型画像和补贴规则是示例，需要运营维护；接入真实机型参数后，“拍照好/续航久”会从标签偏好升级为按参数排序。
