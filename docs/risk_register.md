# 当前风险和下一步处理

| 风险 / 缺口 | 影响 | 状态与处理 |
|---|---|---|
| 缺少地图/天气凭据 | 无法验收完整旅行规划 | DeepSeek 已真实接通、本地 RAG 可用；AMAP_WEB_SERVICE_KEY 待填 |
| PostgreSQL/Redis 未安装 | 参考项目认证、任务持久化不可用 | 两项集成测试明确失败；提供可选 Compose，待 Docker 可用后实测 |
| 两个参考仓库无明确许可证文件 | 业务代码复用/发布存在授权缺口 | 独立运行和研究；确认授权前不并入主项目 |
| 主项目原远程 HTTP 关闭 TLS 校验 | 原配置缺少证书校验 | 已恢复 MCP 和地理编码 TLS 校验；自签名服务需配置可信 CA |
| 主项目 create_admin.py 含固定弱口令 | 误执行可能产生弱管理员账号 | 本轮未执行；ADMIN_USERS 为空；后续替换安全创建方式 |
| 原依赖多数是宽松下界 | 后续安装漂移、可选 API 不兼容 | 本轮冻结实装 lock；TripBreeze 使用自带 uv.lock；Langfuse 未实测 |
| HTTP health 返回 200 但 Provider/数据库缺失 | 容易把存活误当业务就绪 | status JSON、README 和报告明确功能限制 |
| 本轮未进行完整公网生产审计 | 认证、CORS、请求限额和隔离仍需完善 | 仅监听回环地址，未发布公网 |
| Docker 配置尚未实测 | 容器部署和卷持久化不能保证 | 明确未通过 Stage 6；不能宣称 Docker 部署完成 |

已处理：Python 3.11 语法兼容问题（主环境改 3.12）、测试 DB fixture、匿名 /me 错误断言、dotenv 覆盖测试 key、Windows 路径断言、Next 构建目录争用。所有变更以补丁留存。
