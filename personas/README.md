# 人格模板（翻译自 agency-agents）

来源：https://github.com/msitarzewski/agency-agents （MIT）
已全文翻译为简体中文，frontmatter 的 `name` 保留英文标识符。

这些是**角色设定文档**，不是可执行代码。循环由宿主执行。

## 文件

在 myagent 那 8 个的基础上，多了 3 个与答辩/汇报场景相关的：

| 文件 | 角色 | 为什么需要 |
|---|---|---|
| `engineering-mobile-app-builder.md` | 移动端开发 | `android/` 的 Kotlin + Compose 客户端 |
| `engineering-frontend-developer.md` | 前端开发 | PWA、离线缓存、iOS 输入框缩放 |
| `agents-orchestrator.md` | 编排器 | 逐题流式评分 + workflow 并行，需要质量门和重试上限 |

其余 8 个：

| 文件 | 角色 |
|---|---|
| `engineering-prompt-engineer.md` | 提示词工程师（答辩/汇报的两套评分维度） |
| `engineering-rag-pipeline-engineer.md` | RAG 流水线（题库检索） |
| `engineering-backend-architect.md` | 后端架构 |
| `security-appsec-engineer.md` | 应用安全（上传是不可信输入） |
| `testing-test-automation-engineer.md` | 测试自动化 |
| `testing-evidence-collector.md` | 证据收集 QA |
| `engineering-code-reviewer.md` | 代码审查 |
| `engineering-technical-writer.md` | 技术写作 |

**这个项目最该先看的**：`security-appsec-engineer.md`（docx/pptx/pdf 上传、zip 解压上限、只读不落盘）和 `agents-orchestrator.md`。

## 怎么用

- 阅读：重点看 `vibe` 和「关键规则」。
- 激活：把文件移到 `D:\刘宇童\2026软件创新大赛\interdefense-agent\.claude\agents\`。
- 不建议一次全激活。
