# Docker 部署与操作说明

更新：2026-11-27。本机容器构建、真实业务、重启、重新创建与独立卷恢复均已通过。详见 [部署报告](stage6_deployment_report.md)。

## 1. 访问与账号

页面：[TripMind](http://127.0.0.1:8088/tripmind)；接口：[API 文档](http://127.0.0.1:8088/docs)。首次进入在该页面注册账号。

容器使用独立 SQLite/Chroma 卷，未自动迁移 5173/8765 原生入口的账号与行程。原数据保留，不要覆盖运行中的卷。

## 2. 启停

先启动 Docker Desktop，等待 Linux 引擎就绪。在 PowerShell 执行：

```powershell
cd E:\AI-Agent\TripMind
.\scripts\docker.ps1 status
.\scripts\docker.ps1 start
.\scripts\docker.ps1 logs
.\scripts\docker.ps1 restart
.\scripts\docker.ps1 stop
```

start 复用已有镜像并等待健康；stop 保留容器与卷。Docker Desktop 启动后，运行中的服务按 unless-stopped 策略恢复；被手动停止的服务需再次 start。

## 3. 配置与重建

私密凭据继续放在根 .env 与主项目 .env，浏览器只接收 VITE_ 公开地图字段。修改服务端配置后执行 start，让 Compose 按变化重新创建容器；修改源码、Linux 锁文件或 VITE_ 配置后执行：

```powershell
.\scripts\docker.ps1 build
.\scripts\docker.ps1 start
```

本机 Docker Hub 直连超时，已通过现有 Windows 本地系统代理完成官方拉取。build 自动识别已启用、无认证的本地系统代理，仅当前进程使用，退出时恢复环境变量。代理端口变化无需修改项目；无代理时应保证仓库连通。

## 4. 持久化

| 对象 | 容器路径 | 方式 |
|---|---|---|
| SQLite | /app/main/backend/data | tripmind_sqlite 命名卷 |
| Chroma | /app/persist/vectors | tripmind_vectors 命名卷 |
| BGE | /app/persist/models | runtime/embedding-models 本机挂载 |

首次索引 41 块资料，重启不重复增加。JWT_SECRET 来自稳定本地配置，正常重启后旧 Token 保留至原到期时间。

## 5. 备份与恢复

```powershell
.\runtime\main312\Scripts\python.exe .\scripts\docker_volume_backup.py
```

脚本停止运行中的主容器，备份一致的 SQLite/向量目录、两份配置及容器环境快照，再按原运行状态启动。备份在 runtime/docker-backups，最新路径见 runtime/latest-docker-backup.json，包含私密凭据，不应公开上传。

```powershell
.\runtime\main312\Scripts\python.exe .\scripts\docker_volume_backup.py --verify-restore
```

该命令将备份恢复到唯一命名的临时卷，以随机本机端口启动同一镜像，检查 SQLite 完整性/计数和系统语义查询，再清理本轮临时资源。验收期间额外验证了 JWT、登录、四个行程版本及个人语义查询；日常没有临时验收状态时执行基础数据/检索验证。

脚本不会覆盖正式卷。真实故障恢复应先保留故障副本，再停止服务、恢复到新卷验证后切换。备份不包含模型权重副本，另保留固定版本模型缓存或使用项目下载脚本恢复。

## 6. 排障

| 现象 | 处理 |
|---|---|
| 找不到 docker | 新开 PowerShell，或用项目 docker.ps1 自动定位用户安装路径 |
| Linux Engine 管道不存在 | 打开 Docker Desktop，等待引擎启动 |
| docker-credential-desktop 不在 PATH | 项目脚本会补齐当前进程工具目录 |
| auth.docker.io 超时 | 确认已配置本机代理运行，再 build |
| 能打开页面但无法规划 | 查看 logs 与真实 Provider 返回，health 不代表上游就绪 |
| 旧账号无法登录 | 原生与容器数据库不同；8088 注册或另做一致性迁移 |
| 无内嵌地图 | 配置 JSAPI 凭据并重建，现有地点链接仍可使用 |

日常 stop 不删除卷。直接使用 Compose 时，down 保留命名卷，down -v 会删除业务卷。
