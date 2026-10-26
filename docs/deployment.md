# 运行、配置、备份与排障

项目根目录：E:\AI-Agent\TripMind。主业务源码：repos/travel-planning-agent/aggentic_RAG。Python3.12.15；Node24.14.1；主前端Vue3/Vite。确切包版本见requirements/main-py312.lock；容器Linux哈希锁单独维护。参考仓库Python环境互不共享。

## 本机运行

```powershell
cd E:\AI-Agent\TripMind
.\scripts\start.ps1 -Project main
.\scripts\status.ps1
.\scripts\stop.ps1 -Project main
```

入口5173/tripmind；生产前端由8765/tripmind托管；API文档8765/docs。使用完整URL http://127.0.0.1:端口/路径。所有绑定仅限本机。服务PID、启动时间和可执行文件均核对后才停止进程，重复启动不会重复创建进程。

首次安装：setup.ps1拉取repos.lock.json固定源码、应用累计补丁、安装隔离依赖并构建前端；download_embeddings.ps1下载固定模型，prepare_rag.py建立索引。setup不会覆盖现有.env。新机器完整安装与Docker验收状态以stage6报告为准，不将依赖解析成功等同于运行成功。

## 配置位置

根.env：DEEPSEEK_API_KEY、DEEPSEEK_BASE_URL、DEEPSEEK_MODEL、AMAP_WEB_SERVICE_KEY、WORKFLOW_VERSION、Embedding选项。Chat与Embedding独立，本地Embedding不需要密钥。VITE_AMAP_KEY/VITE_AMAP_SECURITY_CODE为浏览器JSAPI公开凭据，不能填服务端Web服务Key。

主仓库aggentic_RAG/.env保存随机JWT_SECRET、ADMIN_USERS与CORS；根.env优先覆盖同名选项。不要轮换JWT密钥后还期待旧Token有效。没有默认管理员名单；普通用户修改全局模型配置被拒绝。不要运行原仓库带固定弱口令的create_admin.py。

更改后重启主项目。更改VITE_项还需运行build_main_frontend.py重新构建；构建脚本只注入公开字段并扫描实际私密Key是否混入产物。

## 存储与备份

SQLite：aggentic_RAG/backend/data/app.db。系统/用户Chroma集合位于配置的CHROMA_PERSIST_DIR；当前本地BGE索引路径data/travel_vectordb_local_fb38bc0249。模型缓存位于runtime/embedding-models。根.env、主仓库.env、SQLite、向量库共同决定可恢复性。

```powershell
.\scripts\backup-main.ps1
.\runtime\main312\Scripts\python.exe .\scripts\verify_backup.py
```

备份脚本短暂停止主服务，SQLite使用一致性备份API，复制向量库与本地配置，按原运行状态恢复服务。备份保存在被Git忽略的runtime/backups，包含私密配置；不要公开上传。校验将副本恢复到独立runtime/restore-drills目录，检查SQLite完整性/计数、向量检索与配置一致性，绝不覆盖正式数据库。

实际恢复应先停止主服务、备份当前数据，再用选定备份恢复app.db、向量目录和两份.env；清理SQLite旧WAL/SHM前须确认服务完全停止。重启后验证自己的账号和行程。不要在运行时直接复制覆盖数据库，也不要将他人备份配置混用。当前已完成的恢复演练及限制见backup-restore-results.json。

## 回退

UI选择“原版文本规划”即可使用保留的V1。WORKFLOW_VERSION可切v1作为默认；V2版本化接口保留。新增表不改写原会话表，回退V1无需删除V2表或旧版本。需要彻底回到旧源代码时先备份所有数据，在单独固定SHA副本演练，不能直接重置用户当前工作目录。

## 排障

| 现象 | 检查与处理 |
|---|---|
| budget输出格式失败 | 已有限自动修复；仍失败时预算文字明确降级，费用硬规则保留；查看budget-structure-fix.md |
| POI不足/没有路线 | 检查高德服务权限、限流/日配额；适当减少活动数，不能补造地点或时长 |
| 日期无天气 | 仅有提供方实际日期范围的预报，超期属于正常未知状态 |
| 预算太低 | 明确取消住宿、减少活动或提高预算；系统不会假定免费来掩盖超支 |
| 409版本冲突 | 先读取最新版本，再发起有意的新修改 |
| 刷新/tripmind失败 | 检查前端构建、主API静态路由；未知/api/...应404 |
| 页面无内嵌地图 | 配置JSAPI两项并重新构建，或使用现有真实高德地点链接 |
| 重启后任务消失 | 未完成任务只在内存，重启后重新提交；已完成计划在SQLite保留 |
| health为200但外部服务不可用 | health主要测进程/数据库，另运行check_providers.py --live |
| 参考项目数据库失败 | PostgreSQL/Redis未安装不影响主业务；参考环境保持独立 |

Docker配置、卷与健康检查见stage6_deployment.md。公网HTTPS、反向代理、备份策略及负载安全审计属于单独发布验收，当前未发布公网。
