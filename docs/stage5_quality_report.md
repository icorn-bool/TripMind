# Stage 5：工程回归与质量评测

日期：2026-10-26。

主后端完整测试 **182 passed**。新增 travel_agent.tripmind 包语句覆盖672/714，**94.12%**，不包含前端与整个上游代码。日志 logs/budget-fix-tests.log，机器证据 core-coverage.json。包括真实来源约束、城市隔离、预算拒绝、路线时间、受限重试、并行状态汇合、版本CAS、用户隔离、SSE重放、全局模型配置管理员权限。

30个固定规则场景全部符合预期：24个有效安排、6个预算过低明确拒绝。这里显式使用离线 Provider/LLM 夹具，覆盖2–7天、1–5人、1–3个每日活动和三类交通；它验证工程规则，不验证真实推荐水平。

21份原始攻略、41块加入城市、文件ID、标题、块编号及索引时间。50个问题通过真实本地 BGE 检索，未加城市过滤的文档 Recall@5=1.0。问题与文档标签由开发代理编写，未经独立人工审核，有同源资料偏差；不是泛化能力结论。

真实外部闭环单独记录在 stage3-live-results.json、stage4-live-results.json：DeepSeek与高德并非离线夹具。前端生产构建通过，产物未包含配置中的私密 API Key。浏览器验收涵盖注册、生成、自然语言修改、版本预览/恢复、刷新与手机布局。

本阶段工程回归通过。正式独立质量验收仍需人工评价行程合理性及来源有效性，并以相同城市、日期、预算、重复次数对照 V1/V2 的质量、时延、Token和失败率。当前数据不支持声称 V2 比 V1 更好。费用和开放时间依旧明确未核实。

复现：运行 scripts/evaluate_tripmind.py，案例和输出位于 evals/rag_cases.json、rule_results.json、rag_results.json，摘要 stage5-evaluation-results.json。真实向量模型使用已有固定缓存，无需付费 Embedding API。

最终检查新增Windows路径回归：正常SPA深链接200，未知API、文档子路径和JS资产404；独立临时目录测试通过，真实8765接口再次核验通过。
