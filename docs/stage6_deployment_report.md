# Stage 6：Docker 部署与持久化验收报告

更新：2026-11-27。**本机 Linux Docker 部署已完成，真实业务、重启、重新创建与独立卷恢复验收均通过。** 用户已安装 Docker Desktop，早期暂缓状态现已恢复并完成本机运行验收。

## 1. 入口与数据

页面：http://127.0.0.1:8088/tripmind；API 文档：http://127.0.0.1:8088/docs。

容器以 tripmind 非 root 用户运行，仅绑定 127.0.0.1:8088。SQLite、Chroma 使用独立命名卷，BGE 模型缓存挂载自 runtime/embedding-models。原本机数据未覆盖或自动迁移，首次使用容器入口需注册账号。

## 2. 实际验收结果

| 项目 | 结果与证据 |
|---|---|
| Linux 构建 | 官方基础镜像、Linux 哈希依赖真实安装、npm ci 与 Vite 构建通过；logs/docker-build-2026-11-27.log |
| 可复现基础 | Node、Python、Dockerfile frontend 均按已验证摘要固定；deploy/Dockerfile |
| 服务健康 | healthy；端口、用户、重启策略见 docker-deployment-results.json |
| 真实生成 | DeepSeek + 高德规划成功，SSE 游标重放通过 |
| 编辑与规则 | 局部替换、自然语言取消住宿/降预算、超支拒绝不保存 |
| 权限与版本 | 跨用户 404、过期写入 409、恢复创建版本 4 |
| 检索 | 系统 41 块资料可查询，个人资料上传与隔离通过 |
| 重启持久化 | JWT、口令登录、四个版本及系统/个人向量保留 |
| 重新创建 | 命名卷内容保留，系统片段仍为 41，无重复增长 |
| 卷备份恢复 | 停止后一致备份，恢复到独立临时卷和随机本机端口；SQLite 完整性/计数、JWT、计划、版本、个人与系统语义查询均一致 |
| 私密配置 | 19 个前端文件未包含已配置私密值；镜像 ENV 未烘焙 Key |

真实业务结果见 docker-live-results.json，恢复结果见 docker-volume-restore-results.json。验收账号、测试个人集合及本轮唯一标签的临时容器/卷在结束后清理；正式卷与原生数据库没有被覆盖。

## 3. 构建网络

Docker Hub 直连超时，通过已有 Windows 本机系统代理完成官方镜像与依赖拉取。仅为当前构建进程配置代理，容器构建通过 host.docker.internal 连接本机端口；未改系统代理、镜像源或防火墙。日常构建脚本自动识别已启用、无认证的本机系统代理，不在项目中写死端口。

## 4. 日常操作

在 E:/AI-Agent/TripMind 执行 scripts/docker.ps1，支持 start、stop、restart、status、logs、build。完整命令见 [操作说明](stage6_deployment.md)。

备份位于 runtime/docker-backups，最新路径记录在 runtime/latest-docker-backup.json。备份包含私密配置与验收时的数据快照，不应公开上传。docker_volume_backup.py 默认只备份；--verify-restore 在独立卷演练，不覆盖正式卷。

## 5. 仍保留的边界

本轮完成本机 Docker 实测。另一台干净机器全量源码复装、公网 HTTPS/负载验收、独立人工检索标签与旅行体验审核仍未完成。JS 内嵌地图需独立 JSAPI 凭据验收，已有地点链接可使用。费用、营业时间、预约仍按原业务范围标注。

未完成任务驻内存，容器重启不能续跑；已完成计划、版本与知识库持久化。原生恢复与本轮真实 Docker 卷恢复为两份独立证据。
