# 新增岗位题库来源

- 生成日期：2026-11-18
- 原则：只导入题目，不导入答案正文；仅采用 MIT / Apache-2.0 / Unlicense / CC0-1.0。
- 生成脚本：`interview/import_role_banks.py`

| 岗位 | role | 文件 | 题数 | 语言 | 来源 | 许可 |
| --- | --- | --- | --- | --- | --- | --- |
| Android | `Android 工程师` | `android_questions.json` | 812 | 中文 788 / 英文 24 | [JsonChao/Awesome-Android-Interview](https://github.com/JsonChao/Awesome-Android-Interview) · [stormzhang/android-interview-questions-cn](https://github.com/stormzhang/android-interview-questions-cn) · [amitshekhariitbhu/android-interview-questions](https://github.com/amitshekhariitbhu/android-interview-questions) | Apache-2.0 |
| iOS | `iOS 工程师` | `ios_questions.json` | 100 | 英文 | [dashvlas/awesome-ios-interview](https://github.com/dashvlas/awesome-ios-interview) | MIT |
| DevOps / SRE | `DevOps 工程师` | `devops_questions.json` | 159 | 英文 | [chassing/linux-sysadmin-interview-questions](https://github.com/chassing/linux-sysadmin-interview-questions) | Unlicense |
| 产品经理 | `产品经理` | `product_questions.json` | 87 | 英文 | [landedjobs/ai-pm-interview-prep](https://github.com/landedjobs/ai-pm-interview-prep) | MIT |
| 数据工程 / MLOps | `数据工程师` | `data_engineering_questions.json` | 36 | 英文 | [SepidehHosseinian/MLOPs-Interview-Questions](https://github.com/SepidehHosseinian/MLOPs-Interview-Questions) | CC0-1.0 |
| PHP 后端 | `PHP 工程师` | `php_questions.json` | 145 | 中文 | [colinlet/PHP-Interview-QA](https://github.com/colinlet/PHP-Interview-QA) | Apache-2.0 |
| Node/Go 后端 | `Node.js 工程师` | `node_questions.json` | 119 | 英文 | [Gauthamjm007/Backend-NodeJS-Golang-Interview_QA](https://github.com/Gauthamjm007/Backend-NodeJS-Golang-Interview_QA) | MIT |

## 未采用与原因

- `limboy/iOS-Developer-Interview-Questions`（MIT）：2026-11-18 检查时 README 已被篡改为
  `Hacked by @Nyx_FallagaTn, sorry admin but your security have been compromised`。
  仓库内容不可信，**未导入任何内容**。
- 测试/QA、安全方向：暂未找到许可证合规且成体系的题库。
- GPL-3.0 / 无 LICENSE 的仓库：不作为导入来源。

## 版权声明

题库题目文本来自上述仓库，按各自许可证保留署名：

- JsonChao/Awesome-Android-Interview：Apache-2.0
- stormzhang/android-interview-questions-cn：Apache-2.0
- amitshekhariitbhu/android-interview-questions：Apache-2.0
- dashvlas/awesome-ios-interview：MIT
- chassing/linux-sysadmin-interview-questions：Unlicense
- landedjobs/ai-pm-interview-prep：MIT
- SepidehHosseinian/MLOPs-Interview-Questions：CC0-1.0
- colinlet/PHP-Interview-QA：Apache-2.0
- Gauthamjm007/Backend-NodeJS-Golang-Interview_QA：MIT

# 2026-12-15 从知识文档生成的补充题（只采用明确 MIT 许可的文档）

生成脚本：`tools/generate_questions_from_docs.py`（从文档提炼知识点后生成原创问法，
不照抄文档原句；生成时按规范化题干与已有题库去重）。

| 岗位 | role | 文件 | 新增题数 | 来源文档 | 许可 |
| --- | --- | --- | --- | --- | --- |
| 数据工程 / MLOps | `数据工程师` | `data_engineering_docs.json` | 40 | [sarangambekar1997/data-engineering-handbook](https://github.com/sarangambekar1997/data-engineering-handbook) | MIT（仓库 LICENSE 已核对） |
| 大模型算法 | `大模型算法工程师` | `llm_docs.json` | 24 | [LofiSu/LLM-NoteBook](https://github.com/LofiSu/LLM-NoteBook) | MIT（仓库 LICENSE 已核对） |
| PHP 后端 | `PHP 工程师` | `php_docs.json` | 60 | [ag-sanjjeev/PHP-Notes](https://github.com/ag-sanjjeev/PHP-Notes) | MIT（仓库 LICENSE 已核对） |

说明：
- 题目文本是由模型根据上述文档知识点新生成的问法，未复制文档正文；
- `difficulty` 字段为 基础 / 进阶 / 深入（仅作分类参考），`source` 记录文档仓库；
- 同批搜索中已排除的仓库：`markthepixel/pmguidebook`（实际为 AGPL-3.0）、
  `krahets/hello-algo`（CC BY-NC-SA 4.0）、`ChenYilong/iOSInterviewQuestions`
  （仓库根目录未见明确 LICENSE）、`zero2PM`（未见 LICENSE 文件），未导入任何内容。
