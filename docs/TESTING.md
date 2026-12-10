# 测试说明

本文说明怎么在本机把前后端跑起来，以及怎么验证各项功能。命令都在仓库根目录 `app_sousuo/` 下执行，除非另有说明。

## 1. 环境要求

| 软件 | 版本 |
|---|---|
| Python | 3.10 及以上 |
| Node.js | 18 及以上（自带 npm） |
| 浏览器 | Chrome / Edge，打开开发者工具切到手机尺寸体验更接近真实效果 |

大模型可选：不配置也能完整跑通（规则模式）；配置后需求解析、推荐理由、对比总结、问一问会改由大模型生成。

## 2. 启动后端

### Linux / macOS

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # 按第 3 节填写大模型，不填就是规则模式
python -m app.ingest          # Excel → SQLite，约 5 秒，输出入库统计
python -m uvicorn app.main:app --port 8000
```

### Windows（PowerShell）

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # 用记事本编辑 .env，按第 3 节填写
python -m app.ingest
python -m uvicorn app.main:app --port 8000
```

> PowerShell 提示“禁止运行脚本”时，先执行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`，再激活虚拟环境。

启动后打开 <http://127.0.0.1:8000/api/health>，能看到：

- `llm.enabled`：是否启用了大模型
- `data.rows`：11203（商品总行数）
- `data.phone_models`：190（聚合后的手机机型数）

`http://127.0.0.1:8000/docs` 是自动生成的接口文档，可以直接在页面上调接口。

## 3. 配置大模型（可选）

编辑 `backend/.env`，任意 OpenAI 兼容接口都可以：

```ini
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1   # 例：通义千问
LLM_API_KEY=你的密钥
LLM_MODEL=qwen-plus
# 模型不支持 function calling 时改为 false
LLM_USE_TOOLS=true
```

改完重启后端，`/api/health` 里 `llm.enabled` 变为 `true`，前端首页右上角会显示“大模型：模型名”。

**向量召回（可选）**：在 `.env` 里再填 `EMBEDDING_MODEL`（默认复用上面的地址和密钥），然后执行 `python -m app.ingest --embed` 生成向量，`/api/health` 里 `embedding.index_ready` 变为 `true`。

**没有真实模型也想测智能体链路**：仓库里带了一个假的大模型服务 `backend/tests/mock_llm.py`，它会故意返回编造的品牌、不存在的商品 ID 和编造的金额，用来验证护栏。

```bash
# Linux / macOS（两个终端，都在 backend 目录）
python -m uvicorn tests.mock_llm:app --port 9999
LLM_BASE_URL=http://127.0.0.1:9999/v1 LLM_MODEL=mock python -m uvicorn app.main:app --port 8000
```

```powershell
# Windows（两个 PowerShell 窗口，都在 backend 目录并已激活 .venv）
python -m uvicorn tests.mock_llm:app --port 9999
$env:LLM_BASE_URL="http://127.0.0.1:9999/v1"; $env:LLM_MODEL="mock"; python -m uvicorn app.main:app --port 8000
```

## 4. 启动前端

Linux / macOS / Windows 相同（另开一个终端）：

```bash
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>。开发模式下 `/api` 会代理到 `http://127.0.0.1:8000`；后端换了地址时，复制 `frontend/.env.example` 为 `frontend/.env`，修改 `VITE_API_PROXY`。

## 5. 手工测试场景

建议浏览器开发者工具切到 iPhone 尺寸。“规则模式”指未配置大模型，“大模型模式”指已配置。

| # | 操作 | 预期结果 |
|---|---|---|
| 1 | 首页搜索框输入 **三千以内拍照好的手机** 并搜索 | 顶部出现“AI 帮你挑”卡片，2~3 款推荐 + 理由；卡片上的价格、合约到手价来自商品库；下方出现标签“手机 / ¥3,000以内 / 拍照优先”；列表所有商品起价都不超过 3000 |
| 2 | 在场景 1 中点击标签 **¥3,000以内**，改成 5000 回车 | 标签变为“¥5,000以内”，商品数变多，AI 卡片重新生成 |
| 3 | 点标签上的 **×** 删掉“拍照优先”；再点 **＋ 加条件** 选一个品牌 | 列表和 AI 卡片随条件刷新 |
| 4 | 搜索 **iPhone 17** | 走普通搜索：**不出 AI 卡片、不出标签**，结果是 iPhone 17 / 17 Pro / 17 Pro Max 等机型，同款不同颜色合并成一张卡 |
| 5 | 搜索 **给爸妈买个续航久的大屏手机** | 标签含“长续航优先 / 大屏优先 / 适合长辈优先”，推荐的是定位长续航、大屏的机型 |
| 6 | 搜索 **月租50以内流量多的套餐** | 标签含“套餐 / 月费≤¥50 / 流量≥30GB”，结果是套餐，不是手机 |
| 7 | 搜索 **有腾讯视频会员的套餐** | 商品库没有含腾讯视频的套餐，页面提示“已放宽：商品类型”，改为展示含腾讯视频的会员、流量包 |
| 8 | 搜索 **华为**，在 2~3 款商品上点 **＋ 对比**，点底部 **开始对比** | 对比页按“价格、合约到手、品牌、可选存储、颜色、机型定位、在售版本数”逐行对比，有差异的行里最优项标橙；顶部有差异总结和选购建议 |
| 9 | 对比中混选手机和套餐 | 提示“手机只能和手机对比” |
| 10 | 进入任一手机商品页，在“机卡合一”里切换 **单买手机 / 合约购机 / 存费送机**，合约下切换 128~398 元档，勾选积分抵扣 | 到手价、月均成本、明细行随之变化。核对：合约直降 = min(机价 × 比例, 封顶)，比例和封顶见 `backend/knowledge/deal_rules.json`；存费送机多一行“今日另付预存话费 ¥1,200”；页面注明补贴规则为示例 |
| 11 | 商品页 **问一问** 点“合约买划算吗？” | 回答里的到手价与上方机卡合一区域（198 元档）一致，并显示“依据”；规则模式下标注“规则回答” |
| 12 | 问一问输入 **拍照怎么样** | 商品库没有像素参数，回答说明“商品库暂无这款的详细参数”，不编造数值 |
| 13 | （大模型模式，用第 3 节的模拟模型）问一问点“合约买划算吗？” | 模拟模型故意说“再送你8888元红包”，页面显示为“（价格以页面为准）红包”，说明编造金额被拦截；推荐卡片里模拟模型写的“仅需2999元”也不会出现 |
| 14 | 搜索不存在的词，如 **asdfgh** | 显示“没有符合条件的商品” |

### 用接口直接验证（可选）

```bash
curl -s -X POST localhost:8000/api/search -H "Content-Type: application/json" -d '{"q":"三千以内拍照好的手机"}'
curl -s -X POST localhost:8000/api/search -H "Content-Type: application/json" -d '{"q":"iPhone 17"}'
```

第一条返回 `"mode": "ai"` 和 `chips`；第二条返回 `"mode": "plain"`。Windows 下建议直接用 `http://127.0.0.1:8000/docs` 页面调接口，避免 PowerShell 的引号转义问题。

## 6. 后端自动化测试

```bash
cd backend
python -m pytest -q
```

预期 `7 passed`。不依赖大模型，覆盖：

- 价格解析（区间价、“分”单位换算、“以页面显示为准”）
- 手机名称解析（型号与内存粘连、子品牌识别）
- 需求句解析（价格、类目、场景、月费）
- 需求句走 AI 模式、型号走普通模式
- 价格筛选结果都来自商品库且满足条件
- 到手价计算与对比接口
- 价格护栏（编造金额被替换，推荐理由中的金额被删除）

> 测试会用 `backend/data/mall.db`，没有时自动从 Excel 构建。运行测试前不要在同一终端设置 `LLM_BASE_URL`，否则会调用大模型。

## 7. Windows 安装包

打包、安装和验证步骤见 [WINDOWS_PACKAGE.md](WINDOWS_PACKAGE.md)。

## 8. 常见问题

| 现象 | 处理 |
|---|---|
| 商品图片显示为品牌首字 | 原数据里的图片是外链，网络访问不到时显示占位，属正常 |
| 前端提示“搜索失败” | 后端没启动或端口不是 8000，检查 `VITE_API_PROXY` |
| 改了 `backend/knowledge/` 下的词表或规则没生效 | 重新执行 `python -m app.ingest` 并重启后端 |
| 配了大模型但 AI 卡片显示“推荐理由由规则依据商品信息生成” | 大模型调用失败后自动退回了规则，看后端日志里的 `LLM ... failed` |
