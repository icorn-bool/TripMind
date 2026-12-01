# TripMind 详细技术文档附件

配套正文：`../TripMind_详细技术设计与源码导读.md`。

- `diagrams/*.svg`：可缩放的结构图。
- `diagrams/*.mmd`：同名 Mermaid 拓扑源码。
- `source-index.json`：实际源码的 SHA-256、行数和 Python 符号位置，仅含定位信息。
- `manifest.json`：文档与图表清单。
- `verification.json`：文档示例、图拓扑、浏览器排版、源码指纹和凭据扫描检查结果。

优先打开配套 HTML 阅读。HTML 内嵌全部 SVG 和 CSS，不依赖服务器、网络或此附件目录。

Markdown 引用相对路径的结构图，请保留附件目录。压缩包中的源码路径以项目根目录为基准，实际业务源码不包含在文档包中。

构建和验证脚本应放在项目根目录的 `scripts/` 中运行。验证脚本读取本机配置做脱敏检查，只输出匹配次数；不会打印凭据，也不会调用真实模型。浏览器检查数据与截图位于项目 `output/playwright/`，不属于待发布的业务服务。
