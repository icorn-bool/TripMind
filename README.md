# TripMind · 智能旅行规划系统

基于 LangGraph、DeepSeek、本地中文 RAG 和高德工具的结构化旅行规划系统，支持预算与时间约束、自然语言修改、历史行程和 Docker 本地部署。

## 从 GitHub 开始

完整业务源码位于 [source/aggentic_RAG](source/aggentic_RAG)，包含 Python 后端、Vue 3 前端、知识样本和测试；不包含私密配置、用户数据库、模型权重或依赖缓存。原许可证保存在 [source/LICENSE](source/LICENSE)，其他来源说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

Windows 上安装 Git 与 Docker Desktop（Linux 引擎）后，在 PowerShell 执行：

```powershell
git clone https://github.com/icorn-bool/TripMind.git
cd TripMind
.\scripts\configure-docker.ps1
```

在本地 `.env` 填入 `DEEPSEEK_API_KEY` 和 `AMAP_WEB_SERVICE_KEY`，再运行：

```powershell
.\scripts\download_embeddings.ps1
.\scripts\docker.ps1 build
.\scripts\docker.ps1 start
```

访问 http://127.0.0.1:8088/tripmind 并注册账号。模型从固定版本下载并验证 SHA-256，首次构建需要访问镜像与依赖仓库。配置初始化会保留已有密钥，不需要把密钥提交到 GitHub。

`source/` 是可独立构建的发布源码；`repos/` 是本机隔离开发与参考检出的目录，不提交。当本机存在主项目开发检出及 Python 环境时，`docker.ps1 build` 会先执行 `export_main_source.py` 同步源码副本。直接从 GitHub 克隆时使用已提交的副本；原生环境可继续使用 `setup.ps1`。

详细学习与维护文档：[离线 HTML](docs/TripMind_详细技术设计与源码导读.html) · [Markdown 源文件](docs/TripMind_详细技术设计与源码导读.md)。包含 24 个章节、10 张结构图、完整请求链路与源码阅读路线。

**本机 Docker 部署已验收（2026-11-27）；独立人工质量审核仍待审。** [本次交付范围](docs/non-docker-delivery.md)。 完整 [项目技术文档](docs/TripMind_项目技术文档.md)、[相对原仓库改进](docs/source_attribution.md)、[逐项验收矩阵](docs/acceptance-matrix.md)、[正式V1/V2评测](docs/stage5_evaluation_report.md)。

项目目录：`E:\AI-Agent\TripMind`。2026-10-26 已完成三仓库基础部署，并在主仓库上完成可本地使用的 V2：DeepSeek、多专家规划、真实高德 POI/路线/天气、本地中文 RAG、结构化行程、局部修改、整体改期、预算/住宿调整和历史恢复。

**Docker 使用入口：[TripMind](http://127.0.0.1:8088/tripmind)**；[API 文档](http://127.0.0.1:8088/docs)。首次在此入口注册自己的账号。容器使用独立数据库，原生入口账号与行程未自动迁移，原本机数据保留。原生开发入口 5173/8765 仍可单独使用，全部服务仅对本机开放。

支持单个国内目的地、2–7天、1–20人。程序验证预算估算上界、每日时间、真实交通时长、地点来源和版本一致性。费用为明确标注的估算，不含往返目的地的大交通与购物；门票、开放时间和预约状态仍需出行前核实。超过高德预报范围时显示天气不可用，不补写预测。

## 配置

私密凭据统一放在本目录 **`.env`**，已加入 Git 忽略。DeepSeek 和高德 Web 服务 Key 已通过真实调用验证，不必再发送到聊天。

```dotenv
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=在本地填写
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_ANALYSIS_MODEL=deepseek-flash
AMAP_WEB_SERVICE_KEY=在本地填写
EMBEDDING_PROVIDER=local
EMBEDDING_LOCAL_MODEL=BAAI/bge-small-zh-v1.5
WORKFLOW_VERSION=v2
```

`VITE_AMAP_KEY` 和 `VITE_AMAP_SECURITY_CODE` 是可选的高德 JS 地图凭据。未填时活动仍有真实高德地点链接；如需页面内地图，申请 JSAPI 凭据并填写这两项，再重新构建和启动。不要把 Web 服务 Key 填到 `VITE_` 字段。

JWT 随机密钥由初始化脚本保存在主仓库 `.env`，已有密钥不会覆盖。没有默认管理员账号，`ADMIN_USERS` 为空；普通用户不能修改全局模型配置。请勿运行上游带固定口令的 `create_admin.py`。

## Docker 启停

先启动 Docker Desktop，再在 PowerShell 执行：

```powershell
cd E:\AI-Agent\TripMind
.\scripts\docker.ps1 status
.\scripts\docker.ps1 start
.\scripts\docker.ps1 stop
```

源码或前端配置变化后执行 docker.ps1 build 再 start。脚本可定位用户安装路径，并复用已启用的本机系统代理完成构建。完整操作与备份见 [Docker 部署说明](docs/stage6_deployment.md)；实际业务与卷恢复结果见 [验收报告](docs/stage6_deployment_report.md)。

## 原生启停与验证

在 PowerShell 中运行：

```powershell
cd E:\AI-Agent\TripMind
.\scripts\start.ps1 -Project main
.\scripts\status.ps1
.\scripts\stop.ps1 -Project main
```

修改服务端配置后停止、重新启动主项目。启动全部六个服务用 `start.ps1`，停止全部用 `stop.ps1`；脚本核对进程身份后只管理本工作区进程树。日志位于 `logs/`。HTTP 200 表示存活，业务就绪以真实 Provider 和闭环报告为准。

首次安装或恢复依赖：`scripts\setup.ps1`，联网拉取锁定源码/依赖并构建前端，保留已有配置；随后执行：

```powershell
.\scripts\download_embeddings.ps1
.\runtime\main312\Scripts\python.exe .\scripts\prepare_rag.py
.\scripts\start.ps1 -Project main
```

若没有 Codex 自带 Python，用 `setup.ps1 -BootstrapPython C:\path\to\python.exe` 指定可用解释器。模型固定版本及 SHA 校验见下载脚本。完整新机器安装尚未验收；已有工作区 setup 重跑通过。Git 所有者提示可对单条命令添加 `-c safe.directory=E:/AI-Agent/TripMind`，无需修改全局配置。

```powershell
.\scripts\test.ps1
.\runtime\main312\Scripts\python.exe .\scripts\check_providers.py --live
.\runtime\main312\Scripts\python.exe .\scripts\evaluate_tripmind.py
.\runtime\main312\Scripts\python.exe .\scripts\build_main_frontend.py
```

真实 Provider 检查会使用少量 API 额度。`live_v2_api.py` 是真实生成/编辑/恢复验收脚本，同样会产生 API 调用。

## 验收结果与边界

- 主后端 **206 项通过**；新增 `travel_agent.tripmind` 核心语句覆盖率 **95.17%**，不代表整个仓库覆盖率。
- DeepSeek/高德真实生成、局部修改、跨用户隔离、冲突拒绝、恢复到新版本及重启持久化通过；浏览器桌面/390px 手机交互通过。
- 中文 RAG：21 个原始资料文件、41 块；50 个回归问题文档 Recall@5=1.0。标注由开发代理编写，未经独立人工审核，不能据此声称 V2 推荐质量优于 V1。
- 30 个明确使用离线模型和工具夹具的规则场景全部符合预期；生产前端构建和实际私密 Key 扫描通过。
- **Docker Linux 镜像构建、哈希锁安装、真实规划/编辑、重启/重新创建与独立卷恢复均已实测通过**；原生数据未覆盖，干净新机器全量复装仍未验收。操作见 [容器交付说明](docs/stage6_deployment.md)。

详细证据：[Stage 4 行程与版本验收](docs/stage4_itinerary_report.md)、[Stage 5 评测](docs/stage5_quality_report.md)、[汇总](docs/validation-summary.json)、[路线与剩余工作](docs/roadmap.md)。

## 三个基础仓库

| 仓库 | 入口 | 用途与状态 |
|---|---|---|
| travel-planning-agent | [主页面](http://127.0.0.1:5173/tripmind) / [API](http://127.0.0.1:8765/docs) | 唯一业务底座；保留 V1，新增独立 V2 图与版本化页面 |
| Travel-Agent | [Streamlit](http://127.0.0.1:8501) / [API](http://127.0.0.1:8080/docs) | 架构参考；页面可访问，持久化缺 PostgreSQL/Redis，2项集成测试明确失败 |
| TripBreeze | [Next](http://127.0.0.1:3000) / [API](http://127.0.0.1:8100/docs) | 工程参考；453后端、66前端测试通过，真实认证/历史仍需其数据库与外部服务 |

主项目不依赖参考项目数据库。可选 `deploy/compose.infra.yml` 与 `scripts/infra-start.ps1` 尚未启动实测。

三仓库保留独立 Git 历史及固定 SHA，详见 `repos.lock.json`。主仓库 MIT 声明保留；另两个仓库未发现许可证文件，当前独立运行研究，未将其业务代码并入主项目。变更保存在根仓库累计补丁 `patches/main-baseline.patch`，setup 可重放；配置、数据库、缓存和日志不会提交。

目录：`repos/` 源码；`scripts/` 运维与验收；`requirements/` 依赖锁；`patches/` 源码差异；`evals/` 回归数据；`deploy/` 容器配置；`docs/` 方案与证据；`runtime/` 隔离运行环境；`output/playwright/` 浏览器截图。

默认表单预算专家结构故障已修复；真实默认参数连续3次通过，含一次首轮异常自动修复。详见 [修复记录](docs/budget-structure-fix.md)。

本轮补齐30组正式同模型/同数据快照对照、60个含歧义/无答案的检索案例、240组结构引用审计、日期/费用调整和独立数据恢复演练。实验限制与未审核标签保留；2026-11-27 已补齐本机 Docker 运行和卷恢复验收，详见验收矩阵。
