# TripMind 结构化数据契约

当前模型位于主项目 travel_agent/tripmind/models.py。原 /api/plan、/api/auth、SSE、会话接口保留。

| 对象 | 核心字段与约束 |
|---|---|
| TravelRequest | destination 单一国内城市；start_date/end_date 包含首尾2–7天；travelers为总人数；budget为全体旅行者的CNY总预算；needs_lodging、indoor_only、daily_start/end、activities_per_day |
| ToolResult | status、provider、data、retrieved_at、source_url、error；不可用不补写成成功 |
| Evidence | source_id、source_type、provider、source_url、retrieved_at、valid_until、fields；资料日期未核实必须说明 |
| BudgetBreakdown | items、estimated_min/max、currency、scope；Decimal计算，不含目的地往返大交通与购物，所有单价当前为估算假设 |
| ItineraryPlan | plan_id/version、request、days、costs、references、validation、trace；活动含稳定ID、POI、时间、坐标、来源；交通含时长和来源 |

JSON 中 Decimal 以字符串序列化，客户端只负责展示，后端执行计算。所有日期为 YYYY-MM-DD；每日活动时间为目的地本地 HH:MM。只有 validation.passed=true 的方案可作为合格方案保存。

说明：本阶段“预算通过”表示程序计算的费用估算上界不超过输入预算，不等于保证实时价格或实际支出。开放时间、门票与预约状态始终保留未核实标记，直至有明确可信来源。

## V2接口

除settings外均使用既有Bearer JWT鉴权，不通过URL传递token。

- `GET /api/tripmind/settings`：默认工作流（WORKFLOW_VERSION=v1|v2）及范围；版本化接口始终可显式调用。
- `POST /api/tripmind/jobs`：TravelRequest → 202及job_id；每用户最多2个运行任务、5分钟10次，全局最多12个排队/运行任务，4个并发执行。
- `GET /api/tripmind/jobs/{job_id}/events?after=0`：SSE进度/complete/error；after为已读取事件数，可重放；仅任务所有者可读。
- `GET /api/tripmind/plans`、`GET /api/tripmind/plans/{plan_id}`：当前用户行程列表及当前版本。
- `GET /api/tripmind/plans/{plan_id}/versions`、`.../versions/{version}`：只读版本列表与快照。
- `POST .../{plan_id}/modify`：expected_version、day_index、activity_id、keyword、indoor_only、keep_budget；仅替换一个活动。
- `POST .../{plan_id}/revise`：expected_version、message；模型解析修改范围，目标不明确返回422要求补充。
- `POST .../{plan_id}/restore`：expected_version、target_version → 新快照版本。
- `DELETE .../{plan_id}`：仅所有者可删除，级联删除该行程快照。

401表示未登录；404不区分资源不存在和不属于该用户；409为版本冲突；422为约束/证据不足；429为任务限额；503为上游暂不可用。任务记录驻内存保留30分钟，已完成行程和版本写入原SQLite，重启保留。
