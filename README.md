# TripMind · 智能旅行规划系统

**本地工程交付版 V1.2；用户已暂缓Docker，独立人工质量审核仍待审。** [本次交付范围](docs/non-docker-delivery.md)。 完整 [项目技术文档](docs/TripMind_项目技术文档.md)、[相对原仓库改进](docs/source_attribution.md)、[逐项验收矩阵](docs/acceptance-matrix.md)、[正式V1/V2评测](docs/stage5_evaluation_report.md)。

项目目录：`E:\AI-Agent\TripMind`。2026-10-26 已完成三仓库基础部署，并在主仓库上完成可本地使用的 V2：DeepSeek、多专家规划、真实高德 POI/路线/天气、本地中文 RAG、结构化行程、局部修改、整体改期、预算/住宿调整和历史恢复。

**使用入口：[TripMind](http://127.0.0.1:5173/tripmind)**。首次进入注册自己的账号。也可使用后端托管的生产构建：[8765/tripmind](http://127.0.0.1:8765/tripmind)。API 文档：[8765/docs](http://127.0.0.1:8765/docs)。全部服务仅对本机开放。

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

## 启停与验证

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
- Dockerfile、Linux 哈希依赖锁与 Compose 配置已提供并完成配置校验；**本机无 Docker 引擎，镜像构建、容器启动与卷恢复尚未实测**。操作见 [容器交付说明](docs/stage6_deployment.md)。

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

本轮补齐30组正式同模型/同数据快照对照、60个含歧义/无答案的检索案例、240组结构引用审计、日期/费用调整和独立数据恢复演练。实验限制、未审核标签和Docker未运行状态均保留，详见验收矩阵。
