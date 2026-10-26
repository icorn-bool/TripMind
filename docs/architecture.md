# TripMind 架构与状态流

更新：2026-10-26。源码底座固定为 travel-planning-agent 的 73240af9e768f923aecb0c710d118d7333c0cb6a。实际代码根是 repos/travel-planning-agent/aggentic_RAG，保留原目录、SQLite、Chroma、Vue3、认证与SSE。

```mermaid
flowchart TD
  UI[Vue3 TripMind 页面] --> API[FastAPI JWT与SSE]
  API --> C[Coordinator 请求与预算前置校验]
  C --> A[Attraction 景点专家]
  C --> W[Weather 天气专家]
  A --> P[高德POI与本地RAG]
  W --> T[高德日期预报]
  A --> COL[Collector 汇总证据]
  W --> COL
  COL --> R[Route 真实路线工具]
  COL --> B[Budget 计算与文字建议]
  R --> I[Itinerary 行程专家]
  B --> I
  I --> V[Validator 预算时间来源硬校验]
  V -->|有限修复| I
  V -->|通过| DB[SQLite 不可覆盖版本快照]
  DB --> API
  API --> UI
  UI --> EDIT[活动替换或日期预算调整]
  EDIT --> V
```

## 职责

| 模块 | 判断与输出 | 实现 |
|---|---|---|
| Coordinator | 请求合法性、费用估算可行性、执行边界 | 确定性节点；不将纯函数冒称LLM Agent |
| Attraction | 从真实候选选择景点、结合偏好与攻略 | 独立LLM专家 + Provider |
| Weather | 分析实际日期天气风险，未知日期明确说明 | 独立LLM专家 + Provider |
| Route | 查询实际距离、时长、方式与来源 | 确定性工具节点 |
| Budget | Decimal费用计算；LLM提供取舍与风险建议 | 计算器 + 独立LLM专家 |
| Itinerary | 给定地点/日期/顺序下安排活动时长和理由 | 独立LLM专家；程序校正路线与缓冲时间 |
| Validator | 地点、证据、日期、总额、时间和交通校验 | 确定性规则 |

这是四类LLM专家和明确的调度/工具/校验节点，不以节点数量作为“多Agent能力”的证明。V2从不把V1完整规划流当子图调用。

## 并行与状态

第一轮Attraction/Weather并行，各写独立attraction_result/weather_result；Collector单点去重证据。第二轮Route/Budget并行，分别写route_result/budget_result。轨迹trace采用列表Reducer，其余共享字段不由并行节点同时覆盖。State只保存可序列化数据，不保存数据库连接或HTTP客户端。

V2最多8次模型尝试、32次逻辑工具调用、180秒总时限、30步Graph递归限制；规划硬规则修复最多2轮。单个结构输出首次不合格时修复1次，也计入8次上限。高德短暂限流/超时/5xx最多3次HTTP尝试，逻辑工具次数与底层HTTP次数不同。

## 可信度边界

POI身份/坐标来自高德；路线为查询时估计；天气仅使用实际返回日期。攻略是静态知识，采集/发布日期未知时保留unknown，不将索引时间冒充发布日期。票价、开放时间与预约仍未核实。费用来自本地规划假设，不是实时报价。

攻略经过城市、知识类型、相关度过滤；可按发布日期新鲜度过滤，未知日期不会被当作新鲜资料。相似度阈值在校准集上固定，保留独立测试结果，不能把高相似度等同于事实已核实。

## 存储与并发

SQLite沿用原users/sessions等表，新增tripmind_plans与tripmind_versions。所有读写限定所有者；不存在与越权均返回404。BEGIN IMMEDIATE及expected_version实施比较交换；过期写入409。恢复历史创建新版本，旧快照保留。

V2任务是进程内作业，4并发、全局12个排队/运行、每用户2个未完成任务、5分钟10次提交；完成/失败记录保留约30分钟供SSE重放。重启中止未完成任务，已保存计划及JWT密钥保留；没有宣称任务队列支持断点恢复。

## 编辑

单个活动替换仅重查相邻路线，保持未涉及日期及稳定活动ID，重新计算费用并全局校验。整体改期保持原天数、活动与路线，重新查询天气；预算/住宿调整保持每日活动不变。超预算或时间不满足时不保存，用户可读取原版或恢复旧版。

## 实际模块

- travel_agent/graph/workflow.py：兼容V1基线。
- travel_agent/tripmind/workflow.py：V2图、角色提示、结构修复与调度。
- models.py / validation.py：契约与硬规则。
- providers.py / rag_metadata.py：事实边界、检索政策与元数据。
- editing.py / adjustments.py：活动替换、日期与费用调整。
- storage.py：用户隔离、版本快照与CAS。
- backend/app/routers/tripmind.py：任务、SSE、历史及修改API。
- frontend/src/views/TripMindView.vue：结构化页面；复用原地图/认证组件。
