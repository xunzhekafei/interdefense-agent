# interdefense-agent 开发台账

> 开始：2026-11-24
> 用途：每个工作批次追加一节；既是进度记录，也是交接材料。
> 续接：读「当前状态」+ 最后两节 + `git log --oneline -8`。
> 行号说明：§2、§3 以提交 `92069f6` 为准；§5 尚未提交，行号以当前工作区为准。

## 当前状态（随时更新）

- 目标：把上游 `myagent` 的 AI 面试运行时改造成「答辩 / 课程汇报复盘」学习工具，参加第二十届全国大学生软件创新大赛赛题 1（面向移动终端），同时保留面试场景。
- 已完成：
  - 赛题解析与仓库基线（§1）
  - 陈述单元锚定追问（§2，提交 `92069f6`）
  - 三场景技能（§3，提交 `92069f6`）
  - 仓库拆分并推送（§4，远程 `main` 已同步）
  - 摘要卡生成 / 修正 / 确认 / 下一场检验（§5，提交 `512f499`）
  - 前端三块界面：场景 + 讲稿、摘要卡确认、报告单元覆盖与检验点（§6）
  - 本机验证 + 真实模型端到端 + 四处修复（§7）
  - 答辩四维评分 spec（§8，口径 v5）
  - 讲稿文件导入 .docx / .pptx / .txt / .md（§9）
  - 试用修复：摘要卡 405 / 拖拽上传 / 报告自适应（§10–§11）
  - 报告收紧：逐题建议限长、导出补覆盖与锚定（§12）
  - 移动端第一版：PWA（§13）
  - 移动端原生骨架 + Bearer 鉴权（§14）
  - 手机端修复（按钮/布局/轮数/语音）与语音可用（§15–§16）
  - 试用工具链（§17）
  - 线上部署（双站点，§18）
  - AI 交互日志导出与两份参赛文档草稿（§19）
  - Android 首次编译通过 + 真机三轮迭代（§20）：三场景入口、讲稿文件上传、
    录音上传服务端转写、面试岗位下拉、练习记录（含删除与返回主页）
  - 网页端体验审计与叙事修正（§21）
  - 场景与表单精简（§22）
  - 场次标题取上传文件名（§23）
  - 从讲稿生成 PPT 初稿 + 多文件/PDF 导入（§24）
  - PPT 内置主题选择（§25）
  - PPT「科技霓虹」主题（§26）
  - PPT「科技蓝」「中国红」主题（§27）
  - PPT 内容版式系统（§28）
  - 18 种版式 + 大纲独立页（§29）
  - 侧栏吸附、版式画廊、PPT 逐页预览（§30）
  - 导航调整：生成 PPT 主按钮、版式预览内嵌（§31）
  - 合并上游 `myagent` 拆分重构与运维设施，评分口径统一为 v6（§32）
  - 讲稿导入支持演讲者备注与 300 MB 大文件（§33、§39–§40）
  - 报告 U 编号可点开讲稿原文，PDF 补覆盖率与锚定原文（§35）
  - 多用户隔离 + 邀请码自动开户 + 管理员视图（§36）
  - 并发闸门与每日配额：报告 10/天、PPT 10/天、配图 10/天（§37–§38）
  - PPT 使用记录（大纲/预览/成品）与 `tools/ppt_stats.py`（§42）
  - PPT 配图：后端（§43）+ 前端开关/提示词/生成/上传（§45）+ 提示词按页面意图（§47）
  - 配图切换火山智能视觉 `volc_visual`（AK/SK 签名），图中文字改为 PPT 原生标签叠加（§46、§49–§50）
  - PPT 大纲历史：自动保存、继续编辑、PPT 记录页（§48）
  - 版式预览返回丢失大纲修复（§44）、讲稿草稿跨页保留
  - 陈述单元合并不再吞标题、比赛名不再误判段落（§41）
  - 固定题目练习：按岗位抽题、免模型出题、复用报告评分（固定题目练习批次）
  - 视频转笔记：B 站分 P 批量、扫码 Cookie、AI 字幕修复、任务取消（§58–§61）
  - iOS 题库扩充 91 道中文题（来自视频课程笔记，本批次）
  - 视频转笔记：离开页面后自动恢复运行中任务、任务列表接口与结束任务元数据持久化（本批次）
  - 视频转笔记：暂停 / 继续任务（暂停释放 CPU/GPU，取消可唤醒暂停中的任务）
  - 视频转笔记：分 P 任务每集单独生成 Markdown，按集查看/复制/下载，暂停或取消后已完成集仍保留（本批次）
  - 外部试用收尾：服务器邀请码全部撤销（2026-12-21）；回收 31 份问卷、35 条使用记录
  - 视频转笔记题库：9 个岗位按 2000 字/块全量重跑，各 500 题，共 4500 题（2026-12-21）；题库总数 15788
- 当前快照（2026-12-15）：
  - 代码：本地 `main` 含至本批次（取消任务 + iOS 题库）；服务器 `/opt/interdefense-agent` 仍停在 `4978d60`（§42），§43 之后的配图/大纲历史/视频笔记/固定题练习均未部署服务器
  - 本地测试：`.env` 用 `IMAGE_PROVIDER=volc_visual` + 火山智能视觉 AK/SK（不进 git）；本地登录暂时关闭（`.web-data/auth.json.bak`）
  - 配图效果：图文相关性可接受，中文由 PPT 原生标签叠加保证清晰；AI 直接画文字能力不足，暂无更好模型替代
  - 外部试用：问卷已发（`体验反馈问卷.md`），服务器上有外部用户场次；配图 / 大纲历史 / 300MB 上传等新功能未上线服务器
  - 试用已结束（2026-12-21）：服务器 50 个邀请码全部置为 revoked（含 34 个已使用的；管理员账号仍可登录看全部）；PPT 使用记录仅 1 条大纲（12-17，12 页），成品生成配额 3 次（3 位用户在 12-13/12-14 各 1 次）发生在 `ppt_events` 上线前
- 正在做：试用数据整理与材料收尾；准备下一步功能。
- 待验证：
  - **服务器更新**：把 `c2fe9ef` 部署到 `/opt/interdefense-agent`（含配图/大纲历史/新导入/统计），并按需配置生图服务
  - 真机完整回归：面试答满 3 题出报告、录音识别、历史记录打开/继续/删除
  - PWA 在新域名 `defense.47-95-146-46.sslip.io` 上的安装与竖屏复验
  - 模型评测按 v6 口径重跑，建立答辩四维基线
  - 同一讲稿多次评分的稳定性（答辩报告分散度）
  - 配图质量：通用 3.0 出图效果「可接受但未到最佳」；后续可评估文字/构图更强的模型
- 已记录但暂缓：
  - 图片/场景类题目：题库增加 `image` / `image_alt` 字段、静态图片展示、评分上下文兼容；
    先由用户多收集文字版题目，后续再考虑（2026-12-18 记）
  - PPT 配图空间布局编辑（第二阶段）
  - 三航视觉型 PPT 导入清洗（原始文件 `D:\刘宇童\PPT三航科普支教赋能乡村教育振兴.pptx`）
  - 固定题目练习（题库已有，待做）

## 剩余计划（2026-12-08 更新）

> 按优先级排；完成一项就勾掉，并把细节写进对应批次的章节。

**P0：参赛必需**
- [ ] 真实用户试用：10–20 人、两轮练习（间隔 1–3 天）、问卷 A/B、
      `tools/trial_export.py` 导出前后对比（详见 `documents/TRIAL.md`）
- [ ] 参赛材料剩余 3 份：项目开发文档、技术研究报告、设计及创新性分析报告
      （计划书 / 测试文档 / AI 交互记录已有草稿，需按试用数据补第 4.4 节）
- [ ] 差异化对标表（对标牛客 AI 面试、面试鸭、演讲训练类产品）
- [ ] 演示预案：预生成报告、逐题流式、录屏兜底

**P1：报告与评测质量**
- [ ] 按 v6 口径重跑 `evals/`，建立答辩四维基线（旧基线是面试四维）
- [ ] 同一讲稿重复评分的稳定性测量（答辩报告分散度）
- [ ] 试用数据回填测试文档 4.4、计划书 3.1

**P1：PPT 生成后续**
- [ ] 模板/主题选择：3–4 套内置主题（配色 + 版式），用户可选；**不依赖外部模板文件**，
      避免版权与解析风险（详见对话结论）
- [ ] 图片/扫描件 OCR：本地 OCR（RapidOCR）或视觉模型，二选一
- [ ] 报告联动「答辩提示页」；手机端入口

**P2：移动端**
- [ ] Android 只做维护，不新增功能（网页端为主）；有空再编译/安装验证
- [ ] PWA 在 `defense` 域名上的安装与竖屏复验

**运维**
- [ ] 前端每次改动：本机构建 → 传 `frontend/dist`（dist 不进 git；PowerShell 不能用二进制管道，
      要用 Git Bash 或「打包 + scp 单文件」）
- [ ] 服务器 `tools/deck` 已装 pptxgenjs；依赖变更后需重装并重启 `interdefense`
- [ ] 可选：服务器 Node 升到 22，之后可直接在服务器 `npm run build`

## 2026-11-24 赛题解析与仓库基线（已完成）

**目标**：确认比赛硬约束，判断上游项目可复用程度。

**改动**
- 无代码改动；解析 `附件1`（赛题详情）、`附件2`（可支持能力清单）、`附件8`（评分标准）三份 PDF。
- 上游仓库克隆至 `myagent/`，HEAD `7c539ad`。

**验证**
- 阅读 `README.md`、`documents/PROGRESS.md`、`documents/AGENT_RUNTIME.md`，确认已有能力：逐题流式、证据逐字校验、跨场次弱点生命周期、场次隔离与断线恢复。

**决策/踩坑**
- 评分权重以 PDF 为准：初赛创新 40 / 应用 20 / 技术 25 / 工程 15；复赛创新 20 / 应用 30 / 技术 30 / 工程 20。md 摘要漏了“工程从 15 升到 20、架构从 5 升到 10”。
- 上游 `validate_evidence`（证据必须是回答的逐字子串）直接支撑“答辩证据回链”，因此不做重写，只在单元层复用。

**下一步**
- 定场景边界与移动端路线（见「用户/产品决定」）。

## 2026-11-24 陈述单元锚定追问（已提交 92069f6）

**目标**：让追问锚定讲稿的具体段落，而不是像面试一样只追上一句话。

**改动**
- `script_units.py:179` `segment()`：按标题 / 空行 / 句号切单元，保留 `start/end` 偏移；超长时合并相邻单元而不是丢弃（上限 24 个、单元 600 字）。
- `script_units.py:224` `split_markers()`：解析并剥离 `[[U2]]`；`:255` `unit_of_quote()` 证据回链；`:266` `coverage()` 覆盖统计。
- `backend/service.py:145` `create(..., scene, script)`：讲稿归一化、切单元、入库。
- `backend/service.py` 回合收尾：剥离标记并写入 `message["unit_ref"]`。
- `backend/app.py:81` `SessionInput` 增加 `scene` / `script`。
- `backend/agent_adapter.py:182` `reply()`：答辩/汇报注入单元清单与锚定规则。
- `agent.py:2730` `_interview_report()`：评分时对照锚定单元；`:2920` 报告输出 `unit_coverage`。
- `tests/test_units.py`：19 条。

**验证**
- `python -m pytest tests/test_units.py -q`：19 通过。
- 纯逻辑回归 `test_spec + test_evidence + test_units`：41 通过（当时）。
- `ruff check`：通过。

**决策/踩坑**
- 标记用行内 `[[U2]]` 而不是结构化 JSON：保持现有 WebSocket 流式协议，收尾时统一剥离，展示层看不到标记。
- 单元必须保留原文偏移：报告里的证据要能回到用户提交的原文，这是“可检查”的底座。
- 踩坑：替换 `plan_block` 时漏了首行缩进，并把 `unit_block` 整段覆盖，直接 `IndentationError`。修法是按“前一行 + 目标行”整体替换，替换后立刻跑单测。

**下一步**
- 三场景技能。

## 2026-11-24 三场景技能（已提交 92069f6）

**目标**：答辩、课程汇报、面试各有一套行为规则，避免“面试换皮”。

**改动**
- `skills/defense-coach/SKILL.md`：评委视角、证据优先、单个单元最多 2 层追问、不设反问、编号不念出来。
- `skills/course-report-coach/SKILL.md`：助教视角、重点追问分工与个人贡献、允许一次提示、轮次更短。
- `backend/agent_adapter.py:21` `SCENE_SKILLS` 场景路由；`:108` `_unit_plan()` 用“单元覆盖”替换面试轮数配额；技能缺失回退 `mock-interviewer`。
- `tests/test_scene_skills.py`：9 条。

**验证**
- `python -m pytest tests/test_scene_skills.py -q`：9 通过。
- 面试场景两条回归（`test_reply_injects_round_plan`、`test_reply_forces_reverse_on_last_round`）：2 通过。

**决策/踩坑**
- 技能分两份而不是一个技能加 `if`：三场景的追问对象不同，长上下文里容易串到面试节奏。
- 答辩/汇报不再注入“项目深挖 / 反问”配额，改为“尚未覆盖的单元列表”。
- 技能里的评分口径写成“现有四维在答辩语境下的解释”，没有宣称已换四维——技能与代码保持一致，避免“技能说要评 X、报告里没有 X”。

**下一步**
- 摘要卡闭环。

## 2026-11-24 仓库拆分与推送（已推送）

**目标**：`myagent` 保持纯面试版，答辩改造独立成仓库。

**改动**
- 以 `myagent` 的 HEAD 本地克隆 `interdefense-agent`，复制 10 个改动文件；移除本地 origin 后提交 `92069f6`。
- `myagent` 执行 `reset --hard` 并删除 5 个新增项，恢复到 `7c539ad`、工作区干净。
- README / 页面标题 / FastAPI title 改为 InterDefense Studio。

**验证**
- 新仓库 53 条纯逻辑测试通过后才恢复 `myagent`。
- `myagent` 中 `grep script_units|unit_ref|defense-coach` 无结果；`git ls-files -m` 为空。
- 远程 `main` 已由用户在网页端建库后推送成功。

**决策/踩坑**
- 保留上游 git 历史（MIT 来源可追溯），只移除 origin。
- 踩坑：本地仓库是 `--depth 1` 浅克隆，push 一直被拒；用户在本机处理后才成功。**以后 fork 前先确认是否浅克隆。**
- 沙箱访问 `127.0.0.1:7897` 代理被拦、直连 GitHub 被 reset，推送只能在本机执行。

**下一步**
- 摘要卡闭环。

## 2026-11-24 摘要卡闭环（待验证，未提交）

**目标**：让用户确认/修正 AI 对讲稿的理解，并把确认结果变成下一场的定向检验点。

**改动**
- `script_summary.py:140` `build_card()`：模型结果优先，伪造 `unit_id` 丢弃，为空则规则兜底；`source` 标注 `model|rules`。
- `script_summary.py:174` `apply_edits()` 逐条修正；`:182` `confirm()`；`:192` `focus_items()` 生成检验点（带单元原句 `quote`）；`:222` `focus_checks()` 报告核对。
- `backend/service.py:385` `summary_card()`（生成走 `memory_executor`，不占对话队列）；`:414` `patch_summary_card()`；`:427` `confirm_summary_card()`。
- `backend/service.py:145` `create()` 增加 `focus_from`：服务端读上一场卡片，不接受客户端伪造的检验点。
- `backend/app.py:307/319/333` 三个路由；`SessionInput` 增加 `focus_from`。
- `backend/agent_adapter.py:291` `summarize()`；`reply()` 注入上一场检验点；`report()` 传 `focus`。
- `agent.py:2926` 汇总阶段统计 `focus_checks`，未检验的点在 summary 里如实提醒。
- `tests/test_summary_card.py`：15 条。

**验证**
- `python -m pytest tests/test_summary_card.py -q`：15 通过。
- 合并回归 `summary_card + units + scene_skills + spec`：53 通过（15 + 19 + 9 + 10）。
- `ruff check`：All checks passed。

**决策/踩坑**
- 规则兜底必须保留：模型不可用时仍能出卡；`source` 明确告诉用户这张卡是不是模型写的。
- 检验点用单元原句前 80 字而不是 U 编号：下一场讲稿会重新切分，编号会变。
- 报告核对用 `quote` 前 16 字匹配：追问会改写措辞，精确匹配必漏；这是启发式，只说明“是否问及”，不宣称“是否答好”。
- 确认语义：`pending` 主张一键转 `confirmed`，`rejected` 不进下一场；`open_questions` 未确认也进入检验（缺证据本身就该被问），只有 `dismissed` 才排除。
- 踩坑：规则 claim 取到了 Markdown 标题（`## 研究背景`），修 `_first_sentence` 先剥标题再取正文；测试断言 `is` 改 `==`（SQLite 反序列化出来是新对象）。

**下一步**
- 提交本批改动（含本台账）。
- 前端三块界面：场景 + 讲稿、摘要卡确认、报告里的单元覆盖与检验结果。

## 2026-11-24 前端三块界面（待验证，未提交）

**目标**：让答辩/汇报链路能在浏览器里完整走通：选场景 → 提交讲稿 → 确认摘要卡 → 追问 → 看报告。

**改动**
- `frontend/src/types.ts`：新增 `Scene / ScriptUnit / SummaryCard / SummaryEntry / FocusItem / UnitCoverage`；`Session` 扩展 `scene/script/units/summary_card/focus`，`Report` 扩展 `unit_coverage/focus_checks`。
- `frontend/src/api.ts`：新增 `apiPatch()`（原 `api()` 固定 POST）。
- `frontend/src/components/SummaryCardView.tsx`（新增）：逐条确认/改写/驳回主张，保留/已解决/不需要待补充点；规则卡显示“模型暂不可用”提示。
- `frontend/src/App.tsx`：场景选择与讲稿输入；创建答辩场次后先拉摘要卡，确认后再进入对话；侧栏/标题/对话称呼按场景切换。
- `frontend/src/components/ReportView.tsx`：新增“陈述单元覆盖”“上一场检验点”两块，逐题显示锚定的 U 编号。
- `frontend/src/style.css`：摘要卡与报告新增样式。
- `backend/sessions.py:11`：`SUMMARY_FIELDS` 增加 `scene`，列表页能区分场景。
- `tests/test_summary_card.py`：新增 1 条，验证 `summaries()` 暴露 `scene`。

**验证**
- `npm install`：251 packages，50s。
- 后端回归 `summary_card + units + scene_skills`：44 通过。
- `npm run build`：**未完成**。沙箱内 6 分钟无输出、没有生成 `dist/`；`ls node_modules/.bin` 也超时，判断是 node_modules 目录扫描卡住，不是编译错误。需本机执行。

**决策/踩坑**
- 摘要卡确认放在“创建后、进入对话前”，而不是对话中途：理解错了，追问越准越偏；先确认再开始。
- 前端用本地状态编辑、点确认时一次 PATCH + 一次 confirm，减少请求；失败不清空编辑。
- 场景切换时自动把 `role` 填成“毕业设计答辩 / 课程汇报”，避免答辩场景还显示“岗位”下拉。
- `npm --prefix` 在 Windows 下没有生效（读到了父目录 `package.json`），改为在 `frontend/` 目录内直接 `npm install`。以后统一用目录内执行。
- 沙箱构建不可用：依赖能装（50s），但 vite/tsc 扫描 `node_modules` 时长时间无输出。构建验证放到本机，不要反复重试。

**下一步**
- 本机走一遍真实场次：提交讲稿 → 摘要卡 → 3 轮追问 → 结束 → 报告。
- 端到端确认后提交本批，commit message 引用 §6。

## 2026-11-25 本机验证与端到端修复（未提交）

**目标**：把沙箱里做不了的验证补上，并用真实模型跑一遍完整答辩闭环，确认 §6 可提交。

**验证结果（本机 Windows）**
- 后端 `python -m pytest`：**356 通过 / 2 skipped**（含新增回归）。
- 前端 `npm run build`：**成功**（199 modules，1.1s）。此前沙箱里「6 分钟无输出」不是扫描卡住，而是 `tsc` 报错——`types.ts` 里 `SessionSummary` 重复声明，`tsc --noEmit` 直接失败。
- 前端 `npx vitest run`：10 通过；`npx eslint .`：无输出（干净）。
- 真实模型端到端（DeepSeek flash，API 层，产物写临时目录）：创建答辩场次 → 摘要卡 `source=model` → 确认 → 5 轮追问 → 报告 → Markdown 导出。报告 23–43 秒，证据校验 4/4 通过。
- 摘要卡质量：模型能稳定抓到缺基线/缺口径的地方（8.1 分谁评的、40% 对比什么、92% 样本量、「现有产品没有」缺同类对比）。§5 里「真实模型质量未评估」这条风险关闭。

**改动（4 处缺陷 + 1 处提示词）**
- `script_units.py:_blocks`：标题行只用于判定段落类型，不再进单元正文。此前报告「未覆盖单元」里直接显示 `## 研究背景`，单元也把标题喂给了模型。`segment` 改为「标题优先、正文兜底」判断 section。
- `backend/service.py:confirm_summary_card`：确认后的检验点改写进 `next_focus`，不再写 `session["focus"]`。此前第一场练习的报告会声称「上一场有 5 个点没被问到」——它把本场刚确认的卡片当成了上一场遗留。
- `agent.py:_interview_report`：维度均分与加权总分改由代码从逐题分算出，并写进 summary 的 prompt 要求「直接引用」。此前结构化 `overall=2.0`，summary 正文却被模型算成 2.15，同一份报告里两个总分。
- `script_units.py:unit_of_question` + `agent.py` 回链顺序：模型漏写 `[[U3]]` 时，用问题与单元的最长公共片段补回链（≥6 字且领先次优 ≥4 字才链）。实测真实问句正确回链 9–22 字，无关泛问 ≤2 字，阈值取中间。回链顺序改为「模型标记 → 问题 → 证据」。
- `script_units.render` / `backend/agent_adapter.py`：标记规则从「确实锚定」改成「针对具体内容就标，改写措辞也要标」，并说明漏标会让报告误判未覆盖。

**回归测试（新增 4 条）**
- `test_units.py::test_segment_strips_headings_from_unit_text`
- `test_units.py::test_unit_of_question_links_paraphrased_question`（含「纯语义改写不猜」的反例）
- `test_summary_card.py`：`test_service_generates_confirms_and_inherits_focus` 增加「本场 focus 为空、next_focus 有值」断言
- `test_interview.py::test_report_final_scores_are_computed_in_code`

**决策/踩坑**
- 覆盖统计不能全押模型打标记：实测同一条问题，模型时标时不标，覆盖率在 3/5 和 4/5 之间跳。加确定性兜底后才稳定。
- 兜底阈值必须有反例测试：`unit_of_question` 明确「只共享 3 个字不链」，宁可漏也不链错——报告说某段没问到是诚实缺省，链错一段会让整个回链失去可信度。
- 真实模型的追问质量在 5 轮里有 1–2 次「答非所问」被抓住（问创新点答成耗时对比），说明追问链条有效，也说明演示时要选准备充分的讲稿。

**下一步**
- 提交 §6 + §7（含本台账）。
- 把评分维度换成答辩四维（P0）。
- 浏览器手动走一遍 UI。

## 2026-11-25 答辩四维评分（未提交，口径 v5）

**目标**：报告改用答辩自己的四个维度，去掉「面试换皮」最明显的一处证据。

**改动**
- `interview_spec.py`：`SCORING_VERSION` 4 → 5。新增 `DEFENSE_DIMENSIONS`（方法与论证严谨性 35% / 工作量与完整性 25% / 创新与个人贡献 25% / 表达与应答 15%）、`SCENE_DIMENSIONS`、`dimensions_for(scene)`、`dimension_names(scene)`、`all_dimension_names()`；新增 `RUBRICS`（每个维度评什么）与 `BANDS`（答辩自己的五档标尺）；`weighted_overall(scores, dims=None)` 支持传入场景权重，不传时行为与旧版一致。
- `agent.py`：`_interview_report()` 读 `scene`，维度 / 权重 / rubric / 分档全部从 spec 取；新增 `score_schema(dims)` 与 `report_schema(dims)`（原来的 module 级 schema 只适用于面试四维）；答辩场景下模型称呼从「面试官」改为「评委」；汇总阶段维度均分与加权总分仍由代码算，但改用该场景权重。
- `backend/profile.py`：`_dimensions()` 不再只认面试四维，改为读报告里实际存在的维度（含未知维度）；`_overall()` 按该场 `scene` 取权重。此前若直接上答辩四维，答辩场次会因为「一个维度都对不上」而 `weighted_overall` 返回 None，整场从画像里消失。
- `skills/defense-coach/SKILL.md`、`skills/course-report-coach/SKILL.md`：评分口径表换成答辩四维，并说明追问要为中心四维留下可评分材料。
- `README.md`：新增「答辩 / 汇报评分」「陈述单元锚定」两行。

**验证**
- `python -m pytest`：**362 通过 / 2 skipped**；`ruff check` 通过；`npm run build` 通过。
- 新增回归：`test_spec.py` 三场维度互异 / 权重和为 1 / 跨场景权重算分；`test_interview.py::test_defense_report_uses_defense_dimensions`（schema 键、评委称呼、加权 7.2）；`test_profile.py::test_defense_session_keeps_its_dimensions_and_weight` 与 `test_mixed_scenes_aggregate_without_losing_either`。
- 真实模型端到端（答辩讲稿 → 5 轮追问 → 报告）：维度输出 `方法与论证严谨性 3.75 / 工作量与完整性 4.25 / 创新与个人贡献 3.5 / 表达与应答 4.25`，加权 3.89，summary 与结构化数字一致。追问明显更贴近答辩（「两位评分者都是这套方法的开发者，一致性系数算过吗」「最接近的已有产品是什么，具体差在哪」）。

**决策/踩坑**
- 维度必须按场景分，不能靠技能里「在答辩语境下理解为」。换维度后报告的第一句话就变了，这是评委最容易验证的一点。
- `weighted_overall` 用面试权重去算答辩分会返回 None——这正是隐藏的坑：画像会把整场静默丢掉，不报错。所以在 `profile._dimensions()` 里先按报告实际键收集，再按场景取权重。
- 答辩四维的权重没照搬面试的 30/30/25/15：答辩现场最看重论证，给到 35%；表达只占 15%。

**下一步**
- 本机浏览器走一遍（UI 未验证）。
- 同一份讲稿重复评分 3 次，量答辩四维的稳定性（std）。
- 移动端 Android 骨架。

## 2026-11-25 讲稿文件导入（未提交）

**目标**：学生手里的讲稿是 Word 文件，只能粘贴文字不现实。

**改动**
- `backend/script_import.py`（新增）：`.txt/.md`（utf-8-sig → gb18030 兜底）、`.docx`（python-docx，含表格）、`.pptx`（python-pptx，按页取标题与正文）。Word 标题样式与幻灯片标题转成 `## 标题`，和手写讲稿走同一套段落切分。
- 防不可信输入：扩展名白名单（`.doc/.ppt` 旧格式与 PDF 明确拒绝并给替代做法）；单文件 10 MB；zip 条目数 500、解压总量 60 MB 上限；不解压到磁盘、只读不落盘；提取文本限 20000 字并与 `SessionInput.script` 上限一致，超长标记截断。
- `backend/app.py`：`POST /api/import-script`（multipart）。刻意不直接建场次——文本回到输入框让学生确认修改，符合「可检查、可修正」。
- 前端：讲稿区新增上传按钮（键盘可聚焦）+ 导入结果提示（字数、截断警告、错误原因），导入后仍可编辑。
- 依赖：`requirements-web.txt` 与 `requirements-lock.txt` 增加 `python-multipart / python-docx / python-pptx / lxml / XlsxWriter`；`tools/lock_requirements.py` 的 roots 同步增加，并把 `reportlab` 也放进 roots——之前它是手工补进锁文件的，重算时会丢。

**验证**
- `python -m pytest`：**381 通过 / 2 skipped**（新增 19 条导入测试）；`ruff` 通过；前端 `tsc + vite build + eslint + vitest` 通过。
- 真实 HTTP 上传一份 .docx（含标题样式与表格）：返回 `## 研究背景 / ## 研究方法` 和 `准确率 | 81%`，67 字。

**决策/踩坑**
- 解析放服务端：浏览器端要引解析库，且手机/电脑结果要一致；服务端解析一次，后续切分与回链全部走同一条路。
- 不直接建场次：先回填输入框。学生能发现「AI 读错了我的讲稿」，这是答辩场景里最基本的可检查。
- 先按 PPT 一并做了：`.pptx` 与 `.docx` 同为 zip+XML，python-pptx 的增量成本很小；PDF 明确不做并给出理由。
- 踩坑：`tools/lock_requirements.py` 重算会**丢掉手工补的 reportlab**，且会把整份锁降级成当前机器的旧版本。锁文件改为增量添加，roots 一并修正。
- 踩坑：测试时误以为 8000 端口空闲，`taskkill` 掉了一个监听进程——如果那是用户手动起的服务，重启 `.\start.ps1` 即可。

**下一步**
- 浏览器里试一次「上传 .docx → 摘要卡 → 追问 → 报告」。
- 可选：`.pdf`（用 pypdf，需处理扫描件与乱序）；移动端上传（手机端的文件选择器对 .docx 支持不一）。

## 2026-11-25 首次真机试用暴露的三个问题（已修）

**现象**：上传 `.md` 后页面一直「正在读你的讲稿」，服务端日志是
`GET /api/sessions/<id>/summary-card 405 Method Not Allowed`。

**根因**
- **405**：前端拉摘要卡时调用 `api(path)` 没带 body，而 `api()` 在不传 body 时发 GET；生成摘要卡是 POST。上传本身已经成功，卡在下一步。
- **看起来像卡死**：`SummaryCardView` 在 `card` 为空时无条件渲染加载动画，失败状态没有任何出口。错误只进了顶部横幅，用户看到的就是「一直转」。
- **误导性报错**：用户看到的「命令失败」不是本应用的文案，是浏览器/宿主的提示；应用里没有这句话，日志才是有效证据。

**改动**
- `frontend/src/App.tsx`：新增 `loadSummaryCard()`，统一走 POST（带 `{}` 请求体）；新增 `summaryError` 状态与 `cancelSummary()`（退回时删掉刚建的空场次）。
- `SummaryCardView`：新增 `error / onRetry / onBack` 三态——失败时显示原因、「重试」、「返回修改讲稿」，不再永久转圈。
- 讲稿区支持**拖拽上传**，并拦截浏览器的默认「打开文件」行为；`.txt/.md` 支持 **UTF-16**（记事本「Unicode」带 BOM）。
- 服务端加导入日志：`讲稿导入：<文件名>（N 字节）` / `导入成功：N 字`——下次能一眼区分「请求没到后端」和「解析失败」。
- 前端回归：`api.test.ts` 新增两条，锁住「无 body = GET、有 body = POST」和 multipart 上传（不手设 Content-Type）。

**验证**
- 后端 382 通过 / 2 skipped；前端 12 通过；`tsc`、`eslint`、`vite build` 通过。
- 用 curl 对运行中的服务实测：`.md` 上传 200，返回正确文本；`GET .../summary-card` 确实 405，与日志一致。

**经验**
- 「一直转」几乎总是缺少失败出口，而不是请求真的没结束。凡是 loading 状态，必须同时设计 error 状态。
- 排查时先看服务端日志再猜浏览器：这次 curl 一分钟就排除了整条后端链路。

## 2026-11-25 报告过长：答 1 题也出完整答辩报告（已修）

**现象**：真实试用时讲稿切出 24 段、只答 1 题就结束，报告给出四维评分（4.65）、
8 条 P0/P1/P2 建议，并列出 23 个未覆盖单元编号；用户反馈「太复杂」。

**根因**
- 没有最小证据门槛：1 道题也走完整评分 + 汇总，把一次回答的表现当成整场水平。
- 未覆盖单元逐条列编号：讲稿段数（24）多于计划轮数（15），覆盖不全本来就正常，
  逐条列出只会变成 23 条作业。
- 汇总 prompt 允许无限长：没有条数上限，模型自己发明 P0/P1/P2 分级。
- 附带两处不一致：导出标题固定「面试复盘报告」；导出把 4.65 四舍五入成 4.7，
  和 summary 里的 4.65 对不上。

**改动**
- `interview_spec.MIN_SCORED_ROUNDS = 3`；`agent._interview_report()` 在有效回答不足时
  走短报告：`overall=None`、`dimension_scores={}`、`incomplete=True`，只保留逐题反馈，
  不再调用汇总模型（省一次调用，实测报告 11 秒返回）。
- 未覆盖单元：最多列 5 个编号 + 「等 N 段」；讲稿段数多于计划轮数时，明确要求只写
  覆盖面、不许逐条列编号、不许写成逐条补准备的清单。
- 汇总 prompt：优势/短板/建议各最多 4 条、每条一句话、summary ≤200 字、不要 P0/P1/P2。
- `report_export`：标题按场景（答辩/课程汇报/面试复盘报告）；`_score` 保留两位小数去尾零，
  4.65 不再显示成 4.7；无总分时不渲染「综合评分」行。
- 前端：`Report.overall` 可为 null，报告页显示「—」+「样本不足，未评分」。

**验证**
- 后端 **385 通过 / 2 skipped**、ruff 通过；前端 12 通过、`tsc/eslint/build` 通过。
- 真实模型复跑 1 题答辩：`总分=None`、`维度={}`、11 秒、Markdown 1.7KB（此前 11.5KB）。
- 新增回归：`test_report_is_short_when_too_few_answers`、导出标题按场景、
  无总分不渲染评分行；原有评分测试补齐到 3 题以走完整路径。

**待定**
- 3 题这个门槛是拍脑袋定的，用户试用后可能需要调。
- 短报告目前不评价讲稿内容；如果用户希望「只答一题也要有内容反馈」，可改为
  只评已答题目 + 一句讲稿层面观察，但仍不给四维分。

## 2026-11-25 报告再收紧 + 导出自证（已修）

**背景**：第二轮真实试用 6 题，结构已经符合预期（四维、每节 ≤4 条、覆盖只给一句话）。
仍有两处可收：逐题建议每条 150–250 字；导出的 PDF/Markdown 看不到单元覆盖与逐题锚定。

**改动**
- 逐题评分 prompt：`suggestion` 限「一两句话、最多 80 字、不要 1/2/3 分条」。
- `report_export.to_markdown()` 新增三块，让导出的文件自身可检查：
  - `## 陈述单元覆盖`：总段数、覆盖段数与百分比、未追问编号（最多 8 个 + 「等 N 段」），
    段数多于轮数时注明「覆盖不全属正常」；
  - 逐题复盘每题加 `> 锚定讲稿：U3【结果】原文前 36 字`；
  - `## 上一场检验点`：逐条标「已检验 / 未检验」。

**验证**
- 后端 **386 通过 / 2 skipped**、ruff 通过；前端 12 通过、build 通过。
- 真实模型复跑 4 题：加权总分 3.76，四维数字与 summary 一致，覆盖提示只出现一句。
- 新增回归：导出含覆盖率/锚定/检验点；评分 prompt 必须带「最多 80 字」。

**观察（待判断）**
- 第一轮 6 题报告里 Q1–Q3 四维全是 2 分，维度间没有区分度。可能是答得确实空
  （「不是 MIT license」这一类），也可能是模型在低质量回答上直接塌到同一档。
  需要用户对着自己的回答判断是否偏严；若偏严，调分档标尺而不是加下限。

## 2026-11-25 移动端第一版：PWA（未提交）

**目标**：先让手机能用、能装、能练，再决定原生做到哪一步。范围定为练习端三屏
（创建/讲稿 → 对话 → 摘要卡确认），报告完整版留在电脑端。

**改动**
- `frontend/public/manifest.webmanifest`：standalone、portrait、主题色 `#172c2c`，192/512/maskable/apple-touch 四套图标。图标用 Pillow 现画（深底 + 对话气泡 + 三个点），不依赖设计稿。
- `frontend/public/sw.js`：安装时缓存壳；导航网络优先（部署后不会被旧页面锁住）；`/assets` 缓存优先；**`/api` 与 WebSocket 不缓存**。当前只有一个入口 bundle，所以新版本激活时清旧缓存是安全的——将来加代码分割要改。
- `frontend/index.html`：manifest、apple-touch-icon、`viewport-fit=cover`、apple 独立窗口 meta。
- `frontend/src/main.tsx`：只在生产构建注册 SW（开发时注册会缓存旧页面，容易误判「改动没生效」）。
- `components/InstallButton.tsx`：Chrome/Android 走 `beforeinstallprompt`；iOS 没有该事件，改为提示「分享 → 添加到主屏幕」；已独立窗口打开则不显示。
- 手机布局：对话区高度改为跟随视口（不再写死 620px）、`100dvh`、顶部安全区、底部 `safe-area-inset-bottom`、输入框 16px（iOS 小于 16px 会自动放大页面）。
- `backend/app.py`：新增 `/manifest.webmanifest`、`/sw.js`、`/icons/*` —— 之前只有 `/` 和 `/assets`，PWA 文件会 404。`/sw.js` 返回 `Cache-Control: no-cache`，否则浏览器一天才检查一次更新。

**验证**
- 后端 **387 通过 / 2 skipped**、ruff 通过；前端 12 通过、`tsc/eslint/build` 通过。
- 本地起服务实测：`/manifest.webmanifest` 200（manifest+json）、`/sw.js` 200（no-cache）、`/icons/icon-192.png` 200、首页含三个 PWA 标记。
- 新增回归：`test_web.py::test_pwa_assets_are_served_from_root`（前端未构建时 skip，不影响 CI）。

**决策/踩坑**
- PWA 必须先有 HTTPS 才能在手机上安装（Service Worker 只在安全上下文启用，localhost 除外）。局域网 `http://192.168.x.x:8000` 可以打开页面但**装不了、也没有离线缓存**——所以真机验证要么用隧道（cloudflared/ngrok），要么重新部署到已有证书的服务器。
- 手机录音仍是服务端 faster-whisper：笔记本演示可用，2C2G 云服务器跑不动。原生版计划改用 Android 系统语音识别。

**下一步**
- 真机安装验证（HTTPS）。
- Android 原生骨架：登录 → 创建/选讲稿 → 对话（系统 ASR）→ 摘要卡；报告只读。
- 服务端 `WEB_ALLOWED_HOSTS` 加上手机访问的域名/IP。

## 2026-11-25 赛制事实：OPPO 提供的支持（读附件 1、附件 2）

- **平台能力 SDK**（可选，自主选用）：健康服务、**互联开放能力**（设备发现与连接、
  跨设备数据传输）、超级碰一碰（NFC 一碰分享）。
- **OPPO 开放平台**：鼓励以个人开发者身份注册，把作品**上架 OPPO 软件商店**；
  官方原话是「团队工程开发能力、产品完整度的有力佐证」。上架需要 APK，PWA 不行；
  复赛阶段要填写开发者 ID、注册手机号、应用名称。
- 对项目的直接含义：
  1. 原生 APK 不只是加分项，是官方给的交付通道——移动端原生优先级成立。
  2. 「互联开放能力」与「手机练 → 电脑复盘」的跨设备故事天然契合，可作为复赛的
     差异化点（先不接，等主线稳了再评估）。
  3. 健康服务与本项目无关；超级碰一碰可做演示彩蛋，但依赖 NFC 与 OPPO 设备。
- 上架前要处理：明文 HTTP 开关 `usesCleartextTraffic`、隐私政策、录音权限说明。

## 2026-11-25 原生骨架 + Bearer 鉴权（未提交，未编译）

**目标**：给 Android 客户端一个能直接打开继续写的骨架，并把登录从「只能用 cookie」
改成原生客户端也能用。

**改动**
- `backend/app.py`：新增 `request_token()` / `websocket_token()`，优先读
  `Authorization: Bearer`，回退 cookie；HTTP API、`/api/me`、登出、WebSocket 全部接入。
  登录响应新增 `token` 字段（浏览器忽略它，行为不变）。
- `tests/test_auth.py`：新增 3 条——Bearer 免 cookie 访问、登出后 token 失效、
  WebSocket 用 Bearer 连接。
- `android/`（新增，Kotlin + Compose）：Gradle 工程、Manifest（INTERNET / RECORD_AUDIO /
  明文 HTTP）、启动图标（复用 PWA 图标生成五档 mipmap）、五屏 UI、OkHttp REST + WebSocket、
  系统语音识别、`android/README.md`（构建、真机连后端、未验证说明）。

**验证**
- 后端 **390 通过 / 2 skipped**、ruff 通过；前端未改动，此前 12 通过。
- **Android 端没有编译验证**：本机无 Android SDK。AGP 8.7.3 / Gradle 8.9 / Kotlin 2.0.21
  的构件可达（repo1 与 dl.google.com 均 200），但 wrapper jar 无法从 GitHub 下载，
  需在 Android Studio 里首次同步时生成或本机 `gradle wrapper`。

**决策/踩坑**
- 原生登录不用 cookie：OkHttp 的 CookieJar 能做，但 token 头更简单，也方便以后接
  互联 SDK 或后台任务；服务端两种都收，网页端零改动。
- 手机语音用系统识别而不是上传音频：云服务器跑不动 whisper，系统识别零成本、
  结果可改；代价是识别质量看厂商。
- 手机端报告只做结论层：小屏读长报告体验差，且无法对照讲稿原文。

**下一步**
- 装 Android Studio → 编译 → 修 API 差异 → 真机跑通一场。
- 讲稿文件上传（docx/pptx）在移动端的形态：先做「从文件选择器读文本」需要
  multipart 客户端 + 服务端已有接口。
- 评估 OPPO 互联开放能力：手机练完一题，电脑端自动出现「继续」入口。

## 2026-11-26 iPhone 真机试用：按钮变灰 + 顶部被遮（已修）

**现象**：iPhone PWA 里讲稿能上传，但「生成摘要卡」一直是灰的；顶部「新建练习」被状态栏
遮住点不到；历史卡片和删除按钮挤在一起。

**根因**
- **按钮变灰**：禁用条件里写的是 `!health?.configured`，而 `health` 只在页面加载时请求一次。
  手机上首次打开时后端/隧道可能还没就绪，请求失败后 `health` 永远是 `null` → 按钮永久禁用，
  且没有任何提示。
- **顶部被遮**：PWA 独立窗口下内容延伸到状态栏区域，侧栏只有内边距、没有安全区内边距；
  移动端还把品牌、新建、画像、历史列表挤进同一个两列网格，删除按钮用绝对定位叠在卡片上。
- **文案**：答辩场景下「面试轮数」的措辞不对。

**改动**
- `App.tsx`：health 改为失败每 5 秒重试；按钮只在 `health?.configured === false`（确定没配密钥）
  时禁用，health 未返回时允许尝试。
- 练习记录独立成页 `components/HistoryView.tsx`：整行可点、删除是独立按钮，不再绝对定位。
- 侧栏改为「品牌 + 操作组」：新建练习 / 练习记录 / 成长画像 三个按钮并列；桌面竖排、手机横排。
- 安全区：`.sidebar` 加 `env(safe-area-inset-top)`；手机端网格改单列。
- `format.ts`：状态与日期文案抽出来，历史页和会话标题共用。
- 轮数标签按场景显示「面试轮数 / 练习轮数」。

**验证**
- 前端 12 测试通过、`tsc`/`eslint`/`vite build` 通过；后端 390 通过（未改后端）。
- **手机端效果未验证**：需要 iPhone 上退出 PWA 后重新打开（Service Worker 导航走网络优先，
  但已打开的页面不会自动刷新）。

**下一步**
- 手机上确认：按钮可点、顶部不被遮、历史页可进入。
- 如果按钮仍灰，说明是另一种原因（例如 `health` 返回 configured=false），把 `/api/health`
  的返回贴出来即可定位。

## 2026-11-26 完整答辩测试反馈：语音缺失 / 轮数不生效 / 手机布局（已修）

**现象**（iPhone，完整跑一场答辩）
1. 完全没有语音；2. 选 10 轮，到 10 轮仍在继续问；3. 手机端仍是网页布局，页面乱晃、不适配。

**根因与改动**
- **语音**：本机没装 `faster-whisper`，`/api/health` 的 `speech.asr=false`，前端因此不显示麦克风。
  - 安装 `faster-whisper`（CPU，不需要 torch/nvidia 依赖）。
  - `whisper_asr.py`：未显式设 `WHISPER_MODEL` 且回落到 CPU 时，默认用 `small`（约 460MB）。
    原来默认 `large-v3-turbo` 在 CPU 上转 1 分钟音频要几十秒到几分钟，手机端体验会像卡死。
  - `start.ps1` 补上 `HF_ENDPOINT=https://hf-mirror.com`（原来只有 `start-web.ps1` 有），
    否则首次下载模型大概率超时。
- **轮数不生效**：`_unit_plan()` 只写「按单元覆盖、每个单元至少问到一次」，没有把 `rounds`
  当约束；24 段讲稿会一路问下去。
  - 改成硬上限：写明「问满 N 题必须停止提问，提示学生结束；未覆盖单元留给报告」；
    同时把「目前已经问了 X 题」注入提示词；到达上限时只做收尾、不再列未覆盖清单。
  - 新增两条回归：`test_unit_plan_enforces_round_cap`、`test_unit_plan_still_lists_units_before_cap`。
- **手机布局**：
  - 上一版把 `.conversation` 的高度改成 `auto`，消息不再内部滚动，输入框被内容顶着跑
    ——这就是「屏幕乱晃」的直接原因。
  - 改为：侧栏压成一行并 `position: sticky`；隐藏开场大标语；对话区固定
    `calc(100dvh - 190px)` 且内部滚动；输入区加底部安全区；`overflow-x: hidden`；
    正文 14px、输入框 16px。
  - 品牌文字在手机上隐藏，只留图标；三个入口按钮同行。

**验证**
- 后端 **392 通过 / 2 skipped**、ruff 通过；前端 `tsc/eslint/build` 通过。
- 手机端效果待真机确认。

**补充：PyAV 与 faster-whisper 的版本不兼容（已修）**
- 装完后实际转写报错：`TypeError: open() got an unexpected keyword argument
  'metadata_errors'`。faster-whisper 1.2.1 仍在传这个参数，PyAV 19 已移除；
  `av==18` 因网络重置没装上，所以不靠锁版本解决。
- 在 `whisper_asr._patch_av_open()` 里包一层 `av.open`，丢掉这个 kwarg。它只是
  「忽略元数据错误」的开关，语音识别用默认行为无影响；以后 av 再变也不会炸。
- 回归测试：`test_speech.py::test_av_open_patch_tolerates_metadata_errors`（没装 av 时 skip）。

**验证（真实语音）**
- 用 Windows 自带的 TTS 合成一段 4 秒英文语音 → `small` int8 转写 **1.7 秒**，
  结果与原文逐字一致；模型已缓存，冷启动加载约 3 秒。
- `/api/health` 返回 `asr: true, input_modes: ["text","voice"]`。
- 全量测试：**393 通过 / 2 skipped**。

**待验证 / 风险**
- 首次语音识别会下载 small 模型（约 460MB，走 hf-mirror），之后常驻内存。
- CPU 转写延迟：30 秒音频预计 5–15 秒（small/int8），比云端慢；2C2G 云服务器更慢，
  演示优先在本机。
- 中文识别质量还没用真人录音验证过（只有英文 TTS 样本）。
- 轮数上限依赖模型遵守提示词；报告里的 `target_rounds` 会如实记录。

## 2026-11-26 试用工具链（未提交）

**目标**：让「真实用户验证」有可解释的数字，而不是一句「大家觉得不错」。

**改动**
- `tools/trial_export.py`：只读 SQLite（`.web-data/interviews.sqlite3`）→
  `trials/sessions.csv`（每场：有效作答、计分题数、未计分、陈述单元覆盖、总分、四维）
  与 `trials/summary.md`（同人两轮前后对比、覆盖变化、每人明细）。
  默认按参与人代号匿名（P01…），`--names` 才保留真实称呼；纯确定性聚合，不调用模型。
- `tests/test_trial_export.py`：7 条（匿名化、指标、两轮配对、汇总口径、读库）。
- `documents/TRIAL.md`：招募与两轮流程、问卷 A/B（8 条封闭 + 3 条开放）、执行清单、
  隐私与「不是对照实验」的表述口径。
- `.gitignore`：忽略 `trials/`、`trials-named/`（含参与者数据）。

**验证**
- 真实库跑通：3 场 / 1 人 / 1 组两轮配对，输出「总分 3.55 → 3.86，覆盖 0.17 → 0.21」。
- 后端 **400 通过 / 2 skipped**、ruff 通过。

**下一步**
- 部署新版本到有 HTTPS 的服务器（旧部署仍是改造前代码），建 `trial` 账号。
- 第 1 轮试用；结束后用 `trial_export.py` 检查指标是否齐全。

## 2026-11-26 线上部署：双站点并存（已完成）

**目标**：把答辩复盘版上线给试用者，同时**不影响**旧 myagent 服务的评委演示账号。

**线上拓扑**

| 用途 | 域名 | 端口 | 服务 / 数据目录 |
| --- | --- | --- | --- |
| 旧版面试（评委） | `47-95-146-46.sslip.io` | 8010 | `myagent.service` / `/opt/myagent/.web-data` |
| 答辩复盘（试用） | `defense.47-95-146-46.sslip.io` | 8011 | `interdefense.service` / `/opt/interdefense-agent/.web-data` |

两个 `.web-data` 完全独立，账号不互通；nginx 按 `server_name` 分流，证书各自独立。

**配置要点**
- nginx 新站点：`client_max_body_size 20m`（讲稿上传）、WebSocket 的 `Upgrade/Connection` 头、
  `proxy_read_timeout 600s`（报告生成是分钟级）。
- 服务文件：`User=admin`、`EnvironmentFile=/etc/interdefense.env`、`--port 8011 --workers 1`。
- `/etc/interdefense.env` 从 `/etc/myagent.env` 复制后改 `WEB_ALLOWED_HOSTS`，
  权限 `root:admin 640`。语音：`WHISPER_DEVICE=cpu`、`WHISPER_MODEL=small`、`HF_ENDPOINT` 镜像。
- 证书：`certbot --nginx -d defense.47-95-146-46.sslip.io`。
- 前端产物在本机构建后上传（服务器 Node 18 不满足 Vite 7）。

**踩坑**
- 服务器 Node 18.19，Vite 7 要求 20.19+/22.12+ → 本机构建 + 传输 dist。
- `sudo npm ci` 让 `node_modules` 变成 root 所有，后续 `npm run build` 报 EACCES。
- Windows `scp -r` 传目录失败（SFTP 协商）→ 用 `tar | ssh` 管道。
- `tar -czf - frontend/dist` 会保留 `frontend/` 前缀，解压后变成 `frontend/frontend/dist`；
  正确写法是 `tar -czf - -C frontend dist`。
- 旧服务实际监听 **8010**、密钥在 `/etc/myagent.env`（不是写在 unit 里），差点按 8000 误停。
- sslip.io 支持任意子域名解析到同一 IP，所以不用买新域名。

**验证**
- `http://127.0.0.1:8011/api/health`、两个公网域名均 200。
- 旧域名用原评审账号「退出 → 重新登录」通过；新域名用 `trial` 登录通过。
- 两站点可同时访问，互不影响。

**遗留**
- 手机端在新域名上重新「添加到主屏幕」、上传 .docx、语音作答的完整复验。
- 2G 内存：两个服务 + `small` 模型常驻，观察报告生成时是否 OOM；必要时换 `base`。

## 2026-11-26 AI 交互日志导出 + 计划书/测试文档草稿（未提交）

**背景**：组委会要求提交《AI 辅助编程交互记录》。台账是事后提炼的工程记录，
不包含原始提示词与回复，**不能替代**；官方允许把原始会话导出作为补充材料。

**改动**
- `tools/export_ai_log.py`：读取 Claude Code 的 JSONL（默认取最近会话，可 `--file` /
  `--project` / `--since`），只保留 user / assistant 的文字，剔除 thinking、工具结果、
  请求体与成本遥测；输出
  `logs/<owner>/<日期>/claude-code__<session>.md`（可读）与同名 `.jsonl`（精简规范化，
  字段对齐往届格式：schema_version/seq/ts/role/text）。
- `tests/test_export_ai_log.py`：3 条（过滤噪声、超长截断、输出与目录结构）。
- `logs/` 加入 `.gitignore`：对话内容单独打包提交，不混进代码仓库。
- `documents/contest/项目计划书.md`、`项目测试文档.md`：按官方模板结构写的草稿，
  含真实测试数（392 函数 / 400 用例）、报告耗时、语音指标；模型基线标注「v5 待重跑」，
  试用数据留占位。

**验证**
- 本会话导出：30MB 原始 JSONL → 120KB Markdown + 140KB 精简 JSONL，164 条交互。
- 后端 **403 通过 / 2 skipped**、ruff 通过。

**下一步**
- 写《AI 辅助编程交互记录》正文：从导出日志里挑 8–12 条代表性交互（需求→架构→缺陷→验证），
  每条写「提示词 / AI 回复要点 / 团队判断」。
- 按 v5 重跑 `evals/`，建立答辩四维的评测基线。
- 试用数据出来后补进测试文档 4.4。

## 2026-11-29 Android 首次编译通过（已完成，真机待验证）

**结果**：`assembleDebug` 成功，APK 9.7MB：
`android/app/build/outputs/apk/debug/app-debug.apk`。

**修掉的问题**
- `AppController.openChat()` 调用 `SessionSocket(baseUrl = ...)`，而构造参数是 `base` ——
  两个编译错误，已改。
- `local.properties` 的 SDK 路径用了反斜杠，被 properties 当作转义符吞掉，
  AGP 报「文件名、目录名或卷标语法不正确」。改用正斜杠。
  **教训**：最初误判成「中文路径导致」，为此试过 `subst P:` 和复制到 `D:/build`，
  都没解决；看栈追踪指向 `SdkLocator.validateSdkPath` 才定位到真正原因。
- 中文路径本身可以编译：`gradle.properties` 加 `android.overridePathCheck=true` 即可。
- Gradle 发行版从 services.gradle.org 下载不通（winget 也没有包）；用腾讯镜像下载 8.9，
  生成 wrapper 并把 `distributionUrl` 指向镜像。

**环境事实（重装时用）**
- JDK 17：`D:/Java`（64 位）；Android Studio 在 `D:/Android Studio`（自带 JBR 是 Java 25，
  不适合 Gradle 8.9）。
- SDK：`C:/Users/18137/AppData/Local/Android/Sdk`（platform 37.0、build-tools 36.0.0）。
- 构建命令：`JAVA_HOME=D:/Java gradlew.bat :app:assembleDebug`。

**补充：真机首轮试用发现的缺口（已修）**
- 首页只有答辩/汇报两个场景，求职面试入口缺失 → 加第三个场景；面试不需要讲稿与摘要卡，
  创建后直接进入对话，并增加温和/标准/压力三档。
- 手机端不能上传讲稿文件 → 用系统文件选择器（`OpenDocument`）+ 服务端 `/api/import-script`，
  支持 .docx/.pptx/.txt/.md，10MB 上限，解析结果填进输入框并显示字数。
- 对话页标题随场景切换（模拟面试 / 答辩追问 / 课程汇报）。

**真机第二轮反馈（已修）**
- 面试里一题没答就点「结束并出报告」，界面卡在生成报告：后端会把失败原因写进
  快照的 `error` 字段，而安卓端只轮询 `report`、忽略 `error`。现在快照与轮询都会识别
  错误并退出等待；另外空作答会被前端直接拦下（「先答一题再结束」）。
- 该 OPPO 机型没有任何系统语音识别服务（`cmd package query-services` 返回 No services），
  所以原来的麦克风被隐藏。改为**手机录音 + 上传 `/api/sessions/{id}/transcribe`**，
  由服务端 faster-whisper 转写；界面上的「录音作答」按钮始终显示。

**真机第三轮反馈（已修）**
- 语音把「喂喂」识别成「卫卫/维维」：本地 A/B 复现，结论是 small 模型对短语气词的同音错误，
  与提示词有关也与模型大小有关。提示词加入「喂/你好/嗯/啊/那个/就是说」后本地识别正确；
  更大的模型 CPU 跑不动，保留 small + 提示词方案，并保留「转写后确认再发送」的流程。
  注意：该改动需要在服务器拉取代码并重启才生效。
- 面试少了岗位选择：首页新增岗位 chips（AI/前端/后端/Android/DevOps/数据/产品），
  创建场次时作为 role 传入，题库与追问按岗位走。
- 缺练习记录页：新增 HistoryScreen，列出场次（场景/日期/状态）；
  点开有报告看报告，未完成则接着聊（恢复消息但不重发 start）。
- 记录页只能进不能出、不能删：记录项加「删除」（二次确认，调 DELETE 接口），
  顶部「返回主页」；从记录打开的对话页也加了返回按钮。
- 岗位选择从一排标签改成下拉（ExposedDropdownMenu），窄屏不再挤成一块一块。

**待办**
- 手机未被 adb 识别（`adb devices` 为空）：优先用无线调试；USB 需换数据线并打开 OPPO 的「USB 安装」。
- 真机运行后验证：登录 → 摘要卡 → 对话（文字/系统语音）→ 报告。
- 临时目录 `D:/build/interdefense-android`（编译副本）与 `D:/tools/gradle-8.9` 可删除，
  但 rm 被安全策略拦截，留给用户手动清理。

## 2026-12-08 网页端体验审计（Playwright 走查，已修）

**背景**：确定以网页端为主。用隔离实例（8020、无鉴权、独立数据目录）走完整链路：
首页 → 毕业答辩 → 摘要卡 → 3 轮追问 → 报告 → 练习记录，并对比桌面/手机视口。

**发现并修复**
- **叙事仍是面试产品**：主标语「让下一次面试」、底栏 `INTERVIEW STUDIO`、模式「文字面试」、
  默认场景是求职面试。改为答辩优先：
  - 标语「让下一次答辩，更有底气」，副文案改为讲稿/评委视角；
  - 三条特性改为「锚定你的讲稿 / 像评委一样追问证据与边界 / 每条评价都能回到讲稿原句」；
  - 底栏改 `INTERDEFENSE STUDIO`；默认场景改「毕业答辩」；
  - 模式卡片按场景显示「文字练习 / 文字面试」，语音状态文案同步；
  - 切换场景时 role 在固定称呼与岗位之间正确复位；背景输入 placeholder 按场景给出示例。
- **消息署名硬编码「面试官」**：按场景显示答辩评委 / 课程助教；「正在组织回答 / 正在说」
  等状态文案一并改为场景称呼。
- **报告页眉** `YOUR INTERVIEW REVIEW` → 按场景 `YOUR DEFENSE / COURSE / INTERVIEW REVIEW`。
- **输入框占位**「开始面试后，在这里回答」改为按场景显示。
- **摘要卡底部说明**原写「确认后仍可回到记录里修改」，与实际不符；改为说明确认结果会进入下一场检验点。

**验证**
- 后端 404 通过 / 2 skipped；前端 12 通过；`tsc`、eslint、vite build 通过。
- 走查截图：首页（桌面/手机）、摘要卡、对话、报告、练习记录。

**遗留（候选）**
- 确认摘要卡后仍需再点一次「开始复盘」，可改为自动开始。
- 「答辩题目」默认值仍是「毕业设计答辩」，建议改为空 + placeholder，由用户填项目名。

## 2026-12-08 场景与表单精简（已修）

**产品决定**（用户）：答辩场景不限于毕业答辩，比赛/课程答辩也常见；课程汇报与答辩没有实质区别；
讲稿本身足够判断，不需要额外填题目；「经历与练习重点」是空壳。

**改动**
- 场景改名：毕业答辩 → **答辩**；网页与 Android 都只保留「答辩 / 求职面试」两个入口。
  后端仍兼容 `presentation` 旧数据，历史记录按旧场景正常显示。
- 删除「答辩题目」字段：答辩场次的 `role` 固定为「答辩」，不再要求用户填写。
- 删除「经历与练习重点」（`background`）字段：所有场景都不再显示，创建时传空串。
- 报告提示词：答辩场景不再拼成「答辩的答辩复盘报告」，直接用报告类型作为主语。
- Android 同步：首页两个场景、创建时 role 映射为「答辩」。

**验证**
- 后端 404 通过 / 2 skipped；前端 12 通过；`tsc`、eslint、build 通过；Android `assembleDebug` 通过。
- Playwright 截图：表单只剩 场景 / 称呼 / 讲稿 / 轮数 / 模式。

## 2026-12-08 场次标题取上传文件名（已修）

**背景**：删掉「答辩题目」后，所有答辩场次都叫「答辩」，历史记录难以区分。

**改动**
- 网页：导入讲稿时记录文件名（去掉扩展名，截断 120 字），创建答辩场次时作为 `role`；
  直接粘贴、没有文件名时回退为「答辩」。
- Android：控制器保存 `scriptTitle`，创建场次时作为 role；放弃场次时清空。

**验证**：后端 404 / 前端 12 / Android `assembleDebug` 通过。

## 2026-12-08 从讲稿生成 PPT 初稿 + 多文件 / PDF 导入（已完成）

**目标**：比赛/答辩普遍要 PPT，而开发者更愿意专注项目本身。做成「讲稿 → 可编辑大纲 →
.pptx」，与现有陈述单元共用同一份切分。

**采用现成方案（调研结论）**
- Anthropic 官方 skills 仓库的 `pptx` 技能（Apache-2.0）明确推荐 **pptxgenjs**（MIT）生成原生、
  可在 PowerPoint 继续编辑的演示文稿，并提供结构化 deck 规范与 OOXML 校验脚本。
- 因此不自研排版引擎：模型只出大纲，`tools/deck/build_deck.js` 用 pptxgenjs 确定性渲染。

**改动**
- `backend/slides.py`：大纲 schema、规范化（页数/条数/长度上限）、**无模型时的规则兜底**
  （按陈述单元分节）、渲染（调用 Node）、清理 zip 目录条目（官方校验器提示的兼容性问题）。
- `backend/agent_adapter.py`：`outline()` 用现有 `_workflow_agent_call` 生成大纲。
- `backend/app.py`：
  - `POST /api/slides/outline`（讲稿 + 结构要求 + 标题）→ 可编辑大纲；
  - `POST /api/slides`（确认后的大纲）→ `.pptx` 下载；
  - `POST /api/import-script` 支持多文件（`file` 兼容单文件，`files` 多文件），按顺序拼接。
- `backend/script_import.py`：新增 `.pdf`（pypdf 文字层提取）；扫描件落到「没有提取到文字」。
- 前端：侧栏新增「生成 PPT」；上传（**多选**，支持 pdf）或粘贴 → 结构要求 → 大纲逐页编辑
  （标题/要点/备注，可增删、上下移动）→ 下载 `.pptx`；`api()` 支持自定义超时（大纲生成 180s）。
- 依赖：`pypdf` 入 requirements；`tools/deck/package.json` + lock（pptxgenjs 4.0.1）。
- 文档：部署文档补 Node/pptxgenjs 前置。

**验证**
- 后端 **414 通过 / 2 skipped**；前端 12 通过；tsc/eslint/build 通过。
- 真实模型端到端：9 页大纲（按「结果多讲一页」拆分），下载得到 11 页 deck，每页备注带讲稿原句；
  官方 `validate.py` 输出 **All validations PASSED**。
- 测试覆盖：规范化上限、规则兜底、目录条目清理、渲染（Node 可用时）、空大纲拒绝、多文件导入、PDF 提取。

**待办 / 后续**
- 服务端首次部署需在 `tools/deck` 执行 `npm install`。
- 图片 OCR（扫描件/截图）留后一期；可接本地 OCR 或视觉模型。
- 可选：2–3 套主题、报告联动「答辩提示页」、手机端入口。

## 2026-12-08 PPT 内置主题（已完成）

**目标**：生成的 PPT 能按场景选风格，先做简约版；用户后续找到好模板再按色板/版式实现。

**改动**
- `tools/deck/themes.js`：4 套主题——经典深绿 / 学术简约（白底蓝灰）/ 黑白极简 / 暖色汇报。
  只差配色与字体，版式保持一致（封面、内容页、结束页三段结构不变）。
- `tools/deck/build_deck.js`：主题参数化；未知主题回退 `classic`。
- `backend/slides.py`：`THEME_IDS`、`resolve_theme()`，未知主题不报错直接回退；
  `render_pptx(outline, theme)` 把主题随 JSON 传给 Node。
- `backend/app.py`：`/api/slides` 增加 `theme` 字段。
- 前端：生成 PPT 页新增「PPT 风格」四张色卡（选中态），生成文件时带上主题；顺手修了
  PPT 页上传按钮被 `.slides-section label` 拉满的问题。
- 不打包任何外部模板文件：只借鉴配色，避免版权与解析风险（详见「用户/产品决定」）。

**验证**
- 四套主题逐一生成并读取封面背景色：`172C2C / FFFFFF / 111111 / FBF7F0` 全部符合预期；
  未知主题回退正常。
- 后端 **419 通过 / 2 skipped**；前端 12 通过；tsc/eslint/build 通过。

**下一步**
- 用户找到喜欢的模板后，把它的色板/封面气质实现成第 5 套主题（不引入 .pptx 文件）。
- 若需要版式差异（双栏、章节页），再给大纲加可选 `layout` 字段；上传模板暂不做。

## 2026-12-08 PPT「科技霓虹」主题（已完成）

**背景**：用户提供了一份 92MB 的挑战杯 PPT 模板，希望作为可选风格。
分析结论：约 50MB 是内嵌字体、约 14MB 图片；21 页全部是 0 占位符的自由文本框，
且本身是填好的成品页——**不能作为可填充模板**，打包也有版权与体积风险。

**决定**：只取视觉语言，做成第 5 套内置主题。
- 配色取自模板：深底 `0B1E20`、霓虹青绿 `0EEAD5` / `45F8B5`、浅字 `E8FFFB`。
- `tools/deck/themes.js` 新增 `neon`；后端 `THEME_IDS` 增加；前端色卡增加一张，
  网格改为 `auto-fit minmax(120px, 1fr)`，5 张卡在桌面一行、手机两列。
- 版式仍与其它主题一致：封面 / 内容页 / 结束页。

**验证**
- neon 封面背景实测 `0B1E20`；后端 **420 通过 / 2 skipped**；前端 12 通过；build 通过。

**不做 / 后续**
- 上传 `.pptx` 模板作为版式基底：本模板 0 占位符，效果有限；如以后要做，建议只支持
  带占位符的模板，并清理内嵌字体与未用媒体。
- 模板文件本身不放入仓库/作品包；可用于手工制作演示视频与比赛材料。

## 2026-12-08 PPT 科技蓝 / 中国红主题（已完成）

**背景**：用户提供了 8 份创赛 PPT（均为 0 占位符的成品稿），另附开源字体包与安装说明。
经确认不引入模板文件，只从高频色提取主题；本轮新增两套。

**改动**
- `tools/deck/themes.js`：新增
  - `blue` 科技蓝：封面 `0A1A33`、强调 `006EFF` / `2BAEFF`（取自「智检先锋」）；
  - `red` 中国红：封面 `7B0B11`、强调 `D21305`、正文米白（取自「红印焕装」）。
- 后端 `THEME_IDS` 增加 `blue`、`red`；前端主题顺序调整为：
  经典深绿 / 科技蓝 / 中国红 / 科技霓虹 / 学术简约 / 黑白极简 / 暖色汇报。
- 字体说明：配套 zip 只含 OFL 字体（思源黑/宋、Bebas Neue）和许可原文，商业字体需自行
  按 HTML 链接安装；**不进仓库、不进作品包**，生成端统一用微软雅黑。

**验证**
- 封面背景实测 `0A1A33` / `7B0B11`；后端 **422 通过 / 2 skipped**；前端 12 通过；build 通过。

## 2026-12-08 PPT 内容版式系统（已完成）

**背景**：用户反馈生成的内容页「只有几行文字」，封面/结尾之外太空。参考小米 openvela 答辩模板
（31 页模块库、0 占位符、MiSans 字体），提取出可程序化的版式类型，而不是复制模板文件。

**版式（6 种）**
- `bullets` 要点（原有）
- `cards` 卡片：2–4 块，彩色标题条 + 浅底，条目按「标题：说明」拆分
- `process` 流程：2–4 步，编号 + 顶部色条 + 箭头
- `stats` 数据：2–4 个大数字指标，从「8.1 分：平均评分」这类要点解析
- `section` 章节页：深底 + 大号序号 + 标题 + 引导语
- `agenda` 目录页：2×3 网格，编号 + 标题 + 说明

**改动**
- `tools/deck/build_deck.js`：按 layout 分发；主题新增 `palette / soft / onPalette` 色板。
- `tools/deck/themes.js`：7 套主题补齐卡片色板与浅底色。
- `backend/slides.py`：`LAYOUTS` 白名单；schema 增加 `layout`；提示词要求模型按内容选版式
  （并列用 cards、步骤用 process、指标用 stats、章节用 section、开头可加 agenda）。
- 前端：大纲每页增加版式下拉（要点/卡片/流程/数据/章节页/目录页），模型建议可被覆盖。
- 修复：数据页标签带前导冒号；卡片正文改为垂直居中。

**验证**
- 用 **PowerPoint COM 导出页面为 PNG** 目视检查：目录、章节、卡片、流程、数据五类版式均正常。
- 后端 **424 通过 / 2 skipped**（slides 18 条，含每种版式渲染、备注保留、标签格式）；
  前端 12 通过；eslint/build 通过。

**不做**
- 不引入模板文件、不用商业字体；图表页/对比表暂未做（可后续按需加）。

## 2026-12-08 18 种版式 + 大纲独立页（已完成）

**背景**：用户觉得内容页还是单薄，要求把所有模块类型都加上（至少 15 种）；
大纲编辑页太长、下拉堆叠，左侧导航滚到底就消失；希望大纲预览独立成页、顶部用表格总览。

**版式（19 个 id）**
bullets / cards / cards2 / cards3 / cards4 / columns2 / columns3 / columns4 /
process / timeline / stats / icon / center / compare / table / chart / quote /
section / agenda。条目约定：卡片/流程/图标/长文「标题：说明」，表格用 | 分隔，
对比「对比项：方案A｜方案B」，图表「标签：数值」，时间线「阶段：发生了什么」，
中心辐射第一条为中心模块。

**改动**
- `tools/deck/build_deck.js`：版式注册表 + 各版式绘制函数；主题色板用于卡片、序号、图表。
- `backend/slides.py`：`LAYOUTS` 19 项、schema 枚举、提示词逐条说明版式与数据格式，
  并加「保守选择」规则（不确定用 bullets；quote 仅整页金句；stats/chart 必须有数字）。
- 前端拆成两页：
  - `SlidesView`：只做导入/结构要求/主题选择/生成大纲；
  - `OutlineView`（新）：标题与副标题、**结构总览表**（页码/标题/版式/要点，点行切换）、
    单页编辑器（分组版式下拉、要点、备注、上移/下移/删除/添加、上一页/下一页）、下载。
- 桌面侧栏 `position: sticky`，长页面滚动时不再消失；总览表 max-height 滚动、表头吸附。

**踩坑**
- 生成的 PPT 被 PowerPoint 拒绝打开，虽然官方 XSD 校验通过：`center` 版式连接线用了**负宽高**，
  写出非法的 ext 值。改为正交线段 + 非负尺寸；并用 **PowerPoint COM 实际打开**作为最终校验。
- 柱状图数据标签默认取整（8.1→8），加 `dataLabelFormatCode: "General"`。
- 时间线最后一个标签越界，收窄文本盒。

**验证**
- Playwright 全链路：生成大纲 → 独立大纲页 → 表格点选 → 改版式（表格同步）→ 下载。
- 下载文件用 PowerPoint 打开：11 页、9 条备注；官方校验器通过。
- 后端 **426 通过 / 2 skipped**（slides 20 条，含 19 种版式逐一渲染）；前端 12 通过。

**后续**
- 模型偶尔选错版式（如把创新点选成金句），已加保守规则，用户可逐页改。
- 图表目前只做柱状；折线/饼图可按需扩展。

## 2026-12-09 侧栏吸附 + 版式画廊 + PPT 逐页预览（已完成）

**背景**：用户反馈长页面滚动后左侧导航会消失；希望有两个预览：所有版式的示例，
以及确认大纲后逐页查看 PPT 实际效果。

**改动**
- **侧栏吸附修复**：根因是 `html, body { overflow-x: hidden }` 把 body 变成滚动容器，
  `position: sticky` 失效。改为 `overflow-x: clip`；桌面侧栏 sticky、100vh、`align-self: flex-start`。
- **版式画廊**：用渲染器一次性生成 19 张示例图（PowerPoint 导出 1600×900 → JPEG 1000×563，
  共约 324KB），放在 `frontend/public/layouts/<layout>.jpg`；后端新增 `/layouts` 静态挂载；
  新页面「版式预览」按分组展示（图 + 名称 + 一句话说明），点图放大。
- **逐页预览**：`backend/slides.preview_pages()` 把同一份大纲真实渲染成 JPEG——
  Windows 用 PowerPoint COM 导出、Linux 用 LibreOffice + pdftoppm；最近 3 份缓存；
  `POST /api/slides/preview` 返回 base64 页面；大纲页新增「预览 PPT」弹窗（上一页/下一页/关闭）。
- 部署文档补充预览依赖（PowerPoint 或 LibreOffice+poppler；都没有时预览 503，生成/下载不受影响）。

**验证**
- Playwright：生成大纲 → 预览弹窗显示 1/12 封面 → 翻到第 3 页（要点页）正常；
  画廊页 19 张示例图全部加载（后端挂载前是 404，已修）。
- 后端 **430 通过 / 2 skipped**（含真实 PowerPoint 预览导出测试）；前端 12 通过；build 通过。

**踩坑**
- `/layouts` 新目录没有静态挂载 → 画廊 404；补 mount 并加测试。
- 预览图片过大导致弹窗溢出，限高 `calc(100vh - 140px)`。

## 2026-12-09 导航调整（已完成）

**改动**
- 侧栏「生成 PPT」改成与「＋ 新建练习」同款的大按钮（`new-session` 样式，图标 ▦）。
- 「版式预览」不再与练习记录、成长画像并列：入口移到生成 PPT 页头的「PPT 版式预览 →」，
  画廊页提供「返回生成 PPT」；大纲编辑器的工具栏加「版式示例」快捷入口。
- 画廊标题改为「PPT 版式预览」，顶部面包屑同步。

**验证**：Playwright 截图确认侧栏两个主按钮、画廊入口与返回路径；tsc/eslint/build 通过。

## 2026-12-09 合并 myagent 重构（已完成）

**改动**
- 上游把单文件 `agent.py` 拆成 `agent_core/`（settings、providers、logging、interview_spec）
  与 `runtime/`（session、tools、workflow、memory、cron、team 等）、`interview/`
  （bank、records、scoring、importers）。本仓库按新结构合并，答辩逻辑全部保留。
- 评分口径统一到 `agent_core/interview_spec.py`（**v6**）：求职面试四维 + 答辩四维、
  每维判断依据、场景分档标尺、无效作答识别、轮数计划；根目录 `interview_spec.py`
  只做兼容 re-export。
- `interview/scoring.py` 合并两边的 `_interview_report`：场景维度/标尺、陈述单元与
  检验点、`MIN_SCORED_ROUNDS=3` 短报告、全 0 分视为无效、代码算均分与加权总分、
  统计行置于 summary 前。
- `backend/app.py` 接入上游运维设施：结构化日志 + `X-Request-ID`、进程内限流、
  Prometheus `/metrics`、`/readyz`（库可写/磁盘/上游配置）、`APP_ENV=prod` 关闭
  `/docs`；备份 unit 更名为 `interdefense-backup.*`（`User=admin`、`/opt/interdefense-agent`）。
- `backend/agent_adapter.py` 合并轮数阶段计划：开场/项目/基础/设计/行为/反问的
  「阶段划分」与当前阶段剩余题数写进每轮提示。
- `Dockerfile` 增加 node 运行时与 `tools/deck` 依赖，生成 PPT 在容器里也能用。

**验证**
- 后端 `python -m pytest`：**449 passed / 2 skipped / 7 deselected**（26s）。
- 前端 `tsc --noEmit`、`eslint src`、`vitest run`（12 通过）、`npm run build` 均通过。
- TestClient 冒烟：`/api/health` 200、`/readyz` 200（三项检查全 true）、`/metrics`
  200、响应头带 `X-Request-ID`。

**踩坑**
- Git 把两边的评分测试交错合并成一个非法文件；按「保留答辩场景测试 + 适配 v6
  三题下限」重写冲突块，零分测试改用能匹配 evidence 的答案。
- heredoc 又一次吃掉反斜杠，`split("\n\n")` 被写成真实换行；改用 Edit 工具逐行修。
- `SCORING_VERSION` 断言 5 → 6；测试数据不足 3 题时应断言 `incomplete` 而不是维度分。

**下一步 / 待验证**
- 服务器 `/opt/interdefense-agent` 拉取合并后的 `main` 并重启，验证 `/readyz`、
  限流与请求 ID（nginx 后 IP 维度会退化为全局计数，属预期）。
- 用 v6 口径重跑模型评测，更新答辩四维基线。
- 真实用户试用与剩余 3 份参赛文档。

## 2026-12-09 讲稿导入支持演讲者备注与大文件（已完成）

**背景**
组内测试准备用团队真实的答辩 PPT（`预面答辩_完整版.pptx`，14 页、33 MB、
口播稿全写在演讲者备注里）。按旧实现会踩两个坑：只导入页面要点，不导入备注；
10 MB 上限直接拒收。

**改动**
- `backend/script_import.py`：`.pptx` 导入时把 `notes_slide` 的演讲者备注一并
  写入对应页；备注与正文重复时不重复追加。
- 单文件上限 10 MB → **40 MB**，zip 解压总量 60 MB → 120 MB（图片/内嵌字体的
  答辩稿常见 20–35 MB）。实测 33 MB 的 14 页稿：解析 **0.65 s、峰值 72 MB**、
  提取 4478 字 / 14 段。
- 前端提示改为「单个不超过 40 MB」；README 同步，并注明备注会被导入。
- 测试：PPT 示例带备注，断言备注进入提取文本；全量 **449 passed / 2 skipped**。

**已知限制（写进测试说明）**
- 原 PPT 的标题占位符为空，导入后段落标题是「第 N 页」；图片上的文字提取不到。
- 更大的文件仍会被 40 MB 上限挡住，需要先压缩图片或只保留正文页。

**下一步**：与组内测试任务卡一起交付；服务器更新后先跑这份 33 MB 稿做冒烟。

## 2026-12-11 检查 PPT 组员测试交付包（已完成）

**交付内容**（`Interdefense_PPT生成测试交付包.zip`）
- `Interdefense_PPT生成测试报告.docx`：本机 conda 环境、commit `9bc23ed`、Python 3.13 /
  Node 24；规则大纲与 DeepSeek 大纲都完成导出和逐页预览；`tests/test_slides.py` 23 项通过。
  报告明确范围只是 API 与样例产物，**未逐页验收内容与版式**。
- `ppt-generation-conda.pptx`（规则大纲，3 页）、`ppt-generation-8018.pptx`
  （DeepSeek 大纲，10 页）、`铭牌识别答辩_DeepSeek扩展版.pptx`（15 页源稿，含备注）。

**检查发现**
- DeepSeek 10 页产物相对 15 页源稿丢失了全部量化信息（1354 / 1348 / 373 / 981 /
  955 / 947）与技术术语（YOLO-Pose、AP、拒判、Group ID、每行 11 个数），
  多页 note 重复；答辩报告最需要的「工作量与论证」证据被概括掉了。
  需先确认生成时输入的到底是 15 页源稿还是另一份简短讲稿。
- 规则大纲的 note 由多个单元直接拼接，英文句子粘成 `hands.Annotate`（已修）。

**修复**
- `backend/slides.py` fallback note 改用 `"\n".join`；新增 `test_fallback_notes_keep_sentences_apart`。
  幻灯片测试 **24 passed**。

**下一步**
- 让组员补任务卡要求的逐页验收（PowerPoint 打开、主题、画廊）并提供生成输入原文。
- 若确认输入是 15 页源稿，下一步在 outline prompt 里要求保留关键数字/指标，
  并用同一输入复跑 DeepSeek 对比保留率。

## 2026-12-13 报告单元可点开、导出件带原文（已完成）

**来源**：答辩/面试组员的反馈——"U1、U2 这些编号做成能点开的，点一下就能看到对应的
讲稿原文；导出的 PDF 里最好也能体现一下。"

**改动**
- 前端 `ReportView`：逐题复盘的「锚定陈述单元 U3」和覆盖率里的未追问单元，徽标改为
  可点击按钮；点开弹窗显示单元编号、所属小节和**完整原文**（不再只显示截断 80 字）。
  老场次没有 `units` 时仍按纯文本显示，不报错。
- 后端 `report_export.py`：
  - PDF 新增「陈述单元覆盖」（总数/覆盖数/未追问编号），此前只在 Markdown 里有；
  - PDF 逐题新增「锚定讲稿：U3【结果】原文……」；
  - Markdown 的锚定原文从截断 36 字改为完整原文，与 PDF 一致。
- `types.ts` 的 `Report` 补 `units` 字段（后端本来就返回，只是类型没声明）。
- 新增 PDF 断言：覆盖率、U 编号、原文都从 PDF 文本里读得到。

**验证**：后端 **451 passed / 2 skipped**；前端 vitest 12 通过、tsc/build 通过。

**说明**：组员发来的 `04_答辩复盘报告_安全帽检测示例.pdf` 里没有覆盖率，是因为旧版
`to_pdf` 根本没渲染这部分；重新导出即可看到。网页点 U 编号需要刷新到新构建的前端。

## 2026-12-13 多用户隔离与邀请码（已完成）

**产品决定**：试用者走「邀请码自动开户」，一个码一个身份，不用账号密码；
管理员账号（`ADMIN_USERS`）才能查看全部场次。宣传前必须先隔离，否则任何登录账号
都能看到所有人的讲稿和问答。

**后端**
- `backend/participants.py`：邀请码参与者表（渠道、同意时间、最后访问、撤销）。
  CLI：`python -m backend.participants create/list/revoke`。
- `backend/auth.py`：新增 guest token（`guest:<参与者ID>`）与 `ADMIN_USERS` 判断；
  撤销邀请码后，已签发的 token 在中间件里立即失效。
- `backend/sessions.py`：schema v2，新增 `owner` 列与索引；列表/画像/读取全部支持
  按 owner 过滤；老场次 owner 为 NULL，只有管理员可见，读取时自动把列值补回 payload。
- `backend/app.py`：
  - 新增 `POST /api/join`：邀请码 + 勾选同意 → 签发 guest token；
  - 在鉴权中间件统一校验 `/api/sessions/{id}` 归属，越权按 404 处理，
    覆盖详情/删除/报告/摘要卡/转写，避免新路由漏检查；
  - 列表与成长画像按当前账号过滤；WebSocket 建连时也校验 owner；
  - 限流键从 IP 改为「已登录账号优先」，避免反代后全站共用 127.0.0.1 额度。
- `backend/service.py`：创建场次写入 owner；继承上一场检验点时校验归属。

**前端**
- 登录页改为两个入口：默认「邀请码进入」（输码 + 同意数据说明），
  第二个「账号登录」给管理员/评审。
- 侧栏对邀请码用户显示「试用参与者」，不暴露内部 ID。

**数据导出**
- `tools/trial_export.py` 优先按 owner 匿名化，CSV 新增「渠道」列；
  从 `participants.sqlite3` 读取渠道，兼容没有 owner 列的旧库。

**验证**
- 后端 **460 passed / 2 skipped**；新增参与者、guest token、跨用户越权、
  管理员全量、撤销邀请码、导出渠道等测试。
- 前端 tsc / eslint / vitest 12 / build 通过。

**上线步骤（服务器）**
1. `git pull` → `pip install -r requirements-web.txt`（无新依赖）→ `npm run build` → 重启；
2. `.venv/bin/python -m backend.auth add admin`；
3. `/etc/interdefense.env` 加 `ADMIN_USERS=admin`；
4. `.venv/bin/python -m backend.participants create --count N --channel ...` 生成邀请码；
5. 现有 2 场老数据如归 trial，按 `documents/DEPLOYMENT.md` §三 回填 owner。

**下一步 / 待验证**
- 并发闸门：报告生成 2–3 路、转写 1–2 路、PPT 预览 1 路；上线压测。
- 每人场次配额与「删除我的全部数据」；管理员查看参与者渠道的前端入口。
- 真实邀请码走查：两人同时登录，确认互相看不到记录与画像。

## 2026-12-13 并发闸门（已完成）

**背景**
实测服务器 2 vCPU / 1.6 GiB / 无 swap。检查发现 `InterviewService.executor`
是 `max_workers=1`：所有用户的回合和报告都排在一个线程后面，第二个人答题要等
第一个人整轮结束。这不是「容量不够」，是串行设计。

**改动**
- 回合线程池默认 **8 路**（`TURN_MAX_CONCURRENT`），I/O 等待不再互相堵；
  `agent_loop(isolated=True)` + thread-local 工具上下文保证可并行。
- 报告单独闸门 **2 份**（`REPORT_MAX_CONCURRENT`）：占满时 `finish` 直接返回
  「当前正在生成的报告较多，请等一两分钟再点」，不会把场次卡在 scoring。
  名额用 future 完成回调归还，成功/失败/取消都会释放。
- 语音转写 **1 路**（`TRANSCRIBE_MAX_CONCURRENT`）：占满返回 503
  「正在处理其他录音」，避免 2 核 CPU 被多路 whisper 拖垮。
- PPT：预览 **1 路**（503）、生成 **2 路**（503）、大纲模型调用 **3 路**
  （占满时静默回退规则大纲，不阻塞用户）。
- 文档更新：`.env.example`、`DEPLOYMENT.md` 增加全部变量与 2C2G 实测容量，
  并补充 swap 建议；README 增加并发闸门一行。

**验证**
- 新增 `tests/test_concurrency.py`：报告名额占满拒绝、转写忙返回 503、预览忙返回 503。
- 后端 **463 passed / 2 skipped**；前端 tsc 通过。

**上线**
- 默认值即生效，服务器只需 `git pull` + 重启；想调小可在 `/etc/interdefense.env` 覆盖。
- 加 2 GB swap 后，2C2G 混合使用约 10 人；纯文字 15–25 人，语音 2–3 人。

**下一步 / 待验证**
- 用 10 个模拟会话压测，看 `/metrics` 延迟与 `free -h` 峰值；
- 每人每日场次配额（防止单账号刷报告）；
- 「删除我的全部数据」入口。

## 2026-12-13 每个邀请码的每日配额（已完成）

**规则**：每个账号/邀请码每天最多 **10 份报告**、**10 份 PPT**（两个额度分开计）。
管理员（`ADMIN_USERS`）不受限；本地无鉴权模式也不限。按服务器本地日期（CST）
零点重置。注意这是**每日配额**，不是「同时 10 个并发」——同时并发仍由上一节的
全局闸门控制（报告 2、PPT 生成 2）。

**实现**
- `backend/sessions.py`：schema v3 新增 `usage_daily(owner, day, kind, count)`，
  `consume_quota()` 原子占用并返回是否还有额度。
- `backend/service.py`：提交 `finish` 时先检查报告额度；额度用完直接返回
  「这个账号今天的报告次数已用完（10 场/天）」，不占用报告线程。
- `backend/app.py`：`POST /api/slides` 生成前检查 PPT 额度，超限返回 429。
- 环境变量：`DAILY_REPORT_LIMIT=10`、`DAILY_SLIDES_LIMIT=10`；文档同步。

**验证**
- 新增配额测试：按账号/日期独立计数、报告额度耗尽、PPT 额度耗尽。
- 后端 **466 passed / 2 skipped**。

**下一步**：服务器 `git pull` + 重启即生效；现有邀请码自动适用，无需重建。

## 2026-12-13 讲稿上传上限提升到 300 MB（已完成）

**反馈**：试用者上传答辩 PPT 时被 40 MB 上限挡住；PPT 带图片/内嵌字体后常见
100–300 MB。

**改动**
- 上限：`.pptx` **300 MB**，其他格式（docx/pdf/txt/md）**100 MB**。
  zip 条目上限 500 → 3000，声明解压总量 120 MB → 2 GB；只读幻灯片/备注 XML，
  不碰图片和字体。
- `script_import.py` 的 PPTX 解析改为**流式读 zip + 只解析幻灯片 XML**，
  不再用 python-pptx 把整个包加载进内存。实测 33 MB / 14 页的稿：
  旧 bytes 路径峰值 35 MB，流式路径峰值 **1 MB**、0.03 秒，提取文本一致（含备注）。
- 上传接口对 `.pptx` 直接使用 `UploadFile.file`，不 `await read()` 整个文件；
  其他格式仍读入内存，因此限制在 100 MB。
- 前端提示改为「PPT 单个不超过 300 MB，其他格式不超过 100 MB」。
- 服务器 nginx：`client_max_body_size 320m`、`client_body_timeout 300s`
  （已改并 reload；原配置备份在 `/etc/nginx/sites-enabled/interdefense.bak-20261213-upload`）。

**验证**
- 后端 **468 passed / 2 skipped**；新增流式解析、大小限制测试。
- 前端 tsc / build 通过。

**注意**
- 300 MB 文件只是**上传和文本提取**，AI 实际只读提取出的 2 万字；
  上传后仍建议删掉无关页或压缩图片，速度更快。
- 服务器要更新到这次提交并重新构建前端，提示和 300 MB 上限才完全生效。

## 2026-12-13 大 PPT 上传超时排查（已完成）

**现象**：上传 170 MB PPT，等一会儿提示「请求超时」。

**日志证据**
- 18:56 nginx：`client intended to send too large body: 164403186 bytes`
  —— 当时 `client_max_body_size` 还是 20m，请求在 nginx 就被拒；
- 19:26 调整 nginx 后，access log 是 `POST /api/import-script 499`
  —— 499 = 客户端主动断开，说明是浏览器先超时了。

**原因**
- 前端 `apiUpload` 超时写死 30 秒，多文件 60 秒；170 MB 在家庭上行下很容易超过。
- 后端解析本身很快（流式解析 33 MB 只需 0.03 秒），瓶颈在传输。

**修复**
- 前端上传超时统一改为 **15 分钟**（`UPLOAD_TIMEOUT`），覆盖 300 MB 在约
  0.35 MB/s 上行速度下的传输；更慢的网络需要换网络或压缩文件。
- 已重新构建并原子替换服务器 `frontend/dist`（`index-CK0nRvTe.js`），
  无需重启后端；旧 dist 保留可回滚。

**复测建议**
- 强制刷新（Ctrl+F5）或重开 PWA，确认加载的是新 JS；
- 传 170 MB 的稿子，观察是否在 15 分钟内完成；
- 若仍失败，看 nginx access 是否 499/413，以及后端日志有没有「讲稿导入」行。

**下一步**：给上传加进度条或分片上传；300 MB 一次性上传在慢网下体验仍差，
分片能断点续传，但工作量大，先看真实试用反馈。

## 2026-12-13 三航支教 PPT 导入诊断（已完成）

**原始文件**：`D:\刘宇童\PPT三航科普支教赋能乡村教育振兴.pptx`（35 页，无演讲者备注）。

**现场**：35 页的公益项目 PPT 导入为 6,695 字、24 个陈述单元；后台摘要卡
6 条 claims + 4 条 open_questions，内容本身合理（覆盖规模化服务、教具、资源库、
获奖、筹资结构，追问也指向前后测口径与佐证）。

**真正的问题在输入**
- 这是**视觉型 PPT**，不是讲稿：封面竖排单字（三/航/赋/能…）、目录、章节页、
  团队/顾问页、结尾重复封面都被当作正文导入；
- U1/U3/U24 是封面/目录/结尾封面；U3 的正文里甚至出现了 `## 第 4 页`，
  因为短单元合并跨过了标题；
- 封面含「中国国际大学生创新大赛」，关键词把 U1/U3 误判成「创新」段。

**已修（未部署）**
- `_merge_short` / `_limit`：只在同一段且中间没有标题时合并；宁可多留单元，
  也不把 `##` 标题吞进正文；超过上限不再强制跨标题合并。
- `_section_of`：匹配前剥离比赛官方名称，封面不再被误判成「创新」。
- 新增回归测试：合并不得含标题、比赛名不影响段落判定；单元测试 **470 passed**。

**重新切分结果**：35 个单元、0 个含 `##`，封面归为「背景」；但封面/目录/章节页
仍在，说明**导入清洗**才是下一步，不是切分能解决的。

**建议**
1. 这类 PPT 最好配一份口播稿（.docx/.md），或把讲稿写进演讲者备注；
2. 若坚持直接传 PPT，下一步加「导入清理」：跳过封面/目录/章节分隔/重复结尾页、
   合并单字竖排标题，并在前端保留可编辑预览；
3. 当前会话的摘要卡可以参考，但不要直接拿这份页面文字当答辩讲稿。

## 2026-12-15 紧急：PPT 使用记录（已完成）

**需求**：服务器上已有人在试用，但只有答辩/面试场次统计，PPT 生成没有记录；
不要求保存生成内容，至少要能回答「多少人用了 PPT」。

**实现**
- `backend/sessions.py`：schema v4 新增 `ppt_events`（owner、时间、动作
  `outline`/`preview`/`build`、主题、页数、标题、来源 model/rules、输入字数、文件字节）；
  **不保存讲稿、大纲或 PPT 正文**。
- `backend/app.py`：三个接口成功后各记一条（失败不影响返回）：
  `/api/slides/outline`、`/api/slides/preview`、`/api/slides`。
  记录 owner 为当前登录账号/邀请码用户 `guest:p_xxx`。
- `tools/ppt_stats.py`：SSH 上直接跑，输出使用人数、成品份数、仅大纲人数、
  按天、按渠道（关联 `participants.sqlite3`）和最近记录；默认排除 `admin`，
  可用 `--include-admin`、`--since`、`--csv` 导出明细。
  ```bash
  cd /opt/interdefense-agent && .venv/bin/python tools/ppt_stats.py
  ```
- 说明：历史记录无法补录（之前没有落库），统计从更新重启后开始；
  历史近似量可看 nginx access log 里的 `POST /api/slides`。

**验证**：新增 `tests/test_ppt_tracking.py`（三个接口写入 owner/动作、
统计按渠道计数并排除管理员）；后端 **472 passed / 2 skipped**。

**待敲定方案（内部讨论，未实现）**
- PPT 支持配图：方向是「生成大纲 → 逐页选择是否需要图片描述 → 预览 → 下载」，
  改动较大，待评估。
- 固定题目练习：已有题库，可直接做固定题模式的练习与评分。

## 2026-12-15 PPT 配图后端（第一期，已完成；前端待做）

**范围**：按讨论的链路先完成后端——每页可选配图、提示词生成/编辑、AI 生成或
上传图片、资产鉴权、`side`/`full` 两种配图版式接入预览与导出。前端大纲页的配图
开关/缩略图界面尚未实现。

**新增**
- `backend/image_provider.py`：文生图适配（`zhipu` / `ark` / `siliconflow` /
  `openai_compatible` / 本地 `placeholder`）；未配置时明确返回 503；提示词兜底模板
  （含「不要出现文字/水印」等约束）。
- `backend/slide_assets.py`：配图资产存储（`slide-assets/<owner哈希>/<id>.jpg` +
  `slide_assets.sqlite3` 元数据）；上传/生成统一转 JPEG、最长边 1280；同账号鉴权；
  `resolve_outline` 在渲染前把 `asset_id` 换成服务端校验过的本地路径；启动时清理
  过期资产（默认 7 天）。
- `backend/app.py` 新接口：
  - `POST /api/slides/image-prompt`：按页文字生成可编辑提示词 + alt；
  - `POST /api/slides/image`：AI 生成（配额 `DAILY_IMAGE_LIMIT=10`，失败退额度，
    并发闸门 `IMAGE_MAX_CONCURRENT=1`）；
  - `POST /api/slides/image-upload`：上传自己的图片（不占 AI 额度）；
  - `GET /api/slides/assets/{id}`：仅 owner/管理员可读；
  - `/api/slides` 与 `/api/slides/preview` 接收 `image.asset_id` 并解析路径。
- `backend/slides.py`：`normalize_outline` 保留可选 `image` 字段（只允许
  `asset_id/prompt/position/alt`，不接受前端传路径）。
- `tools/deck/build_deck.js`：有图时走 `side`（左文右图）或 `full`（整页背景 +
  遮罩）；缺文件回退普通版式。
- `tools/ppt_stats.py`：统计新增配图提示词、AI 生成配图、上传配图数量。
- `.env.example` / `DEPLOYMENT.md` 增加生图配置项。

**验证**
- 新增 `tests/test_slide_images.py`：资产存储/鉴权、提示词兜底、placeholder 生成与
  配额、未配置 503、上传与跨账号 404、预览/导出解析路径、缺失资产 400。
- `tests/test_slides.py` 新增真实 node 渲染测试：side/full 各嵌入 1 张图且保留备注。
- 后端 **480 passed / 2 skipped**。

**上线配置（不配置也能正常用原功能）**
- 正式生图：在 `/etc/interdefense.env` 设 `IMAGE_PROVIDER=zhipu`（或 ark /
  siliconflow / openai_compatible）、`IMAGE_API_KEY`、按需 `IMAGE_MODEL`；
- 只想先跑通链路：`IMAGE_PROVIDER=placeholder`（本地渐变占位图，不调用外部服务）。

**下一步**
- 前端：大纲页配图开关、位置/图源选择、提示词编辑、生成中/缩略图、上传入口。
- 真实生图供应商联调与效果评估（提示词约束、主题一致性、成本）。
- 第二阶段再考虑空间布局编辑。

## 2026-12-15 修复版式预览返回丢失大纲（已完成）

**反馈**：大纲页点「版式示例」进 19 种版式预览后，点「返回生成 PPT」回到初始界面，
大纲不见了。

**原因**
- 版式预览的返回写死 `setPage("slides")`，不管从哪里进来；从大纲页进入也回生成页，
  而大纲在另一个页面状态下，看起来就像丢了。
- 生成 PPT 页的讲稿/标题/主题是组件本地 state，页面切走就重置，重新生成也回不去。

**修复**
- `App.tsx` 记录 `galleryFrom`（`slides` / `outline`），版式预览按来源返回：
  从大纲进回到大纲（大纲编辑状态保留），从生成页进回到生成页。
- `SlidesView` 的讲稿/标题/结构要求/主题提升到 `App` 的 `slidesDraft`，
  从大纲「返回修改讲稿」或看版式预览回来后内容仍在。
- 前端 tsc / eslint / vitest 12 / build 通过。

**注意**：配图前端按钮尚未实现——本地网页上看不到生成图片入口是预期的；
本轮只修导航问题，配图界面下一步接。

## 2026-12-15 PPT 配图前端（已完成）

**改动**
- `slideOptions.ts`：`OutlineSlide.image`（source / prompt / asset_id / position / alt）
  与 `SlideAsset` 类型；`api.ts` 新增 `slideImagePrompt`、`generateSlideImage`、
  `uploadSlideImage`（生图 3 分钟、上传 15 分钟超时）。
- `OutlineView.tsx`：每页编辑区新增「配图」块（默认关闭）：
  - 打开后选位置（右侧插图 / 整页背景）与来源（AI 生成 / 上传自己的图片）；
  - AI：根据本页标题/要点/备注生成描述（可编辑）、生成图片、显示缩略图、
    重新生成、今日剩余额度提示、未配置服务的明确提示；
  - 上传：JPG/PNG/WEBP ≤15 MB，不占 AI 额度；
  - 结构总览表的小标题前显示「图」标记；移除配图；
  - 预览/下载沿用同一份 outline，后端解析 asset_id 嵌入图片。
- `style.css`：配图开关、来源切换、缩略图预览与移动端适配。

**验证**：tsc / eslint / vitest 12 / build 通过；本地 `/api/slides/image-prompt`
已用真实模型返回提示词；配图生成走火山方舟由用户本地验证（消耗额度）。

**下一步**：真实 Seedream 5.0 Flash 出图效果与成本观察；如需可加图片删除/替换缓存、
第二阶段空间布局。

## 2026-12-15 配图：识别并适配火山引擎智能视觉服务（volc_visual）

**诊断**：用户开通的是火山引擎「图像生成大模型 / 智能视觉服务」模型广场，
文档 `universal-30-text-to-image` 用的是 `visual.volcengineapi.com`、
`Action=CVProcess&Version=2022-08-31`、`req_key=high_aes_general_v30l_zt2i`、
AK/SK V4 签名；后端此前走的是火山方舟 Ark（`ark.../api/v3/images/generations`、
Bearer API Key、`model`），两套产品不互通，所以 Ark 对所有模型都返回 404。

**改动**
- `backend/image_provider.py` 新增 `IMAGE_PROVIDER=volc_visual`：
  - 火山引擎 V4 签名（`HMAC-SHA256`、`Region=cn-north-1`、`Service=cv`）；
  - 请求 `CVProcess`，默认 `VOLC_VISUAL_REQ_KEY=high_aes_general_v30l_zt2i`；
  - 解析 `data.binary_data_base64`（字符串或列表）与 `image_urls`；
  - 视觉服务错误码映射：50400/50401 模型未开通或 req_key 未启用、50413 内容审核。
- 配置项：`VOLC_ACCESS_KEY`、`VOLC_SECRET_KEY`、`VOLC_VISUAL_REQ_KEY`；
  本地 `.env` 已切到 `IMAGE_PROVIDER=volc_visual`，等待填 AK/SK。
- 新增签名与响应解析单测；后端 **481 passed / 2 skipped**。

**待验证**：填 AK/SK、重启本地后端后实测出图；若报 req_key 未启用，按控制台开通的
模型换成对应的 req_key。

## 2026-12-15 配图提示词更贴合页面内容（已完成）

**反馈**：技术难点页（四块卡片：数字麦、Wi-Fi 驱动、屏幕触摸、按键自启）生成的
提示词变成了「霓虹科技风发光电路板」，像是只抽了几个关键词套模板；用户希望改成
更贴合页面意图，或允许用户补充配图要点。

**改动**
- `backend/agent_adapter.py` 重写 `image_prompt` 的生成指令：
  - 先判断页面类型（并列难点/流程/对比/成果/概念），再决定画面；
  - 多要点并列时要求用几个具体小场景分别表现，不要只画通用电路板和光效；
  - 明确「主题只决定配色，不要因为是科技霓虹就画霓虹电路板」；
  - 接收 `focus`（用户配图要点）和 `layout`（版式）并优先参考。
- `backend/image_provider.py`：调整主题风格措辞（避免「霓虹 = 电路板」），
  兜底模板也带上用户的配图要点。
- `POST /api/slides/image-prompt` 新增可选字段 `focus` / `layout`。
- 前端大纲页「AI 生成」下新增「配图要点（选填）」输入框，内容随页面保存并传给
  提示词生成；提示词仍可编辑后再生成图片。

**验证**：后端 **481 passed / 2 skipped**；前端 tsc/eslint/build 通过。
本地需重启后端加载新提示词逻辑，并强刷页面。

## 2026-12-15 PPT 大纲历史记录（已完成）

**需求**：生成完 PPT 后想改之前某个细节，没有入口回到原大纲；希望保留 PPT 大纲。

**后端**
- `backend/sessions.py` schema v5 新增 `slide_projects`（owner、title、theme、outline、
  script、structure、created/updated_at）；增删改查、按账号过滤、`slide_project_asset_ids`
  供资产清理时保留引用到的配图。
- `POST /api/slides/outline` 生成后自动建一条历史（接收 `theme`，返回 `project_id`）。
- 新增 `GET/PUT/DELETE /api/slides/projects[/id]`；PUT 用 `allow_image_draft=True`
  保留尚未生成图片的提示词/要点草稿，不让自动保存把草稿清掉。
- 启动清理过期配图时跳过被历史大纲引用的资产。

**前端**
- 侧栏新增「PPT 记录」页（`SlideHistoryView`）：列出历史大纲、主题、页数、是否有图、
  更新时间；可继续编辑、删除、新建一份。
- 生成大纲 / 打开历史后记录 `outlineProjectId`；大纲编辑 0.8 秒防抖自动保存
  （`PUT /api/slides/projects/{id}`），仅在内容变化时保存。
- 打开历史同时恢复标题、讲稿、结构要求、主题到生成页草稿，方便返回修改讲稿。
- `SlideImage` 增加 `focus` 字段并在类型/接口/自动保存中保留。

**验证**
- 新增 `tests/test_slide_projects.py`：生成自动保存、更新/删除、跨账号隔离、
  配图草稿保留、过期资产清理保留引用图。
- 后端 **485 passed / 2 skipped**；前端 tsc / eslint / vitest 12 / build 通过。

**使用**：本地重启后端、强刷前端后，新生成的大纲会出现在「PPT 记录」里；
之前未保存的旧大纲无法补录。

## 2026-12-15 配图支持图中文字（已完成）

**反馈**：配图已经能贴合页面内容，但画面里没有文字，展示不够全面；希望图片中能带文字。

**改动**
- 配图新增 `labels`（图中文字，短标签）：
  - 用户可在「图中文字（选填）」填写（顿号/换行分隔）；留空时由提示词生成模型从要点提炼
    2–4 个短标签（每个 ≤8 字），生成后回填到输入框，可继续改。
  - 提示词生成模型只写画面描述和 labels；后端用固定规则把 labels 追加到提示词：
    「必须清晰、准确、逐字出现以下中文文字…除这些文字外不要出现其他文字、字母、数字、
    logo、水印或边框」；没有 labels 时保持无文字约束。
  - 切换为上传图片时仍不涉及图中文字。
- `ImagePromptInput` 新增 `labels`；接口返回 `labels`；`OutlineView` 新增输入框；
  `SlideImage.labels` 随大纲历史自动保存/恢复。
- 兜底模板同步支持 labels。

**验证**：后端 **486 passed / 2 skipped**；前端 tsc / eslint / build 通过。

**注意**：通用 3.0 对中文短标签的渲染准确度需要实际出图观察；若个别字糊/错，
可换文字能力更强的模型（对应 req_key/model），或后续做 PPT 原生文字叠加。

## 2026-12-15 配图文字改为 PPT 原生叠加（已完成）

**反馈**：在提示词里要求通用 3.0 逐字画出「跨场成长、薄弱点追踪、下次重点、副语言」
等中文标签，实际出图没有文字——文生图模型对中文短标签不可靠。

**方案调整**：不再让图像模型画字，改为 **图片只出画面 + 在 PPTX 里用原生文本框叠加标签**：
- 后端提示词生成仍返回 `labels`（用户填写或模型从要点提炼 2–4 个短标签），
  但提示词固定追加「画面中不要出现任何文字，文字由 PPT 叠加」；
- `tools/deck/build_deck.js`：`drawImageLabels` 解析 `image.labels`，在 `side` 图的
  底部区域（2×2 胶囊）或 `full` 背景图底部（单行胶囊）绘制半透明圆角标签，白字、
  主题色描边；最多 4 个，带顿号/逗号/换行分隔；
- 前端「图中文字」说明改为「由 PPT 原生叠加在图片上（清晰可编辑）」。
- 好处：中文 100% 清晰可编辑、不会乱码，也不受生图模型文字能力限制。

**验证**：更新 `test_image_prompt_keeps_labels_for_native_overlay` 与真实 node 渲染测试
（断言标签文字出现在 PPT 形状中）；后端 **486 passed / 2 skipped**，前端 build 通过。

**说明**：若以后想要文字真的「长在图里」的生成效果，需要切到文字能力更强的生图模型
（对应 req_key/model），可以再评估。

## 2026-12-15 固定题目练习（已完成）

**需求**：利用已有 `interview/data/` 题库，新增固定题目练习模式。

**后端**
- `interview/bank.py`：`fixed_question_roles()` 统计 16 个岗位与题量（共 11,073 题），
  `pick_fixed_questions(role, count)` 按岗位去重随机抽题。
- `backend/service.py`：
  - `create(..., practice_mode="fixed", fixed_count=10)` 创建固定场次，保存
    `fixed_questions`，`rounds` 设为实际题数；
  - `_submit_fixed()`：`start` 直接推送第 1 题，`answer` 记录回答并推下一题，
    最后一题后提示结束；不调用模型出题、不占对话并发；
  - `finish` 仍走原有报告流程（面试四维评分、配额/并发闸门照旧）。
- `backend/app.py`：`SessionInput` 新增 `practice_mode`（free/fixed）与 `fixed_count`；
  新增 `GET /api/fixed/options` 返回岗位与题量。

**前端**
- 设置页「求职面试」下新增「练习方式：自由追问 / 固定题目」；固定题目时岗位下拉
  改为题库岗位（带题量），题量可选 5/10/15/20，隐藏压力档位。
- 会话页欢迎语与按钮改为固定题目文案；标题下显示「固定题目」；
  复用现有 WebSocket 命令/回复、进度与报告视图。

**验证**
- 新增 `tests/test_fixed_practice.py`：岗位统计/抽题去重、不调用模型出题与顺序推进、
  最后一题提示与报告落库、API 创建固定场次。
- 后端 **489 passed / 2 skipped**；前端 tsc/eslint/vitest 12/build 通过。

## 2026-12-16 视频转学习笔记工具（已完成）

**需求**：找课程视频补充题库，但视频没有现成总结文档；先做视频 → 知识笔记的工具。

**新增 `tools/video_to_notes.py`**
- 输入：视频 URL（YouTube / B站等，yt-dlp）或本地视频/音频文件；
- 取字幕优先：平台人工字幕 → 自动字幕（含 B站 AI 字幕 / json 解析），
  支持 `--cookies-from-browser chrome` 处理需要登录的视频；没有字幕或 `--force-asr`
  才走 faster-whisper（复用 `backend/whisper_asr.py` 的模型/设备/中文 prompt 配置）；
- 转写带时间戳，按约 5000 字分段调用文本模型整理成 Markdown（概念/原理/步骤/对比/例子，
  保留 [MM:SS]，禁止编造；失败时保留原转写片段）；可选 `--transcript-output` 保存完整转写；
- 输出 Markdown 可直接交 `tools/generate_questions_from_docs.py --input xxx.md` 出题。
- 依赖：本地文件只需已有 faster-whisper；URL 需 `pip install -r requirements-video.txt`（yt-dlp）。

**验证**：新增 `tests/test_video_notes.py`（VTT/SRT/B站 JSON 解析、时间格式、分段）；
后端 **489 passed / 2 skipped**。本地 pip 安装 yt-dlp 时网络超时，未实测视频下载；
用户本地安装后即可试。

## 2026-12-16 视频转笔记接入前端（已完成）

**需求**：命令行来回倒腾费劲；在生成 PPT 按钮下方放一个小入口，前端直接上传/贴链接
生成视频笔记。

**后端**
- 把 `tools/video_to_notes.py` 的主流程抽成可复用 `process_video(..., progress=...)`；
- 新增 `backend/video_jobs.py`：`VideoJobManager`（内存任务表 + 单线程/可配并发执行器、
  `.web-data/video-jobs/<id>/` 临时目录、`.web-data/video-notes/<id>.md` 结果文件、
  7 天清理；状态 uploading/queued/running/done/error）；
- `backend/app.py` 新增：
  - `POST /api/video-jobs`（multipart：`url` 或 `file` 二选一，`language`/`force_asr`）：
    上传文件流式落盘，上限 500 MB；URL 校验 http(s) 且禁止本机/内网地址；立刻返回 job；
  - `GET /api/video-jobs/{id}`：按 owner（管理员/本地无鉴权可看全部）轮询状态与笔记；
  - lifespan 创建/关闭 VideoJobManager。

**前端**
- `api.ts` 增加 `startVideoJob`（长超时）/`getVideoJob`。
- 新增 `VideoNotesView`：链接/文件切换、语言与强制 Whisper 选项、提交后每 2.5 秒轮询、
  阶段进度显示、完成后 Markdown 文本可编辑、复制、下载 .md、再整理一个。
- 侧栏「生成 PPT」下方新增小按钮「视频转笔记」，topbar 同步。
- `style.css` 增加视频页 tab、进度、结果区样式。

**验证**
- 新增 `tests/test_video_jobs.py`：上传任务完成与轮询、URL 任务、内网/非法协议/空提交 400、
  上传超限 413。
- 后端 **496 passed / 2 skipped**；前端 tsc/eslint/build 通过。
- 本机已通过清华镜像装好 yt-dlp 2026.12.12（原 pip 源超时）。

**注意**
- 本地重启后端并强刷前端后可用；B 站需要登录/字幕受限的视频服务器端暂不支持 cookie
  （前端仅支持公开可访问链接；命令行可用 `--cookies-from-browser`）。
- 服务器是 2C2G，长视频 Whisper 会很慢，建议先本地试；需要上线时再评估。

## 2026-12-16 修复视频转写 CUDA/cuBLAS 缺库崩溃（已完成）

**现象**：本地 Windows（RTX 4060）提交视频任务，faster-whisper 加载 CUDA 模型成功，
第一次 encode 报 `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded`。

**原因**：机器有 NVIDIA 显卡但没装 `nvidia-cublas-cu12` / `nvidia-cudnn-cu12`，
CTranslate2 能创建 CUDA 模型，推理时才报缺 DLL；原有 fallback 只覆盖加载阶段，
没覆盖 encode 阶段。

**修复**
- `backend/whisper_asr.py`：`WhisperRecognizer._with_device_fallback()` 在推理出现
  CUDA/cuBLAS/cuDNN/DLL 相关 `RuntimeError` 时清掉 CUDA 模型、切换到 CPU 重试一次；
  `_run`（小程序语音）和新增的 `transcribe_file_segments`（视频工具）共用该逻辑。
- `tools/video_to_notes.py`：`transcribe_audio` 改用 `transcribe_file_segments`。
- 可选：想用 GPU 加速可安装 `nvidia-cublas-cu12 nvidia-cudnn-cu12`；不装会自动用 CPU
  （更慢，CPU 默认小模型）。

**验证**：`tests/test_speech.py` 等 31 项通过；全量 **496 passed / 2 skipped**。

## 2026-12-16 修复 Windows GPU 推理仍找不到 cuBLAS DLL（已完成）

**现象**：装了 `nvidia-cublas-cu12` / `nvidia-cudnn-cu12` 后仍报
`Library cublas64_12.dll is not found or cannot be loaded`。

**原因**：`_register_cuda_dlls()` 只用 `os.add_dll_directory()`，实测 CTranslate2
加载 cublas 时仍会查 `PATH`；且注册调用发生在 `import faster_whisper` 之后。

**修复**：`backend/whisper_asr.py`
- `_register_cuda_dlls()` 把 `nvidia/*/bin` 同时追加进 `PATH`；
- `_load()` 里先注册 DLL 目录，再 import faster_whisper。

**验证**：本机 RTX 4060，`WhisperRecognizer()._model.transcribe`（CUDA,
large-v3-turbo float16）成功；首次加载约 55 秒。全量测试此前 496 passed。

## 2026-12-16 视频转笔记：分 P 批量与 Cookie（已完成）

**需求**：B 站多 P 视频 URL 只有最后的 `p=N` 不同（例：BV1YH4y1w7cQ，共 200 P，第一集无 `&p=`）；
需要一次跑完整合集；部分视频字幕/访问需要登录 Cookie。

**改动**
- `tools/video_to_notes.py`：
  - `parse_parts("1-200" / "1,3,5-10")`、`url_for_part()`：替换或追加 `?p=N`；
  - `process_video(..., parts=...)` 批量顺序处理：每集复用字幕优先/Whisper 转写/LLM 整理，
    逐集进度「第 k/N 集 · 阶段」，合并为一份 Markdown（`## 第 N 集 · 标题`），
    单集失败不中断并记录失败原因；
  - Cookie：`--cookies-from-browser`（本机浏览器）与 `--cookies-file`（Netscape cookies.txt），
    透传到 yt-dlp 字幕/音频下载选项。
- `backend/video_jobs.py` / `app.py`：任务提交支持 `parts`、`cookies_from_browser`、
  `cookies_file`（≤2 MB）；校验浏览器名与分 P 格式；后台 worker 透传参数。
- 前端 `VideoNotesView`：URL 模式下新增「分 P 范围」输入、浏览器 Cookie 下拉（Edge/Chrome/Firefox）
  与 cookies.txt 上传；提示本机 Cookie 从运行后端的电脑读取。
- `tests/test_video_notes.py` / `tests/test_video_jobs.py` 增加分 P 解析、URL 替换、
  批量合并与参数透传测试；全量 **498 passed / 2 skipped**；前端 tsc/eslint/build 通过。

## 2026-12-16 视频 Cookie 读取失败提示（已完成）

**反馈**：选 Edge 读取浏览器 Cookie，yt-dlp 报 `Could not copy Chrome cookie database`
（实测选 Edge 也显示 Chrome，yt-dlp 的 Chromium 提取器共用该文案），批量 8 集全部重复失败。

**原因**：Edge/Chrome 正在运行，cookie 数据库被锁，yt-dlp 无法复制；属于 yt-dlp 已知问题 #7271。
**修复**：
- `tools/video_to_notes.py` 把该错误翻译为可操作提示（完全关闭 Edge/Chrome 或改用 cookies.txt），
  批量模式下遇到 Cookie 读取失败立即停止，不再对剩余分集重复失败；
- 前端 Cookie 提示补充「读取前需完全关闭浏览器」。

**用户做法**：关闭 Edge（含后台进程）再试，或从浏览器扩展导出 cookies.txt 在页面「上传 cookies.txt」，
也可先选「不使用」看公开视频是否可拿字幕。

## 2026-12-16 视频转笔记：B 站扫码登录自动保存 Cookie（已完成）

**需求**：手动导出 cookies.txt 麻烦；希望把「拿浏览器 Cookie」放进代码里自动完成。

**方案**：不直接读正在运行的 Edge/Chrome 数据库（会被锁，且新版 Chromium 有
App-Bound Encryption），改用 Playwright 打开独立 Chromium 登录窗口：
- `tools/browser_cookie_login.py`：打开 `passport.bilibili.com/login`，用户用 B 站 App 扫码；
  轮询 context.cookies 等到 `SESSDATA` + `DedeUserID` 后，把 bilibili.com 的 Cookie 写成
  Netscape 格式 `cookies.txt`（默认 `.web-data/video-cookies/bilibili.txt`，POSIX chmod 600）；
- `backend/video_jobs.py`：保存的 B 站 Cookie 若存在，用户没显式选浏览器 Cookie / 上传
  cookies.txt 时，B 站链接自动使用；新增 `cookie_status()` / `start_cookie_login()`；
- `backend/app.py`：新增 `GET /api/video-cookies/status`（不返回 Cookie 内容）、
  `POST /api/video-cookies/bilibili/login`（后台线程打开登录窗口）；
- 前端 `VideoNotesView`：URL 模式下新增「B 站扫码登录（推荐）」卡片，显示是否已保存/更新时间，
  点按钮后轮询登录状态，成功后后续 B 站链接自动使用。
- 风险提示：登录窗口只适合运行后端且带图形界面的本机；部署服务器无桌面时仍用 cookies.txt。
  Cookie 文件只在 `.web-data` 本地，不进仓库、不返回前端。

**验证**：新增 Netscape 格式、自动使用已保存 Cookie、扫码登录接口测试；
后端 **501 passed / 2 skipped**；前端 tsc/eslint/build 通过；本机 Playwright Chromium 可启动。

## 2026-12-16 修复扫码 Cookie 被手动浏览器选项覆盖（已完成）

**现象**：扫码登录显示「已保存 Cookie」，但提交视频仍报 `Could not copy Chrome cookie
database`，日志显示 cookies_from_browser=edge；换成 chrome 同样报错。

**原因**：前端里用户仍选着手动浏览器 Cookie（edge），后端优先级是
「手动浏览器/上传文件 > 已保存扫码 Cookie」，于是 yt-dlp 仍去读被锁的 Edge 数据库。

**修复**
- 前端：扫码登录成功后自动把「浏览器 Cookie」重置为「不使用」、清空 cookies.txt；
  说明文字明确扫码登录后手动项要保持留空。
- 后端 `VideoJobManager._run`：对 B 站链接，若选了手动浏览器 Cookie 但读取失败、且存在已保存的
  扫码 Cookie，自动改用扫码 Cookie 重试一次。
- 新增测试覆盖该回退；后端 **502 passed / 2 skipped**；前端 build 通过。

## 2026-12-16 修复 B 站 AI 字幕被误判为不存在（已完成）

**现象**：B 站视频页明明有「中文 AI」字幕，工具却显示没字幕并降级去下载音频转写。
**原因**：`download_video_subtitle` 的 `extract_info` 没传 `listsubtitles: True`，
yt-dlp 默认不抓字幕元数据，返回的 `subtitles/automatic_captions` 为空，于是误判。
实测加 `listsubtitles: True` 后，`BV11P4y177ZN p9` 拿到 `ai-zh` 字幕 1959 段，
`BV1YH4y1w7cQ p2` 拿到 411 段，均无需 Whisper。

**修复**：`tools/video_to_notes.py` info_opts 加 `listsubtitles: True`。
**验证**：实际调用 `download_video_subtitle` 两个 B 站链接均成功解析 AI 字幕；
视频/任务测试通过。

## 2026-12-16 视频转笔记：任务取消（已完成）

**需求**：任务跑起来后停不下来（页面没有停止入口）。
**实现**
- `tools/video_to_notes.py` / `backend/whisper_asr.py`：传递 `cancel_event`，
  Whisper 分段迭代、每集开始/每段总结、下载前后检查取消并抛 `InterruptedError`；
- `backend/video_jobs.py`：每任务一个取消 Event；`cancel()` 立即把状态置为
  `cancelled`，worker 下一检查点退出（下载/单次模型调用需等当前调用返回）；
  `_run` 中取消后不再覆盖状态；
- `backend/app.py`：新增 `POST /api/video-jobs/{job_id}/cancel`；
- 前端 `VideoNotesView`：进度区新增「停止任务」按钮，取消后显示「任务已取消 / 重新开始」。
- 后端 **503 passed / 2 skipped**；前端 build 通过。

**注意**：Whisper 单段/yt-dlp 下载一旦在 C 层执行无法立刻打断，取消会在下一检查点生效；
当前旧进程没有取消接口，需先重启后端（若 Ctrl+C 不退出，用任务管理器/按端口杀进程）。

## 用户/产品决定（代码里看不到的）

- 2026-11-24 选三场景：答辩 + 课程汇报 + 面试，面试保留为能力底座（不是纯答辩产品）。
- 2026-11-24 移动端走 OPPO/Android 原生，不走 PWA；降险方案是“原生只做练习端三屏，现有 Web 做电脑端复盘”。
- 2026-11-24 第一个改造包定为陈述单元锚定追问：它是其他功能的地基，也最能体现差异化。
- 2026-11-24 仓库拆分：答辩改动独立到 `interdefense-agent`，`myagent` 保持只有面试。
- 2026-11-25 讲稿必须支持文件上传（至少 Word / txt），PPT 属于后续必需项；只在输入框里粘贴文字不算可用。
- 2026-11-25 移动端路线调整为「先 PWA 保底，再 Android 原生」：PWA 用来让试用者直接扫码/点链接就能练，不必装 APK；原生负责练习端三屏，报告完整版留在电脑端。

## 维护约定

- 一个工作批次一节，标题带日期与状态（待验证 / 已上线 / 已回滚 / 已提交）。
- 写文件路径 + 行号、命令 + 结果、数字（测试数、延迟、commit hash）。
- 失败方案也记，写清为什么放弃。
- 用户/产品决定单独记（见上一节）。
- 每节结尾必须有「下一步 / 待验证」。
- 台账和代码一起提交，commit message 引用节号（如 `docs: 台账 §5`）。
## 2026-12-16 视频转笔记跑通 + iOS 题库扩充（已完成）

**视频转笔记实测**：用户运行 11 小时 iOS 面试课程 `BV11P4y177ZN`，分 9 集：
第 1 集无字幕走 Whisper，约 7 分钟；第 2–9 集使用平台 AI 字幕（`listsubtitles` 修复后）
合计不到 10 分钟。产物为本机 `.web-data/video-notes/` 下的两份 Markdown
（第 1 讲 RunLoop 34 KB，第 2–9 讲 229 KB）。

**题库扩充**
- 新增 `interview/data/ios_docs.json`：`iOS 工程师` 中文题 **91 道**
  （`source=video-notes:BV11P4y177ZN`，`doc` 标注 9 讲来源，`difficulty` 分三档），
  按笔记知识点整理为原创口述题，不附答案；转写不确定的符号/数字未写入题干。
- 分布：RunLoop 12、GCD 11、Crash/Runtime 16、编程思想 7、离屏渲染 10、
  异步渲染/TableView 10、启动优化 11、字符串匹配 5、Swift/OC 混编 9。
- iOS 岗位题库从 100 道（英文）增至 **191 道**（中文 91 + 英文 100），
  固定题目练习与检索自动加载。
- `interview/data/ROLE_BANKS_SOURCE.md` 追加来源、许可与覆盖范围说明。

**验证**：`ios_docs.json` 91 题题干唯一、与现有题库无规范化重复、字段完整；
`tests/test_role_banks.py` 通过；后端全量测试见本轮执行结果；前端未改动。

**下一步 / 待验证**
- 在固定题目练习里选「iOS 工程师」抽查题目与报告中追问质量；
- 继续用视频笔记补其它薄弱岗位（Node、DevOps、产品等）；
- 最新提交仍需确认 GitHub 推送（此前网络连接重置）。

## 2026-12-16 视频任务离开页面后恢复状态 + 并发说明（已完成）

**现象**：用户在视频转笔记任务运行时点「新建练习」，再回到视频页，转写状态消失，
以为后台也停了。实际检查发现旧后端进程仍在跑该任务
（`.web-data/video-jobs/f4a47.../p1/audio.m4a` 已下载，`GET /api/video-jobs/{id}` 返回
`running · 第 1/17 集 · 整理笔记`）；原因是前端 `VideoNotesView` 卸载后组件内 `job` 状态丢失。

**实现**
- 后端 `backend/video_jobs.py`：
  - 新增 `list_jobs(owner, limit)`：按创建时间倒序列出任务（不返回 notes 正文，
    普通用户只能看自己的，管理员可看全部）；
  - 已结束（done/error/cancelled）的任务写轻量元数据到 `.web-data/video-jobs-meta/<id>.json`，
    启动时按 `created_at` 顺序恢复并从 `video-notes/` 读回 done 任务的笔记正文；
    清理任务时同步清理 meta（保留 7 天）。运行中的任务无法跨进程恢复。
- 后端 `backend/app.py`：新增 `GET /api/video-jobs?limit=20`。
- 前端 `api.ts`：新增 `listVideoJobs(limit)`。
- 前端 `VideoNotesView`：
  - 进入页面先拉任务列表，优先恢复当前账号运行中的任务；否则用 `localStorage`
    记住的上一次任务 id 恢复（兼容旧后端/刷新）；失败则清掉记录；
  - 提交成功写入 localStorage，点「重新开始 / 再整理一个」时清除；
  - 进度提示改为「可以离开本页，任务会在后台继续，返回本页自动恢复进度」。

**并发说明**
- 视频任务在后台 `ThreadPoolExecutor` 线程执行，与练习/PPT 的 HTTP/WebSocket 请求互不阻塞；
- 视频任务之间默认串行（`VIDEO_MAX_CONCURRENT=1`，避免 2C2G 同时跑多个 Whisper），
  需要时可在 `.env` 调大并重启后端；排队中的视频任务按顺序执行。

**验证**
- 新增后端测试：列表倒序且不带 notes、owner 隔离、结束任务跨 manager 重启可恢复；
- `tests/test_video_jobs.py` 10 passed；后端全量测试退出码 0；
- 前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

**注意**：当前正在运行的旧任务由旧进程启动，新前端 `localStorage` 里没有它的 id，
重启后端会中断它；新代码重启后生效（重启前可先在旧页查看或等它结束）。

## 2026-12-16 视频转笔记：暂停 / 继续任务（已完成）

**需求**：长视频走 Whisper 音频转写可能连续跑 1 小时以上，希望任务可以暂停，释放 CPU/GPU，
之后从断点继续，提升容错。

**实现**
- `tools/video_to_notes.py`：新增 `_wait_if_paused(pause_event, cancel_event)`（取消优先）；
  `process_video` / `_process_single` / `build_notes_markdown` / `transcribe_audio`
  透传 `pause_event`，在流程入口、字幕/音频下载前后、每集循环、每段总结、
  每次 `report` 前检查暂停。
- `backend/whisper_asr.py`：`transcribe_file_segments(..., pause_event=None)` 在模型加载后、
  每得到一段 segment 前等待暂停（当前正在解码的那一段会在返回后停住）。
- `backend/video_jobs.py`：
  - 每个任务增加 `pause_events`；`_run` 透传给 `process_video`；暂停期间忽略 progress
    更新，不用「正在运行」覆盖 paused 状态；`_persist` 排除 `_paused_*` 内部字段；
  - `pause()`：记录暂停前状态/阶段/信息，把 status 置为 `paused`、stage 置为 `已暂停`；
    幂等；`resume()`：清除暂停标记并恢复原 status/stage/message；
  - `cancel()` 支持取消 `paused` 任务（唤醒等待线程退出）；`_run` finally 清理 pause_events。
- `backend/app.py`：新增 `POST /api/video-jobs/{job_id}/pause`、`POST .../resume`。
- 前端 `api.ts`：VideoJob 状态加 `paused`；新增 `pauseVideoJob` / `resumeVideoJob`。
- 前端 `VideoNotesView`：
  - 轮询与恢复任务的活跃状态集合加入 `paused`，离开页面回来仍能恢复暂停任务；
  - 运行中进度区增加「暂停任务」按钮；暂停时显示「任务已暂停」卡片与「继续任务 / 停止任务」；
  - 进度提示说明长任务可暂停释放资源。

**行为与边界**
- 暂停在下一个检查点生效：Whisper 当前一段、单次 yt-dlp 下载、单次模型调用/文件写入
  不会被强行打断；当前段返回后线程进入等待，不再继续下一段。
- 暂停期间任务仍占用单路视频 worker（默认 `VIDEO_MAX_CONCURRENT=1`），新的视频任务会排队；
  但 CPU/GPU 不再做推理。暂停任务不落盘，后端重启会丢失（与运行中任务一致）。
- 取消暂停中的任务会立刻唤醒并结束；已结束任务会照常持久化。

**验证**
- 新增后端测试：暂停→确认 worker 停住且状态不被覆盖→恢复→完成；
  暂停中取消→cancelled；`build_notes_markdown` 暂停时阻塞、恢复后继续；
- `tests/test_video_jobs.py` + `tests/test_video_notes.py` 共 20 passed；
  后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

## 2026-12-16 视频转笔记：分 P 任务按集生成独立笔记（已完成）

**需求**：分 P 长视频原来只把各集合并进一个 Markdown，暂停/中途停止后想单独拿某一集不方便。
现在每集完成即单独落盘，前端按集查看、复制、下载；暂停或取消后已完成的分集仍可访问。

**实现**
- `tools/video_to_notes.py`：
  - `process_video(..., on_part=None)`：每集 `_process_single` 成功后立即写入独立文件
    `<output_stem>_p<part>.md`，并回调 `on_part(episode)`；失败分集也会回调
    `{part, status:"error", error}`，不中断后续分集；
  - 返回结果新增 `episodes` 列表（每项含 part/title/duration/transcript_kind/status/
    error/notes/output）；仍保留一份合并 `output`（兼容 CLI 与旧调用）。
- `backend/video_jobs.py`：
  - `_run` 把 `on_part` 接到 `_record_episode`，每集完成立刻写入 `job["episodes"]`；
  - 任务公开字段新增 `episodes` 元数据（`notes` 恒为空，避免轮询带大段正文），
    新接口按集取正文；分集任务完成时顶层 `notes` 置空；
  - 新增 `get_episode(job_id, part, owner=None)`；
  - 终态元数据持久化 `episodes`（不含 notes），启动时从
    `video-notes/<job_id>_p<part>.md` 恢复各集正文；取消/失败也保留已完成分集。
- `backend/app.py`：新增 `GET /api/video-jobs/{job_id}/episodes/{part}`。
- 前端 `api.ts`：新增 `VideoEpisode` 类型、`VideoJob.episodes`、`getVideoEpisode`。
- 前端 `VideoNotesView`：
  - 存在分集时显示「分集笔记（已完成 x/y 集）」：集数标签切换、当前集 textarea、
    「复制本集 Markdown」「下载本集 .md」；失败集显示错误；
  - 分集列表在运行中、暂停、取消、完成状态下都显示，已完成集可随时获取；
  - 只有单视频/无分 P 时保留原来的整篇笔记区域；分 P 提示补充「每集单独生成一份笔记」；
  - 选中集正文首次按需请求 episode 接口并缓存在本地状态，避免轮询重复拉大段文本。

**验证**
- 新增测试：批量流水线写独立 `_p1/_p2` 文件且内容互不混入；暂停时仅完成第 1 集可经
  episode 接口读取，取消后仍可读取，重启后端后恢复；完成的多任务顶层 notes 为空、
  episodes 元数据、各集正文接口可用；
- 视频相关测试 23 passed；后端全量测试退出码 0；
- 前端 tsc / eslint 无警告 / vitest 12 passed / `npm run build` 通过。

## 2026-12-16 生成第二批 20 个试用邀请码（已完成）

- 在服务器 `/opt/interdefense-agent` 执行：
  `.venv/bin/python -m backend.participants create --count 20 --channel campus`
- 服务器 `participants` 表现有 **50** 个可用邀请码（首批 30 + 本次 20），均未启用；
- 导出文件放在仓库外：`D:\刘宇童\2026软件创新大赛\邀请码_20261216.csv` /
  `邀请码_20261216.xlsx`（邀请码内容不写入仓库/台账）；
- 注意：服务器当前代码仍停在 `4978d60`，新功能（视频笔记/暂停/分集/固定题等）尚未部署到线上。

## 2026-12-17 视频转笔记：去掉复制按钮，新增下载全部（已完成）

- `frontend/src/components/VideoNotesView.tsx`：
  - 移除单视频的「复制 Markdown」和分集区的「复制本集 Markdown」按钮（文本可直接框选复制）；
  - 分集区保留「下载本集 .md」，新增「下载全部 .md」：按需拉取尚未缓存的已完成分集正文，
    去掉每集重复的一级标题/来源行后合并为一份 Markdown（含已完成/总集数、失败集占位），
    文件名 `<标题>_全部.md`；下载全部时按钮显示「正在打包…」并禁用防重复点击；
  - 当前集正文未加载完成时禁用「下载本集 .md」，避免下载到空文件。
- 验证：前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

## 2026-12-17 修复分集「下载全部」触发 429 + 99–119 集失败排查（已完成）

**现象 1：下载全部时后端 429 Too Many Requests**
- 原因：前端 `downloadAllEpisodes` 对未缓存分集用 `Promise.all` 并发请求
  `/api/video-jobs/{id}/episodes/{part}`，137 集瞬间发出 100+ 请求，
  触发全局限流 `RATE_LIMIT_PER_MINUTE=60`。

**修复**
- `backend/video_jobs.py`：新增 `get_all_episodes(job_id, owner)`，一次返回全部分集正文；
- `backend/app.py`：新增 `GET /api/video-jobs/{job_id}/episodes`（含正文，按 owner 隔离）；
- 前端 `api.ts` 新增 `getVideoAllEpisodes`；`VideoNotesView.downloadAllEpisodes`
  改为**只发一次请求**取回全部分集，再与本地已加载/编辑内容合并生成 `<标题>_全部.md`。

**现象 2：137 集任务中 99–119 集失败「没有得到可用的字幕或转写内容」**
- 排查任务 `446032fe...`：137 集中 116 集 done，失败集中在 99–119 共 21 集；
- 该批分集没有平台字幕，流程降级下载音频并用 Whisper 转写；
- 复测 p99/p100 音频发现近乎静音（峰值约 0.005、RMS 约 0.0033，而正常 p137 峰值 1.0 / RMS 0.12）；
  `vad_filter=True` 直接返回 0 段（不走 VAD 时 Whisper 只会重复幻觉句），因此被标记失败，
  不是后端崩溃或任务中断；
- 另外发现 `_pick_subtitle_lang` 会把 yt-dlp 的 `danmaku` 伪字幕当成语言（挡住自动字幕判断），
  已改为忽略 `danmaku`；失败错误文案补充「该集可能没有平台字幕，且音频近乎静音或无法识别，可稍后只重跑该集」；
- 当前本地 `video-cookies/bilibili.txt` 中未见 `SESSDATA`，重跑 99–119 前建议重新扫码登录 B 站或上传有效 cookies。
- 已完成 116 集的分集文件与任务元数据均已落盘（`video-notes/446032fe..._p*.md`、`video-jobs-meta/...json`），
  重启后端后可恢复查看；重跑失败集只需以同一链接把分 P 范围填 `99-119` 再提交。

**验证**：新增全部分集接口与 danmaku 过滤测试；视频相关测试 24 passed，后端全量测试退出码 0；
前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

## 2026-12-17 岗位合并：大模型算法工程师 → 算法工程师（已完成）

**决定**：算法岗默认已包含机器学习/大模型内容，不再区分「算法工程师」与「大模型算法工程师」，
统一为 `算法工程师`；后续用户收集的新题也直接加到 `算法工程师`。

**数据**
- `interview/data/zh_questions.json`：120 条 `大模型算法工程师` → `算法工程师`；
- `interview/data/llm_docs.json`：24 条 `大模型算法工程师` → `算法工程师`；
- `interview/data/algorithm_questions.json` 原有 133 条 `算法工程师` 不变；
- 合并后 `算法工程师` 共 **277** 题；题库中旧岗位名计数为 0（跨文件去重检查：合并前
  仅 algorithm_questions 内 1 组大小写/空格差异，合并前后均无新增跨文件重复）。

**代码与文档同步**
- `frontend/src/App.tsx`：自由面试岗位下拉框移除「大模型算法工程师」，保留「算法工程师」；
- `interview/import_github_bank.py`：LLM FAQ、BAT_interviews 机器学习两个来源的 role 改为 `算法工程师`，
  避免以后重跑导入脚本重新引入旧岗位；
- `interview/bank.py` 工具说明更新；`tests/test_interview.py`、`tests/test_web.py` 旧岗位引用更新；
- `tests/test_role_banks.py` 新增合并回归测试（旧岗位不存在、算法工程师 ≥250 题）；
- 同步 `README.md`、`skills/mock-interviewer/SKILL.md`、`ROLE_BANKS_SOURCE.md`、
  `ALGORITHM_SOURCE.md`（`documents/PROGRESS.md` 属历史记录保留原样）。

**验证**：题库加载后 `算法工程师` 277 题、旧岗位无；固定题练习抽题正常；
后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

**后续**：等用户把收集的题目整理完，再新增一轮到 `算法工程师`（含算法题、机器学习、大模型）。

## 2026-12-17 重置线上 admin 密码（已完成）

- 在服务器 `/opt/interdefense-agent` 重置 `admin` 账号密码（新密码只在交付消息中给出，
  不写入仓库/台账）；`ADMIN_USERS=admin` 未变；旧 admin 登录会话随版本号提升自动失效。
- `AuthStore.verify("admin", 新密码)` 返回通过；`trial` 账号未改动。

## 2026-12-18 视频课程题库：固定出题流水线（已完成工具，未出题）

**背景**：用户把课程转写笔记放到 `D:/刘宇童/2026软件创新大赛/视频转写内容`
（6 个岗位文件夹，47 个 Markdown，7.6 MB）。此前 iOS 那批是人工整理；旧脚本
`tools/generate_questions_from_docs.py` 只是简单按 3500 字切块 + 按顺序取前 N 题的半固定流程，
遇到多集合并文档会跨集切块、只抽前面章节、无缓存/质量过滤/岗位映射。

**升级固定流水线**（重写 `tools/generate_questions_from_docs.py`，保留原 CLI 参数）：
1. 收集与映射：递归扫描 md；`--role` 显式指定或 `auto` 按顶层目录映射
   （iOS→iOS 工程师、安卓→Android 工程师、产品经理→产品经理、算法工程师→算法工程师、
   agent开发→AI Agent 开发；`未确认岗位` 默认跳过，可用 `--role-map` JSON 覆盖/按文件名映射）；
2. 清洗与拆单元：去掉 `> 来源/时长/转写方式/分集笔记汇总` 元数据；按 `## 第 N 集` 拆集，
   单集文档整份为单元；按段落/长度（默认 3500 字，最小 160 字）切块；过滤「处理失败」占位集；
3. 均匀抽样：同一岗位按等间距抽知识块，避免长课程只出前几集；多岗位按知识块比例分配 `--count`；
4. 固定出题：统一提示词与 JSON schema（最多 `--per-chunk` 题；禁止资料指代/选择题/编造），
   带上该岗位已有分类与最多 60 道已有题避免撞题；每块结果按 prompt 哈希缓存到
   `.web-data/question-gen-cache/`，断点重跑不重复调模型；
5. 质量过滤与去重：题干 8–300 字；过滤「本视频/老师/根据资料/选择题/以下哪项/选项」等；
   规范化完全去重 + 同岗位近义去重（SequenceMatcher ≥ 0.9）；难度/关键词补全；
6. 输出候选 JSON：字段含 `question/keywords/role/category/difficulty/source/license/doc/section`；
   `--dry-run` 只统计不调用模型。

**当前课程目录 dry-run 统计（--count 100 --per-chunk 4）**
- 可用知识块 870，涉及 5 个岗位：
  - 算法工程师 3 文件 / 209 集 / 280 块 → 约 32 题，计划 16 次调用
  - Android 工程师 1 文件 / 159 集 / 195 块 → 约 22 题，12 次
  - iOS 工程师 37 文件 / 77 集 / 180 块 → 约 21 题，12 次
  - AI Agent 开发 1 文件 / 100 集 / 161 块 → 约 19 题，10 次
  - 产品经理 1 文件 / 48 集 / 54 块 → 约 6 题，4 次
- 跳过「未确认岗位」4 文件（2 份机器学习课、AI 产品经理+大模型课两份），待确认岗位映射。

**验证**：新增 `tests/test_question_docs_pipeline.py` 7 项测试通过；后端全量测试退出码 0。
**下一步**：用户确认「未确认岗位」映射并决定各岗位题量后，运行流水线出题并审核入库。


## 2026-12-18 待办：图片/场景类题目（暂缓）

**想法**：工具类课程很多内容难以转成纯文字题，用户提出可加入图片题（界面截图、原型图、
架构图、报错/监控截图、图表等）模拟实际场景。

**已评估方案（暂不做）**
- 题库可选字段：`image`（图片路径）/ `image_alt`（文字说明）；图片放独立静态目录，不进 JSON 本体；
- 前端固定练习显示图片，语音只读题目文字；
- 评分优先把 `image_alt` 并入上下文；视觉模型传图作为可选增强（需确认模型与成本）；
- 版权优先自绘 SVG/HTML 原型或自有项目截图，不直接截课程视频；
- 先做 10–20 道试点，验证展示、评分、移动端展示后再批量。

**当前决定**：用户先继续收集文字版题目，图片题功能与出题暂缓，等用户后续确认再启动。

## 2026-12-18 视频课程笔记第一批转题（150 题入题库）

**执行**：对 `D:/刘宇童/2026软件创新大赛/视频转写内容` 中 5 个已确认岗位目录运行固定流水线：
- 产品经理 30（`product_video_docs.json`）
- 算法工程师 45（`algorithm_video_docs.json`，含 137 集课程中 116 集有效内容，21 个失败占位集已跳过）
- AI Agent 开发 30（`agent_video_docs.json`）
- iOS 工程师 25（`ios_video_docs.json`）
- Android 工程师 20（`android_video_docs.json`）
- 共 **150 道**中文题；`未确认岗位` 4 个文件本轮跳过。
- 新题与现有题库规范化/近似去重检查：无新增重复；抽查题干未出现「本视频/资料」指代。
- 生成缓存保存在 `.web-data/question-gen-cache/`（不进仓库）。

**题库变化**：总数 11288 → **11438**；产品经理 87→117、算法工程师 277→322、
AI Agent 开发 315→345、iOS 工程师 191→216、Android 工程师 812→832。
`interview/data/ROLE_BANKS_SOURCE.md` 已追加来源与文件映射表。

**后端/前端更新**
- 已重启本地后端（uvicorn 127.0.0.1:8000），`/api/fixed/options` 已验证返回新题量；
- 前端固定练习岗位/题量是接口动态读取，刷新页面即可看到新计数（无需重新构建前端）；
- 服务器 `/opt/interdefense-agent` 仍待下次部署时一并更新题库与代码。

**验证**：`/api/health` 200、`/api/fixed/options` 新题量正确；新文件 0 重复；
后端全量测试见下一步执行结果。

## 2026-12-18 视频知识库状态标记 + 第一轮问卷回收分析（已完成）

**知识库标记**（`D:/刘宇童/2026软件创新大赛/视频转写内容/`）
- 新增 `index.json`：47 个文件逐条记录 role/converted/对应题库文件/converted_at/size/sha256；
  已转换 43 个（5 个岗位、150 题），未确认岗位 4 个标记 `converted=false`；
- 新增 `转换状态.md`：按目录列出 ✅/⬜ 与对应题库文件，方便后续新增文件区分；
- 不修改原始 Markdown，不改名（题目里的 `doc/section` 仍可回链）。

**问卷回收**
- 用户提供问卷星导出链接，已下载至仓库外
  `D:/刘宇童/2026软件创新大赛/问卷数据/20261218/作品使用体验问卷_原始导出.xlsx`
  （31 份，2026-12-13～12-18）；生成匿名汇总
  `问卷数据/20261218/问卷结果摘要.md`（不含联系方式/IP/邀请码明文）。
- 关键结果：核心体验同意率 79%–100%，其中「追问针对讲稿」100% 同意、评分可信度最低 79%；
  Q7 明天再用 25/31 会；Q22 固定题目练习 27 人作答、15 个数字均分 8.67，需求较高；
  邀请码字段 29 份填写（25 个不同码，2 份空），可与服务器 35 条使用记录匹配；
  痛点集中在追问不够深入（有时像新开问题）/报告细节/PPT 自定义模板/与通用 AI 差异化。
- 待办：将问卷与服务器使用数据合并做试用收尾分析，并回填比赛文档第 4.4 节。

## 2026-12-18 视频转笔记：分P字幕预检 + 有字幕优先处理（已完成）

**需求**：多集课程里偶尔某几集没有平台字幕，会触发 Whisper 语音转写，耗时可能是字幕转写的百倍；
希望先检测哪些分P有字幕，有字幕的先做，需语音转写的放最后，并给用户提示。

**实现**
- `tools/video_to_notes.py`：
  - 新增 `probe_video_subtitle(url, cookies_from_browser, cookies_file)`：只用 yt-dlp
    `skip_download + listsubtitles` 探测是否有真实平台字幕（忽略 danmaku），不下载文件；
  - `process_video(..., on_plan=None)`：多分P且未强制 ASR 时先逐集预检字幕（支持暂停/取消），
    生成 `subtitle_plan`（with/without/unknown 数量与分P列表），回调给后端；
    处理顺序改为 **有字幕分集 → 检测失败/未知分集 → 需语音转写分集**（组内保持原顺序）；
  - 进度阶段改为 `P{实际集号} · 阶段（第 x/N 个任务）`，避免重排后集号与序号混淆。
- `backend/video_jobs.py`：
  - `_run` 接收 `on_plan` 并记录 `job["subtitle_plan"]`；
  - 任务公开字段新增 `subtitle_plan`；结束任务元数据持久化并在重启后恢复该字段；
- 前端 `api.ts`：新增 `SubtitlePlan` 类型与 `VideoJob.subtitle_plan`；
- 前端 `VideoNotesView`：
  - 分P任务在检测完成后显示「分P字幕检测」卡片：有字幕/需语音转写/检测失败数量，
    需语音转写的分P按连续区间显示（如 99-119），并提示已排在最后；
  - 分P范围提示补充「会先检测字幕，有字幕的优先处理，需语音转写的排最后」。

**验证**
- 新增测试：预检后处理顺序为有字幕分集优先（[2,4,1,3]）且 plan 字段正确；
  任务 `subtitle_plan` 经 API 暴露且 manager 重启后恢复；
- 视频相关测试 26 passed；后端全量测试退出码 0；
- 前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。

**注意**：本地已有正在运行的视频任务（第 2/16 集 · 语音转写），因此未自动重启后端；
需等该任务结束后重启本地后端，再强刷页面生效。

## 2026-12-18 视频转笔记：按 URL 记录已处理视频并提示重复（已完成）

**需求**：B 站按关键词找课容易忘记哪些已经处理过；希望按 URL 记录历史，重复输入 URL 时提示。

**实现**
- 新增 `backend/video_history.py`：
  - `canonical_video_key(url)`：B 站按 BV 号归一（忽略 `?p=` / `spm_id_from` / `vd_source` 等参数），
    YouTube 按视频 ID 归一，通用 URL 去掉跟踪参数并排序查询串；
  - `VideoHistoryStore`：`.web-data/video-history.json` 持久化，按 `(owner, key)` 保留最近一条，
    记录标题、最近分P范围、状态、总集数/完成集数、最近任务 id、首次/最近时间；
- `backend/video_jobs.py`：
  - 任务 dict 保存 `source_url` / `parts_spec` / `expected_parts`；
  - 提交链接、开始运行、每集完成、暂停/继续/取消、任务结束都会同步历史；
  - 启动 `_load_persisted` 时从旧笔记头部 `> 来源：` / `> 分集：` 解析 URL 并补种历史（只补空缺）；
  - 新增 `lookup_history(url, owner)`。
- `backend/app.py`：新增 `GET /api/video-history?url=...`（按当前账号返回最近记录）；
- 前端 `api.ts`：新增 `VideoHistoryEntry`、`lookupVideoHistory`；
- 前端 `VideoNotesView`：URL 输入停止 450ms 后自动查询（B 站换分P/推荐参数也能匹配），
  命中时显示黄色提示卡：之前处理过的标题、分P范围、状态、完成集数、最近时间，并提示可只补跑缺失分集；
  切换模式/修改 URL 自动清除旧提示，不影响用户仍要重新提交。

**验证**
- 新增 `tests/test_video_history.py`：B站/YouTube/通用 URL 归一、历史持久化与账号隔离、
  提交任务后 `/api/video-history` 命中且重启后端仍可查到；视频相关测试 29 passed；
  后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / `npm run build` 通过。
- 按用户要求本地后端已停止（8000 端口空闲）；用户稍后自行启动即可生效。

## 2026-12-18 视频转笔记：失败分集友好提示 + 一键重试失败分集（已完成）

**问题**：最新任务（171 集）中 105–111 共 7 集失败；前端只显示原始 yt-dlp 日志
（含 ANSI 颜色码、`Failed to resolve 'www.bilibili.com' ([Errno 11001] getaddrinfo failed)`），
用户不知道原因也无法只重跑失败集。

**排查结论**：7 集失败原因是运行中 DNS 解析 `www.bilibili.com` 失败（网络/DNS 临时异常），
不是字幕缺失；任务本身其余 164 集已成功保存。

**实现**
- `tools/video_to_notes.py`：新增 `friendly_video_error()`：去掉 ANSI 控制符和 yt-dlp 前缀，
  把 DNS 解析失败、超时、HTTP 412/403/404、下载中断、Cookie 数据库、格式不可用等归类成中文提示；
  批量处理失败分集时使用该文案记录错误和进度消息。
- `backend/video_jobs.py`：
  - `_display_error()` 统一清洗错误文案（含旧任务从 meta 恢复时）；`_public_episode` /
    `_public` 返回的用户错误不再带堆栈/颜色码；
  - `submit_url` 保存 `language / force_asr / cookies_from_browser` 供重试复用；
  - `_public` 新增 `can_retry_failed`（有源 URL 且存在失败分集时为 true）；
  - 新增 `retry_failed(job_id, owner)`：收集 `status=error` 的分P编号，压缩成区间（如 `105-111`），
    用原 URL/原参数新建只处理失败分集的任务；
- `backend/app.py`：新增 `POST /api/video-jobs/{job_id}/retry-failed`。
- 前端：
  - `api.ts` 新增 `retryFailedVideoJob`、`VideoJob.can_retry_failed`；
  - 分集区在有失败集时显示红色失败摘要：失败集数、分P区间、按错误分组的中文原因；
  - 增加「重试失败分集（N 集）」按钮，点击后创建新任务只跑失败分集，并把当前任务切到新任务；
  - 失败分集 tab 仍能查看单集错误原因。

**验证**
- 新增测试：DNS/ANSI/Cookie/超时/412/下载中断错误文案映射；失败结果 `can_retry_failed=true`、
  错误已中文化、`retry-failed` 新任务 `parts_spec` 只包含失败集合并成功完成；
- 视频相关测试 31 passed；后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / build 通过。
- 本地后端当前在 8000 端口运行（PID 12228，应为用户自行启动），未自动重启以免打扰；
  重启后端并强刷页面后新按钮与提示生效（旧任务 37aa... 的 7 个失败集也可重试）。

## 2026-12-18 修复历史查重把「当前刚提交的任务」误报为以前处理过

**现象**：用户输入新的 B 站视频 `BV1BP4y1R7f9`（产品经理面试题 146 集）后，页面提示
「这个视频以前处理过」，但用户此前确实没处理过。

**核实**：`.web-data/video-history.json` 中该 BV 只有一条记录，时间 19:58:59、状态 `running`、
已完成 17/146 集，正是用户刚提交的当前任务；提交时 `submit_url` 立即写历史，
前端 `useEffect` 依赖 `job?.status`，任务创建后再次查询历史就命中了当前任务本身。

**修复**：前端 `VideoNotesView` 的历史查重过滤掉 `entry.last_job_id === 当前 job.id` 的记录，
并把 `job?.id` 加入 effect 依赖；当前任务/刚提交的任务不再显示「以前处理过」提示，
真正的历史任务不受影响。前端 tsc / eslint / vitest 12 passed / build 通过。

## 2026-12-18 排查 URL 历史查重「刚处理完却不提示」与历史文件位置

**核实**
- 历史文件真实存在且不在隐藏目录：`D:/刘宇童/2026软件创新大赛/interdefense-agent/.web-data/video-history.json`
  （当前 13 条记录，最后更新 20:01:59）；
- 最近记录包括：`BV1BP4y1R7f9`（当前运行中 41/146，20:01:59）、
  `BV13z4y1m7UQ`（19:49:38，重试任务 105-111 共 7/7；同一视频多次任务只保留最近一次，覆盖了最初 1-171 那次）、
  `BV19XaA6jEEF`（159 集 Android）等；
- 上传本地文件的任务不按 URL 记录；新功能上线前被取消且无笔记/无 source_url 的旧任务无法补录。

**修复**：前端历史查重从「永远排除当前 job.id」改为「只在当前任务仍为运行中/排队/暂停时排除」，
任务结束后再次输入同一 URL 会显示历史提示；刚提交运行中的任务仍不会误报「以前处理过」。
前端 tsc / eslint / vitest 12 passed / build 通过。

## 2026-12-19 新增「课程文档转笔记」：中国大学MOOC 课程文档按小节合并生成笔记

**调研**：用户在浏览器登录中国大学MOOC 后打开 `Node.js应用开发`（CCIT-1464628180，
tid=1488407457）。通过页面 RPC 拿到完整课程结构：8 单元 / 58 小节 / 170 个内容项：
视频 52、文档（PPT/案例 PDF）95、附件 16、讨论 7。
- 课程结构接口：`POST /web/j/courseBean.getLastLearnedMocTermDto.rpc?csrfKey=<NTESSTUDYSI>`，
  需要 `edu-script-token: <NTESSTUDYSI>` 请求头；
- 文档地址接口：`POST /dwr/call/plaincall/CourseBean.getLessonUnitLearnVo.dwr`，
  返回 `textOrigUrl/textUrl`（PDF）或 `htmlContent/htmlUrl`（富文本）；
- 样例 PDF 13 页，有文字层（pypdf 可提取），每页有重复的「中国大学MOOC」水印需要清理。

**实现（灵活性：按内容返回字段识别文档，不按「PPT/案例」文件名硬编码）**
- `tools/icourse163_cookie_login.py`：微信扫码登录中国大学MOOC，保存全部 icourse163.org
  Cookie（含 HttpOnly，供后端 RPC 使用）到 `.web-data/course-cookies/icourse163.txt`；
- `tools/icourse163_to_notes.py`：
  - 解析课程链接 `tid` → 获取章节/小节/内容项；视频(1)/讨论(6) 直接跳过；其他未知
    `contentType` 也调用内容接口探测，返回 PDF/HTML 即当文档，否则归入 other/附件跳过；
  - 支持同一小节多份文档（如 PPT + 案例）合并：下载 PDF / 富文本 → pypdf/HTML 提取 →
    清理水印/页码 → 合并后按小节调用文本模型生成一份 Markdown；
  - 输出独立文件 `NN_小节名.md`，带课程/章节/小节/文档列表头部；支持暂停/取消/失败跳过；
- `backend/course_jobs.py`：课程任务管理器（队列、进度、暂停/暂停恢复/取消、按小节增量
  状态、笔记文件持久化、启动恢复、课程 Cookie 状态与扫码登录线程）；
- `backend/app.py`：新增 `/api/course-cookies/icourse163/{status,login}`、
  `/api/course-jobs` 及 `/{id}`、`/{id}/lessons`、`/lessons/{index}`、pause/resume/cancel；
- 前端：新增 `CourseNotesView` 和侧栏「课程转笔记」入口；支持课程链接、微信扫码登录、
  可选 cookies.txt、进度/暂停/继续/停止、课程结构摘要（含跳过视频/讨论/其他数量）、
  按小节标签查看笔记、下载本节 .md / 下载全部 .md；api.ts 增加对应类型与接口。

**验证**
- 新增 `tests/test_course_notes.py`（5 项）：term id/文本清洗、DWR 文档识别（contentType 3 与
  未知类型、HTML）、按小节合并与类型跳过统计、课程任务 API/重启恢复、扫码登录接口；
- 后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / build 通过；
- 示例 PDF 用 pypdf 提取成功；真实后端扫码登录 + 全流程还需重启后端后由用户微信扫码验证。

## 2026-12-19 岗位合并：Data Analyst → 数据工程师；新增 9 个课程笔记待处理

**岗位合并决定**：数据分析师（Data Analyst）与数据工程师（Data Engineer）在平台里定位接近、
且题库体量小，统一合并为 `数据工程师`；`Data Scientist`（偏统计/建模）仍单独保留。
- `interview/data/ai_questions.json`：576 条 `Data Analyst` role 改为 `数据工程师`；
  加上原 `data_engineering_questions.json` 36 条 + `data_engineering_docs.json` 40 条，
  `数据工程师` 共 **652 题**；
- 前端自由面试岗位下拉移除「数据分析师」；`tools/generate_questions_from_docs.py`
  目录映射新增 `"数据分析" → "数据工程师"`；
- `interview/bank.py` 说明、`README.md`、`skills/mock-interviewer/SKILL.md`、
  `ROLE_BANKS_SOURCE.md` 同步；`tests/test_role_banks.py` 增加合并回归测试；
- 前端 tsc / eslint / vitest / build 通过；后端全量测试退出码 0。

**视频转写内容新增（已写入 index.json / 转换状态.md，标为未转换）**
- 共 56 个文件：43 已转换、13 未转换（本轮新增 9 个）；
- 产品经理 4 个：
  - 产品经理基础入门（172集）_全部.md：171 集，164/171 完成（缺 105-111）
  - 产品经理基础入门 p105_全部.md：105-111 共 7 集（补上前者缺失）
  - 产品经理必刷的200道面试题_全部.md：146/146
  - 产品经理必懂技术120课_全部.md：47/47
- 数据分析目录 5 个（目录映射到 `数据工程师`）：79、65、43、12、77 集，均全部完成；
- 尚未把这些新文件跑题（等用户确认/下一批执行）。

## 2026-12-19 第二轮视频课程笔记转题：产品经理 + 数据分析（120 题入库）

**本轮新增文件**（9 个，均已转换）
- 产品经理 4 个：基础入门（172集；164/171 + 105-111 重试 7 集）、必刷200道面试题 146 集、
  必懂技术120课 47 集 → `product_video_docs_round2.json` **60 题**；
- 数据分析 5 个：数据分析入门（79集）、一个月成为数据分析师（65集）、数据治理 CDGA（43集）、
  戴师兄数据分析入门（12集）、吴恩达 Data Engineering（77集）→ `data_engineer_video_docs.json` **60 题**；
- 用 `tools/generate_questions_from_docs.py` 固定流水线生成（每岗位目标 60 题，每块最多 4 题），
  质量过滤 + 去重，与新题库无重复；产品经理/数据工程师各抽样检查无资料指代题。
- 合并后题库总数 **11558**；产品经理 87→177、数据工程师 652→712。
- `视频转写内容/index.json`、`转换状态.md`、`ROLE_BANKS_SOURCE.md` 已同步标记 9 个文件 converted=true。

**注意**：本地后端当前有运行中的课程任务和视频任务，未自动重启；重启后端 + 强刷页面后
固定练习/检索才会加载本轮新题与合并后的岗位题量。

## 2026-12-19 课程文档转笔记：新增「重试失败小节」

- `tools/icourse163_to_notes.py`：`process_course(..., lesson_indices=None)` 支持只处理指定小节编号；
  retry 任务解析目录后会过滤到失败小节，只在计划/结果里展示这些小节；
- `backend/course_jobs.py`：
  - 上传的 cookies.txt 改为保存到 `.web-data/course-cookies/jobs/<job_id>.txt`（7 天清理），
    任务记录 `cookie_file` 与 `lesson_indices`，重试可复用原 Cookie/原链接；
  - `_public` 新增 `can_retry_failed`；
  - 新增 `retry_failed(job_id, owner)`：收集 `status=error` 的小节编号，创建只处理这些小节的新任务；
  - 持久化/恢复记录 `cookie_file` 与 `lesson_indices`；
- `backend/app.py`：新增 `POST /api/course-jobs/{job_id}/retry-failed`；
- 前端 `api.ts` 新增 `retryFailedCourseJob` 和 `CourseJob.can_retry_failed`；
- 前端 `CourseNotesView`：失败小结摘要增加「重试失败小节（N 个）」按钮与提示，点击后切到只重跑
  失败小节的新任务；失败列表仍显示各小节错误原因。

**验证**：新增 `process_course` lesson_indices 过滤测试、retry-failed API 测试（验证第二次任务只收到
失败小节 [2]）；课程测试 7 passed，后端全量测试退出码 0；前端 tsc / eslint / vitest 12 passed / build 通过。

## 2026-12-20 出题流水线：每块上限提高至 10 题 + 关键词内容去重门

**调整**
- `tools/generate_questions_from_docs.py`：
  - `--per-chunk` 默认值 4 → **10**；提示词提醒模型资料充足时尽量覆盖更多知识点/角度，
    避免只围绕一两个点凑题（PROMPT_VERSION → v2，旧缓存不混用）；
  - 去重门升级为 `duplicate_reason()` 三层判定：
    1. `exact`：规范化题干完全一致；
    2. `near`：规范化题干 SequenceMatcher ≥ 0.88；
    3. `keyword`：关键词 Jaccard ≥ 0.8 且题干词 Jaccard ≥ 0.72 或题干相似度 ≥ 0.8；
       仅关键词相同但问法/角度不同则放行，保证「类似题目不同表述」可以进入题库；
  - 同批新接受的题也加入本岗位索引，避免批次内互相重复；生成结束输出过滤统计
    （exact / near / keyword / quality）。
- 新增测试覆盖：改述近似重复拦截、不同表述允许、同关键词不同角度允许、keyword 门生效。

**验证**：`tests/test_question_docs_pipeline.py` 9 passed；后端全量测试退出码 0。

## 2026-12-20 全量重跑已有视频课程题库（415 题替换旧 270 题）

**目的**：应用新的每块最多 10 题 + 关键词去重门，验证已有 52 个已转换文件能榨出多少题。

**执行**
- `tools/generate_questions_from_docs.py` 新增 `--ignore-source-prefix`（去重时忽略旧
  `doc:video-courses*` 题，避免新题被旧题挡掉）；输出先放 `.web-data/regen_20261220/`；
- 6 个岗位分别运行：产品经理 `--count 100`、数据工程师 100、算法工程师 75、iOS 50、
  AI Agent 50、Android 40；`--per-chunk 10`；
- 结果均达到目标：产品 100（12 个块）、数据 100（12 块）、算法 75（8 块）、iOS 50（7 块）、
  AI Agent 50（6 块）、Android 40（5 块）；共 **415 题**（旧 270 题）；
- 新题与基础题库（不含旧视频题）以及新题批次之间规范化去重无重复，抽样检查无明显资料指代题；
- 替换旧 7 个视频课程题库文件为 6 个新文件，旧文件备份到
  `.web-data/old_video_docs_backup_20261220/`；`视频转写内容/index.json`、
  `转换状态.md`、`ROLE_BANKS_SOURCE.md` 已同步。

**题库变化**：总数 11558 → **11703**；产品经理 177→187（90→100 视频题）、
数据工程师 712→752（60→100）、算法工程师 322→352（45→75）、iOS 216→241（25→50）、
AI Agent 345→365（30→50）、Android 832→852（20→40）。

**待办**：重启后端并强刷页面后，固定练习/检索才能看到新题与更新后的题量（当前若有运行中任务先等结束）。

## 2026-12-20 修复 B 站视频误判「全部需要语音转写」（字幕探测改为直连 B 站 API）

**现象**：视频 `BV1E8wezmE4H`（DevOps工具链实践训练营，139 个分P）在 B 站网页上大部分分P有字幕，
但前端字幕预检显示 0 或仅少量分P有字幕（任务记录 `d74500ce` 36/139、`31736044` 0/139），
其余全被排到语音转写。

**根因**
- yt-dlp 2026.12.12 的 Bilibili 提取器在 `_get_subtitles()` 里请求 `x/player/wbi/v2`（未做 WBI 签名），
  该接口对当前视频返回空 `subtitle.subtitles`，只剩 `danmaku` 伪字幕；
- 实测带登录 Cookie 直接请求 `api.bilibili.com/x/player/v2?aid=...&cid=...` 可返回 `ai-zh` 字幕；
  但短时间高频请求会返回 HTTP 412，或偶发空 `subtitles`，需要限速/退避/重试；
- B 站网页新版已改用 `x/v2/subtitle/web/view`（protobuf 响应且 URL 为混淆格式），
  暂未解析该新接口。

**修复**（`tools/video_to_notes.py`）
- 新增 B 站直连字幕探测 `_bilibili_direct_subtitle`：`x/web-interface/view` 取 aid/cid（按 bvid
  缓存 10 分钟）→ `x/player/v2` 取 `subtitles`；空列表时最多 6 次重试（交替 aid/bvid 参数、
  间隔 0.35s）；多字幕轨道按文本总长度选最长，避免误选只有一条广告的伪字幕；
- `_bilibili_get_json` 全局 0.5s 间隔限速；遇到 HTTP 412/429 退避 2s/6s/18s 重试；
- `probe_video_subtitle` 对 B 站优先走直连 API；直连失败时抛错，让预检标记该集为 unknown
  （而不是用 yt-dlp 的空字幕误判为需要 ASR）；
- `download_video_subtitle` 对 B 站直接返回直连 API 字幕（支持 ai-zh 等），失败再回退 yt-dlp；
- `process_video` 预检兼容 unknown 三态；
- 新增单元测试覆盖 `player/v2` 前两次返回空、后续返回字幕的重试探测。

**验证**：`tests/test_video_notes.py` / `tests/test_video_jobs.py` 29 passed；后端全量测试通过；
无运行中任务后已重启本地后端（新 PID 3096，health 200）。

## 2026-12-20 视频字幕预检卡顿修复：改用 B 站新版字幕列表接口

**现象**：修复 yt-dlp 误判后，139 集视频预检仍卡在 P2/P3（每集可能卡 20s+），
用户询问为什么以前没出过、现在又卡住。

**原因**
- B 站网页已切到新版字幕接口 `x/v2/subtitle/web/view`（WBI 签名 + protobuf 列表），
  `x/player/wbi/v2`（yt-dlp 使用）对新视频返回空，只剩 danmaku；
- 上一版修复改用的旧 `x/player/v2` 对连续高频请求会返回 HTTP 412；当时每次调用内部
  退避 2s/5s/……（最多 4 次）、外层又对空列表重试 6 次，412 时叠加放大成几十秒甚至更久，
  导致预检卡在 P2/P3；
- 以前没遇到是因为旧视频/旧接口下 yt-dlp 直接能拿到字幕，且以前没有逐集字幕预检。

**修复**
- 新增 `_bilibili_new_subtitle_info`：调用 `x/v2/subtitle/web/view`（WBI 签名、protobuf 解析）
  仅做「是否有字幕 / 语言 / 标题 / 时长」检测；每集 1 个请求，0.25s 限速，无旧接口 412；
- 保留旧 `_bilibili_direct_subtitle` 用于真正下载字幕正文；去掉 412 时的多层嵌套重试
  （旧 API 最多 2 次短退避，失败即返回 None），外层不再对异常反复重试；
- 新接口判定有字幕但旧接口取正文失败时，显式抛错提示「字幕内容获取失败」，
  不再误判成需要语音转写；
- 预检优先走新接口，失败才回退旧接口；单视频下载同样先确认有字幕再取正文；
- 新增 protobuf 解析 / 新接口探测测试。

**验证**：真实探测本视频多个分P：0.25s 限速下 9 个分P 共约 2.8 秒，P2/P3/P4/P50/P100/P129/P130
均识别到 `ai-zh`，无 412；P1/P139 确为无平台字幕。视频测试 30 passed，后端全量测试通过。
已取消卡住的 `dd6febd0` 任务并重启本地后端（PID 28396，health 200）。

## 2026-12-20 视频字幕正文改走新版接口（解码 protobuf 混淆 URL）

**现象**：新任务 `97fb28f9` 预检已正确识别 113/139 有字幕、26 集无字幕（P1/P6/P8/P22...），
但进度到 118/139 时已有 9 集失败（P2/P3/P4/P5/P9...，错误「B站字幕接口暂时不可用，
字幕获取失败」）；其余无字幕分集进入 Whisper（P22/P23 等，日志显示 faster_whisper 在处理音频），
看起来像卡住。另有一个任务 `81809a78` 处于排队状态。

**原因**
- 预检已切到新版 `x/v2/subtitle/web/view`，但字幕正文仍通过旧 `x/player/v2` 获取；
  旧接口在连续请求下仍会 412/空列表，导致部分有字幕分集报错。
- 新版字号接口返回的 `subtitle_url` 是经过 `subtitle.bilibili.com/<混淆路径>` 的地址：
  从 B 站播放器 `core.c21a5527.js` 反查到解码算法（decodeURIComponent → 用
  `O[i][1] + "bilibili"` 做逐字符 XOR → 校验前缀 `O[i][0]` → 拼成
  `https://aisubtitle.hdslb.com<路径>?<auth_key>`）。

**修复**（`tools/video_to_notes.py`）
- 新增 `_bilibili_decode_subtitle_url`（复刻播放器 JS 解码）与 `_bilibili_lang_rank`；
- `_bilibili_new_subtitle_info` 为每条字幕轨道解码出真实 URL，缓存到 `tracks`；
- `download_video_subtitle` 对 B 站优先直接从新版接口解码出的 `aisubtitle.hdslb.com`
  URL 下载字幕正文，不再依赖旧 `player/v2`；多轨道仍按文本长度选最长；
- 旧 `_bilibili_direct_subtitle` 仅保留作新版接口完全不可用时的后备。

**验证**：真实下载 P2（376 段/4518 字）、P129（450 段/4841 字）、P130（450 段/4840 字）
字幕正文成功；视频测试 30 passed，后端全量测试通过。

**当前运行状态**：旧进程还在跑 `97fb28f9`（108 完成 / 9 失败，正在 P23 无字幕 Whisper），
未自动重启以免丢失 108 集进度；需等它结束后重启后端，再用「重试失败分集」重跑那 9 集。
后端日志已重定向到 `.web-data/uvicorn.out.log` / `.web-data/uvicorn.err.log`。

## 2026-12-21 外部试用收尾：撤销服务器邀请码并查看 PPT 使用统计

**邀请码关闭**
- 服务器 `/opt/interdefense-agent/.web-data/participants.sqlite3` 共 50 个邀请码
  （34 个已兑换、16 个未兑换），全部置为 `revoked=1`；
- 操作前已备份为 `.web-data/participants.sqlite3.bak-20261221-001046`；
- 即时生效，无需重启：`POST /api/join` 返回 404「邀请码无效或已被撤销」，
  已有 guest token 也会被鉴权中间件拒绝；管理员账号登录与 `/api/health` 正常（8011）。

**PPT 使用统计（服务器）**
- `ppt_events`（12-15 部署后开始记录）仅 1 条：2026-12-17 18:15，`guest:p_44af5e4612`，
  动作 `outline`，模型生成，12 页，标题「民意一组，书上重点」，输入 1245 字；
  预览 / 成品 / 配图 / 上传配图均为 0，管理员账号无记录。
- `usage_daily` 中 `slides`（成品生成配额）在 12-13、12-14 有 3 位用户各 1 次：
  `p_f8447187ba`、`p_18f97fa17e`、`p_63de78ea64`；均在 `ppt_events` 上线前，
  没有主题/页数明细。合计：了解 PPT 功能并尝试过的约 4 人，生成过成品（配额）3 人 3 份，
  记录期内仅 1 人生成过大纲、未继续到预览/成品。

## 2026-12-21 视频课程笔记第三轮：PHP + DevOps（共 200 题） + 跨文件均衡抽样

**新增笔记**
- `D:\刘宇童\2026软件创新大赛\视频转写内容\PHP` 6 个文件（约 3.6 MB）→ 角色 `PHP 工程师`；
- `...\视频转写内容\devops` 7 个文件（约 3.5 MB）→ 角色 `DevOps 工程师`；
- `tools/generate_questions_from_docs.py` 的 `ROLE_BY_DIR` 新增 `PHP`、`devops`/`DevOps` 映射。

**流水线修复：跨文件均衡抽样**
- 问题：原先所有知识块拼在一起做一次等间距抽样；目标题量 100 只需 11 个块，
  靠前的超长文件会把名额占满，PHP 首轮只覆盖 2/6 个文件、DevOps 只覆盖 5/7 个；
- 修复：新增 `sample_chunk_indices()`：先按知识块数量比例给每个文件至少 1 个名额（最大余数法），
  文件内仍用 `even_indices` 等间距抽取，输出顺序按文件轮转，提前停止也能覆盖所有文件；
- 新增测试 `test_sample_chunk_indices_covers_every_document`；流水线测试 10 passed。

**生成结果**
- `interview/data/php_video_docs.json`：100 题，`source=doc:video-courses-php`，6 个文件全覆盖
  （64→重跑后分布：猫叔 27、动态网站 20、黑马 19、PHP从入门 18、网络安全 8、速成 8）；
- `interview/data/devops_video_docs.json`：100 题，`source=doc:video-courses-devops`，7 个文件全覆盖
  （18–19 题在三个主力课程，其余 8–16 题）；
- 与已有题库规范化去重 0 重复，本批内部无重复；两文件题目均含完整字段；
- 备份：两次未均衡的中间产物在 `.web-data/regen_20261221/`。

**题库变化**：总数 11703 → **11903**；PHP 工程师 205 → **305**；
DevOps 工程师 159 → **259**。前端岗位下拉与固定题岗位选项已包含这两个岗位，无需改动前端；
`视频转写内容/index.json`、`转换状态.md`、`ROLE_BANKS_SOURCE.md` 已同步（index 另记入 `node.js/` 6 个未转题文件）。

**待确认**：`视频转写内容/node.js/` 6 个文件（约 2.8 MB，岗位 `Node.js 工程师`）尚未转题，待用户确认是否下一批处理。

## 2026-12-21 切块默认改为 2000 字 + Node.js 视频笔记入库（100 题）

**流水线调整**
- `tools/generate_questions_from_docs.py`：`--max-chars` 默认 3500 → **2000**（`raw_chunks`/`chunk_unit`
  默认值同步），`--per-chunk` 仍为 10；目录映射新增 `node.js` / `Node.js` → `Node.js 工程师`；
- 新增测试：默认切块每块不超过 2000 字、`node.js` 目录岗位解析；流水线测试 10 passed。

**Node.js 生成**
- 输入 `视频转写内容/node.js` 6 个文件，2000 字/块共 970 个知识块；
- 输出 `interview/data/node_video_docs.json`：100 题，`source=doc:video-courses-node`；
- 6 个文件全覆盖（三个文件各 20 题，另两个各 15 题，黑马短分集 10 题）；quality 过滤 1 题；
- 与已有题库规范化去重 0 重复，批内无重复。

**题库变化**：总数 11903 → **12003**；Node.js 工程师 119 → **219**。
`视频转写内容/index.json`、`转换状态.md`、`ROLE_BANKS_SOURCE.md` 已同步（75 个文件中 71 个已转换，
仅剩未确认岗位 4 个）；全量测试通过。

**备注**：之前 PHP/DevOps 及更早 6 个岗位的题库仍按 3500 字/块生成，本轮只改了默认值并用于 Node.js；
如需已有批次也按 2000 字重跑，待用户确认。

## 2026-12-21 视频课程题库全量重跑：2000 字/块，每岗位 500 题（4500 题）

**背景**
- 用户觉得 2000 字/块下仍只出 100 题太少，希望扩大覆盖；确认目标为每岗位 500 题
  （全知识块 6372 块约需 6400 次调用、最多 6 万题，规模过大未采用）。

**执行**
- `tools/generate_questions_from_docs.py`：模型调用增加最多 3 次重试（异常或空响应时退避 2s/4s），
  避免长任务偶发失败丢块；
- 旧 9 个视频题库文件移到 `.web-data/old_video_docs_backup_20261221_full/` 后，
  按 `--max-chars 2000 --per-chunk 10 --count 500` 重跑 9 个岗位，3 路并行；
- 全部 exit 0，各岗位均达到 **500 题**；日志在 `.web-data/regen_20261221_full/log_*.txt`；
- AI Agent 有 1 个块重试 3 次仍因长响应失败被跳过（抽样 100 块，不影响 500 题目标）；
  data/devops/ios/agent 各有少量重试后成功。

**结果**
- 9 个视频题库文件共 **4500 题**（旧 715 题）：产品 500、数据 500、算法 500、iOS 500、
  AI Agent 500、Android 500、PHP 500、DevOps 500、Node.js 500；
- 批内规范化重复 0，与其余题库重叠 0，quality 过滤 8 题；
- 65 个已转换文件全部覆盖（iOS 37、DevOps 7、PHP 6、Node 6 等）；
- 题库总数 12003 → **15788**；各岗位：产品 587、数据 1152、算法 777、iOS 691、
  AI Agent 815、Android 1312、PHP 705、DevOps 659、Node.js 619；
- `视频转写内容/index.json`、`转换状态.md`、`ROLE_BANKS_SOURCE.md` 已同步。

## 2026-12-31 合并杨哲评审分支：PPT 只读质检原型 + YouTube / TikTok 视频转笔记

**背景**
- 杨哲评审分支 `review/yangzhe-ppt-video-20261231` 最初基于旧基线 `b9b0891`，与本地 main 冲突；
- 先推送本地 main（含 README 更新，提交 `e3cdc9f`），杨哲随后变基到 `e3cdc9f`，无冲突对齐
  （`5e0588b`，3 个提交：PPT 质检、视频核心功能、网页增强）。

**合并内容**
- PPT 只读质检原型：`tools/deck/audit_pptx.py`、5 份样例大纲 `examples/ppt-audit/`、
  `documents/PPT_AUDIT.md`（依赖 `power-pptx`，未改现有 PPT 生成与导出链路）；
- 视频平台适配：`tools/video_platforms.py`（YouTube 单视频/播放列表、字幕轨道筛选、json3 解析；
  TikTok 单视频/短链、`Source` 补全、无字幕 ASR 回退；代理 `VIDEO_PROXY`、`YTDLP_JS_RUNTIME`；
  MIT OCW 可选字幕兜底）、`tools/video_to_notes.py` 整合；
- 任务接口：保留原任务列表结构与暂停/继续/失败重试/分集能力，新增平台任务去重、`repeat`、
  任务删除、按平台历史查询、重启恢复；
- 前端视频页：保留暂停/继续/停止/按集下载与批量导出，新增历史、刷新恢复、失败集回填、断线处理、
  凭据重置等。

**验证（合并后本地）**
- 后端全量 `pytest`：通过（退出码 0；含新增 98 项视频测试）；
- 前端 `vitest` 12 passed、`eslint` 0 问题、`tsc + vite build` 通过；
- `ruff check backend tests tools settings.py interview_spec.py cron_utils.py` 通过；
- README 已同步 YouTube/TikTok 支持、相关环境变量与文档入口。

**说明**：本地 main 已合并并推送到 origin/main；服务器未更新。

## 2026-12-31 视频转笔记：YouTube PO Token 可选支持 + 抖音扫码登录/分享页适配

**YouTube PO Token（可选）**
- 将 `bgutil-ytdlp-pot-provider` 仓库放在 `D:\刘宇童\2026软件创新大赛\bgutil-ytdlp-pot-provider`（避免占用 C 盘）；
- 在 `server` 执行 `npm ci && npx tsc`，Python 环境安装 `bgutil-ytdlp-pot-provider==2.0.2`；
- `tools/video_platforms.py` 的 `ytdlp_opts` 支持可选配置：`YTDLP_POT_SERVER_HOME`，未配置时自动探测仓库同级
  `../bgutil-ytdlp-pot-provider/server/build/main.js`；实测 yt-dlp 可加载 `bgutil:script-node-2.0.2`；
- YouTube 有字幕视频已验证走平台人工字幕（不再误降级 Whisper）；本地网络需要代理时通过 `VIDEO_PROXY` 指定。

**抖音支持**
- 前端新增「扫码登录抖音」，后端通用化 `/api/video-cookies/{platform}/login` 与 `/api/video-cookies/status?platform=`，
  保存到 `.web-data/video-cookies/douyin.txt`，抖音任务自动使用；
- 抖音搜索/分享页的 `modal_id=<id>` 自动归一为标准视频页；历史记录与去重同样按归一后的视频 ID；
- 实测 yt-dlp 的抖音 web detail 接口对公开视频也返回 403（缺 `a_bogus` 签名），因此新增分享页适配：
  `www.iesdouyin.com/share/video/<id>/` 解析 `_ROUTER_DATA` 拿标题/播放地址（`playwm` 改 `play` 去水印），
  下载媒体后走 Whisper；公开视频通常无需 Cookie；
- 新增对应单元测试（链接归一、分享页解析与异常、下载/转写路径、抖音扫码登录接口），全量后端测试与 ruff 通过。

**抖音补充（2026-12-31 晚）**：抖音分享页/媒体请求改为**直连并绕过系统 HTTP(S) 代理**（`ProxyHandler({})`），同时把已保存的 `douyin.txt` 中 douyin.com Cookie 显式附带到请求头；新增测试链接 `modal_id=7532081271401975076` 与原 `7626399604887637290` 均能成功解析标题与播放地址。公开抖音视频不强制需要 Cookie；扫码登录保留为可选能力。用户反馈抖音短视频平台课程内容有限，该功能作为可选支持保留，不继续投入重点适配。

## 2027-01-02 合并贾逸飞第二阶段验收报告并修复固定题高优先级缺陷

**合并**
- 贾逸飞分支 `ppt-eval/content-study` 追加 `6fe3706`：`qa-eval/` 第二阶段验收报告、
  固定题 46 项用例、9 个问题、视频平台验收与脱敏证据；无代码改动，已合并并推送到 main。

**根据验收报告修复（B01–B04、B08）**
- **B01 固定题超答**：`backend/service.py` 的 `_submit_fixed` 在已答满时拒绝新的 `answer`
  （「全部题目已答完，请点击「结束并生成报告」」）；前端答满后禁用输入框、发送/语音按钮。
- **B02 评分失败扣光配额**：报告配额改为在评分完成后确认；评分失败、取消、异常或并发未执行时
  自动退回（`report_charges` + future 完成回调 `_refund_report_charge`）。
- **B03 纯语音固定题不朗读**：`_submit_fixed` 在语音模式下为开场题和下一题发布
  `reply.completed` 事件，前端既有朗读逻辑可正常触发。
- **B04 历史列表缺模式标记**：会话摘要增加 `practice_mode`（旧数据回退读 payload），
  练习记录列表显示「固定题目 / N 题」；新增 `SessionSummary.practice_mode` 类型。
- **B08 `/api/me` 429 跳登录页**：`me()` 保留服务端错误文案；App 新增加载错误页与重试按钮，
  不再把限流/临时错误当成未登录。
- 新增回归测试：答满拒绝超答、语音事件、评分失败退配额并重试只占一次、历史摘要含固定题模式。

**验证**：后端全量 `pytest` 通过；`ruff` 通过；前端 `vitest` 12 passed、`eslint`、`tsc + vite build` 通过。
**待办**：B05–B07 需换团队正式模型复测；B09 题库重复/指代题清理；TikTok 等平台真实样例补测。

## 2027-01-02 清理题库 B09：去除重复题与缺材料题（15,788 → 15,774）

- `interview/data/fe_questions.json` 删除 8 条：4 组同岗完全重复题的副本、4 条依赖缺失代码的题；
- `interview/data/zh_questions.json` 删除 6 条依赖缺失图片/代码的题（算法工程师 4、AI 应用开发 2）；
- 题库总数 15,788 → **15,774**（前端 6152、算法 773、AI 应用 746，其余岗位不变）；
- 新增 `test_question_bank_has_no_exact_duplicates_or_missing_material` 防回归，README 题量同步。
