# 来源、许可证与相对原始仓库的改进

更新：2026-10-26。未合并三套应用，只有一个业务底座。

| 角色 | 来源与固定Commit | 授权与实际使用 |
|---|---|---|
| 主仓库 | [a805026135/travel-planning-agent](https://github.com/a805026135/travel-planning-agent)，73240af9e768f923aecb0c710d118d7333c0cb6a | MIT；原LICENSE保留，Copyright (c) 2025 alexlmoney83-oss |
| 架构参考 | [LiYiYiMUA/Travel-Agent](https://github.com/LiYiYiMUA/Travel-Agent)，5817cb24f5015d7a73d4d71844c3722d33ab623c | 未发现许可证文件；独立运行，参考专家分工，不复制其业务代码 |
| 工程参考 | [sarakshnbzg/tripbreeze-ai](https://github.com/sarakshnbzg/tripbreeze-ai)，5edc4efc687f4816691a87e58bb1a01919512261 | 未发现许可证文件；独立运行，参考工程实践，仅单独修复Windows测试路径 |

仓库历史未重写。源码修改以根仓库patches/main-baseline.patch累计记录，setup在固定SHA上应用并校验补丁；当前项目不是三个后端的机械拼接。

## 原系统已经具有的能力

原仓库已经使用LangGraph/ReAct、FastAPI、Vue3、RAG/Chroma、SSE、用户认证、SQLite会话、偏好画像、工具注册、缓存与部分重试、深度策略/优化、多方案及修改接口。这些能力属于复用基础，不能写成TripMind从零发明或新增加的成果。

## 改进对照

| 方面 | 原始固定版本 | TripMind改进 | 可核验证据 |
|---|---|---|---|
| 工作流 | 原ReAct thought/action/observation与深度策略 | 另建独立V2：四类专家、Collector、分阶段并行；保留V1 | tripmind/workflow.py、工作流测试与轨迹 |
| 输出 | 结构化需求提取后主要生成文本 | 严格ItineraryPlan作为事实结构；页面直接展示JSON数据 | models.py、API契约、JSON样例 |
| 预算 | 模型文本估算为主，已有API成本追踪 | Decimal分类估算、汇总一致性和预算上限硬校验 | validation.py、超支拒绝测试 |
| 时间 | 自然语言日程安排 | 真路线时长+15分钟缓冲，确定性安排/冲突拒绝 | 时间规则测试、真实路线引用 |
| 地点与天气 | 既有高德/MCP工具 | REST补充适配、来源ID/时间戳、附属设施与异地过滤、预报日期约束 | amap_adapter.py、providers.py |
| 模型接入 | 百炼/GLM等既有默认配置 | DeepSeek兼容客户端、统一服务端配置，Chat与Embedding分离 | settings.py、model_config_service.py |
| Embedding | 原DashScope路径 | 可选本地中文BGE，固定模型版本及SHA，不需要Embedding Key；分离索引空间 | embeddings.py、download_embeddings.ps1 |
| RAG | 既有加载、切分与Chroma检索 | 城市/类型/新鲜度/相关度政策、文档与Chunk元数据、来源追溯与独立查询回归 | rag_metadata.py、检索报告 |
| 编辑 | 既有文本修改/多方案能力 | 真实POI局部替换、未涉及日期保持不变；整体改期、预算/住宿调整 | editing.py、adjustments.py、版本测试 |
| 历史 | 原会话与规划记录 | 不可覆盖快照、expected_version并发冲突、恢复创建新版本 | storage.py、CAS/越权/恢复测试 |
| 输出稳定性 | 结构不合格可能终止任务 | 限一次Schema修复；预算文字可明确降级，数值校验不降级 | budget-structure-fix.md、真实故障恢复记录 |
| 安全 | 部分TLS关闭、全局模型写入权限较宽 | 恢复TLS、模型配置需管理员、ContextVar隔离、密钥不进入前端 | 安全回归、构建Key扫描 |
| 前端 | 原文本规划页面与组件 | 新增/tripmind结构化页面、版本/编辑/导出、手机布局；统一历史入口 | Vue页面、浏览器验收 |
| 部署与复现 | 宽松依赖与手工启动 | 固定SHA、独立Python、锁文件、幂等启停、备份演练、容器交付文件 | scripts/、requirements/、deploy/ |

## 没有夸大的结论

没有测得“65%复用/20%适配/15%新增”的精确比例；原方案明确它只是范围控制目标。Git变更文件数也不能等同于功能复用率。V1/V2比较使用同一DeepSeek条件和冻结事实，结果是工程性描述统计；不据此承诺推荐体验一定更好或实际旅行支出更低。

费用、营业时间和预约没有新增实时核实服务；它们仍标为估算/未核实。没有自动购票、付款、国际多城市、分布式任务恢复等首版外功能。

## 第三方模型与数据

本地BGE模型使用Qdrant/bge-small-zh-v1.5的固定快照46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59；ONNX SHA256见下载脚本与接入记录。模型卡采用MIT标识，已将固定快照README纳入下载；该快照没有单独LICENSE文件，权重不纳入根源码交付。攻略来自主仓库21个原始样本文件；它们不等于已核实的旅游事实。DeepSeek/高德为外部服务，真实Key不随交付包分发，配额与服务条款由用户账号控制。

累计主仓库补丁统计：51个改动文件，其中25个新增；新增2631行、删除76行（包括测试）。这是固定SHA到当前补丁的差异量，不是代码复用率。完整逐文件清单见source-change-stats.json，许可全文见根THIRD_PARTY_NOTICES.md。
