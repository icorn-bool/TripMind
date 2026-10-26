> 历史接入记录：下文保留初期状态。最新进展：DeepSeek与高德真实调用、V2生成/编辑/恢复、206项测试均已通过；当前说明见 README.md、stage4_itinerary_report.md、stage5_quality_report.md。

# DeepSeek 与本地 RAG 接入记录

更新日期：2026-10-26。继续使用 travel-planning-agent 作为唯一业务底座，参考仓库不合并。

## 现在放在哪里

**统一配置文件：`E:\AI-Agent\TripMind\.env`。** 该文件被 Git 忽略，真实密钥不应写到 `.env.example`，也不必发送到聊天。

```dotenv
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=在本地填写
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_ANALYSIS_MODEL=deepseek-flash
EMBEDDING_PROVIDER=local
EMBEDDING_LOCAL_MODEL=BAAI/bge-small-zh-v1.5
AMAP_WEB_SERVICE_KEY=在本地填写高德Web服务Key
VITE_AMAP_KEY=可选的高德Web端JSAPI的Key
VITE_AMAP_SECURITY_CODE=可选的JSAPI安全密钥
```

已经检测到 DeepSeek Key，并已进行真实成功调用；具体值未写入报告。默认模型按当前[官方入门文档](https://api-docs.deepseek.com/)配置为 deepseek-flash。若使用第三方兼容网关，应按其文档修改地址和模型名。普通与工具调用采用非思考模式，避免原工作流丢失 reasoning_content 的兼容性问题；结构化提取显式使用 function calling。

高德 Key 在[高德开发者控制台](https://console.amap.com/dev/key/app)创建应用后添加，服务平台选 **Web 服务**，用于 POI、天气、地理编码与路线。前端可视化另用 **Web 端 JS API** 的 Key 和安全密钥。服务端 Key 不作为 VITE 变量传给浏览器；JS Key 应配置相应的域名限制。

当前真实 POI/天气/路线仍缺 AMAP_WEB_SERVICE_KEY。最终国内单城市产品不需要为两个参考项目再申请 SerpAPI、Chroma Cloud 或 PostgreSQL；参考项目的完整独立运行依赖仍保留原要求。

## 本轮已经实现

- 主聊天、ReAct、方案生成、偏好提取和深度分析统一选择 DeepSeek；保留旧百炼配置兼容。
- 数据库原 glm-5.1 默认配置在 DeepSeek 模式下按读取结果迁移到选定模型；不覆盖用户手工配置，也不破坏数据库。
- 客户端设置超时和有限重试；费用回调缓存按模块分离，避免归错模块；DeepSeek 模式不自动切换到其他厂商模型。
- 系统和个人知识库使用同一个 Embedding 工厂。中文 BGE 模型在 CPU 本地运行，不需要 Embedding API key；不同向量模型使用独立索引路径，保留原百炼向量库。
- 高德 REST 适配保留旧工具名称与注册入口，填写 Key 后自动接入，仍支持已有远程 MCP。
- 天气结果仅使用返回的日期；适配官方嵌套 casts 到原工作流日期格式，错误结果不再被当成天气查询成功。
- 恢复 MCP 与地理编码 HTTPS 证书校验，错误消息避免返回带密钥的请求 URL。
- 前端支持统一 JS 安全码变量；生产构建仅取 VITE_* 配置，并扫描产物是否含已配置的服务端凭据。

## 实测证据

| 内容 | 结果 | 文件 |
|---|---|---|
| 原后端 + 新接入测试 | 113 passed | logs/deepseek-regression.log |
| 真实 DeepSeek 连通性 | 成功 | live-baseline-results.json，provider-readiness.json |
| 上游攻略真实 Embedding 入库 | 21 文件、41 块 | local-rag-results.json |
| 杭州/北京/成都语义查询 | 三次均返回来源 | local-rag-results.json；不是正式 Recall@K 评估 |
| 个人知识库隔离 | 两用户无法检索彼此文档 | personal-rag-isolation.json |
| 真实杭州两日规划/SSE/历史保存 | 成功；首轮约 16 秒 | live-baseline-results.json、live-baseline-plan.md |
| Vue 生产构建与私密 key 泄漏扫描 | 通过 | logs/deepseek-frontend-build.log |
| 高德真实调用 | 待 Key | provider-config.json |

本地模型来源为 [Qdrant/bge-small-zh-v1.5](https://huggingface.co/Qdrant/bge-small-zh-v1.5)，MIT；固定 Commit `46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59`。ONNX 文件 SHA256 为 `1294ea4b6331115a353d81f96b85e8c8d7fdcc284453d5b2fab5b016230aad38`，已校验。FastEmbed 自动下载最初超时，使用固定版本直接下载成功，权重留在 runtime，不进入 Git。

生成的行程明确说明地图/天气未配置、价格为未核实估算。原知识文档包含旧票价和开放时间，当前检索成功不代表这些事实实时有效。仍未通过完整 Gate 1，不提前宣称 V2 多 Agent、硬预算/时间校验、局部版本回退或 Docker 全部署完成。

原项目模型费用表在新 DeepSeek 型号下仍只能提供估算值，不能视为官方账单或精确计费；后续成本评测需使用当前官方价格和真实 usage 单独校准。

## 配好后如何检查

```powershell
cd E:\AI-Agent\TripMind
.\scripts\stop.ps1 -Project main
.\scripts\start.ps1 -Project main
.\runtime\main312\Scripts\python.exe .\scripts\check_providers.py          # 只检查配置
.\runtime\main312\Scripts\python.exe .\scripts\check_providers.py --live   # 小型真实请求
```

本地知识库准备：先运行 `scripts/download_embeddings.ps1`（默认模型），再运行 `runtime/main312/Scripts/python.exe scripts/prepare_rag.py`。重复入库会按既有文档 ID 去重。

修改 JS API 配置后开发页重启即可；静态页面需运行 `runtime/main312/Scripts/python.exe scripts/build_main_frontend.py` 重新构建。主页面为 http://127.0.0.1:5173，API 文档为 http://127.0.0.1:8765/docs。
