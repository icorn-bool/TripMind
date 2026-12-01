# TripMind 智能旅行规划系统

## 0. 文档说明与阅读导航

| 项目 | 内容 |
|---|---|
| 文档名称 | 详细技术设计与源码导读 |
| 文档版本 | 1.1 |
| 编写日期 | 2026-10-27；Docker 更新 2026-11-27，Asia/Shanghai |
| 对应代码 | 当前本地工程交付版 V1.2，默认使用 V2 结构化工作流 |
| 适用对象 | 项目开发者、维护者、技术面试与项目答辩准备者 |
| 编写依据 | 当前源码、数据契约、建表语句及已保存的测试和真实调用报告 |
| 阅读形式 | Markdown 源文件；配套 HTML 内嵌全部结构图，可离线阅读 |

本文围绕“请求如何进入系统、事实如何取得、模型如何推理、规则如何约束、结果如何保存和修改”组织内容。架构图与流程图对应当前实现；后续扩展单独列出。

源码路径约定：

```text
R = E:/AI-Agent/TripMind
S = R/repos/travel-planning-agent/aggentic_RAG
```

后文 `S/travel_agent/tripmind/workflow.py` 表示实际源码位置，不是建议新建的目录。

建议按以下顺序阅读：

1. **理解全局：** 第 1—4 章，建立业务范围、分层与完整请求链路。
2. **理解核心：** 第 5—12 章，掌握数据结构、多专家协作、工具、RAG、费用和时间约束。
3. **理解工程：** 第 13—18 章，掌握编辑、数据库、接口、前端、权限与配置。
4. **理解验证与维护：** 第 19—23 章，了解测试证据、排障、设计取舍与源码阅读路线。

当前状态：2026-11-27 已完成本机 Docker 构建、真实模型/地图闭环、重启/重新创建和独立卷恢复；独立人工旅行质量评价尚未完成。第 19 章对照指标沿用已明确日期的既有评测，本轮容器验收单独记录。凭据、用户数据库和用户真实行程不包含在文档包内。

## 1. 项目目标与业务范围

### 1.1 项目解决的问题

用户输入目的地、日期、人数、预算和兴趣后，系统将分散的攻略、景点、天气及路线信息组织为每日计划。输出同时包含可展示的数据结构、费用假设、事实来源和程序校验结果，便于继续修改与保存。

一次完整业务闭环为：

```text
填写需求 → 生成任务 → 查询事实与攻略 → 专家协作 → 结构化排程
→ 规则校验 → 保存版本 → 页面展示 → 局部修改或整体调整 → 保存新版本
```

### 1.2 首版能力范围

| 维度 | 当前范围 | 设计影响 |
|---|---|---|
| 目的地 | 单个国内城市 | 不进行跨城市住宿与城际交通优化 |
| 日期 | 包含首尾共 2—7 天 | 限制规划规模、工具消耗及上下文大小 |
| 人数 | 1—20 人 | 预算表示所有旅行者的总预算 |
| 每日活动 | 1—3 项 | 最大活动数 21 项；景点在整个计划内不重复 |
| 交通方式 | walking、driving、transit | 查询对应高德路线，不将步行结果冒充驾车或公交 |
| 住宿 | 可选择纳入估算 | 当前不搜索真实酒店或执行预订 |
| 室内要求 | 支持全程室内或替换某项为室内活动 | 室内识别采用场馆名称规则，详见第 8 章 |
| 修改 | 单项景点替换、整体改期、预算及住宿调整 | 不支持一次指令任意重写全部行程结构 |
| 保存 | 当前版本、历史快照、恢复与 JSON 导出 | 不提供公开分享和多人协同编辑 |

### 1.3 输出的可信度分层

| 信息类别 | 生成依据 | 应如何理解 |
|---|---|---|
| 景点 ID、名称、坐标 | 高德 POI 返回值 | 可与工具返回字段核对 |
| 相邻景点路线距离与时长 | 高德路线接口 | 查询时估计，不是未来实际到达时间保证 |
| 具体日期天气 | 高德实际返回的日期预报 | 未返回的日期明确标为不可用 |
| 攻略建议 | 本地文档检索 | 提供知识背景，不代替实时核实 |
| 费用区间 | 程序中的规划假设 | 不是门票、酒店或餐饮实时报价 |
| 排程理由与取舍建议 | DeepSeek 基于证据生成 | 仍需结合来源和实际出行条件判断 |
| 校验通过 | 当前程序规则全部满足 | 不等同于景点已营业、预约成功或实际支出必然达标 |

## 2. 总体架构与技术选型

### 2.1 分层结构

![系统分层与外部依赖](technical-guide/diagrams/01-architecture.svg)

系统采用单后端进程承载业务的模块化设计。四类职责相互分离：

1. **接入与交互：** Vue 负责输入、进度和展示；FastAPI 负责鉴权、任务、接口及响应。
2. **规划与规则：** LangGraph 协调节点；领域模块负责契约、预算、时间校验与编辑。
3. **模型与事实：** DeepSeek 提供语义判断；高德提供地图事实；本地攻略提供背景知识。
4. **持久化：** SQLite 保存账号和行程版本，Chroma 保存文档向量，文件缓存保存模型。

生成函数返回计划后，由 API 任务层调用存储层。LangGraph 中的校验节点本身不写数据库。

### 2.2 技术栈及职责

| 技术 | 实际用途 | 选型理由与约束 |
|---|---|---|
| Python 3.12 | 主后端与工程脚本 | 模型、向量检索及异步服务生态统一 |
| FastAPI | REST API、依赖鉴权、SSE | 与 Pydantic 契约集成，提供 OpenAPI 文档 |
| LangGraph | StateGraph 编排 | 显式表达并行、汇合、条件分支和修复回路 |
| LangChain | 模型客户端、消息、结构输出、检索适配 | 统一调用接口；不替代业务规则 |
| DeepSeek 兼容 API | 四类规划专家与编辑意图解析 | 当前模型由本地配置指定，不写死在每个节点中 |
| Pydantic | 输入、输出及内部数据对象 | 字段约束、类型解析、拒绝额外字段 |
| Chroma | 本地向量库 | 适合当前小规模知识库和本地部署 |
| BGE / FastEmbed | 中文本地 Embedding | CPU 推理，不需要单独购买 Embedding API |
| SQLite | 用户、版本和配置等业务数据 | 部署简单；写入串行，不适合直接横向扩容 |
| Vue 3 / JavaScript / Vite | SPA、组件与构建 | 当前前端使用 JavaScript，不是 TypeScript 项目 |
| SSE / fetch | 单向任务进度推送 | 无需双向长连接；可带 Authorization 请求头 |
| pytest / coverage | 后端回归与核心包语句覆盖 | 单元、接口、故障场景分别验证 |

精确依赖由 `R/requirements/main-py312.lock` 和前端 `package-lock.json` 约束。本文不把依赖解析、安装、构建和业务验收视作同一状态。

### 2.3 三种数据存储的区别

- **SQLite：** 保存“谁拥有哪一个计划、当前版本是多少、历史版本包含什么”。
- **Chroma：** 保存“攻略片段的向量与元数据”，用于相似文档检索。
- **内存 Job：** 保存“当前有哪些生成任务、它们产生了哪些 SSE 事件”。

Chroma 不承担版本管理；SQLite 当前不保存未完成任务的执行位置；内存事件列表不能提供重启续跑。

## 3. 目录结构与模块职责

### 3.1 工程根目录

```text
TripMind/
├─ README.md                     项目入口与运行说明
├─ .env                          本地业务凭据；不提交
├─ .env.example                  配置字段模板
├─ repos.lock.json               源码版本锁
├─ repos/
│  ├─ travel-planning-agent/
│  │  └─ aggentic_RAG/            主业务代码 S
│  ├─ Travel-Agent/               独立参考服务，不参与主业务调用链
│  └─ tripbreeze-ai/              独立参考服务，不参与主业务调用链
├─ scripts/                      安装、启停、构建、备份、评测
├─ requirements/                 Windows 与 Linux 依赖锁
├─ patches/                      可重放的源码变更
├─ deploy/                       Dockerfile、Compose、容器入口
├─ evals/                        规则场景、检索数据和对照结果
├─ docs/                         设计、契约、验收及本文
├─ runtime/                      隔离环境、模型、进程状态和备份
├─ logs/                         本地日志
└─ output/                       文档包与浏览器截图
```

主业务运行不要求同时启动另外两个服务，也不依赖它们的 PostgreSQL 或 Redis。

### 3.2 主业务代码

```text
aggentic_RAG/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 应用工厂、中间件、路由、SPA 托管
│  │  ├─ auth.py                 口令散列、JWT、管理员判断
│  │  ├─ database.py             SQLite 连接与既有表初始化
│  │  ├─ routers/tripmind.py     V2 任务、SSE、计划与版本 API
│  │  ├─ routers/auth.py         注册、登录、身份依赖
│  │  └─ services/
│  │     ├─ model_config_service.py 统一模型客户端与缓存
│  │     └─ cost_tracker.py      调用归属与成本估算记录
│  ├─ tests/                    主后端自动化测试
│  └─ data/app.db               本地业务数据库
├─ travel_agent/
│  ├─ tripmind/
│  │  ├─ models.py             领域契约与修改请求
│  │  ├─ workflow.py           V2 图、专家提示、结构修复、排程
│  │  ├─ providers.py          POI、天气、路线和攻略证据边界
│  │  ├─ validation.py         费用计算和硬规则
│  │  ├─ editing.py            自然语言意图与单活动替换
│  │  ├─ adjustments.py        整体改期、预算及住宿调整
│  │  ├─ storage.py            所有者隔离、快照与版本事务
│  │  └─ rag_metadata.py       攻略来源、城市和日期元数据
│  ├─ tools/
│  │  ├─ amap_adapter.py       高德 REST 适配与 HTTP 重试
│  │  ├─ embeddings.py         本地/远程 Embedding 工厂
│  │  ├─ rag_tool.py           文档加载、切分与 Chroma 管理
│  │  └─ mcp_tools.py          MCP 工具兼容入口
│  ├─ config/settings.py       运行配置与索引命名
│  └─ graph/workflow.py        保留的 V1 文本规划流程
├─ frontend/
│  ├─ src/views/TripMindView.vue  V2 结构化工作台
│  ├─ src/views/SessionsView.vue 统一历史入口
│  ├─ src/components/TravelMap.vue 地图展示
│  ├─ src/composables/useAuth.js  登录状态
│  ├─ src/services/api.js       普通 HTTP 请求
│  ├─ src/router/index.js       页面路由
│  └─ dist/                    生产构建产物
└─ data/                       攻略、向量索引等本地数据
```

### 3.3 依赖方向

| 上层模块 | 依赖模块 | 约束 |
|---|---|---|
| TripMindView | API、鉴权状态、地图组件 | 不直接访问数据库或 DeepSeek Key |
| routers/tripmind | generate、modify、adjust、Store | 处理 HTTP 和用户身份，不实现排程细节 |
| workflow | models、Providers、estimate_budget、validate_plan | 编排图和领域逻辑，不直接写业务数据库 |
| Providers | AmapRestAdapter、RAG 实例 | 将外部返回整理为可信候选和 Evidence |
| editing / adjustments | models、Providers、validation | 返回候选新计划，不直接提交版本 |
| Store | models、validation、database | 保存前再次检查，事务内核对所有者与版本 |

`models.py` 和 `validation.py` 是理解核心行为的基础。图节点、编辑和存储共用同一套契约与规则，减少“生成能通过、修改却采用另一种预算算法”的不一致。

## 4. 一次生成请求的完整链路

### 4.1 请求与结果时序

![一次生成请求的关键时序](technical-guide/diagrams/02-request-flow.svg)

1. 前端整理表单：人数和活动数转为整数，预算转为十进制字符串，兴趣拆分为数组。
2. `POST /api/tripmind/jobs` 验证 JWT、TravelRequest 和提交限额。
3. 服务创建 Job 与异步任务，立即返回 `202 {job_id}`。
4. 前端携带同一 JWT 连接任务 SSE；后台等待并发名额。
5. `generate()` 创建当前请求独立的 Providers 和 LLM，执行 V2 图。
6. 图节点在开始、完成时写入进度事件，并累计执行轨迹。
7. 图结束后，`generate()` 检查最终校验结果；不通过则抛出业务错误。
8. `Store.create()` 再次校验，事务保存版本 1。
9. 事务成功后写入 complete 事件，前端展示计划并刷新历史和版本列表。

### 4.2 为什么使用“提交任务 + 订阅事件”

生成涉及网络请求与多次模型推理。若 HTTP POST 一直等待最终结果，用户无法区分仍在执行、网络中断或已经失败。当前协议将“取得任务标识”和“接收执行事件”分开，支持进度展示及进程存活期间的事件重放。

SSE 断开不会主动取消后台作业。用户可重新连接；如果结果已保存，也可从计划列表读取。重新连接能力不等于浏览器刷新后自动找回未完成任务，后者尚未实现。

### 4.3 任务调度与容量

| 限制 | 当前值 | 代码位置与含义 |
|---|---:|---|
| 同时执行生成 | 4 | Jobs.limit 的 asyncio.Semaphore |
| 全局未完成任务 | 12 | 包含正在等待名额的任务 |
| 每用户未完成任务 | 2 | 防止单个用户占满执行与排队空间 |
| 每用户提交频率 | 5 分钟最多 10 次 | 按内存记录统计 |
| 已结束任务保留窗口 | 创建后约 30 分钟 | 新提交时清理过期已结束记录；不是常驻定时清理器 |
| 单次图执行时限 | 180 秒 | 取得生成执行名额后，对 graph.ainvoke 应用超时 |

等待全局并发名额的时间不包含在 `generate()` 的 180 秒计时内。这些限额只约束生成 Job；同步修改接口不自动共享同一套任务队列限额。

## 5. 核心数据契约

### 5.1 领域对象关系

![结构化计划的对象组合](technical-guide/diagrams/03-domain-model.svg)

所有领域对象继承统一 Model：

```python
model_config = ConfigDict(extra="forbid", validate_assignment=True)
```

`extra="forbid"` 拒绝未声明字段；`validate_assignment=True` 在字段赋值时执行类型与字段约束。跨对象的业务一致性仍由 `validate_plan()` 负责，不能仅靠模型类型自动保证。

### 5.2 TravelRequest

| 字段 | 类型与默认 | 主要约束 |
|---|---|---|
| destination | str，必填 | 去首尾空白；声明长度 2—30；禁止多目的地分隔符 |
| origin | str，默认空 | 可记录出发地；当前不据此规划往返大交通 |
| start_date / end_date | date，必填 | 首尾包含在内，共 2—7 天 |
| travelers | int，默认 1 | strict=True；1—20；不接受字符串或小数冒充整数 |
| budget | Decimal，必填 | 大于 0，不超过 1,000,000，最多两位小数 |
| currency | Literal["CNY"] | 只支持人民币 |
| preferences | list[str] | 最多 10 项；每项非空、最多 50 字，去空白并去重 |
| transport | walking / driving / transit | 默认 walking |
| needs_lodging | bool，默认 true | 是否把住宿纳入费用估算 |
| indoor_only | bool，默认 false | 是否只选规则识别出的室内场馆 |
| daily_start / daily_end | time，默认 09:00 / 18:00 | 使用本地时间、无时区、秒为 0；结束晚于开始 |
| activities_per_day | int，默认 2 | strict=True；1—3 |

“国内单城市”是业务范围。输入校验主要拒绝分隔符，实际候选还需通过 Provider 城市匹配；当前没有完整行政区标准库验证。日期类型校验也不等同于“必须从明天开始”：当前没有统一拒绝历史开始日期的规则。

### 5.3 ItineraryPlan

| 字段 | 作用 |
|---|---|
| plan_id | UUID；整个版本链共用同一标识 |
| version | 从 1 开始的版本号 |
| workflow_version | 固定为 v2 |
| request | 生成或调整后的完整请求快照 |
| days | 逐日活动、相邻交通、天气与说明 |
| costs | 分类费用区间、汇总、假设和建议 |
| references | POI、天气、路线、攻略证据集合 |
| validation | passed、issues、warnings |
| created_at | 当前快照时间，默认 UTC |
| change_summary | 首次生成、活动修改、整体调整或恢复说明 |
| trace | 节点耗时、修复信息和调用统计 |

### 5.4 事实与证据

`ToolResult` 表示工具边界的统一结果，具有 status、provider、data、retrieved_at、source_url 和 error。status 可为 ok、partial、unavailable、error；当前高德封装主要产生 ok、unavailable 或调用上限错误。

`Evidence` 表示可被计划引用的具体来源，source_type 为 poi、weather、route、local_guide。活动和路线通过 source_id 关联证据，而不是仅展示一个笼统的“来自高德”标签。

`valid_until` 是可选字段，当前未对所有证据执行统一 TTL 失效策略。历史版本中的来源时间用于判断快照年代，不代表读取时重新验证了外部事实。

### 5.5 时间与金额序列化

- 请求日期使用 `YYYY-MM-DD`。
- 输入每日时间使用 `HH:MM`；JSON 输出也可能为 Pydantic 的 `HH:MM:SS`，当前有效值的秒为 00，前端截取前五位展示。
- 证据采集时间和快照时间包含时区，默认 UTC；前端按浏览器本地时区展示。
- Decimal 在 JSON 中序列化为字符串，如 `"680"` 或 `"680.00"`。客户端不应要求固定两位显示才能解析；显示格式与精确计算分开。

## 6. 多专家工作流与状态设计

### 6.1 实际执行图

![V2 StateGraph 的实际拓扑](technical-guide/diagrams/04-stategraph.svg)

两次汇合分别使用多前驱边：先等待 attraction 与 weather，再等待 route 与 budget。V2 是独立图，不把完整 V1 规划流作为一个子节点调用。

### 6.2 节点职责与读写状态

| 节点 | 类型 | 主要输入 | 主要输出 |
|---|---|---|---|
| coordinator | 程序 | request | 标准化请求、plan_id、repair_count=0；预算不可行时提前终止 |
| attraction | LLM + Provider | request、真实 POI、检索攻略 | 选中 POI、选择理由、对应证据 |
| weather | LLM + Provider | request、真实日期预报 | 预报映射、建议、不可用说明与证据 |
| collector | 程序 | 两个专家分支结果 | 按 source_id 去重后的 evidence |
| route | 程序 + Provider | 已选景点、请求交通方式 | 按日分组、相邻交通、补充路线证据 |
| budget | 程序 + LLM | request、活动总数 | 程序费用区间、模型文字建议或明确的降级说明 |
| planner | LLM + 程序 | 顺序、路线、费用、天气建议、旧校验问题 | 排程候选、时间调整说明、draft_errors |
| validator | 程序 | 候选计划和 draft_errors | 校验结果、更新后的计划与修复次数 |

四类生成专家是 attraction、weather、budget、planner。editor 是修改阶段的意图解析角色。coordinator、collector、route、validator 具有必要职责，但没有独立 LLM 判断，不按“节点数”等同统计 Agent 数量。

### 6.3 State 字段

| 字段 | 含义与更新策略 |
|---|---|
| request / plan_id | 请求与计划身份 |
| attraction_result | 景点分支独占写入 |
| weather_result | 天气分支独占写入 |
| evidence | collector 汇总，随后 route 补入路线证据 |
| route_result | 路线分支独占写入 |
| budget_result / budget_advice_status | 费用分支独占写入 |
| plan | planner 生成、validator 写回带校验的候选 |
| draft_errors | 模型改变已验证日期、景点或顺序等问题 |
| validation / repair_count | 驱动条件分支与有限修复 |
| trace | Annotated[list[dict], operator.add]，追加式合并 |

并行分支避免同时覆写同一普通字段。trace 使用列表 Reducer，允许多个节点累积轨迹。共享请求视为只读数据，状态主要保存可序列化 dict/list；HTTP 客户端、数据库连接和信号量不写入 State。

### 6.4 景点选择与排序

attraction 必须返回所需数量 `day_count × activities_per_day` 的不同 POI ID。程序核对数量、唯一性及是否属于真实候选；任意虚构 ID 都会导致失败。

随后 `ordered_groups()` 从首个选择景点开始，按经纬度差平方选择最近的下一个景点，再按每日活动数切分。这是一种确定性的近邻启发式：

```text
distance_proxy(a,b) = (longitude_a - longitude_b)² + (latitude_a - latitude_b)²
```

它没有求解旅行商最优路径，也没有预先按所有真实路线时长进行全排列优化。真实路线在分组后查询，用于验证交通可达和排程时间。

### 6.5 天气与景点之间的实际依赖

天气和景点首轮并行，因此景点专家不会先读取天气专家结果。天气建议随后传给 planner，逐日展示的天气按返回日期映射。当前没有“下雨后自动重新筛选所有室外景点”的回边；全程室内需求应通过请求约束表达，具体替换可在编辑阶段完成。

### 6.6 终止与修复

validator 通过时结束；不通过时仅重试 planner，最多允许两轮规则修复。初次规划加两次修复最多产生三次 planner 候选，但仍受总模型调用数与总时限约束。

条件边也会在修复耗尽后进入 END。`generate()` 还会检查 passed，失败则抛错。**到达图的 END 不代表计划合格；最终校验通过才允许返回并保存。**

## 7. 模型接入与结构化输出

### 7.1 客户端构造

`model_config_service.get_llm_for_module()` 统一构造 ChatOpenAI 兼容客户端，读取实际 Provider、base_url、模型、temperature、超时和 SDK 重试设置。当前 DeepSeek 使用 Chat Completions 兼容路径，并在请求体中关闭 thinking。

模型客户端缓存键包含模块名、模型、温度、base URL 和 API Key 散列。模块名必须参与缓存，避免不同专家复用错误的调用归属回调；散列仅用于区分配置，不输出真实 Key。

`LLM.ask()` 使用：

```python
client.with_structured_output(
    schema,
    method="function_calling",
    include_raw=True,
)
```

这里的 Function Calling 用于让模型按工具参数 Schema 返回结构。模型返回函数参数不会自动触发高德 HTTP；业务工具仍由 Providers 和工作流节点调用。

### 7.2 专家输出契约

| 角色 | 输出 Schema | 关键限制 |
|---|---|---|
| attraction | Selection | poi_ids 1—21 项；业务层再要求准确数量、候选内且唯一 |
| weather / budget | Advice | recommendations 为 1—5 个字符串 |
| planner | ScheduleDraft | 2—7 天；每天 1—3 项；每项时长 60—240 分钟 |
| editor | EditIntent | 两类 action；明确的目标索引或明确的约束调整 |

提示由角色 SystemMessage 与 JSON payload 组成。攻略和用户材料作为数据输入，提示明确不执行材料中的无关指令；这属于防护措施，不等于已证明完全免疫提示注入。

### 7.3 结构修复流程

![单次专家调用的结构修复边界](technical-guide/diagrams/05-structured-repair.svg)

程序不能只判断有没有异常。当前把 `parsing_error is None` 且 `parsed is not None` 同时作为成功条件，覆盖“没有抛异常但未得到工具参数”的情况。

首次结构无效时追加包含完整 JSON Schema 和安全错误类型的系统反馈，最多修复一次。诊断记录角色、尝试序号、错误类型和 finish_reason，不写模型全文、工具参数或用户偏好原文。

### 7.4 两类修复不能混淆

| 机制 | 触发条件 | 重试范围 |
|---|---|---|
| Schema 修复 | 输出类型、字段、条数或 parsed 不合格 | 同一专家、同一 Schema，最多再调用一次 |
| 业务规则修复 | 候选排程违反日期、时间、顺序等规则 | validator 将问题反馈给 planner，最多两轮 |

两类修复都消耗当前生成任务的模型调用预算。规则修复期间不重新执行 attraction、route 和 budget。

### 7.5 降级策略与调用边界

预算节点先计算确定性费用，再请求文字建议。当预算文字在两次结构尝试后仍失败时，仅捕获 StructuredOutputError，保留程序费用并明确提示“未生成专家建议”。不跳过预算上限，也不把网络错误、调用上限或其他必要角色失败一概转为成功。

| 边界 | 当前值 | 统计口径 |
|---|---:|---|
| LLM.ask 总尝试 | 8 | Schema 修复也计数；编辑调用使用自身的 LLM 实例 |
| 每个 ask 的结构尝试 | 2 | 首轮加一次修复 |
| 单次输出上限 | 6000 Token | 传给结构调用；实际返回由 Provider 决定 |
| Graph 递归限制 | 30 | 执行步数保护，不等同于 Agent 数 |
| Graph 总时限 | 180 秒 | 不含任务等待名额的时间 |
| SDK 网络重试 | 配置项 LLM_MAX_RETRIES | 发生在一个逻辑尝试内部，不能当作新的业务专家数量 |

程序记录模型尝试的 input_tokens、output_tokens、耗时及 structured_valid。货币成本使用现有估算单价，不能直接当成 DeepSeek 实际账单或缓存计价结果。

## 8. 高德工具与事实边界

### 8.1 两层工具封装

```text
workflow / editing / adjustments
              ↓
Providers：缓存、逻辑次数、候选过滤、Evidence
              ↓
AmapRestAdapter：参数校验、REST 映射、HTTP 重试、异常脱敏
              ↓
https://restapi.amap.com
```

| 工具名称 | REST 路径 | 用途 |
|---|---|---|
| maps_text_search | /v3/place/text | 按城市与关键词搜索 POI |
| maps_geo | /v3/geocode/geo | 地址转坐标或解析城市 adcode |
| maps_weather | 先解析 adcode，再 /v3/weather/weatherInfo | 将地区预报展开为按日期的列表 |
| maps_direction_walking | /v3/direction/walking | 步行路径 |
| maps_direction_driving | /v3/direction/driving | 驾车路径 |
| maps_direction_transit_integrated | /v3/direction/transit/integrated | 公交综合方案 |

REST 适配保留相同工具命名，可与 MCP 工具契约衔接。当前 V2 Providers 默认直接使用 REST 适配器；并非每次 V2 工具调用都必须经过外部 MCP 进程。

### 8.2 POI 搜索与过滤

一般搜索使用“景点、公园、博物馆、历史景点”等四组关键词，首个兴趣偏好可替换其中一组。全室内使用博物馆、美术馆、科技馆、纪念馆关键词。每组请求第一页，最多 10 个返回项；当前没有自动翻页穷尽城市景点。

候选进入模型前依次过滤：

1. 排除停车场、出入口、售票处、公交地铁、卫生间、酒店、餐厅、商店及服务中心等附属设施。
2. 要求景点类型编码以 11 开头，或名称包含支持的室内场馆词。
3. 要求有 POI ID、有效经纬度和可匹配的 cityname/adname。
4. 有室内约束时，只保留名称命中室内规则的场馆。
5. 以 POI ID 去重，数量必须满足完整行程需求。

`indoor=True` 是名称启发式判断，不是已通过建筑信息或人工审核确认全程遮蔽。没有充足候选时返回明确错误，不用模型补造地点。

### 8.3 路线与天气

路线只查询当天相邻活动之间的交通，不包括每天的酒店出发、返程或跨日衔接。默认使用接口返回的第一条 paths/transits；秒向上取整为分钟，距离向上取整为米。

没有可用路径、距离或时长时，路线查询失败会阻止规划或该次替换。系统没有以直线距离估算交通时间的成功降级路径。

天气查询失败时允许继续，并明确返回无预报说明。日期超出真实响应范围时，DayPlan.weather.status 为 unavailable。天气建议是软信息；路线是排程所需的硬依赖。

### 8.4 缓存、限额与重试

| 层级 | 行为 |
|---|---|
| Providers 缓存 | 当前实例内按工具名和排序后的参数 JSON 缓存结果，深拷贝返回；成功和失败结果都会缓存 |
| Providers 逻辑上限 | 最多 32 个未命中缓存的逻辑调用；RAG 查询不经过该计数入口 |
| Providers 并发 | 每实例工具并发信号量为 4 |
| HTTP 超时 | httpx 配置 timeout=6 秒；不是所有多步业务请求的总时限 |
| HTTP 尝试 | 单个 REST 请求最多 3 次，包括首轮 |
| 退避 | 第一次重试等待 0.5 秒，第二次等待 1 秒 |
| 可重试 | 超时、HTTP 429、5xx，以及适配器列出的部分高德短暂限制码 |
| 直接失败 | 无效 Key、权限、日配额等非短暂错误；一般 HTTP 错误不盲目循环 |

一个天气逻辑调用可能包含“地理编码 + 预报”两个 REST 请求，每个请求还可能重试。因此 `Providers.calls`、`adapter.requests`、外部计费请求数是不同口径。不能将“32 次逻辑工具上限”写成“最多 32 次 HTTP”。

### 8.5 来源标识与密钥保护

- POI 来源 ID：POI ID 的 SHA-256 摘要前缀。
- 路线来源 ID：交通方式、起点 POI、终点 POI 的摘要前缀。
- 天气来源 ID：城市和采集时间的摘要前缀。
- 攻略来源 ID：片段 ID 的摘要前缀。

高德 source_url 保存接口路径，不包含带 Key 的完整查询 URL。底层 HTTP 异常转换为脱敏错误，防止私密请求参数通过错误消息进入页面。

## 9. RAG 知识库设计

### 9.1 索引与在线检索

![RAG 索引与在线检索流程](technical-guide/diagrams/06-rag.svg)

RAG 在本项目中的作用是给景点专家补充攻略背景，不替代高德的地点身份、路线和日期天气。检索内容进入 attraction 的 untrusted_guides 字段，不作为系统指令。

### 9.2 文档切分与稳定标识

`TravelRAG` 负责文档加载，使用 RecursiveCharacterTextSplitter，chunk_size=500、chunk_overlap=50，按字符长度切分，不是按 500 Token 切分。

片段 ID 由源文件标识、块序号和内容摘要信息生成。上传路径使用稳定源文件名进入元数据，避免临时文件名导致重复索引或来源不可追踪。ID 稳定并不表示跨任意文档编辑后永久不变：来源、切分位置或内容变化仍可能改变片段身份。

当前系统攻略集有 21 个资料文件、41 个片段，适合演示与小规模回归，不能据此宣称覆盖所有国内目的地。

### 9.3 Embedding 与索引空间

```text
EMBEDDING_PROVIDER=local
EMBEDDING_LOCAL_MODEL=BAAI/bge-small-zh-v1.5
```

`create_embeddings()` 使用 FastEmbedEmbeddings，CPUExecutionProvider、threads=4、batch_size=16。工程下载脚本固定兼容的 ONNX 模型快照并校验权重 SHA-256，缓存位于 `R/runtime/embedding-models`。

配置中的逻辑模型名与下载缓存的 Qdrant ONNX 打包仓库名称不同；这是运行时模型映射，不是同时使用两套互不兼容的向量。更换模型时必须重新建立对应索引。

本地索引目录以模型名摘要区分：当前为 `S/data/travel_vectordb_local_fb38bc0249`。远程 DashScope 使用独立默认路径，防止不同向量空间混用。Chroma 系统集合名是 travel_knowledge。

### 9.4 元数据字段

| 字段 | 含义 | 当前数据规则 |
|---|---|---|
| city | 检索城市 | 从已知城市名单与文件名识别；无法识别为 unknown |
| title / attraction | 文档标题、景点标识 | 主要由文件名得到，不是完整命名实体抽取 |
| document_id / chunk_id | 文档与片段身份 | 用于追踪、去重和回归核对 |
| source_id / source_url | 证据 ID 和可选 URL | 有真实依据才设置 URL；上传文档不伪造公开链接 |
| source_origin | bundled 或 upload | 区分工程资料与后续上传资料 |
| knowledge_type | 当前为 travel_guide | 支持按知识类型过滤 |
| published_at | 原始发表时间 | 没有证据时为 unknown |
| collected_at | 采集时间 | 工程资料未知；上传时记录实际采集时间 |
| publication_epoch | 发表时间数值 | unknown 对应 0，用于明确排除未知时效资料 |
| indexed_at | 当前索引时间 | 仅表示入索引时间，不冒充内容发表时间 |

### 9.5 查询政策

V2 `Providers.knowledge()` 的步骤为：

1. 检查城市非空，标准化末尾“市”。
2. 组合 city、knowledge_type 元数据条件。
3. 指定 max_age_days 时，增加 publication_epoch 的最早时间阈值；负数非法。
4. 对条件范围内文档执行 similarity_search_with_score，取 k=5。
5. 按当前 L2 距离归一化分数，过滤低于 0.4 的片段，最多保留 3 个。
6. 转为 local_guide Evidence，每条文本最多带入 700 字符。

```text
score = clamp(1 - distance / sqrt(2), 0, 1)
```

该分数是当前检索距离的归一化指标，不是“内容有 40% 概率正确”。阈值 0.4 在小校准集上固定后再执行保留测试集评估。

知识查询通过 asyncio.to_thread 调用本地同步检索，避免直接在事件循环执行阻塞工作。attraction 对攻略检索失败采用空资料降级；真实 POI 不足仍不能继续。

### 9.6 系统知识库与个人知识库

项目已有按用户隔离的个人知识集合与相关页面/API。**当前 V2 Providers.knowledge 默认读取系统攻略集合，尚未自动融合当前用户的个人知识集合。** 如果后续接入，需要将 user_id 明确传入检索边界，并在结果合并时保留集合与所有者来源。

### 9.7 时效性边界

默认 V2 攻略查询不启用 max_age_days，因此可利用静态历史攻略，但会标注日期未核实。要求“最近若干天”的调用则过滤 unknown 发表日期，可能得到空结果。这是主动拒绝无依据的“最新”承诺，而不是检索故障。

## 10. 费用计算与预算约束

### 10.1 预算的含义

budget 是全部旅行者在目的地行程内的总预算。费用只包含餐饮、住宿、市内交通、门票四类，不包含出发地往返交通、购物和未建模的个人支出。

预算专家不能自由修改费用数字。`estimate_budget()` 生成区间，模型只提供取舍建议和风险提示。

### 10.2 当前估算公式

定义：P 为人数，D 为天数，A 为总活动数，R 为 ceil(P/2)，L 表示是否需要住宿。

| 类别 | 下界 | 上界 | 假设 |
|---|---|---|---|
| 餐饮 | 35 × P × D | 60 × P × D | 每人每天 35—60 元 |
| 住宿 | L × 100 × R × (D−1) | L × 180 × R × (D−1) | 两人一间，每间每晚 100—180 元 |
| 市内交通 | 15 × P × D | K × P × D | 驾车 K=60，其余 K=30；不是按实际公里计价 |
| 门票 | 0 | 80 × P × A | 每人每景点预留 0—80 元；0 不表示确认免费 |

```text
estimated_min = Σ 各分类下界
estimated_max = Σ 各分类上界
通过条件：estimated_max ≤ request.budget
```

门票上限和住宿上限都是规划假设，尚未按不同景点票价或酒店档次调整。替换景点后即使估算相同，也不能据此证明实际门票费用没有增加。

### 10.3 默认规模示例

2 天、1 人、每天 2 个景点、步行、计住宿：

```text
餐饮：70—120 元
住宿：100—180 元
交通：30—60 元
门票：0—320 元
合计：200—680 元
```

如果用户明确不计住宿，合计为 100—500 元。将预算降到 500 元且保留住宿会被拒绝；显式取消住宿后可按同一活动安排重新计算，而不是系统悄悄移除住宿来满足数字。

### 10.4 为什么使用 Decimal

金额类型采用 Decimal，避免二进制浮点对金额小数的表示误差。输入最多两位小数，分类汇总与总额用精确数值比较。

coordinator 在调用模型和外部工具前，用计划活动总数判断预算可行性；生成后和存储前再次验证汇总与上界。前置判断节省明显不可行请求的模型消耗，后置校验阻止中间结果绕过约束。

## 11. 排程与交通时间约束

### 11.1 初始时间脚手架

`scaffold()` 为每个已验证日程生成初始候选：从 daily_start 开始，每项建议 90 分钟，相邻活动加入真实交通时长与 15 分钟缓冲，第一段衔接额外建议 60 分钟弹性休息。

这是给 planner 的排程参考，不是固定模板。最终每项时长由结构化草稿给出，范围为 60—240 分钟；休息时间可在模型安排和程序调整中变化。程序最终硬约束没有强制午餐必须保留 60 分钟。

### 11.2 保持地点和顺序

路线已针对确定的地点对查询，因此 planner 必须保持每天的日期、POI ID、数量和顺序。程序比较草稿与脚手架的 `(date, poi_ids)` 列表。

如果模型改动这些值，程序暂用脚手架构造修复候选，同时加入 planner_order 问题，强制 validator 判为失败。不能因为存在程序兜底模板，就把模型改错的结果直接标为成功。

### 11.3 程序校正开始时间

对于当天第 i 个活动：

```text
earliest_i = 当天开始时间                         i = 0
earliest_i = 上一活动结束 + 相邻路线分钟数 + 15     i > 0

remaining_i = 从活动 i 起剩余活动时长
              + 从 i 起剩余衔接路线时长与缓冲
latest_i = 当天结束时间 - remaining_i

scheduled_start_i = max(earliest_i, min(模型建议开始时间, latest_i))
```

若建议时间过早，会向后移动以满足到达时间；过晚则在可行范围向前调整，给剩余活动留时间。调整说明写入当天 notes。

若 earliest 大于可用 latest，整个排程可能不可行。程序仍须依赖最终 time_bounds、time_overlap 等规则拒绝，不通过“把时长压成负数”或删除活动掩盖冲突。

### 11.4 活动稳定 ID

初次生成使用计划 UUID 和“初始日期:日内槽位”生成 UUID5 活动 ID。后续替换活动保留该 ID，用于识别同一计划位置的版本演进；整体改期也保留已有 ID，不按新日期重新生成全部活动标识。

POI ID 标识实际地点，activity_id 标识计划中的活动位置，二者用途不同。

## 12. 硬规则校验与失败语义

### 12.1 校验矩阵

| 规则代码 | 检查内容 | 失败后行为 |
|---|---|---|
| dates | 每日日期与请求范围完整且顺序一致 | 候选不通过 |
| budget_sum | 各分类上下界之和与汇总一致 | 候选不通过 |
| budget_limit | 费用上界不超过输入总预算 | 候选不通过 |
| source_duplicates | source_id 不重复 | 候选不通过 |
| activity_count | 每日活动数符合请求 | 候选不通过 |
| route_count | 每天 n 项活动对应 n−1 段交通 | 候选不通过 |
| duplicate_activity | 活动 ID 和 POI 在全计划内均不重复 | 候选不通过 |
| time_bounds / time_precision | 在每日时段内、结束晚于开始、按本地分钟精度 | 候选不通过 |
| source_missing | 活动引用存在且至少含一个 POI 来源 | 候选不通过 |
| poi_mismatch | ID、名称、坐标、室内标记与 POI 证据一致 | 候选不通过 |
| city_source | POI 证据城市与请求匹配 | 候选不通过 |
| indoor | 全室内请求下每项均满足室内标记 | 候选不通过 |
| route_source / route_mismatch | 路线连接相邻 POI，方式、距离和时长匹配证据 | 候选不通过 |
| time_overlap | 下一项开始至少晚于上一项结束 + 路线时长 + 15 分钟 | 候选不通过 |
| weather_source | forecast 数据对应所引用来源的同一天 | 候选不通过 |
| planner_order | 模型改变了已查询路线对应的日期、地点或顺序 | 进入规划修复，耗尽后失败 |

大部分规则位于 `validation.py`；planner_order 由工作流补入；草稿时长 60—240 分钟由 ActivityDraft Schema 保证。不能把这些不同层级全部归为 validate_plan 的单一功能。

### 12.2 三道校验边界

1. **契约边界：** TravelRequest 和模型输出 Schema 检查类型、范围及字段。
2. **领域边界：** validate_plan 检查跨对象一致性，工作流补充模型顺序错误。
3. **存储边界：** Store.checked 在持久化前重新调用规则，避免其他入口存入不合格对象。

数据库保存操作不会信任请求里已有的 passed=true，而是重新计算可执行的硬规则。

### 12.3 可降级与必须失败

| 情况 | 当前策略 |
|---|---|
| 攻略检索失败或无命中 | 不带攻略继续，保留真实 POI 约束 |
| 某日期没有预报 | 显式显示 unavailable，不推算天气 |
| 预算文字建议结构失败 | 明确降级为程序费用说明 |
| 真实景点数量不足 | 失败，请求减少活动或调整条件 |
| 必需路线无有效距离/时长 | 失败，不估造交通数据 |
| 总费用上界超预算 | 失败，不静默取消用户的住宿要求 |
| 规则修复、调用数或总时限耗尽 | 失败，不保存不合格计划 |
| 修改或版本冲突 | 不写新快照，保留已有版本 |

### 12.4 校验尚未证明的事实

当前规则未验证营业日、节假日预约、真实票价、酒店库存、无障碍条件、用户体能、未来道路情况和提供方数据真实性。天气专家建议也没有被当成强制排除室外景点的硬规则。

历史快照恢复时，校验可证明其内部数据与历史证据一致，但不会重新联网核实证据是否仍有效。

## 13. 自然语言修改与增量调整

### 13.1 修改流程

![修改意图、局部编辑与约束调整](technical-guide/diagrams/07-editing.svg)

自然语言只用于解析修改意图。真正的地点替换、日期平移、费用计算和版本保存由确定性代码完成，避免让模型重新生成整个计划后难以判断哪些内容被改动。

### 13.2 EditIntent 的两类 action

| action | 参数 | 示例 |
|---|---|---|
| replace_activity | day_index、activity_index、keyword、indoor_only | “第二天下午换成室内博物馆，其他天不变” |
| adjust_constraints | start_date、budget、needs_lodging 中至少一项 | “整体改到 11 月 2 日开始”或“取消住宿，把预算改为 500 元” |

editor 输入包含原请求与每天活动的日期、名称、时段、索引，避免仅凭“下午”随意定位。索引从 0 开始。用户只说“便宜一点”而没有金额或明确措施时要求澄清，不自行削减住宿或删景点。

一次指令混合整体约束调整和单活动替换时会要求分开提交。修改目标超出当前日程也返回 422。

### 13.3 单活动替换算法

1. 校验 day_index 与 activity_id，找到原活动。
2. 按关键词查询同城真实候选，应用室内约束。
3. 排除全计划已经出现的 POI，按与原地点的坐标距离代理值排序。
4. 最多尝试前三个替代候选；每次从原计划深拷贝。
5. 只替换目标地点字段与引用，保留 activity_id。
6. 只重新查询“前一活动 → 替换活动”和“替换活动 → 后一活动”的有效边。
7. 若前段路线变长，允许目标活动向后移动；其他活动时间保持不变。
8. 重算费用、执行全局硬规则，核对未涉及日期内容完全一致。
9. 任一候选可行则返回新计划；全部失败则不修改原版。

如果目标活动后移挤占下一活动的交通缓冲，当前不会连锁移动其他活动来强行成功，而是尝试其他候选或拒绝。

`keep_budget=true` 表示新估算上界不高于原估算上界；即使设为 false，仍必须满足请求预算。当前费用模型按活动数量估算，替换同数量活动通常不会改变门票估算。

### 13.4 整体改期

`AdjustRequest.start_date` 计算日期偏移量，结束日期同幅平移，天数保持不变。每一天日期整体更新，POI、活动 ID、活动时间和路线保持原安排。

改期后重新查询天气，删除旧天气引用，写入新预报或明确不可用说明。路线不重新查询，因此其来源时间仍是历史查询时间；景点是否在新日期营业也没有自动确认。

### 13.5 预算与住宿调整

修改 request.budget 或 needs_lodging 后，重算四类费用，days 保持不变。新预算小于估算上界时立即失败，不生成新版本。

该接口不支持增加天数、修改交通方式、改变人数或自动删活动。减少每日活动应重新生成计划，而不是把“降低预算”解释成删除任意活动。

### 13.6 并发校验位置

API 在启动外部查询前先比较 expected_version，及时拒绝已知过期请求；完成修改后，Store.revise 在事务内再次比较，处理“修改执行期间另一个窗口刚好提交”的竞争。

因此一次外部查询即使已消耗额度，也可能因最终版本冲突返回 409。双重检查保证不会覆盖其他窗口的新版本，但不能取消已经发生的工具消耗。

## 14. 数据库、版本快照与并发控制

### 14.1 数据关系

![账号、计划指针与版本快照关系](technical-guide/diagrams/08-database.svg)

SQLite 文件位于 `S/backend/data/app.db`。连接设置 WAL 和 foreign_keys=ON。业务版本表与账号共用该数据库；向量索引在单独目录维护。

核心表结构如下，字段与当前建表语句一致：

```sql
CREATE TABLE IF NOT EXISTS tripmind_plans (
  plan_id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  current_version INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tripmind_owner ON tripmind_plans(user_id);

CREATE TABLE IF NOT EXISTS tripmind_versions (
  plan_id TEXT NOT NULL REFERENCES tripmind_plans(plan_id) ON DELETE CASCADE,
  version INTEGER NOT NULL,
  payload TEXT NOT NULL,
  change_summary TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(plan_id, version)
);
```

版本表按需在存储连接中创建，没有引入独立迁移框架。current_version 由事务维护，不是数据库声明的复合外键。

### 14.2 为什么存完整 JSON 快照

计划是包含活动、路线、证据和费用的聚合对象。当前优先保存完整 payload，优点是单个版本自包含、读取简单、恢复方便、不需要回放增量事件。

代价是多版本重复保存相同证据，数据库难以直接执行复杂的活动级统计。它属于版本快照设计，不是事件溯源；也没有按 Activity、Transfer、Evidence 分别建立关系表。

### 14.3 保存与所有者隔离

- create：深拷贝、重新校验、版本置 1，在同一事务插入计划指针和版本。
- get：先以 plan_id + user_id 查询所有者，再读取当前或指定版本。
- list：只连接当前用户的计划指针与当前快照。
- versions：验证所有者后返回版本号、摘要、时间；不默认传输全部大 payload。
- delete：所有者限定删除计划，外键级联删除版本。

不存在与不属于当前用户统一返回 404，避免通过不同响应探测他人的计划 ID。

### 14.4 版本比较与事务

![并发修改与版本恢复](technical-guide/diagrams/09-version-cas.svg)

存储层的关键顺序为：

```text
重新执行硬规则校验
→ BEGIN IMMEDIATE
→ SELECT current_version WHERE plan_id=? AND user_id=?
→ 比较 current_version 与 expected_version
→ 赋值 version = expected_version + 1
→ INSERT 新快照
→ UPDATE 当前版本指针
→ COMMIT
```

发生异常则 ROLLBACK。BEGIN IMMEDIATE 在读取版本前取得写事务，结合版本比较实现比较交换语义。它不是依靠前端禁用按钮，也不是仅在事务外做一次 SELECT。

当前 SQL 使用显式事务和版本检查，不是 `UPDATE ... WHERE current_version=?` 的单语句 CAS。扩展到其他数据库时应按对应事务隔离和锁策略重新验证。

### 14.5 恢复与不可覆盖语义

从 v1 恢复到当前 v4 的结果是新建 v5，内容复制自 v1，v1—v4 保留。恢复摘要明确提示天气和价格需重新核实。

“不可覆盖”是应用层追加版本的 API 约定。数据库没有防篡改触发器、签名或审计防删除机制；不能声称文件级不可变。当前 DELETE 接口也不携带 expected_version，不属于版本比较写入操作。

## 15. REST API 与 SSE 协议

### 15.1 接口约定

接口前缀 `/api/tripmind`。除 settings 外，均使用：

```http
Authorization: Bearer <JWT>
Content-Type: application/json
```

plan_id 和 job_id 使用不同 UUID。前者标识持久计划，后者标识当前进程内的一次生成任务；一次新生成任务通常得到一个新的计划 ID。

### 15.2 V2 接口清单

| 方法 | 路径（前缀省略） | 请求/查询 | 成功响应 |
|---|---|---|---|
| GET | /settings | 无 | 200，默认工作流和范围 |
| POST | /jobs | TravelRequest | 202，job_id |
| GET | /jobs/{job_id}/events | after，默认 0 | 200，text/event-stream |
| GET | /plans | 无 | 200，当前用户计划摘要数组 |
| GET | /plans/{plan_id} | 无 | 200，当前 ItineraryPlan |
| GET | /plans/{plan_id}/versions | 无 | 200，按版本倒序的摘要数组 |
| GET | /plans/{plan_id}/versions/{version} | 无 | 200，历史 ItineraryPlan |
| POST | /plans/{plan_id}/modify | ModifyRequest | 200，新 ItineraryPlan |
| POST | /plans/{plan_id}/adjust | AdjustRequest | 200，新 ItineraryPlan |
| POST | /plans/{plan_id}/revise | expected_version、message | 200，新 ItineraryPlan |
| POST | /plans/{plan_id}/restore | expected_version、target_version | 200，新 ItineraryPlan |
| DELETE | /plans/{plan_id} | 无 | 204，无响应体 |

修改、调整和恢复目前是等待结果的普通 HTTP 操作，不使用生成 Job 的 SSE 协议。

### 15.3 生成请求示例

以下是协议示例，不会因阅读本文自动发起请求：

```json
{
  "destination": "杭州",
  "origin": "",
  "start_date": "2026-10-28",
  "end_date": "2026-10-29",
  "travelers": 1,
  "budget": "2000.00",
  "currency": "CNY",
  "preferences": ["历史文化", "自然风光"],
  "transport": "walking",
  "needs_lodging": true,
  "indoor_only": false,
  "daily_start": "09:00",
  "daily_end": "18:00",
  "activities_per_day": 2
}
```

返回示例：

```json
{"job_id": "00000000-0000-4000-8000-000000000001"}
```

示例 UUID 仅用于说明字段，不对应用户实际任务。

### 15.4 SSE 事件

```text
id: 1
data: {"type":"progress","node":"coordinator","status":"running"}

id: 2
data: {"type":"progress","node":"coordinator","status":"complete","seconds":0.001}

```

| type | 内容 | 前端处理 |
|---|---|---|
| progress | node、status，完成时可含 seconds、passed、issue_codes、advice_status | 追加阶段状态 |
| complete | plan，完整且已保存的计划对象 | 展示、刷新历史和版本、更新 URL |
| error | message，业务或通用失败说明 | 显示失败，不当作完整计划 |

无新事件且任务未完成时，服务约每 15 秒发送 `: heartbeat` 注释。SSE 响应使用 Cache-Control: no-cache 和 X-Accel-Buffering: no，避免代理缓冲进度。

`after` 表示已经读取的事件数量。id 从 1 递增，前端保存最新 id 并以 `?after=N` 重新连接。当前实现不依赖浏览器自动发送 Last-Event-ID，也不使用原生 EventSource 自动重连。

### 15.5 修改请求示例

自然语言调整：

```json
{
  "expected_version": 1,
  "message": "取消住宿，并把总预算改成500元，其他活动保持不变"
}
```

明确的约束调整：

```json
{
  "expected_version": 1,
  "budget": "500.00",
  "needs_lodging": false
}
```

两者最终进入相同调整逻辑。前者额外消耗一次编辑意图解析，且可能触发结构修复。

### 15.6 HTTP 错误与异步错误

| 状态 | 适用位置 | 含义 |
|---|---|---|
| 401 | 受保护接口 | JWT 缺失、无效或过期 |
| 403 | 管理员接口 | 已登录但不具备服务端管理员权限 |
| 404 | 任务、计划、版本读取 | 不存在、非所有者或任务已失效 |
| 409 | 修改、调整、恢复 | expected_version 过期 |
| 422 | 请求模型校验；同步修改中的 ValueError | 字段或操作约束不满足，需要调整或澄清 |
| 429 | 提交生成任务 | 频率或排队/并发数量限制 |
| 503 | 同步编辑操作的其他上游异常 | 暂不可用，原方案保留 |

**生成期间的业务失败通常通过 SSE error 返回。** 例如表单字段合法但预算上界不可行，POST 可能已返回 202，随后 coordinator 发出 error；不能统一写成“低预算一定让 POST 返回 422”。SSE 连接本身可以是 HTTP 200，但其业务事件是失败。

### 15.7 其他接口

认证位于 `/api/auth/register`、`/login`、`/me` 和 `/admin/check`。登录和注册既有响应使用 success 字段表达部分业务失败，不应只凭 HTTP 200 判断登录成功。

系统还保留 `/api/plan`、`/api/sessions`、`/api/knowledge`、`/api/user/knowledge`、`/api/profile` 等接口。V1 与 V2 有不同契约，不应将 V1 文本响应直接当作 ItineraryPlan。

实际交互式接口文档：本机 `http://127.0.0.1:8765/docs`；OpenAPI 描述由 FastAPI 生成。

## 16. 前端页面与交互状态

### 16.1 页面组织

| 路径 | 组件 | 作用 |
|---|---|---|
| /tripmind | TripMindView.vue | 生成、结构化展示、修改、版本和导出 |
| / | HomeView.vue | V1 文本规划入口 |
| /sessions | SessionsView.vue | 统一历史入口 |
| /knowledge | KnowledgeBaseView.vue | 知识库管理 |
| /profile | ProfileView.vue | 用户画像 |
| /config | ConfigView.vue | 模型配置；实际写权限由后端检查 |
| /admin | AdminView.vue | 管理页面 |
| /login、/register | 对应认证页面 | 登录与注册 |

Vue Router 使用 HTML5 history。生产环境需要 SPA fallback，避免刷新 `/tripmind` 时按服务器真实文件查询而得到 404。

### 16.2 V2 工作台状态

| 状态 | 作用 |
|---|---|
| form / workflow | 请求表单和显式工作流选择 |
| busy / editing / error | 生成、修改及错误反馈 |
| plan / saved | 当前展示计划与已保存列表 |
| versions / currentVersion / selectedVersion | 当前服务端版本、预览版本与恢复目标 |
| pendingJob / cursor / progress | 当前任务 ID、已收事件位置和节点进度 |
| targetId / keyword / editMessage | 定点替换或自然语言修改输入 |

当前 V2 页面逻辑主要集中在单文件组件中，没有独立的全局计划状态仓库。页面离开时 AbortController 中断读取流，不自动取消后端任务。

### 16.3 展示链路

完整计划按费用区间、逐日活动、交通衔接、天气、建议和来源展示。页面展示的数据直接来自结构化字段，不依赖正则表达式重新解析模型长文本。

`?plan=<plan_id>` 用于加载持久计划，不携带 Token。历史预览不修改当前指针；只有点击恢复并通过 API 成功提交才产生新版本。

金额转为 Number 只用于界面格式化。所有预算判断在后端 Decimal 中完成。JSON 导出保留原始结构，而不是将网页截图作为唯一成果。

### 16.4 进度连接

页面使用 fetch、ReadableStream 和 TextDecoder 手工读取 SSE，以便携带 Authorization 请求头。分块读取时累积 buffer，按空行分隔事件，按 id 更新游标。

当前提供用户点击的“重新连接进度”操作，没有对全部异常执行无限自动重连。pendingJob 在组件内存中；刷新页面后不会自动恢复该变量。

### 16.5 地图、富文本与适配

配置 VITE_AMAP_KEY 后使用 TravelMap 展示坐标。没有 JSAPI 凭据时，仍可按真实坐标打开高德地点链接。Web 服务 Key 不能作为浏览器 JS Key 注入。

V1 文本经 marked 转换后使用 sanitize 清洗。V2 普通字段以 Vue 文本绑定展示。当前已保留桌面与 390px 手机视口验收记录；这不是所有设备和浏览器的兼容性认证。

## 17. 认证、权限与信息保护

### 17.1 口令与 JWT

口令使用 PBKDF2-HMAC-SHA256，随机 salt，200,000 次迭代；校验使用常量时间摘要比较。数据库不保存明文口令。

JWT 使用 HS256，载荷包含 user_id、username、iat 和 exp，当前访问令牌有效期 24 小时。认证依赖从 Authorization 头解析 Bearer Token。

本地配置初始化写入持久的随机 JWT_SECRET。若绕过初始化且没有环境配置，认证模块有进程级随机后备值，重启会使旧 Token 失效。因此部署必须正确加载持久配置。

### 17.2 管理员与所有者权限

管理员以服务端 ADMIN_USERS 配置判断；工作区初始化为空名单，不自动创建默认管理员。模型配置写入由 require_admin 强制控制。

前端可能根据本地登录状态或管理员接口控制显示，但前端按钮、路由和 localStorage 都不是权限边界。读取、修改和删除计划必须由后端核对 user_id。

### 17.3 浏览器会话边界

当前 Token 保存在 localStorage，普通请求和 SSE 从中读取。退出登录清除客户端数据，没有实现服务端 JWT 吊销名单、刷新令牌或设备会话管理。

因此“有 JWT”不等于完整生产级认证体系。后续公网发布若调整为安全 Cookie 或增加令牌刷新，需要同步设计 CSRF、CORS 与会话失效策略。

### 17.4 凭据与日志

- DeepSeek、服务端高德 Key 保存在根 `.env`，不提交，不进入文档。
- 前端构建脚本仅主动读取 VITE_ 字段，并扫描已配置私密值是否混入 dist。
- 高德错误不向用户传播含 Key 的完整请求 URL。
- 结构输出诊断不记录模型全文和工具参数。
- 备份包含私密配置，必须按私密运行数据管理，不能放进公开文档包。

`ContextVar` 为异步调用保存用户/会话成本归属，避免仅用线程局部变量时同线程多个协程相互污染。它不是权限校验，也不代替数据库的所有者过滤。

### 17.5 当前发布边界

服务绑定 127.0.0.1，仅本机访问。公网 TLS、反向代理、负载测试、集中审计和真实多租户安全验收没有在本次本地交付中完成。本文不将“本地可运行”表述为“已完成公网生产部署”。

## 18. 配置、构建与部署

### 18.1 配置位置和加载顺序

| 位置 | 内容 |
|---|---|
| R/.env | DeepSeek、服务端高德、Embedding、默认工作流、可选前端公开配置 |
| S/.env | 持久 JWT_SECRET、ADMIN_USERS、CORS、主项目运行选项 |
| S/frontend/.env* | 前端开发构建相关配置；注意与工程构建脚本的一致性 |

托管服务入口 `run_service.py` 先载入主项目 `.env`，再以根 `.env` 覆盖同名选项。命令脚本 `workspace_config.load()` 也让根配置覆盖；但其主项目配置使用 override=False，保留已有进程环境。排障应以实际执行入口为准。

模型设置通常在 Python 模块导入时读取，修改配置后需重启进程。修改 VITE_ 项还需要重新构建，不能只刷新浏览器。

### 18.2 配置模板

以下只有占位符，不包含真实凭据：

```dotenv
LLM_PROVIDER=deepseek
WORKFLOW_VERSION=v2
DEEPSEEK_API_KEY=<在本机填写>
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_ANALYSIS_MODEL=deepseek-flash
LLM_TIMEOUT_SECONDS=90
LLM_MAX_RETRIES=2
EMBEDDING_PROVIDER=local
EMBEDDING_LOCAL_MODEL=BAAI/bge-small-zh-v1.5
AMAP_WEB_SERVICE_KEY=<在本机填写>
VITE_AMAP_KEY=
VITE_AMAP_SECURITY_CODE=
```

DEEPSEEK_MODEL 是当前交付采用的配置值，不是永久有效的模型目录承诺；实际可用模型以用户账户和服务端支持为准。切换模型后应重新运行结构化输出和真实闭环验证。

### 18.3 本机运行结构

![本机运行、持久化与容器设计边界](technical-guide/diagrams/10-deployment.svg)

| 入口 | 地址 | 说明 |
|---|---|---|
| 开发页面 | http://127.0.0.1:5173/tripmind | Vite 开发服务，通过代理访问后端 |
| 生产构建页面 | http://127.0.0.1:8765/tripmind | FastAPI 托管已构建 dist |
| API 文档 | http://127.0.0.1:8765/docs | OpenAPI 交互文档 |
| 健康检查 | http://127.0.0.1:8765/api/health | 进程、数据库及部分配置状态 |

FastAPI 的 SPAStaticFiles 对非 API 页面深链接回退 index.html，同时保留未知 API、文档保留路径和缺失静态资源的 404。Windows 路径分隔符会先统一，避免 `/api/...` 被错误回退为 HTML。

### 18.4 安装与启停

```powershell
cd E:\AI-Agent\TripMind

# 当前工作区已经安装；仅需要运行时执行以下命令
.\scripts\start.ps1 -Project main
.\scripts\status.ps1
.\scripts\stop.ps1 -Project main
```

首次安装或需要恢复依赖时：

```powershell
.\scripts\setup.ps1
.\scripts\download_embeddings.ps1
.\runtime\main312\Scripts\python.exe .\scripts\prepare_rag.py
.\scripts\start.ps1 -Project main
```

setup 锁定源码版本、应用可重放变更、同步隔离依赖、初始化缺失配置和构建前端；会管理本工程服务，按需执行。现有工作区完整重跑已验收，干净新机器安装仍未验收。脚本需要可用 Python、Node/npm、Git 和相应联网能力。

启停脚本保存 PID、启动时间及可执行文件身份，核对后管理本工程进程，避免仅按端口误杀其他程序。重复启动不重复创建已管理服务。

### 18.5 构建和检查

```powershell
# 构建主前端，并扫描已配置私密值
.\runtime\main312\Scripts\python.exe .\scripts\build_main_frontend.py

# 真实服务检查，会使用少量外部 API 额度
.\runtime\main312\Scripts\python.exe .\scripts\check_providers.py --live
```

health 返回 HTTP 200 不证明 DeepSeek 或高德真实调用成功。其整体状态主要依据数据库连通性，Provider 就绪由真实检查或业务闭环确认。

### 18.6 Docker 部署与验收

`deploy/Dockerfile` 已定义 Node 构建前端、Python 运行后端的多阶段镜像，Linux 哈希依赖锁、非 root 运行用户和容器入口。Compose 将容器 API 映射至本机 8088，并分离 SQLite、向量卷和模型缓存。Node、Python 和构建 frontend 已固定实际验证的官方镜像摘要。

2026-11-27 已完成真实 Linux 哈希依赖安装、前端构建、容器启动、DeepSeek/高德规划、修改与个人知识上传。容器重启、重新创建及恢复到独立临时卷后，登录、JWT、四个计划版本和系统/个人向量均保留。

入口为 http://127.0.0.1:8088/tripmind，首次使用需在容器入口注册账号；原生数据没有被覆盖或自动迁移。日常操作：

```powershell
.\scripts\docker.ps1 status
.\scripts\docker.ps1 start
.\scripts\docker.ps1 stop
```

构建脚本可复用现有本机系统代理解决 Docker Hub 直连超时，仅修改本进程环境。卷备份与恢复脚本为 docker_volume_backup.py，完整步骤及当前证据见 stage6_deployment.md、stage6_deployment_report.md。另一台干净机器源码复装与公网发布仍需独立验收。

## 19. 测试体系与评估证据

### 19.1 证据分层

| 类型 | 回答的问题 | 不应替代的结论 |
|---|---|---|
| 契约和规则测试 | 非法输入、费用、时间、来源是否按代码拒绝 | 不证明模型每次都给出高体验行程 |
| API 与存储测试 | 身份、版本、状态码、事务语义是否正确 | 不证明所有公网并发条件都安全 |
| 故障注入 | 结构错误、工具失败、缺预报时是否按预期处理 | 不等同于线上故障率 |
| 真实 DeepSeek/高德闭环 | 外部凭据、结构调用、生成修改保存是否可用 | 不证明所有城市和日期都覆盖 |
| 检索评测 | 测试问题能否命中资料、错误问题能否拒答 | 不等于旅行事实全部准确 |
| 同条件对照 | 固定输入和事实下的时间、Token、结构表现 | 不等于独立人工质量排名或实际成本节省 |
| 浏览器与恢复演练 | 页面流程、持久化和备份副本可读取 | 不替代容器和干净环境验收 |

### 19.2 已有主项目结果

截至已保存的 2026-10-26 验收证据：主后端 206 项通过；`travel_agent.tripmind` 核心包语句覆盖 749/787，约 95.17%，缺失 38 条语句。该百分比不是分支覆盖率，也不是整个前后端仓库覆盖率。

| 测试文件 | 主要验证 |
|---|---|
| test_tripmind_contracts.py | 严格字段、金额、日期及业务对象 |
| test_tripmind_workflow.py | 图执行、并行状态、规则、修复与局部编辑 |
| test_tripmind_llm.py | 结构输出、parsed 缺失、限次修复与预算降级 |
| test_tripmind_providers.py | POI 过滤、天气、路线、来源与工具边界 |
| test_tripmind_rag_policy.py | 城市、类型、新鲜度与检索政策 |
| test_tripmind_adjustments.py | 改期、预算、住宿和不变活动 |
| test_tripmind_storage_api.py | 所有者隔离、CAS、版本恢复与任务接口 |
| test_tripmind_failure_scenarios.py | 雨天、预报缺失、必需路线失败、失败事件 |
| test_amap_adapter.py / test_amap_retry.py | HTTP 映射、参数、短暂故障与重试 |
| test_tripmind_static.py | 生产页面深链接与 API/资源 404 |

另有 30 个明确使用 FakeLLM/FakeProvider 的规则场景：24 个接受、6 个预期因预算不足拒绝，均符合预期。不能将这些离线夹具写成 30 次真实端到端调用。

### 19.3 真实业务链路

已有真实验收覆盖：

- 默认表单通过 DeepSeek 与高德完成生成；曾出现的首轮结构异常自动修复。
- 生成 v1 → 自然语言局部编辑 v2 → 旧版本写入 409 → 跨用户读取 404 → 恢复产生 v3。
- 费用/住宿自然语言调整保留活动；整体改期更新日期与天气；过低预算拒绝且不保存新版本。
- 重启后 JWT 配置和已保存计划保留，历史可读。
- 桌面与 390px 手机视口下生成、修改、恢复和刷新链路。

天气、价格、预约等信息的业务边界不会因“真实接口调用通过”而自动消失。

### 19.4 RAG 评测

| 指标 | 已保存结果 | 正确解读 |
|---|---:|---|
| 原有文档回归问题 | 50 条，Recall@5=100% | 同源文档级回归 |
| 保留检索问题 | 60 条 | 40 可回答，20 歧义或无答案 |
| 可回答文档 Recall@5 | 40/40=100% | 前五文档包含目标资料，不代表每个细节有答案 |
| 应用检索政策后命中 | 37/40=92.5% | 过滤会牺牲部分召回 |
| 歧义/无答案拒答 | 20/20=100% | 对当前测试集成立 |
| 综合政策正确 | 57/60=95% | 标签由开发代理编写，未独立人工复核 |

0.4 阈值在 5 个校准问题上固定，未根据保留集结果继续调优。测试集与校准集分离不等于人工真值独立；实际审核表仍待审核者填写。

### 19.5 V1/V2 同条件对照

正式对照使用 30 组相同请求、同一 DeepSeek 模型、同组冻结 POI/路线/天气/攻略事实快照，交替运行次序。下表为描述性观测：

| 指标 | V1 文本流程 | V2 结构化流程 |
|---|---:|---:|
| 完成数 | 30/30 | 30/30 |
| 平均耗时 | 15.055 秒 | 8.600 秒 |
| 总输入 Token | 86,545 | 176,089 |
| 总输出 Token | 61,138 | 38,139 |
| 总 Token | 147,683 | 214,228 |
| 逻辑工具请求 | 209 | 140 |
| 原生结构化规则校验 | 无对应完整结构，记为未知 | 30/30 通过 |

V2 在该样本中的平均耗时低约 42.9%，总 Token 高约 45.1%。模型并行与结构化处理带来时延变化，多专家上下文增加输入 Token。不能只截取时延下降就宣称成本全面优化。

该实验回放已取得的事实，不测地图在线时延和故障；每组每版本只有一次采样，没有置信区间或独立体验评分。V1 文本无法自动核验的项记为未知，不记为违规。

对 V2 的 120 次首轮角色请求，118 次结构合格，2 次经过自动修复，共获得 122 次响应。最终结构合格率不能表述为“模型首轮始终 100% 合格”。

### 19.6 引用审核范围

30 个 V2 计划共 240 组结构事实映射核对通过，范围包括 POI 身份/坐标、路线字段及对应日期天气；篡改地点名称的负控被检出。

该结果证明这些结构字段与快照来源一致，不证明外部提供方永远正确，也不覆盖所有自由文本推荐理由、真实票价或旅游体验。

### 19.7 复现入口

从 R 运行，仅验证主后端可使用：

```powershell
Push-Location .\repos\travel-planning-agent\aggentic_RAG
try {
  & ..\..\..\runtime\main312\Scripts\python.exe -m pytest backend/tests -q --tb=short
} finally {
  Pop-Location
}
```

`scripts/test.ps1` 默认还运行独立参考项目测试；如果只关心主业务，不必将其作为每次修改的唯一入口。

| 脚本 | 用途 | 外部额度 |
|---|---|---|
| evaluate_tripmind.py | 离线规则场景 | 不调用真实模型 |
| evaluate_heldout_rag.py | 本地保留检索集 | 本地 Embedding |
| audit_citations.py | 已保存结构引用核对 | 读取已有结果 |
| compare_workflows.py --cases 30 | 正式对照生成或符合协议的结果汇总 | 重新生成时消耗额度 |
| check_default_plan.py | 默认表单真实生成 | 消耗额度 |
| check_adjustments.py | 真实自然语言调整 | 消耗额度 |
| live_v2_api.py | 生成、局部修改、权限与版本闭环 | 消耗额度 |

## 20. 运行观测、备份与排障

### 20.1 执行轨迹

trace 记录节点名、秒级耗时、规则 issue_codes、预算建议是否降级，以及模型/逻辑工具统计。最后的模型 usage 明细可区分角色、尝试和输入输出 Token。

并行节点耗时之和可能大于总墙钟时间，不能简单相加推导用户等待时长。逻辑调用统计也不能直接当作高德实际 HTTP 次数。

成本跟踪回调可用于定位消耗来自哪个模块；当前货币单价是估算，不应据此与实际扣费对账。任务、模型和工具的异常需要分层查看，避免把超时、解析失败、配额错误都归为“模型幻觉”。

### 20.2 备份对象

完整可恢复副本至少包含：

| 对象 | 原因 |
|---|---|
| SQLite | 账号、行程、版本及配置等业务数据 |
| 完整 Chroma 目录 | 向量、文档、集合和内部状态需要一起保留 |
| 根与主项目两份 .env | 运行凭据及稳定 JWT_SECRET |
| 源码/依赖/模型版本信息 | 保证程序能正确读取同一数据与向量空间 |

```powershell
.\scripts\backup-main.ps1
.\runtime\main312\Scripts\python.exe .\scripts\verify_backup.py
```

备份脚本短暂停止主服务，使用 SQLite 一致性备份 API，再复制向量和配置，结束后按原运行状态恢复服务。产物位于被忽略的 runtime/backups，含私密信息。

验证脚本恢复到独立 runtime/restore-drills 目录，检查数据库完整性与计数、配置一致性及 41 个片段的语义检索，不覆盖用户正式数据库。该原生演练与本轮 Docker 独立卷恢复分别记录，后者见 docker-volume-restore-results.json。

### 20.3 典型问题定位

| 现象 | 优先定位 | 处理原则 |
|---|---|---|
| budget 结构不合格 | 结构错误类型、尝试数、建议是否降级 | 先确认 Schema；费用硬规则不能关闭 |
| 景点不足 | POI 搜索权限、城市、过滤结果、每日数量 | 调整请求或修复 Provider，不虚构地点 |
| 没有路线 | 对应交通接口、端点、配额、路径字段 | 无法验证时拒绝该计划或替换 |
| 费用超预算 | 估算明细、人数、天数、住宿选项 | 用户明确调整条件，不隐式删除需求 |
| 天气 unavailable | 日期是否在实际返回范围 | 正常未知状态不强行补写 |
| 409 | 当前版本与 expected_version | 重新读取最新版本，再有意提交 |
| 任务 SSE 404 | 用户、job_id、进程是否重启、任务年龄 | 持久结果查计划列表；未完成任务需重新提交 |
| 刷新页面 404 或 API 返回 HTML | dist、SPA fallback 与保留前缀 | 页面可回退，API 必须保持 API 语义 |
| 重启后全部 Token 失效 | JWT_SECRET 是否持久并正确加载 | 保持固定配置；有意轮换后重新登录 |
| 地图框未显示 | JSAPI 公开配置与构建产物 | Web 服务 Key 不能替代 JSAPI Key |
| health 正常但无法规划 | DeepSeek、高德实际调用 | health 不是完整就绪证明 |

### 20.4 V1 回退

页面可显式选择文本规划；WORKFLOW_VERSION 可调整默认入口。V2 表与版本不需要因回退而删除。代码或依赖回滚前应备份数据，在隔离副本演练，避免直接重置用户当前工作区。

## 21. 关键设计决策与扩展方向

### 21.1 已实现的设计取舍

| 决策 | 获得的能力 | 代价或限制 |
|---|---|---|
| 显式 StateGraph | 控制顺序、并行和有限修复，可解释执行轨迹 | 增加节点契约和状态维护成本 |
| LLM 负责判断、程序负责数字和硬规则 | 降低模型改写事实与费用的影响 | 规则需要维护，不能覆盖全部现实约束 |
| 先确认地点顺序再查询路线 | 交通证据与活动对应，便于校验 | 当前近邻排序不保证全局最优 |
| 严格结构化计划 | 前端稳定展示、精确修改和可测试 | 多专家上下文增加输入 Token |
| 本地 Embedding | 不依赖额外 Embedding Key | 需要模型下载、CPU 与缓存管理 |
| 原计划深拷贝后增量修改 | 保留未涉及范围，失败不破坏原版 | 可行替换空间较小，部分请求被拒绝 |
| JSON 版本快照 | 简单恢复、自包含、版本可追踪 | 数据冗余，复杂分析不方便 |
| SQLite 与内存任务 | 本地部署简单，组件数量少 | 写入吞吐和多进程任务共享受限 |

### 21.2 后续可扩展项

以下是设计建议，当前没有作为已完成功能实现：

1. **持久任务与共享事件：** 把任务状态、结果与事件游标迁移至共享基础设施，再考虑多 worker。仅增加 uvicorn workers 会使 POST 和 SSE 可能落到不同进程。
2. **更强的路线优化：** 结合真实路线矩阵、开放时段和体力约束优化每日分组；需要控制 O(n²) 工具查询成本。
3. **实时费用和营业信息：** 为票价、住宿、预约增加可靠来源及失效策略，替换统一经验上限。
4. **个人知识融合：** 显式传递 user_id，检索系统与个人集合，保留出处并防止跨用户资料泄露。
5. **独立人工评审：** 审核检索标签与旅行安排，补充可执行性和偏好符合度评价。
6. **前端职责拆分：** 将任务流、版本、编辑和数据请求拆为可复用 composable，降低 TripMindView 单文件复杂度。
7. **生产运行验收：** 本机 Docker 构建、启动与卷恢复已通过；后续执行干净机器源码复装，公网发布前另做认证、代理、限流和负载检查。

## 22. 源码阅读路线与理解检查

### 22.1 按调用链阅读

| 顺序 | 文件与重点符号 | 阅读时要回答的问题 |
|---:|---|---|
| 1 | models.py：TravelRequest、ItineraryPlan、修改请求 | 输入输出是什么？字段层能保证什么？ |
| 2 | validation.py：estimate_budget、validate_plan | 哪些结论来自程序？失败如何表达？ |
| 3 | providers.py：Providers、search、weather、route、knowledge | 外部数据如何转为候选与证据？ |
| 4 | tools/amap_adapter.py：_get、call_tool | 工具名如何落到 REST？何时重试？ |
| 5 | workflow.py：State、LLM.ask、build_workflow、generate | 谁先执行？并行如何汇合？何时退出？ |
| 6 | editing.py：EditIntent、parse_edit、modify | 模型解析和程序修改如何分工？ |
| 7 | adjustments.py：adjust | 哪些字段允许改变？不变范围如何保证？ |
| 8 | storage.py：checked、Store.create/revise/restore | 保存前为何再校验？如何避免覆盖？ |
| 9 | routers/tripmind.py：Jobs、events、各端点 | 身份、异步任务和 HTTP 语义如何衔接？ |
| 10 | TripMindView.vue：submit、stream、edit、restoreVersion | 表单、SSE、版本预览如何变成用户体验？ |
| 11 | main.py、auth.py、database.py | 应用、鉴权、连接与生产静态路由如何启动？ |
| 12 | scripts 与 backend/tests | 如何复现、维护和验证上述行为？ |

前八行的普通文件名默认位于 `S/travel_agent/tripmind/`；amap_adapter.py 位于 `S/travel_agent/tools/`；接口位于 `S/backend/app/routers/`；前端位于 `S/frontend/src/views/`。

### 22.2 六个重要问题

**问题一：LangChain 和 LangGraph 分别做什么？**

LangChain 统一模型、消息、结构输出与检索适配；LangGraph 定义节点、状态合并与执行顺序。本项目的费用与版本规则是业务代码，不能归因于框架自动完成。

**问题二：为什么不只用一个提示让模型输出全部行程？**

拆分后可以并行取得事实、限制每个角色的输出范围，并用确定性规则约束结果。代价是上下文与实现复杂度增加，并非角色越多就一定质量越高。

**问题三：RAG 是否彻底解决幻觉？**

不能。RAG 提供可引用资料，POI/路线核验与结构规则约束部分事实字段；资料本身、自由文本理由和现实变化仍有边界。

**问题四：通过预算校验是否意味着真实费用一定足够？**

不能。通过说明当前假设下的估算上界未超用户预算；真实门票、住宿和其他支出尚需确认。

**问题五：SSE 断了，计划会丢吗？**

只断开读取通常不会取消后端任务。同一进程内可按游标重连，完成计划会保存；进程重启会丢失未完成任务与事件，已保存版本仍在 SQLite。

**问题六：恢复历史为什么还要新建版本？**

这样保留完整修改顺序，也能再恢复到其他版本。恢复是一次新的写操作，仍需版本比较和校验；它不会自动把历史天气更新为当前天气。

### 22.3 设计复述建议

能够准确复述以下链路，基本即可建立项目整体理解：

```text
Vue 表单与 JWT
→ FastAPI 创建内存任务并返回 job_id
→ SSE 订阅进度
→ StateGraph 两阶段并行专家协作
→ 高德提供事实，本地 RAG 提供攻略
→ 模型提供选择与排程，程序计算费用和修正时间
→ validator 与 Store 两次检查
→ SQLite 保存完整快照
→ 前端结构化展示
→ 编辑解析生成有限命令
→ 深拷贝、工具重查、全局校验
→ 事务核对版本后保存新快照
```

## 23. 术语、证据索引与文档维护

### 23.1 术语表

| 术语 | 本项目中的含义 |
|---|---|
| Agent / 专家 | 有独立任务目标、提示与输出 Schema 的 LLM 角色 |
| StateGraph | 节点执行、状态写入、并行汇合和条件转移的显式图 |
| Reducer | 多个更新到达同一状态字段时的合并规则 |
| POI | 地图兴趣点，具有 ID、名称、坐标等字段 |
| Evidence | 可追溯事实记录，供活动、路线和天气引用 |
| RAG | 将检索资料作为上下文提供给生成模型 |
| Embedding | 将文本编码为可比较的向量 |
| Schema | 数据结构与字段约束，不等同于业务事实正确性 |
| SSE | 基于 HTTP 的服务器到客户端单向事件流 |
| 乐观并发控制 | 客户端提交所读版本，服务端拒绝过期写入 |
| CAS | 比较当前状态与预期状态，一致才提交更新的语义 |
| 快照 | 某一版本的完整数据副本 |
| WAL | SQLite 预写日志模式，改善读写协作但仍是单写者 |
| Token | 模型输入/输出计量单位，不等同于字符或实际货币扣费 |

### 23.2 验收证据索引

以下文件均位于 `R/docs/`，按需求阅读，无需把所有报告串成主调用链：

| 文件 | 内容 |
|---|---|
| architecture.md | 简版架构和执行边界 |
| api_contract.md | 简版契约与接口 |
| validation-summary.json | 主工程验收状态汇总 |
| core-coverage.json | 核心包语句覆盖机器数据 |
| budget-structure-fix.md | 预算结构故障原因与修复证据 |
| budget-fix-live-results.json | 默认表单真实调用与修复记录 |
| stage4-live-results.json | 局部编辑、权限、版本与恢复 |
| adjustments-live-results.json | 改期、费用及住宿调整 |
| rag-heldout-report.json | 保留检索集指标与限制 |
| v1-v2-comparison.json | 正式对照汇总 |
| citation-support-report.json | 结构引用支持核对 |
| stage5_evaluation_report.md | 质量、时延、Token 与评测限制 |
| backup-restore-results.json | 隔离备份恢复演练 |
| stage6_deployment_report.md | 本机 Docker 构建、真实业务、重启与卷恢复验收 |

独立人工审核材料位于 `R/evals/human-review/`，空白表格代表待审核，不是审核通过。源代码定位与 SHA-256 指纹见配套 `technical-guide/source-index.json`，便于识别本文依据的源码是否后来发生变化。

### 23.3 结构图与离线文档维护

10 张 SVG 图位于 `docs/technical-guide/diagrams/`，同名 `.mmd` 保存可编辑 Mermaid 拓扑。SVG 是配套构建脚本生成的静态排版图，Mermaid 文件保存相同节点和有向边，二者视觉布局可以不同。

生成入口：

```powershell
.\runtime\main312\Scripts\python.exe .\scripts\build_technical_guide.py
```

脚本从本文构建 HTML，内嵌 SVG 和 CSS，没有 CDN、在线脚本或字体依赖。章节导航由标题自动生成。浏览器可搜索、跳转章节，也可使用打印功能导出 PDF；本文交付物为 Markdown、HTML 和结构图源码，不把未检查的打印结果作为已交付 PDF。

源码行为发生变化时，应同步更新相关章节、图拓扑和验收证据，重新生成文档并检查源文件指纹。未来设计不能直接加入“当前架构”图；验收状态以实际证据更新。
