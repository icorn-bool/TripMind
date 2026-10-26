> 阶段时点记录：保留下文当时的测试数、限制与操作。当前能力/证据见 TripMind_项目技术文档.md、acceptance-matrix.md、validation-summary.json；后续进展不反向改写历史记录。

# Stage 1：基础部署验收报告

日期：2026-10-26，Asia/Shanghai。范围是三个基础仓库的本机部署与原系统初步复现；尚未完成整个 TripMind 项目，也未通过完整 Gate 1。

**后续更新**：在本报告的初始部署之后，已接通真实 DeepSeek，完成本地中文 RAG（21 来源/41 块）、真实 SSE 规划和历史保存，主后端测试增至 113 项通过。完整最新情况与剩余高德 Key 要求见 `deepseek-integration.md`；下面保留初始阶段记录。

## 已验证

| 检查 | 结果 | 证据 |
|---|---|---|
| 三仓库克隆、SHA、许可证检查 | 完成 | repos.lock.json、stage0_source_audit.md |
| 三个独立 Python 环境与前端依赖 | 完成 | dependency_matrix.md、requirements/*.lock、各仓库锁文件 |
| 主项目离线测试 | 105 passed | logs/main-tests.log |
| TripBreeze 后端离线测试 | 453 passed | logs/tripbreeze-tests.log |
| TripBreeze 前端类型检查与单元测试 | 66 passed / 12 files | logs/tripbreeze-frontend-tests.log |
| Vue、Next 生产构建 | 两项通过 | logs/main-frontend-build.log、logs/tripbreeze-frontend-build.log |
| 六个服务 HTTP 探测 | 全部 200 | service-status.json |
| 主项目真实 HTTP 登录/认证/会话 CRUD/隔离 | 通过 | smoke-results.json |
| 主项目重启后 SQLite 会话保留、旧 JWT 有效 | 通过 | restart-results.json |
| 本地 Chroma 跨进程写入与检索 | 通过，显式合成向量 | smoke-results.json；不等同真实 Embedding/RAG 验收 |
| Travel-Agent 原显式 /mock-plan 测试入口 | 通过 | smoke-results.json；返回内容为模拟数据 |
| Travel-Agent Redis/PostgreSQL 集成测试 | 2 failed | logs/travel-agent-tests.log；本机未安装服务 |

合计 624 项现有离线测试通过（105 + 453 + 66），另有 2 项依赖外部基础服务的测试未通过。没有将失败测试标记为 skip 或删除。TripBreeze 首轮 452 passed / 1 failed，失败为 Windows 路径断言；修复测试后 453 passed。主项目失败与修复过程见 Stage 0 和原始日志。

页面入口：主项目 5173、Travel-Agent 8501、TripBreeze 3000；后端分别 8765、8080、8100。应用仅本机监听，进程状态存于 runtime/services.json，日志存于 logs。重复启动检查和主项目真实重启均已执行。

Next 构建与开发服务曾同时使用 .next 导致构建失败；停止开发服务后重新生产构建通过，运行切换为 next start。setup 脚本会先停止本工作区管理的服务，再安装和构建，防止重现该冲突。

## 未验证与阻断

1. 没有 DashScope/OpenAI 兼容 LLM、SerpAPI、高德/MCP、QWeather 或 Chroma Cloud 真实凭据。未执行任何真实行程生成或实时 POI/天气/路线请求。
2. 主项目知识文档未通过真实 Embedding 入库；只验证了 Chroma 本地存储，不宣称 RAG 语义检索效果。SSE 单元路径通过，完整真实规划 SSE 仍需联调。
3. Travel-Agent 的 Redis/PostgreSQL 未运行；当前只有进程、页面和显式 Mock 基础链路。它的完整任务、事件流及持久化未验收。
4. TripBreeze 数据库未配置，登录、用户历史及持久化 checkpoint 不能实际使用；/healthz 是轻量存活检查。
5. 本机没有 Docker。deploy/compose.infra.yml 和 infra-start.ps1 仅准备好配置，未实测镜像、卷、数据库重启及干净环境容器部署。Stage 6 未完成。
6. 全新机器安装未执行；setup.ps1 已在当前工作区完整回归运行成功，包括停止已有服务、SHA 检查、补丁幂等检查、独立依赖同步与两个前端构建，日志为 logs/setup-verification.log。这是当前工作区复装验证，不冒充干净环境验收。

## Gate 1

**状态：基础部署完成，完整 Gate 1 待验收。** 需要补齐外部服务与凭据，完成真实规划、SSE、知识入库/检索、POI/天气及历史保存闭环，再进入 Stage 2/3。当前保留原 V1，不新增 V2 工作流。
