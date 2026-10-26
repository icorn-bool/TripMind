> 阶段时点记录：保留下文当时的测试数、限制与操作。当前能力/证据见 TripMind_项目技术文档.md、acceptance-matrix.md、validation-summary.json；后续进展不反向改写历史记录。

# Stage 3：独立 V2 多智能体验收

日期：2026-10-26。代码：travel_agent/tripmind/workflow.py；原 V1 工作流保留。

流程：Coordinator → Attraction 与 Weather 并行 → Collector → Route 与 Budget 并行 → Planner → Validator → 最多两次定向修复。四个专家均有独立任务提示、结构化输入输出和真实模型调用；预算求和、路线和硬校验仍由确定性程序/工具执行。V2 不调用 V1 总流程。

共享状态只保留可序列化数据，各并行分支写入独立字段；trace 使用明确 reducer。工具最多32次、模型最多8次、Graph递归上限30、全局超时180秒。失败不生成伪造路线或合格方案。费用上下文改用 ContextVar，隔离并发任务，保留旧调用接口。

验收：

- 后端148项测试通过；新增用例覆盖并行屏障、独立专家、未知天气、虚构POI、交通查询不重复及修复上限。
- DeepSeek + 高德 + 本地RAG真实运行通过，生成2日4活动，费用估算上界680元，预算2000元。
- 来源包含 local_guide、poi、weather、route；所有地点和交通保留真实来源。
- 真实运行进行了1次定向修复后通过；模型5次、工具7次。trace 和 token 记录保留。

证据：stage3-live-results.json、v2-live-plan.json、logs/stage3-tests.log、logs/stage3-live.log。

Gate 3：通过。可以接入版本持久化与页面。该阶段尚未宣称局部编辑、UI闭环或V1/V2质量收益已通过；费用仍是估算而非报价。
