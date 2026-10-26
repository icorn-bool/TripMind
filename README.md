# TripMind · 基础部署工作区

2026-10-26 已完成三个仓库拉取、版本锁定、隔离依赖安装、前后端本机启动，并继续完成 DeepSeek 和本地中文 RAG 联调。地图、天气与参考项目数据库联调仍待完成；尚未开始 V2 多 Agent 改造。

**后续进展：DeepSeek 已真实接通，本地中文 RAG 已入库 21 个文件、41 块，真实规划/SSE/历史保存已验证，主后端 113 项测试通过。统一配置放在本目录 `.env`，当前还需填写 `AMAP_WEB_SERVICE_KEY`。** 详见 [DeepSeek 接入记录](docs/deepseek-integration.md)。

| 项目 | 页面入口 | API 文档 | 当前状态 |
|---|---|---|---|
| 主项目 travel-planning-agent | <http://127.0.0.1:5173> | <http://127.0.0.1:8765/docs> | DeepSeek/本地 RAG/SSE/SQLite 可用；高德 Key 待配置 |
| 架构参考 Travel-Agent | <http://127.0.0.1:8501> | <http://127.0.0.1:8080/docs> | Streamlit/FastAPI 可用，显式 Mock 接口通过；真实模型和持久化待配置 |
| 工程参考 TripBreeze | <http://127.0.0.1:3000> | <http://127.0.0.1:8100/docs> | Next 生产构建/FastAPI 可用；登录、历史和规划需要数据库及 API Key |

所有入口只监听本机回环地址。主项目已完成生产前端构建，也可通过 <http://127.0.0.1:8765> 查看构建后的页面；开发入口 5173 带有 API 代理。

## 日常操作

在 PowerShell 中执行：

```powershell
cd E:\AI-Agent\TripMind
.\scripts\start.ps1                 # 六个服务，重复启动不会创建多份
.\scripts\status.ps1                # HTTP 可达性检查
.\scripts\stop.ps1                  # 核对 PID、启动时间和路径后停止自己的进程树
.\scripts\start.ps1 -Project main   # 仅主项目；还支持 travel-agent/tripbreeze
.\scripts\test.ps1                  # 113 + 453 + 66 项离线测试
.\runtime\main312\Scripts\python.exe .\scripts\smoke.py
```

首次安装或恢复依赖：`.\scripts\setup.ps1`。该脚本会停止本工作区已管理的服务、验证固定 Commit、应用最小补丁、同步依赖并构建前端，最后再运行 `start.ps1`。需要联网；已有 `.env` 不会覆盖。若缺少 Codex 自带 Python，可通过 `-BootstrapPython C:\path\to\python.exe` 指定可用解释器。

启动日志位于 `logs/<服务名>.out.log` 和 `.err.log`。HTTP 200 表示进程可访问，**不代表外部 API 或业务闭环已就绪**；`status.ps1 -Json` 可查看后端返回的详细状态。

如果手动操作 Git 时提示仓库所有者不同，可仅对当前命令指定可信工作区，例如 `git -c safe.directory=E:/AI-Agent/TripMind/repos/travel-planning-agent -C E:/AI-Agent/TripMind/repos/travel-planning-agent diff`。setup 已对各固定路径作同样处理，没有修改全局 Git 安全设置。

## 配置真实服务

请在本地文件中填写凭据，不要提交到 Git：

- 主项目：本工作区根目录 `.env` 中填写 `DEEPSEEK_API_KEY` 和 `AMAP_WEB_SERVICE_KEY`，本地 Embedding 无需密钥。JS 地图另填 `VITE_AMAP_KEY`、`VITE_AMAP_SECURITY_CODE`。旧百炼凭据和 MCP 仍可选用，优先使用根配置；详见接入记录。
- Travel-Agent：`repos/Travel-Agent/backend/.env` 中配置 OpenAI 兼容模型、QWeather 和 Chroma Cloud。它的 RAG 实际使用 Chroma Cloud。
- TripBreeze：`repos/tripbreeze-ai/.env` 中配置 `OPENAI_API_KEY`、`SERPAPI_API_KEY`、`DATABASE_URL`。缺少数据库时仅页面和健康接口可用，认证与历史不可用。构建 RAG 使用其原始 `scripts/rebuild_rag.py`，会调用真实 Embedding 服务。

主项目 JWT 和 TripBreeze session secret 已本地随机生成；没有建立默认管理员账号，`ADMIN_USERS` 为空。修改配置后先 `stop.ps1` 再 `start.ps1`。不要运行上游默认弱口令的 `create_admin.py`。

## 可选的参考项目数据库

本机未安装 Docker、PostgreSQL、Redis。已提供 `deploy/compose.infra.yml`，**尚未实际构建或启动验证**。安装并启动 Docker Desktop 后执行：

```powershell
.\scripts\infra-start.ps1
.\scripts\test.ps1 -WithInfrastructure
```

该脚本启动本机 `15432` PostgreSQL 和 `16379` Redis，分别创建 `tripbreeze`、`travel_agent` 数据库并更新参考项目连接配置。密码来自被忽略的 `runtime/infra.env`。已有数据库卷不会重建。此配置只服务参考项目；主项目继续使用原有 SQLite/Chroma。

## 工程组织与证据

```text
TripMind/
  repos/          三个独立 Git 仓库，未相互合并
  runtime/        独立 Python、虚拟环境、缓存、进程记录和本地凭据
  scripts/        安装、启动、停止、测试与存储探针
  requirements/   主项目和 Travel-Agent 的实测依赖锁定
  patches/        最小修复补丁，原始 Commit 保持不变
  config/         MCP 空配置和填写示例
  deploy/         参考项目可选数据库 Compose
  docs/           原始方案、审计、验收报告和 JSON 证据
  logs/           安装、构建、测试及运行原始日志
  repos.lock.json 三仓库地址、分支、SHA 与许可证结果
```

主仓库 MIT 声明保留；两个参考仓库未发现许可证文件，当前独立运行和研究，不将其业务代码并入主项目。详见 [源码审计](docs/stage0_source_audit.md)、[部署验收](docs/stage1_baseline_report.md)、[依赖矩阵](docs/dependency_matrix.md) 和 [后续路线](docs/roadmap.md)。
