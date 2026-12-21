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

# 2026-12-16 从 iOS 视频课程笔记生成的补充题

来源：用户提供的 B 站课程《2022-iOS开发面试教程（底层面试必看系列）》
（`https://www.bilibili.com/video/BV11P4y177ZN`，共 9 讲，用户用本项目「视频转笔记」
功能生成转写笔记；第 1 讲为 Whisper 转写，第 2–9 讲为平台 AI 字幕）。

- 文件：`ios_docs.json`，新增 **91** 道中文题，岗位 `iOS 工程师`；
- 覆盖 9 讲：RunLoop、GCD、Crash/Runtime、编程思想、离屏渲染、
  异步渲染与 TableView 优化、启动时间优化、字符串匹配算法、Swift/OC 混编；
- 生成方式：按笔记知识点人工整理成原创口述题，只保留题目与关键词，不附答案；
  笔记中转写不确定的内容（如部分源码符号、数字）没有写入题干；
- 字段：`source=video-notes:BV11P4y177ZN`，`license=用户提供的视频转写笔记`，
  `difficulty` 为 基础 / 进阶 / 深入，`doc` 标注所属讲次；
- 题库中 iOS 岗位题目由 100 道（英文）增加到 191 道（中文 91 + 英文 100）。

说明：该视频笔记仅作为用户本地出题依据，未复制课程原句；如后续对外分发题目，
需自行确认课程内容的授权范围。

# 2026-12-17 岗位合并：大模型算法工程师 → 算法工程师

- 将 `zh_questions.json` 中原 `大模型算法工程师` 的 120 题、`llm_docs.json` 中的 24 题
  的 `role` 统一改为 `算法工程师`；`algorithm_questions.json` 原有 133 题不变；
- 合并后 `算法工程师` 共 **277** 题（133 + 120 + 24）；题库中不再有 `大模型算法工程师`；
- 同步更新：`interview/import_github_bank.py` 两个来源的 role、前端岗位下拉框、
  `interview/bank.py` 工具说明、`skills/mock-interviewer/SKILL.md`、`README.md`。

# 2026-12-18 视频课程笔记生成题（第一批，150 题）

来源：用户整理的 `/视频转写内容` 课程转写笔记（D 盘 `2026软件创新大赛/视频转写内容`，
由本项目视频转笔记功能生成；`未确认岗位` 目录的 4 个文件未映射岗位、本轮跳过）。
生成工具：`tools/generate_questions_from_docs.py` 固定流水线（按 `## 第 N 集` 拆分集、
3500 字切块、等间距抽样、模型按 JSON Schema 出题、质量过滤、规范化+近似去重）。

| 岗位（role） | 文件 | 新增题数 | 来源课程 | 备注 |
| --- | --- | --- | --- | --- |
| 产品经理 | `product_video_docs.json` | 30 | 产品经理入门基础课程（48 集） | 渠道/来源 `doc:video-courses-product` |
| 算法工程师 | `algorithm_video_docs.json` | 45 | 算法工程师路线/自学路线/AI 岗算法课程（3 文件） | `doc:video-courses-algorithm` |
| AI Agent 开发 | `agent_video_docs.json` | 30 | AI Agent 零基础全套教程（100 集） | `doc:video-courses-agent` |
| iOS 工程师 | `ios_video_docs.json` | 25 | iOS 架构与开发工程化 + 面试教程（37 文件） | `doc:video-courses-ios` |
| Android 工程师 | `android_video_docs.json` | 20 | 现代 Android 完整课程（159 集） | `doc:video-courses-android` |

- 每题字段：`question / keywords / role / category / level / difficulty / stage / lang /
  source / license / doc`（合并文档还带 `section` 标注第几集）；`license` 为
  `用户提供的视频转写笔记`，未附答案与原文片段；
- 合并后题库总数 11438 道；各岗位：产品经理 117、算法工程师 322、AI Agent 开发 345、
  iOS 工程师 216、Android 工程师 832；
- 未包含「未确认岗位」的 4 份机器学习/AI 产品经理课程；后续确认岗位后再跑。

# 2026-12-19 岗位合并：Data Analyst → 数据工程师

- `ai_questions.json` 中原 `Data Analyst` 的 576 题 role 改为 `数据工程师`；
  加上 `data_engineering_questions.json` 36 题与 `data_engineering_docs.json` 40 题，
  `数据工程师` 合计 **652 题**（中英文混合）；`Data Scientist` 仍单独保留。
- 同步更新：前端岗位下拉框移除「数据分析师」、`interview/bank.py` 工具说明、
  `skills/mock-interviewer/SKILL.md`、`README.md`；出题流水线目录映射新增
  `"数据分析" → "数据工程师"`。

# 2026-12-19 视频课程笔记第二轮（产品经理 + 数据分析，共 120 题）

来源：用户新增的 9 个视频课程转写 Markdown（产品经理 4 个 + 数据分析 5 个）。
生成工具：`tools/generate_questions_from_docs.py` 固定流水线：每岗位目标 60 题，每块最多 4 题，
规范化/近似去重与质量过滤，均无新增重复。

| 岗位（role） | 文件 | 新增题数 | 来源文件 / 备注 |
| --- | --- | ---: | --- |
| 产品经理 | `product_video_docs_round2.json` | 60 | 产品经理基础入门（172集，含 105-111 重试补集）、产品经理必刷200道面试题、产品经理必懂技术120课；`doc:video-courses-product-20261219` |
| 数据工程师 | `data_engineer_video_docs.json` | 60 | 数据分析 5 个文件（数据分析入门/分析师/数据治理/CDGA/吴恩达 Data Engineering）；`doc:video-courses-data-20261219` |

- 合并后题库总数 **11558**；产品经理 177 题，数据工程师 712 题；
- `视频转写内容/index.json` 与 `转换状态.md` 已把本轮 9 个文件标为已转换。

# 2026-12-20 视频课程题库全量重跑（per-chunk 10 + 关键词去重门）

- 范围：`视频转写内容` 中全部 52 个已转换文件（产品经理 5、数据工程师 5、算法工程师 3、iOS 37、AI Agent 1、Android 1）；
- 用新流水线参数 `--per-chunk 10`、`--ignore-source-prefix doc:video-courses` 重新生成，
  替换原 7 个视频课程题库文件（旧文件已备份到 `.web-data/old_video_docs_backup_20261220/`）；
- 新题分布：

| 岗位 | 文件 | 新题数 | 旧题数 |
| --- | --- | ---: | ---: |
| 产品经理 | `product_video_docs.json` | 100 | 90（原 30+60 两个文件） |
| 数据工程师 | `data_engineer_video_docs.json` | 100 | 60 |
| 算法工程师 | `algorithm_video_docs.json` | 75 | 45 |
| iOS 工程师 | `ios_video_docs.json` | 50 | 25 |
| AI Agent 开发 | `agent_video_docs.json` | 50 | 30 |
| Android 工程师 | `android_video_docs.json` | 40 | 20 |

- 合计 **415** 道（旧 270 道）；与新题库（不含旧视频课程题）规范化去重无重复；
- 关键词去重门、同批去重与质量过滤均已生效；生成时每块最多 10 题，实际每块约产出 8–10 题。

# 2026-12-21 视频课程笔记第三轮（PHP + DevOps，共 200 题）

来源：用户新增的 `视频转写内容/PHP`（6 个文件）与 `视频转写内容/devops`（7 个文件）课程转写笔记。
生成工具：`tools/generate_questions_from_docs.py` 固定流水线（本轮改进为跨文件按篇幅比例分配名额 +
文件内等间距 + 按文件轮转抽样，保证每个文件都被覆盖；每块最多 10 题；规范化/近似/关键词去重门）。

| 岗位（role） | 文件 | 新增题数 | 来源课程 | 备注 |
| --- | --- | ---: | --- | --- |
| PHP 工程师 | `php_video_docs.json` | 100 | PHP 从入门到精通（上）、猫叔 PHP8、网络安全 PHP 入门、动态网站开发、PHP 速成、黑马 PHP | `doc:video-courses-php`，6 个文件全覆盖 |
| DevOps 工程师 | `devops_video_docs.json` | 100 | DevOps 训练营（上/下）、DevOps 工具链实践训练营、字节 96 小时 DevOps、云原生 Java 第一课、2026 两套 DevOps 入门/实战课 | `doc:video-courses-devops`，7 个文件全覆盖 |

- 流水线岗位映射新增：`PHP → PHP 工程师`、`devops / DevOps → DevOps 工程师`；
- 每题字段同前（`question / keywords / role / category / level / difficulty / stage / lang / source / license / doc / section`），
  `license` 为 `用户提供的视频转写笔记`，未附答案与原文片段；
- 合并后题库总数 **11903** 道；PHP 工程师 205 → **305** 题（145 基础 + 60 文档 + 100 视频），
  DevOps 工程师 159 → **259** 题（159 基础 + 100 视频）；
- 与其余题库及本批内部规范化去重无重复；`视频转写内容/index.json`、`转换状态.md` 已同步；
- 另发现 `视频转写内容/node.js/` 6 个文件尚未转题，已在 index 中记为未转换（岗位 `Node.js 工程师`）。

# 2026-12-21 视频课程笔记第四轮：Node.js（100 题）+ 切块默认改为 2000 字

- `tools/generate_questions_from_docs.py`：默认切块 `--max-chars` 3500 → **2000**，
  `--per-chunk` 仍为 10；新增目录映射 `node.js / Node.js → Node.js 工程师`；
- 来源：`视频转写内容/node.js` 6 个文件（Node.js 应用开发课程笔记、2026 Node.js 全栈、
  全 140 集零基础、核心概念课、黑马 Node.js 上下两段）；
- 输出：`interview/data/node_video_docs.json`，**100** 题，`source=doc:video-courses-node`，
  `license=用户提供的视频转写笔记`，6 个文件全覆盖（20/20/20/15/15/10 题）；
- 与已有题库及批内无重复（quality 过滤 1 题）；
- 合并后题库总数 11903 → **12003**，Node.js 工程师 119 → **219** 题；
- `视频转写内容/index.json` 与 `转换状态.md` 同步：75 个文件中 71 个已转换，仅剩 4 个未确认岗位文件。

# 2026-12-21 视频课程题库全量重跑（2000 字/块，每岗位 500 题）

- 范围：`视频转写内容` 全部 65 个已转换文件，9 个岗位统一按 `--max-chars 2000 --per-chunk 10 --count 500` 重跑；
- 生成目标：每岗位 500 题，实际 9 个岗位均达到 500 题，共 **4500 题**（旧版 715 题）；
- 重跑前旧视频题库已备份到 `.web-data/old_video_docs_backup_20261221_full/`；
- 抽样仍为跨文件按篇幅比例分配 + 文件内等间距 + 按文件轮转，65 个文件全部有题入选；
- 模型调用增加 3 次重试（原单次异常即跳过）；少量长响应重试后成功，AI Agent 跳过 1 块，不影响达到 500 题；
- 去重结果：4500 题批内无重复，与其余基础/文档题库规范化重叠 0；quality 过滤共 8 题；
- 题库变化：总数 12003 → **15788**：

| 岗位 | 旧题数（含视频） | 新题数（含视频） | 视频题变化 |
| --- | ---: | ---: | --- |
| 产品经理 | 187 | 587 | 100 → 500 |
| 数据工程师 | 752 | 1152 | 100 → 500 |
| 算法工程师 | 352 | 777 | 75 → 500 |
| iOS 工程师 | 241 | 691 | 50 → 500 |
| AI Agent 开发 | 365 | 815 | 50 → 500 |
| Android 工程师 | 852 | 1312 | 40 → 500 |
| PHP 工程师 | 305 | 705 | 100 → 500 |
| DevOps 工程师 | 259 | 659 | 100 → 500 |
| Node.js 工程师 | 219 | 619 | 100 → 500 |

- `视频转写内容/index.json`、`转换状态.md` 已同步为每岗位 500 题。
