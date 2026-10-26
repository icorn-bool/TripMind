> 阶段时点记录：保留下文当时的测试数、限制与操作。当前能力/证据见 TripMind_项目技术文档.md、acceptance-matrix.md、validation-summary.json；后续进展不反向改写历史记录。

# Stage 2：契约、来源与规则验收

日期：2026-10-26。以 Stage 1 真实联调通过为起点，继续使用原主仓库。

新增 travel_agent/tripmind/models.py、providers.py、validation.py：

- TravelRequest 明确单城市2–7天、人数、CNY 总预算、活动数与每日时段；非法日期、超长偏好、额外字段被拒绝。
- ToolResult 区分 ok/partial/unavailable/error；Evidence 带来源类型、地址、时间与稳定标识。
- Poi 使用真实地图 ID 与坐标，并过滤停车场、售票处、出入口等附属设施。
- 系统 Chroma 已原位更新41个块的城市、文本块和来源元数据；V2 检索按城市过滤，不更换向量系统。
- BudgetBreakdown 使用 Decimal 分类求和。费用明确为规划假设，含餐饮/住宿/市内交通/门票，不含大交通和购物；不把估算当报价。
- ItineraryPlan 将每日活动、地图路线、费用、引用及校验报告持久化为结构化数据。
- 硬规则覆盖预算总和/上界、日期范围、活动/交通/15分钟缓冲、地点和来源一致性、天气日期及内容一致性。

验收：主后端143项测试通过，包含30项新契约、规则和附属设施过滤用例；日志 logs/stage2-tests.log。旧工作流继续可用。

Gate 2：通过。可以构建独立 V2 Graph。完整检索 Recall@K、引用支持率及多 Agent 收益不在此阶段宣称通过，留待 Stage 5 实测。
