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
