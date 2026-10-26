> 阶段时点记录：保留下文当时的测试数、限制与操作。当前能力/证据见 TripMind_项目技术文档.md、acceptance-matrix.md、validation-summary.json；后续进展不反向改写历史记录。

# Stage 0：来源与运行入口审计

审计日期：2026-10-26（Asia/Shanghai）。证据以本地固定 Commit 和实际运行结果为准，原始实施方案单独保留于 `project-plan-v1.0.md`。

| 角色 | 仓库 | 原始 Commit | 分支 | 许可证文件 |
|---|---|---|---|---|
| 唯一主项目 | a805026135/travel-planning-agent | 73240af9e768f923aecb0c710d118d7333c0cb6a | master | 根 LICENSE：MIT，原版权信息保留 |
| 架构参考 | LiYiYiMUA/Travel-Agent | 5817cb24f5015d7a73d4d71844c3722d33ab623c | main | Git 跟踪文件中未发现 LICENSE/COPYING/NOTICE |
| 工程参考 | sarakshnbzg/tripbreeze-ai | 5edc4efc687f4816691a87e58bb1a01919512261 | main | Git 跟踪文件中未发现 LICENSE/COPYING/NOTICE |

源地址记录在 `../repos.lock.json`。仅主项目作为 TripMind 业务底座；两个参考仓库独立存放。未引入第二套前端、认证或数据库到主项目。未发现许可证文件不等于获得复制与再发布许可，后续复用参考代码前需确认授权。

## 实际入口与差异

- 主项目的代码根是 `aggentic_RAG/`，而不是方案示意的根目录。FastAPI 入口为 `backend/app/main.py`，原工作流为 `travel_agent/graph/workflow.py`，前端为 `frontend/`。保留全部 import 和原 API 路径。
- 主项目 README 声称 Python >=3.11，但 `graph/nodes.py` 包含 3.12 的 f-string 语法，3.11 实测 SyntaxError。生产基线固定为独立 Python 3.12.15，不为支持 3.11 改写业务工作流。
- 主项目 pyproject.toml 仅提供工具配置；未使用 README 的 `pip install -e .`，而是安装真实依赖并由启动器设置原有导入路径。原依赖清单没有完整声明 PyJWT 和测试依赖，本工作区已补齐并冻结。
- 主项目默认 MCP JSON 不在 Git 中。新增工作区空配置及本地默认空配置，工具未接入时明确显示未初始化，不伪造结果。
- Travel-Agent 没有 requirements/pyproject/package 清单。由实际 import 推导 `requirements/travel-agent.in`，安装结果冻结为 `travel-agent-py311.lock`。入口为 `backend/api_server.py` 和 `frontend/streamlit_app.py`，前端不是 Vue；RAG 使用 Chroma Cloud。
- TripBreeze 要求 Python >=3.13，自带 `uv.lock`，使用 Python 3.13.17 + `uv sync --locked`。入口为 `app.py`/`presentation/api.py`，前端为 Next.js。数据库是认证和历史功能的必需依赖，不可用 SQLite 替换后声称原始系统已复现。

## 本轮最小修改

主项目补丁 `patches/main-baseline.patch`：

1. 测试 SQLite fixture 原本 yield None，导致认证与会话测试无法执行；现在返回独立连接并关闭。
2. `/api/auth/me` 的旧测试错误地期望匿名访问成功；按实际鉴权契约验证 401。
3. 测试 JWT key 增加长度；本地真实运行使用随机 key。
4. settings 的 dotenv 改为保留进程环境变量优先级，避免空 `.env` 覆盖测试/部署注入值。
5. 酒店失败提示增加自行核实房价与可订情况，保持明确不可用状态。

TripBreeze 补丁 `patches/tripbreeze-windows-test.patch` 只修复测试中的路径分隔符断言，使用 Path.as_posix；业务源码未修改。Travel-Agent 业务源码未修改，仅创建被 Git 忽略的本地配置。

Git HEAD 均保留原始上游 SHA，修改以工作区补丁追踪，可通过 `git diff` 审查；根目录的部署脚本、锁文件及报告单独版本管理。

## 安全与外部依赖检查

- 未发现或借用任何真实 API 凭据；未执行付费 Provider 请求。
- 生成随机 JWT/session secret，禁用默认管理员名单，没有执行上游 `scripts/create_admin.py`。该脚本仍含固定弱口令，记录为风险而非自动运行。
- 主项目 MCP 与 modify 模块存在 `verify=False`；本轮没有配置远程 MCP，不作为公网生产配置验收通过，真实联调前修复。
- 所有六个应用服务仅监听 127.0.0.1。日志、环境文件、缓存和仓库副本不进入根管理仓库。
- 主项目原输入、认证和知识库隔离机制继续保留；当前只验证基础隔离路径，不能据此宣称全面安全审计通过。

## Gate 0

主底座来源、许可证、启动入口、依赖和本机运行环境已明确，可开展 Stage 1。参考项目代码授权仍待确认，保持独立运行。公网生产安全、真实工具服务和完整业务复现仍需后续验收。
