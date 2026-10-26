# 实测依赖矩阵

日期：2026-10-26。各项目虚拟环境互不共享；没有修改系统 Python 或已有项目环境。

后续接入更新：主项目新增 FastEmbed 0.9.1，本地中文 BGE 模型（固定版本与 SHA 见 deepseek-integration.md）；主项目依赖锁已更新，后端测试增至 206 项通过；新增核心包语句覆盖率95.17%，Linux锁另见main-linux.lock（仅解析，未安装）。原始矩阵保留为最初部署记录。

| 项目 | Python / 环境 | 依赖来源 | 存储 | 验证 |
|---|---|---|---|---|
| 主项目 | 3.12.15 / runtime/main312 | 原两份 requirements + PyJWT/pytest/pytest-asyncio/httpx；冻结 requirements/main-py312.lock | 原 SQLite、本地 Chroma | 安装、105 测试、HTTP、重启、Chroma 存储探针通过 |
| Travel-Agent | 3.11.17 / runtime/travel-agent | 按 import 补充 requirements/travel-agent.in；冻结 travel-agent-py311.lock | Redis、PostgreSQL、Chroma Cloud | 安装和启动通过；持久化 2 测试失败，服务缺失 |
| TripBreeze | 3.13.17 / runtime/tripbreeze | 上游 uv.lock，uv sync --locked（含默认 dev 组） | PostgreSQL、本地 Chroma + OpenAI embedding | 453 后端、66 前端测试、生产构建和 HTTP 通过 |

共用工具：Windows、PowerShell、Git 2.53.0.windows.2、Node 24.14.1、npm 11.11.0、uv 0.13.5。Python 使用工作区独立下载版本，bootstrap 使用 Codex 自带 Python 3.12.14 建立。

主项目重要实测版本：FastAPI 0.162.0、Pydantic 2.14.1、LangGraph 1.2.17、LangChain 1.4.7、ChromaDB 1.5.9、OpenAI 3.37.0、Langfuse 5.0.4。精确完整版本以 lock 为准。安装成功及离线测试通过不能证明可选 Langfuse 实时调用兼容；追踪未配置，待联调。

主前端和 TripBreeze 前端分别使用上游 package-lock.json + npm ci。主前端使用 Vite 6，TripBreeze 实际锁定 Next 15.5.15。两个前端生产构建均通过。运行时主项目使用 Vite 开发服务器，TripBreeze 使用 next start；主项目构建产物也由 8765 端口 FastAPI 静态托管。

失败尝试留档：主项目 Python 3.11 的原测试结果 69 passed / 21 failed / 15 errors，含语法、fixture 和旧断言问题。该环境仅保留排障证据，不用于启动。默认 PATH 的 Python 3.13 无法执行，因此不使用；Docker、PostgreSQL、Redis 本机不可用。
