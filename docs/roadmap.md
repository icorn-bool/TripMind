# 后续实施顺序

已从基础部署继续推进 DeepSeek 和本地 RAG 联调，完整 Gate 1 仍待高德真实调用验收。

| 阶段 | 当前状态 | 下一次验收内容 |
|---|---|---|
| Stage 0 来源和环境 | 基础审计完成 | 后续复用参考代码前补授权；处理真实联网前 TLS 风险 |
| Stage 1 原系统复现 | DeepSeek、本地真实 RAG、SSE 规划与会话保存已通过；完整 Gate 待验收 | 高德 POI/天气/路线 Key 与真实闭环；参考项目数据库独立待验收 |
| Stage 2 契约和工具 | 未开始 | 请求、证据、预算、结构化输出和 Provider 错误语义 |
| Stage 3 多 Agent V2 | 未开始 | 独立 StateGraph、专家职责、状态合并、限次恢复，保留 V1 |
| Stage 4 行程与修改 | 未开始 | 硬预算/时间校验、局部编辑、历史版本和前端联动 |
| Stage 5 质量评测 | 未开始 | 固定场景、RAG 标注、V1/V2 质量与成本对照 |
| Stage 6 容器交付 | 未开始 | 完整镜像/Compose、干净环境、卷持久化、重启恢复 |

后续继续使用 repos/travel-planning-agent/aggentic_RAG 作为唯一业务底座；不合并参考项目的 Next/Streamlit、PostgreSQL 认证或完整 Graph。每一步先验收再扩展。
