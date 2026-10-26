# TripMind：基于 LangGraph 多智能体协作的智能旅行规划系统

> **项目实施方案 V1.0**  
> 制定日期：2026-10-25  
> 状态：方案基线，待 Stage 0 仓库审计和 Stage 1 实际复现后确认  
> 实施原则：**单一主仓库、高比例复用、低侵入扩展、接口契约先行、各阶段 Gate 验收；不得将不同 GitHub 项目机械拼接。**

---

## 目录

- [1. 项目概述与最终决策](#1-项目概述与最终决策)
- [2. 开源项目复用与授权策略](#2-开源项目复用与授权策略)
- [3. 项目范围及技术选型](#3-项目范围及技术选型)
- [4. 总体系统架构](#4-总体系统架构)
- [5. Agent 设计与 StateGraph 编排](#5-agent-设计与-stategraph-编排)
- [6. 工程目录与接口契约](#6-工程目录与接口契约)
- [7. RAG、Tool Calling 与数据可信度](#7-ragtool-calling-与数据可信度)
- [8. 个性化行程、多轮修改与规则校验](#8-个性化行程多轮修改与规则校验)
- [9. 阶段实施路线与 Gate](#9-阶段实施路线与-gate)
- [10. 测试评估与 V1/V2 对照实验](#10-测试评估与-v1v2-对照实验)
- [11. 工程可靠性、安全与部署](#11-工程可靠性安全与部署)
- [12. 主要风险与回退机制](#12-主要风险与回退机制)
- [13. 最终交付物与执行规则](#13-最终交付物与执行规则)
- [附录 A. GitHub 来源](#附录-a-github-来源)
- [附录 B. 启动实施清单](#附录-b-启动实施清单)

---

## 1. 项目概述与最终决策

### 1.1 项目名称及定位

**TripMind — 基于 LangGraph 多智能体协作的智能旅行规划系统**

面向旅行者的目的地、预算、出行日期、兴趣偏好及约束条件，使用 LangGraph 组织多 Agent 协作，结合旅行攻略的 RAG 检索和真实地图、天气等工具调用，形成“信息检索—分析—规划—校验—交互修改—持久化”的完整闭环。

项目预期功能：

1. 基于用户输入解析目的地、时间、人数、预算与旅行偏好。
2. 通过景点推荐、天气分析、费用分析、行程规划等角色协作完成任务。
3. 使用 ChromaDB 检索旅游攻略和景点知识，并保留依据来源。
4. 调用景点 POI、天气、路线等外部工具，并区分实际数据与估算值。
5. 生成每日活动时间安排、交通方案和结构化费用明细。
6. 支持多轮对话修改行程、历史保存、方案回退与可视化展示。
7. 提供 FastAPI 接口、Vue3 页面、自动化测试及 Docker 化部署。

### 1.2 核心技术目标

- **Multi-Agent 协作编排**：基于 `LangGraph StateGraph` 实现职责明确的专家 Agent、共享状态、任务依赖、条件路由与失败恢复。
- **RAG 知识增强**：保留现有 ChromaDB 检索栈，完善知识入库、元数据、来源追踪与检索评测。
- **Tool Calling**：通过统一工具适配层调用天气、POI、路线、费用计算服务。
- **个性化行程**：按照预算、偏好和日期形成结构化逐日行程，支持局部调整。
- **工程质量**：使用契约、测试、日志、评估和部署验收保证结果可复现。

### 1.3 核心实施决策

**只选择一个主仓库作为工程底座，另外两个项目仅作为有选择的架构与工程实践参考。**

| 角色 | GitHub 项目 | 主要用途 | 整合原则 |
|---|---|---|---|
| **唯一主仓库** | [a805026135/travel-planning-agent](https://github.com/a805026135/travel-planning-agent) | FastAPI、Vue3、RAG、ChromaDB、LangGraph、工具层、会话与前端功能 | 优先直接复用、尽量保持旧功能 |
| 架构参考 A | [LiYiYiMUA/Travel-Agent](https://github.com/LiYiYiMUA/Travel-Agent) | 专家 Agent 职责、Supervisor、共享状态、协作与失败恢复 | 借鉴设计，避免整套复制 |
| 工程参考 B | [sarakshnbzg/tripbreeze-ai](https://github.com/sarakshnbzg/tripbreeze-ai) | Docker、测试体系、RAG 评估、人机审核与运行监控 | 借鉴工程方式，不导入第二套技术栈 |

**严禁的做法**：

- 直接把三个后端项目合在一起；
- 直接复制多个彼此独立的完整 `StateGraph`；
- 在主项目已有前端、数据库和认证时，又引入第二套前端/认证/数据库；
- 将普通函数节点随意包装成“多 Agent”，只为增加概念数量；
- 未核实许可证即复制参考项目的源代码；
- 尚未复现主项目就全面重构工程。

### 1.4 工作量与复用目标

规划目标为：**尽量复用主仓库的主要业务功能**，将主要开发集中在多 Agent 编排、结构化输出、质量校验和集成测试上。

可用“现有功能复用约 65%、接口适配约 20%、新增开发约 15%”作为**实施范围控制的初步目标**，但这些比例**不是已核实的代码统计结果**，需 Stage 0/1 后据实修订，不得据此承诺成本或工期。

---

## 2. 开源项目复用与授权策略

### 2.1 主仓库的优先保留能力

| 组件/功能 | 预计处置 | 备注 |
|---|---|---|
| Vue3 前端与旅行规划页面 | 直接保留 | 仅在必要时补充结构化展示字段 |
| FastAPI 路由、SSE 接口 | 保留、兼容性适配 | 尽量不破坏已有路径及响应 |
| 用户认证、会话与历史记录 | 保留，开展安全审计 | 认证、隔离、密钥必须验收 |
| 现有 LangGraph 工作流 | 保留为 V1 | 形成可回退与可对照基线 |
| ReAct 工具调用与工具注册 | 优先复用 | 由 Provider/Tool Adapter 规范化结果 |
| ChromaDB RAG 与文档加载 | 优先复用 | 增加来源元数据、检索评估 |
| 用户偏好/画像或记忆功能 | 条件保留 | 真实功能以源码及运行结果为准 |
| 地图与行程展示 | 优先保留 | 接口适配后与结构化计划联动 |
| 专家 Agent 协作 | 新增重点 | 不等同于原有多节点工作流 |
| 硬预算和时间规则校验 | 新增/增强 | 不允许交由 LLM 心算 |
| Docker Compose | 若缺失则补齐 | 需真实构建、部署验证 |

以上是**先前仓库检索形成的复用候选清单**，并不表示每项已在当前本地环境中验证通过。

### 2.2 参考项目的使用边界

- `Travel-Agent`：参考专家职责、Supervisor 调度、并发 State 设计；不整段复制高度耦合的 Agent 实现。
- `tripbreeze-ai`：参考测试、Docker、RAG 评估和人工审核；不引入完整 Next.js/PostgreSQL 应用栈。
- 参考仓库的**实际许可证和代码授权**应在 Stage 0 核对；没有明确授权的具体代码不能擅自复制。主仓库的许可证亦须固定审计记录、保留版权和许可声明。
- 所有第三方来源均记录版本/Commit SHA、使用文件、许可证、修改内容。

### 2.3 改造方法

采用 **旁路扩展、兼容旧版、逐步替换**：

1. 锁定主仓库版本；
2. 原项目完整复现、保存运行证据；
3. 新建 `TripMind V2` 工作流，保留原 `V1`；
4. 通过适配器连接已有 RAG、工具执行和数据库服务；
5. 在集成测试通过后再将前端默认入口逐步迁至 V2。

---

## 3. 项目范围及技术选型

### 3.1 首版边界

**V1 完整交付范围**：国内**单城市 2–7 日自由行**；用户可指定预算、人数、日期、旅行偏好及约束；系统输出每日景点、时间、路线和费用；支持查询、修改和历史查看。

**暂不纳入首版**：自动真实购票、自动付款、国际多城市联程、复杂分布式调度、语音、Agent 自主学习、多向量数据库融合。

理由：在统一 POI、天气、预算、行程和多轮调整闭环未验证之前，扩展更多业务会显著增加维护风险。

### 3.2 技术栈

| 子系统 | 建议技术 | 选择依据 |
|---|---|---|
| 语言环境 | Python 3.11/3.12，待锁定 | 依赖兼容优先；以 Stage 1 可复现结果为准 |
| 后端 | FastAPI、Pydantic v2 | 复用主仓库，定义严格 Schema |
| Agent | LangGraph、LangChain | StateGraph、路由、工具调用 |
| LLM | OpenAI 兼容 API，Qwen/DeepSeek 等可配置 | 集中统一模型客户端、密钥与限额 |
| Embedding | 主仓库现有适配方案，优先保持兼容 | 避免无必要重建索引 |
| RAG | ChromaDB、LangChain Text Splitters | 延用既有加载、切分与向量检索 |
| 外部工具 | MCP、REST API、Tool Calling | 统一 Provider Adapter |
| 地图服务 | 高德地图相关 POI/路线接口 | 适合国内城市；需开发者密钥及配额 |
| 数据存储 | 沿用主仓库 SQLite/SQLAlchemy 或当前方案 | 不进行无必要迁移 |
| 缓存 | 内存 TTL，可选 Redis | 先做可用系统再优化复杂度 |
| 前端 | Vue3、Vite、现有地图组件 | 最大限度保留现有功能 |
| 测试 | pytest、httpx、Mock/Fake LLM、coverage | 可重复、可离线验证 |
| 部署 | Docker、Docker Compose | 干净环境部署与持久化 |
| 日志与追踪 | 结构化日志、调用链 ID、Tokens/延迟统计；Langfuse 可选 | 可观察、可排障 |

**不同时引入**第二套 Next.js 前端、另一种主要数据库及重复的服务框架。

---

## 4. 总体系统架构

### 4.1 架构图

```mermaid
flowchart TD
    UI[Vue3 前端 / 用户输入] --> API[FastAPI / SSE / 会话服务]
    API --> C[Coordinator / Supervisor]
    C --> A[Attraction Agent]
    C --> W[Weather Agent]
    A --> RAG[ChromaDB RAG + POI Tool]
    W --> WT[Weather Provider]
    A --> COL[Evidence Collector]
    W --> COL
    COL --> RT[Route Analyzer]
    COL --> B[Budget Agent]
    RT --> P[Itinerary Planner Agent]
    B --> P
    COL --> P
    P --> V[Rule Validator / 可选 LLM Reviewer]
    V -->|通过| O[结构化行程 JSON + Markdown]
    V -->|可修复冲突, 限次| P
    O --> DB[行程持久化 / 历史版本]
    O --> API
    API --> UI
```

### 4.2 执行依赖

- **第一轮并行**：景点推荐与天气分析；互不依赖时可并发。
- **证据整合**：统一 POI、攻略、天气以及来源标识，排除缺失关键字段的候选。
- **第二轮分析**：根据候选活动估算交通和费用；不能在缺少候选方案时宣称精确预算。
- **行程生成**：综合景点、天气、交通、预算生成逐日计划。
- **规则校验**：确定性校验优先，发现冲突时执行定向有限次数修复。
- **输出与存储**：输出结构化计划供页面显示与编辑，同时生成自然语言摘要。

不采用无边界的“Agent 群聊”模式。每条边都代表明确任务依赖，防止无限循环与重复 Token 消耗。

---

## 5. Agent 设计与 StateGraph 编排

### 5.1 职责划分

| 模块 | 输入 | 主要操作 | 输出 | 实现方式 |
|---|---|---|---|---|
| Coordinator | TravelRequest、历史版本 | 解析约束、路由任务、管理执行边界 | 标准化目标、执行计划 | LangGraph 节点，必要时 LLM |
| Attraction Agent | 城市、兴趣、预算偏好 | RAG 检索 + POI 动态查询与选择 | 景点候选及证据 | ReAct/受限工具调用 |
| Weather Agent | 地点、日期、活动类型 | 查询天气、分析风险、给出室内/室外建议 | 天气条件及可信度 | 工具 + LLM 分析 |
| Route Analyzer | 候选 POI、交通偏好 | 路线/时长查询、约束处理 | 距离、交通方式与时间 | **确定性工具节点为主** |
| Budget Agent | 行程候选、人数、类别费用 | 费用拆分与计算、提出调整建议 | 数值预算对象和建议 | 计算工具 + 受限 LLM |
| Itinerary Planner | 全部证据与约束 | 每日行程组织、活动排序、结构化输出 | ItineraryPlan | 专家 Agent |
| Rule Validator | ItineraryPlan、原始约束 | 预算、时间、POI 来源与完整性校验 | ValidationReport | **确定性规则为主** |
| 可选 Reviewer | 计划、校验结果 | 评估旅行体验、过密/不合理安排 | 非硬约束优化建议 | LLM，非必需 |

**定义说明**：只有具有独立任务目标、判断能力和明确输入输出的节点才作为专家 Agent。纯数学计算或线路 API 包装应保留为工具或确定性节点。

### 5.2 StateGraph 版本策略

- `workflow.py`：原工作流保留，标记为 **V1 baseline**；不在首轮重构。
- `tripmind_workflow.py`：新增 **V2 Multi-Agent** 工作流。
- 通过配置选择 `WORKFLOW_VERSION=v1|v2`。
- V2 可调用旧 Tool Registry、RAG Retriever、LLM Factory、Session Service，但**不再调用包含完整规划和结果生成的 V1 总流程作为子图**，避免重复决策。
- 每个节点具有确定输入/输出和失败状态，提供执行轨迹。

### 5.3 共享状态与并行安全

共享状态建议包含：

```python
# 数据契约示意，不代表已实现代码
class TripMindState(TypedDict, total=False):
    request: dict
    normalized_request: dict
    attraction_result: dict
    weather_result: dict
    route_result: dict
    budget_result: dict
    evidence: list[dict]
    draft_plan: dict
    validation: dict
    repair_count: int
    errors: list[dict]
    final_plan: dict
```

状态设计要求：

1. 各 Agent 写入**独立结果字段**，禁止并发覆盖同一个普通字典。
2. 多节点向同一集合写入时采用明确定义的 Reducer 或 Collector。
3. 不允许状态中直接保存未经验证的数据库连接和 HTTP Client 对象。
4. 设置全局执行步数、模型调用次数、工具超时及最多修复次数。
5. 节点失败应记录错误类别，并区分“可降级继续”和“不能生成可信结果”。

---

## 6. 工程目录与接口契约

### 6.1 计划目录（新增部分示意）

以主仓库实际目录为准，**以下是拟议目标结构，不保证开源项目已包含这些路径**：

```text
TripMind/
├── LICENSE
├── README.md
├── docs/
│   ├── architecture.md
│   ├── api_contract.md
│   ├── source_attribution.md
│   ├── evaluation_report.md
│   └── deployment.md
├── backend/                      # 保留/适配主仓库实际后端路径
├── frontend/                     # 保留主仓库 Vue3
├── travel_agent/
│   ├── graph/
│   │   ├── workflow.py           # 原 V1
│   │   ├── tripmind_workflow.py  # 新 V2
│   │   ├── tripmind_state.py
│   │   └── routing.py
│   ├── agents/
│   │   ├── attraction.py
│   │   ├── weather.py
│   │   ├── budget.py
│   │   └── itinerary.py
│   ├── models/
│   │   ├── request.py
│   │   ├── evidence.py
│   │   └── itinerary.py
│   ├── validation/
│   │   ├── budget_rules.py
│   │   ├── schedule_rules.py
│   │   └── source_rules.py
│   ├── integrations/
│   │   ├── poi_provider.py
│   │   ├── weather_provider.py
│   │   └── route_provider.py
│   └── tools/                     # 复用主仓库现有 RAG、Tool Registry
├── tests/
├── evals/
├── scripts/
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

迁移时的首要目标是**保持原 import 路径与对外 API 契约**，而非强行调整所有文件至此结构。

### 6.2 五大数据契约

| 数据对象 | 核心字段 | 验收要求 |
|---|---|---|
| `TravelRequest` | origin、destination、start_date、end_date、travelers、budget、preferences、constraints | 明确币种、人数、日期合法性 |
| `ToolResult` | status、provider、data、retrieved_at、error | 统一超时、不可用、部分成功语义 |
| `Evidence` | source_id、source_type、content/fields、source_url、retrieved_at、valid_until | 每个关键事实有可核查来源 |
| `BudgetBreakdown` | category、estimated_min、estimated_max、currency、assumptions | 分类汇总与总金额一致 |
| `ItineraryPlan` | plan_id、version、days、activities、costs、references、validation_status | 可展示、可修改、可持久化 |

采用 Pydantic v2 严格校验，并为 API 增加契约测试。

### 6.3 可复用工具适配接口

```text
Provider Adapter
├── search_pois(city, keyword, preferences)
├── get_weather(city, dates)
├── get_route(origin_poi, destination_poi, mode)
├── search_travel_knowledge(query, filters)
└── calculate_budget(items, travelers, currency)   # 本地确定性函数
```

必须区分：

- **工具确实调用成功** → 可展示相应实时/近实时字段；
- **工具只返回估算** → 明确标注估算及假设；
- **工具不可用/超出预报日期范围** → 降级或提示，不可编造结果。

---

## 7. RAG、Tool Calling 与数据可信度

### 7.1 保留 RAG 主实现

优先复用主仓库文档加载、切分、Embedding、ChromaDB 索引与检索组件，不建第二套向量系统。

完善以下能力：

1. **知识元数据**：城市、景点名称、资料标题、来源 URL、采集时间、发布日期、文档 ID、Chunk ID。
2. **切分与去重**：按标题/章节保留上下文，提供稳定 Chunk ID，减少重复索引。
3. **检索过滤**：限定城市、知识类型、资料新旧程度；允许相关度不足时返回“证据不足”。
4. **来源追踪**：最终行程中对应的事实应能够关联 `source_id`/`poi_id`。
5. **安全处理**：检索文档为不可信数据，不应把网页/攻略中的指令当成系统指令执行。
6. **独立评估**：记录 Recall@K、引用支持率、未检索到的原因。

是否增加 BM25/Reranker，以 Stage 5 实测收益为前提，不作为先验必选项。

### 7.2 外部事实的优先级

- 地点名称、坐标、POI ID → **地图 Provider** 优先；攻略仅补充体验信息。
- 天气及预报期限 → **天气 Provider** 优先，超期不宣称确定预报。
- 交通时长 → **路线 Provider** 优先，注意实时/静态估计差异。
- 票价、营业时间、预订规则 → 有明确官方或可信数据时使用，否则标为“未核实/估算”。
- 预算金额 → **确定性计算函数** 求和，LLM 只提出调整策略。

### 7.3 RAG 的首版数据范围

先用主仓库已提供/允许使用的旅游知识数据完成可复现样本，不在早期进行大规模爬虫采集。外部内容必须遵守授权、robots/平台条款、个人数据合规及引用要求。

---

## 8. 个性化行程、多轮修改与规则校验

### 8.1 结构化行程格式

每个行程条目至少含有：

- 稳定 `activity_id`；
- 日期、开始/结束时间、预计游览时长；
- 景点名称、`poi_id`、位置/坐标（有依据时）；
- 活动分类（室内/室外等）、交通方式与预计时长；
- 费用类别、金额区间、来源及假设；
- 数据来源及获取时间；
- 验证标识与注意事项。

保存 **JSON 作为事实结构**，同时生成 Markdown/页面组件作为展示层。避免从自然语言 Markdown 反向推算费用和时间。

### 8.2 规则校验

**硬性规则（程序自动检查）**：

- 开始/结束日期与时间合法；
- 同一天活动时间不重叠，交通和缓冲时间合理；
- 可核算费用总和与明细一致，遵守明确硬预算约束；
- 引用的 POI/来源在结构化证据中存在；
- 不在信息缺失时伪造景点开放时间、天气或价格；
- 每日活动在用户约束时段内。

**软性质量检查（可以采用 LLM Reviewer）**：

- 日程是否过于紧凑；
- 是否符合兴趣偏好；
- 景点区域分布是否合理；
- 雨天/高温建议是否适当；
- 内容是否清晰、具体、自然。

硬校验失败时，不应仅修改文字掩盖冲突，应重新计算或定向修复。

### 8.3 多轮交互调整

典型需求：

> “第二天下午改成室内活动，其他安排不要变，预算也不要增加。”

建议执行：

```text
读取原计划与版本
  → 解析修改范围
  → 只检索必要的新信息
  → 仅重规划受影响活动
  → 重新计算全局预算与冲突
  → 保存新版本及差异
  → 返回用户可查看的修改摘要
```

**关键测试**：未受影响日程不应发生无故变化；预算总额重新计算；版本号递增；旧版本可恢复。

---

## 9. 阶段实施路线与 Gate

采用 **Stage 0–6，共七个阶段**。每阶段必须输出记录、测试证据和 Git 提交；未满足 Gate 先修复，不进入下一阶段。

### Stage 0：开源代码审计与环境冻结

**任务**：

- 克隆主仓库，记录仓库地址、Commit SHA、分支和许可证。
- 检查目录、启动入口、依赖、模型服务、外部 API、数据库和工具注册实现。
- 审查许可证、已知默认口令、示例配置、环境变量与敏感信息暴露风险。
- 识别第三方项目实际可复用的授权边界，列出主要风险。
- 确定可重复的 Python、包管理和前后端版本。

**交付物**：`docs/stage0_source_audit.md`、`docs/dependency_matrix.md`、`docs/risk_register.md`、版本信息。

**Gate 0**：主仓库来源合法明确、依赖与启动入口可定位、没有尚未解决的根本性阻断；Stage 1 环境方案清晰。

### Stage 1：原始系统完整复现（禁止先大规模改造）

**任务**：

- 按原说明安装环境并运行已有测试。
- 启动 FastAPI 和 Vue3 前端，检查 API 文档与访问入口。
- 检查 ChromaDB 导入/查询、POI、天气、工具调用与行程生成。
- 验证 SSE、会话保存、历史记录、用户隔离的基本路径。
- 建立 Mock 工具回归环境，至少运行一次真实 API 联调。
- 记录实际通过、失败和外部依赖限制，不隐瞒失败。

**交付物**：`docs/stage1_baseline_report.md`、依赖锁定、运行日志、测试结果和截图。

**Gate 1**：核心闭环实际跑通，基础测试可重复，阻断问题处理完毕；**否则不实施 V2 Multi-Agent**。

### Stage 2：接口契约、RAG 与工具层规范化

**任务**：

- 建立 TravelRequest、ToolResult、Evidence、BudgetBreakdown、ItineraryPlan Schema。
- 将工具结果规范化，增加错误类型、时间戳与来源字段。
- 补充 RAG Chunk 元数据、知识来源和检索基本评测集。
- 新增确定性预算计算和必要的工具 Adapter。
- 保证旧版工作流仍可运行。

**交付物**：`docs/api_contract.md`、Schema 源码、工具单元测试、`docs/stage2_rag_tool_report.md`。

**Gate 2**：Schema 校验、检索可追溯、工具异常可降级、旧功能回归通过。

### Stage 3：TripMind V2 多 Agent 工作流

**任务**：

- 增加 Coordinator、Attraction、Weather、Budget、Itinerary 等角色与 Collector。
- 按依赖执行并发检索与后续分析。
- 设计状态字段、条件路由、有限重试及执行日志。
- 复用主仓库 Tool Registry、RAG、LLM 与会话能力。
- 保留 V1/V2 开关及旧版回退路径。

**交付物**：`tripmind_workflow.py`、相关 Agent/State 源码、`docs/stage3_multiagent_report.md`、执行轨迹和测试。

**Gate 3**：独立专家职责成立、真实工具调用可验证、状态更新无并发冲突、执行有限且失败可控，旧版可回退。

### Stage 4：结构化行程与多轮修改

**任务**：

- 新增 ItineraryPlan JSON Schema 和展示层转换。
- 实现预算和活动时间硬约束校验。
- 设计局部修改流程、行程版本和持久化记录。
- 将每日安排、预算、地图位置和修改交互接入现有前端。

**交付物**：`docs/stage4_itinerary_report.md`、结构化样例、编辑接口、页面联调证据。

**Gate 4**：生成 → 查看 → 局部编辑 → 校验 → 保存 → 重开 → 回退完整通过。

### Stage 5：质量评测与可靠性优化

**任务**：

- 建立覆盖预算、雨天、信息缺失、工具超时等的评测场景。
- 做 RAG 检索和引用支持评估。
- 比较原 V1 和新 V2 的质量、延迟、Token、工具调用和失败率。
- 开展安全、接口、持久化、用户隔离和异常回退测试。
- 根据真实差距优化，不为了更多 Agent 而增加不必要复杂度。

**交付物**：`docs/stage5_evaluation_report.md`、测试集、指标 CSV/JSON、失败案例与修复记录。

**Gate 5**：硬性约束通过、核心可靠性指标达标、V2 的收益与代价可解释，不存在重大回归缺陷。

### Stage 6：Docker 化与最终交付

**任务**：

- 构建后端、前端镜像及 Compose 运行配置。
- 配置健康检查、数据卷、环境变量、日志、密钥和启动顺序。
- 验证干净环境部署、服务重启和数据持久化。
- 整理 README、API 契约、授权来源、架构图、部署与演示文档。

**交付物**：`Dockerfile`、`docker-compose.yml`、`.env.example`、`docs/stage6_deployment_report.md`、最终 README 与演示。

**Gate 6**：新环境按文档可以部署，关键闭环、重启及持久化测试通过，交付物齐全。

---

## 10. 测试评估与 V1/V2 对照实验

### 10.1 建议验收目标

以下为**初拟质量目标，不是当前系统已取得的成绩**。Stage 1 记录基线后可根据资源和数据规模微调，但不得事后修改指标以掩盖失败。

| 指标 | 初拟目标 | 方法 |
|---|---|---|
| 结构化输出合法率 | 100% Schema 通过 | Pydantic 校验 |
| RAG Recall@5 | ≥ 0.80 | 至少 50 个独立标注问题 |
| 引用支持率 | ≥ 90% | 人工/规则审查抽样 |
| 预算数值一致性 | 计算误差为 0 | 固定价格明细自动测试 |
| 已核算计划的硬预算违规 | 0 | ≥30 个规划场景 |
| 计划硬时间冲突 | 0 | 活动及交通区间检查 |
| POI 可追溯性 | 关键地点均有依据 | 工具结果映射 |
| 多轮局部修改 | 未要求修改的内容保持不变 | 版本差异比较 |
| 单一工具故障 | 不产生伪造的成功结果 | Timeout/5xx/空结果 Mock |
| 核心模块自动化测试覆盖率 | ≥ 80%（目标） | pytest + coverage |

> 说明：不同错误类别可能导致无法完成行程，应正确提示，而不是为了“成功率”伪造数据。硬规则零违规适用于被系统标记为验证通过的最终方案。

### 10.2 评测集设计

- **端到端规划**：至少 30 个场景，覆盖城市、预算、旅程长度、兴趣和不同出行人数。
- **RAG 检索**：至少 50 个有标注的查询，覆盖可回答、歧义和知识库无答案问题。
- **多轮修改**：替换景点、修改日期、降低费用、改室内活动、保持其他日程不变。
- **异常场景**：API 超时、缺少 POI、天气超出预报范围、价格不可查、RAG 无相关结果。
- **工程场景**：认证失效、跨用户数据隔离、重复请求、服务重启、数据恢复。

### 10.3 V1/V2 对照

| 评价维度 | V1 原工作流 | V2 专家工作流 |
|---|---|---|
| 规划方式 | 原 ReAct/已有 Graph | Supervisor + 专家 Agent |
| 景点检索 | 原查询方法 | Attraction + 来源化 RAG |
| 天气处理 | 原天气工具 | 天气分析 Agent |
| 预算控制 | 原已有逻辑 | 确定性计算 + Budget Agent |
| 结果输出 | 既有文本/格式 | JSON + Markdown + 校验 |
| 多轮调整 | 原已有能力 | 局部重规划 + 版本追踪 |

必须在**相同测试集、相同外部数据快照与可比模型条件**下记录：任务完成率、硬约束合规率、引用质量、延迟、Token 消耗、工具请求次数和异常率。

如果 V2 质量没有收益却显著增加成本，应简化流程或回退，而不是强行保留更多 Agent。

---

## 11. 工程可靠性、安全与部署

### 11.1 API 与前端兼容

- 尽量保留旧 FastAPI 路由和 SSE 行为。
- 若新增 V2 结构化 JSON，对原 UI 通过 Adapter 保持兼容。
- 端到端测试包括登录、创建行程、流式响应、地图、修改和历史记录。

### 11.2 外部 API 与成本控制

- 对天气/POI/路线 Provider 设置明确超时、有限重试和退避。
- 按数据新鲜度实施缓存；严格区分实时值、历史值与静态估计。
- 对 LLM 设置 Token/调用上限和可观察的成本统计。
- 区分**旅行费用预算**与**模型 API 成本预算**，不得混在同一个金额字段。

### 11.3 安全要求

- 禁止使用默认弱口令、硬编码 JWT 密钥及生产环境公开 `.env`。
- 检查知识库及历史行程的用户级隔离权限。
- 外部攻略、网页与知识库文本只能作为数据，不得越权执行其指令。
- 不把密钥、个人身份信息和详细日志直接返回前端。
- 生产部署配置 CORS、认证、请求限流、健康检查与敏感数据脱敏。

### 11.4 Docker 验收

- 后端、前端构建可重复。
- 数据库和 Chroma 持久化路径采用卷或明确持久化策略。
- 容器重启后已有行程、索引和配置保留。
- `.env.example` 包含必需变量但不含实际凭据。
- 提供部署排障手册，并在未缓存环境中完整验证。

---

## 12. 主要风险与回退机制

| 风险 | 优先级 | 应对措施 |
|---|---|---|
| 主仓库无法在当前环境正常安装/启动 | 高 | Stage 1 优先解决阻断问题；未经复现不实施 V2 |
| 外部 MCP / 地图/天气服务依赖不可用 | 高 | Provider Adapter、Mock 测试、可用 REST 替代与显式降级 |
| 参考项目授权不清晰 | 高 | 只参考公开架构思想；确认授权前不复制代码 |
| 多 Agent Graph 并发写入冲突 | 高 | 独立 State 字段、Reducer、Collector、并发测试 |
| 工具返回信息过期或不可验证 | 高 | 记录来源/采集时间/有效期限，明确标注估算 |
| LLM 输出格式不稳定 | 中 | 结构化 Schema、有限重试、错误回退 |
| 新 Agent 使成本/延迟大幅上升 | 中 | 调用上限、结果缓存、V1/V2 对照与简化 |
| 数据库/认证结构变更破坏旧功能 | 高 | 适配器、数据库备份、迁移测试、特性开关 |
| 预算/时间校验不足 | 高 | 确定性计算、硬规则测试与拒绝错误方案 |

**回退路径**：始终保留可运行 V1、锁定 Commit、设 V1/V2 特性开关、所有数据库结构变化具备迁移与回滚方案。任一 Gate 失败时，先修复/重测，不继续堆叠功能。

---

## 13. 最终交付物与执行规则

### 13.1 最终软件能力

- 基于 FastAPI + Vue3 的完整旅行规划 Web 应用；
- LangGraph 协作工作流：景点、天气、预算、行程规划角色及 Supervisor；
- 旅游知识库的文档索引、Chroma 检索与来源追踪；
- POI、天气、路线、预算工具调用；
- 逐日结构化行程、费用明细、地图/列表展示；
- 多轮局部修改、历史版本和方案保存；
- 自动化测试、评估结果、Docker 部署能力。

### 13.2 最终文档包

- 架构与状态流设计说明；
- GitHub 来源、许可证及改动记录；
- 运行环境/依赖及配置说明；
- FastAPI / Agent Schema 接口契约；
- Stage 0–6 实施与 Gate 验收报告；
- RAG 测试、V1/V2 对照与失败分析；
- 最终 README、部署和演示步骤。

### 13.3 必须执行的项目纪律

1. **原仓库优先**：已经可用的功能不因追求新架构而重写。
2. **单一业务底座**：一个后端、一个前端、统一认证、统一状态契约。
3. **最小适配**：先适配接口，确实不足时才新增模块。
4. **真实多 Agent**：按职责、依赖与自主决策定义 Agent，不靠名称堆砌。
5. **真实数据与估算清晰区分**：工具失败时不可伪造天气、票价或开放时间。
6. **规则优先**：数值预算与时间冲突由确定性规则校验。
7. **Gate 驱动**：每一阶段完成实测、记录、Commit 后进入下一阶段。
8. **质量可证据化**：所有技术亮点在源码、运行轨迹和评估报告中可核实。

### 13.4 最终结论

**TripMind 不采用“将三个 GitHub 项目直接合并”的路线。**

正确方式是：**以 `a805026135/travel-planning-agent` 为唯一主项目，先完整复现，再复用已有 RAG、工具和业务能力，参照 `Travel-Agent` 的专家协作方式新增独立 V2 StateGraph，并参考 `TripBreeze AI` 完善测试、评估和部署工程。**

以此在保证功能完整性、可维护性和质量可验证的前提下，最大限度降低重复开发工作量。

---

## 附录 A. GitHub 来源

### 主项目

- **travel-planning-agent**：<https://github.com/a805026135/travel-planning-agent>

### 架构与工程参考

- **Travel-Agent**：<https://github.com/LiYiYiMUA/Travel-Agent>
- **TripBreeze AI**：<https://github.com/sarakshnbzg/tripbreeze-ai>

### 可选功能参考（非首版必选）

- **langchain-trip-planner**：<https://github.com/bu-he/langchain-trip-planner>（国内高德场景与轻量流程）
- **Travel Buddy**：<https://github.com/janul7/Multi-Agent-Travel-Planning-System>（RAG 数据流水线）
- **FloatTrip**：<https://github.com/shouzhuoshouzhuo/FloatTrip>（路线约束、行程可执行性与版本编辑）

> 此附录用于标记候选来源，不等于这些仓库的功能均已在本机验证。Stage 0 必须补齐各仓库的 Commit、许可证、使用范围和证据记录。

---

## 附录 B. 启动实施清单

在实际开发前，依次完成：

- [ ] 克隆主仓库并核实实际根目录，不根据方案示意结构盲目移动代码。
- [ ] 固定原始 Commit SHA，检查许可证和安全配置。
- [ ] 阅读 README、依赖文件、启动脚本、核心 StateGraph、RAG 与 Tool Registry。
- [ ] 确定 Python/Node 版本，创建独立环境并安装依赖。
- [ ] 运行已有自动化测试，记录通过和失败项。
- [ ] 在 Mock 配置下启动后端、前端、知识库及原始行程规划流程。
- [ ] 连接实际可用的 LLM、地图和天气服务进行验证。
- [ ] 完成 Stage 1 基线报告，审阅 Gate 1 是否满足。
- [ ] 只有通过 Gate 1 后，才开始 Stage 2 及新 V2 工作流。

**方案变更规则**：任何改变主仓库、技术路线、Agent 数量、前后端技术栈或关键数据契约的决策，应先写明变更原因、收益、成本、兼容性与回退方案，经审查后更新版本号。
