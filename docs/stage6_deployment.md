> 用户决定：Docker暂缓。以下为保留的后续操作说明，本轮不执行安装、构建或容器验收。

# Stage 6：容器交付与待验收项

日期：2026-10-26。**仅完成交付文件和静态配置校验；本机没有 Docker 引擎，尚未构建、启动容器或验证卷恢复。** 本机原生六个进程已部署，主项目重启持久化已通过，不能将该结果算成容器验收。

deploy/Dockerfile 使用 Node 前端构建与 Python 3.12 多阶段镜像，运行用户 UID10001；仅向前端注入可公开的 JSAPI 凭据。私密 .env、数据库、参考仓库、缓存、node_modules 均由 .dockerignore 排除。requirements/main-linux.lock 使用实测依赖约束，为 Linux x86_64 解析并锁定哈希；尚未在 Linux 实际安装。

deploy/compose.yml 单服务提供 API 和 SPA，端口只绑定127.0.0.1:8088；SQLite/用户与行程、Chroma/用户资料分别使用独立命名卷；本地 BGE 模型缓存从 runtime/embedding-models 挂载。容器启动检查必填环境变量，幂等建立攻略索引，再启动API。JWT沿用主仓库已有随机密钥，不能每次重启更换。容器数据库为新卷，不自动迁移本机已有用户/行程。

已使用官方独立 Compose CLI v5.6.1 执行 config -q 通过，不需要运行引擎；工具下载和SHA记录在 compose-tool.json。没有输出包含密钥的完整渲染配置。基础镜像标签会更新，正式发布应在首次成功构建后固定镜像摘要。

用户安装并启动 Docker Desktop（Linux容器模式）后，在工作区根目录执行：

```powershell
cd E:\AI-Agent\TripMind
# 如模型缓存尚未下载，先执行：
.\scripts\download_embeddings.ps1
docker compose --env-file .env -f deploy/compose.yml config -q
docker compose --env-file .env -f deploy/compose.yml up -d --build
docker compose --env-file .env -f deploy/compose.yml ps
docker compose --env-file .env -f deploy/compose.yml logs --tail 80
```

入口：http://127.0.0.1:8088/tripmind。配置读取根 .env 与主仓库 .env，保持它们在本地并备份。网页内地图需填写JSAPI两项后重新构建；私密服务Key仅运行时读取。

运行验收待完成：镜像构建；健康检查；注册并真实生成/修改/恢复；容器重启与重新创建后仍能登录并读取历史；新用户资料与攻略索引持久化；停止容器后备份SQLite和Chroma并演练恢复；干净环境复装。健康检查只测进程HTTP存活，真实Provider仍要独立检查。

停止：`docker compose --env-file .env -f deploy/compose.yml down`。不要附加 `-v`，该选项会删除业务命名卷。备份须同时保留SQLite卷、向量卷、模型缓存和JWT配置；本阶段未执行卷删除或数据迁移。
