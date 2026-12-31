# InterDefense Studio · 答辩复盘与求职面试练习平台

面向毕业答辩复盘、求职面试练习与学习资料整理的一体化 Web 应用：把讲稿交给评委视角的追问，在复盘里找到下一次要补的证据；同时提供固定题库练习、讲稿生成 PPT、视频转笔记、成长画像与多端支持。

## 导航

- [主要功能](#主要功能)
- [快速开始](#快速开始)
- [使用说明](#使用说明)
- [架构与目录](#架构与目录)
- [数据与配置](#数据与配置)
- [开发与测试](#开发与测试)
- [题库与来源](#题库与来源)
- [文档与许可](#文档与许可)

## 主要功能

| 能力 | 当前实现 |
| --- | --- |
| 答辩复盘 | 上传或粘贴讲稿（支持 `.docx / .pptx / .pdf / .txt / .md`，可多选、可拖拽；PPT 单个 ≤300 MB，其他 ≤100 MB），服务端解析后切成带编号的陈述单元（`U1…Un`，保留原文偏移）。先确认 AI 生成的摘要卡，再进入评委式追问；每个问题锚定到具体陈述单元，报告可点 U 编号查看讲稿原文，并展示陈述单元覆盖率与未追问段落。支持演讲者备注导入、PDF 报告导出 |
| 答辩评分 | 独立于求职面试的四维口径：方法与论证严谨性（35%）、工作量与完整性（25%）、创新与个人贡献（25%）、表达与应答（15%）。逐题评分对照锚定陈述单元，判断是否偏离讲稿或自相矛盾；维度均分与加权总分由代码计算。有效回答少于 3 题时不给出维度分，只保留逐题反馈 |
| 求职面试（自由追问） | 姓名、目标岗位、个人背景、压力档位（温和 / 标准 / 压力）与轮数（10 / 15 / 20 / 30 / 50）；流式回复、多行回答、一次一题，按回答质量决定深入一层 / 同层换角度 / 换主题；支持跨项目笔记、追问深度阶梯、轮数计划 |
| 求职面试评分 | 技术正确性、深度与原理、工程与场景思考、表达与结构四维加权（30% / 30% / 25% / 15%）。每条扣分证据必须是候选人逐字原话，机器校验，改写或概括会触发重试；误触、重复题目、问候、主动跳过和反问环节不计分，单独列在「未计分轮次」。报告逐题流式返回 |
| 固定题目练习 | 求职面试场景可选「固定题目」：从题库按岗位动态读取题量，随机抽 5 / 10 / 15 / 20 题，一题一答、不调用模型出题，答完或随时结束走同一套面试四维评分报告；支持文字或语音作答、系统朗读题目、问答保存与历史恢复 |
| 摘要卡 | 答辩与面试通用的确认链路：AI 先概括讲稿主张并列出缺少证据的追问点，用户逐条确认、驳回或改写；确认后的内容成为下一场的定向检验点，报告用 `focus_checks` 标明是否被追问到 |
| 讲稿生成 PPT | 讲稿 → 可编辑大纲（逐页修改标题、要点、备注、版式）→ 原生可编辑 `.pptx`。内置 **7 套主题**（经典深绿 / 科技蓝 / 中国红 / 科技霓虹 / 学术简约 / 黑白极简 / 暖色汇报）与 **19 种内容页版式**（要点、卡片 2/3/4、两/三/四栏、流程、时间线、数据、柱状图、图标、中心辐射、对比表、表格、金句、章节、目录）。支持逐页预览、大纲自动保存与「PPT 记录」继续编辑、AI 配图（火山智能视觉等）或上传配图（侧图 / 整页背景 + 原生标签） |
| 视频转笔记 | 侧栏「视频转笔记」：粘贴链接或上传本地视频/音频（≤500 MB），后台任务串行/并发管理，优先平台字幕，否则 faster-whisper 转写，再整理为 Markdown 笔记。支持 **B 站（分 P 范围、新版字幕接口与预检）**、**YouTube**（单视频 / 播放列表范围、人工与自动字幕轨道筛选、json3 解析）、**TikTok**（单视频 / 分享短链、自动字幕与无字幕回退）和 **抖音**（视频页 / `modal_id` 链接自动归一，走分享页解析 + 语音转写），支持任务列表与刷新恢复、暂停/继续/取消、失败分集重试、每集独立 Markdown、重复提交复用与 URL 历史提示、B 站 / 抖音扫码登录、浏览器 Cookie / cookies.txt 上传、代理与 JS 运行时配置、中文错误提示 |
| 课程转笔记（实验） | 侧栏「课程转笔记」：针对中国大学 MOOC（icourse163）按小节抓取文档/HTML 并整理笔记，支持 Cookie 上传、暂停/继续/取消、失败小节重试；该功能需要登录 Cookie，当前作为实验性功能保留，使用频率低于视频转笔记 |
| 题库 | 当前共 **15,788 道题、14 个岗位**（含前端、后端、Android、iOS、DevOps、数据、PHP、Node.js、算法、产品、AI Agent 等），支持中英文关键词、类别、岗位与阶段检索；9 个视频课程方向（产品、数据、算法、iOS、AI Agent、Android、PHP、DevOps、Node.js）各有 500 道由课程笔记生成的题目 |
| 成长画像与弱点追踪 | 跨场次聚合已生成报告：总分趋势、各维度变化、岗位对比、反复出现的短板；把短板聚合成主题并记录首次/最近出现、次数、是否改善，按 1/3/7/14 天给出复习建议（纯聚合，不调用模型） |
| 多端支持 | 桌面 Web、移动端 PWA（可安装、竖屏布局、安全区适配）、Android 原生客户端（Kotlin + Compose，`android/`），登录支持 Cookie 与 `Authorization: Bearer` |
| 语音能力（可选） | 本地 faster-whisper 录音转写，结果填回输入框确认后提交；支持浏览器 TTS 朗读题目/回复与纯语音会话。语音依赖是可选项，不装不影响主要功能 |
| 多用户与权限 | 账号密码登录（`.web-data/auth.json`）、邀请码开户（`backend.participants` 批量生成/撤销）、管理员全局视图（`ADMIN_USERS`）、场次按账号隔离、每日报告/PPT 配额与并发闸门 |
| 运行恢复 | 取消、重试、提交去重、断线后恢复快照、服务重启后保留未完成场次；视频任务元数据与历史记录持久化 |

## 快速开始

以下命令以 Windows PowerShell 为例，在项目根目录执行。

### 1. 环境准备

- Python 3.10+
- Node.js 22.12+（推荐 22.x 或 24.x，用于前端构建与 PPT 渲染）
- 模型密钥：默认 DeepSeek；可设 `PROVIDER=kimi` 切换到 Kimi

```powershell
python -m venv .venv
```

已有 `.venv` 时可跳过。

### 2. 安装并启动 Web 版

```powershell
# 安装后端依赖（生产/评审环境用锁文件；开发可用 requirements-web.txt）
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
# 只装 Web 运行依赖（不含 pytest 等）：
# .\.venv\Scripts\python.exe -m pip install -r requirements-web-lock.txt

# 安装前端依赖并构建
cd frontend
npm ci
npm run build
cd ..
```

启动：

```powershell
.\start.ps1 -ApiKey "你的 DeepSeek 密钥"
```

`start.ps1` 会自动选择 Python、检查依赖与前端产物，然后启动并打开浏览器。也可以先设环境变量再启动：

```powershell
$env:ANTHROPIC_API_KEY = "你的 DeepSeek 密钥"
.\start.ps1
```

常用参数：`-Port 8001`、`-Reload`（开发热重载）、`-NoBrowser`、`-CheckOnly`。

打开 <http://127.0.0.1:8000>。没有密钥也能启动查看已有记录，但不能开始模型对话。

也可以直接运行：

```powershell
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

### 3. 视频与语音依赖（可选）

```powershell
# 视频链接/音频处理（yt-dlp；B 站、本地视频/音频）
.\.venv\Scripts\python.exe -m pip install -r requirements-video.txt

# 本地语音转写（faster-whisper；按显卡情况选择 CPU/GPU 依赖）
# 详细说明见「语音转文字」一节
```

### 4. Docker（可选）

```bash
cp .env.example .env
# 编辑 .env，至少填入 ANTHROPIC_API_KEY；公网部署修改 WEB_ALLOWED_HOSTS
docker compose up --build
```

`.env.example` 默认 `APP_ENV=prod`，会关闭 `/docs`、`/redoc`、`/openapi.json`；本地调试设 `APP_ENV=dev`。数据保存在宿主机 `./.web-data/`。

### 5. 终端模式（可选）

Web 是主要入口；也保留命令行入口 `agent.py`，仅使用 CLI 时安装 `requirements.txt` 即可：

```powershell
.\.venv\Scripts\python.exe agent.py
.\.venv\Scripts\python.exe agent.py "请用工具计算 123 + 456"
```

## 使用说明

### 答辩复盘流程

1. 在首页选择「答辩」，填写称呼，上传或粘贴讲稿（可拖拽 Word / PPT / PDF / 文本）。
2. 系统生成摘要卡，逐条确认、驳回或改写 AI 对讲稿的理解。
3. 进入答辩室，回答评委式追问；每个问题锚定到具体陈述单元。
4. 结束并生成报告，查看四维评分、逐题证据、陈述单元覆盖率；可下载报告。
5. 从侧栏「历史」恢复历史场次，「成长画像」查看跨场次趋势。

### 求职面试流程

- **自由追问**：填写岗位、背景、压力档位和轮数，进入面试室；可以中断本轮、重试、结束后生成报告。
- **固定题目**：选择「固定题目 — 从题库按岗位抽题，不追问」，选择题量与岗位；系统立即从题库抽题并逐题记录答案，结束统一评分。
- 支持文字作答、语音输入（需安装语音依赖并启用）以及纯语音会话。

### 讲稿生成 PPT

1. 进入侧栏「生成 PPT」，粘贴讲稿或上传文件（可多文件合并）。
2. 生成大纲后逐页修改标题、要点、备注、版式；可开启 AI 配图或上传图片。
3. 逐页预览效果，确认后下载 `.pptx`；大纲会自动保存到「PPT 记录」。
4. 需要服务端 Node.js 与 `tools/deck/node_modules`（`cd tools/deck && npm install --omit=dev`）；预览在 Windows 上用本机 PowerPoint，Linux 上需 LibreOffice + poppler-utils。

### 视频转笔记

1. 进入侧栏「视频转笔记」，粘贴链接或上传本地视频/音频。
2. 多分 P 链接可填写范围（如 `1-200`）；B 站、抖音支持扫码登录保存 Cookie，也可上传 `cookies.txt` 或使用本机浏览器 Cookie。
3. 任务会在后台运行，可离开页面；返回后自动恢复任务列表；支持暂停、继续、取消、失败分集重试。
4. 有平台字幕时优先使用字幕（先检测哪些分集有字幕，有字幕的优先处理，需要语音转写的排最后）；无字幕走 Whisper。
5. 完成后按集查看/下载 Markdown；重复提交历史视频会给出提示。
6. 目前完整适配 B 站、YouTube、TikTok；抖音通过分享页解析 + 语音转写支持；Vimeo / TED / 通用站点走 yt-dlp 通用链路，平台访问受限时会提示原因，详见 [`documents/VIDEO_PLATFORMS.md`](documents/VIDEO_PLATFORMS.md)。

### 课程转笔记（实验）

侧栏「课程转笔记」用于中国大学 MOOC（icourse163）课程：输入课程学习页链接，按小节抓取文档并整理为笔记。需要登录 Cookie（支持上传 `cookies.txt` 或扫码登录），存在失败小节重试、暂停/取消等能力；该入口当前作为实验功能保留。

## 架构与目录

```text
React + TypeScript 页面（frontend/）
    │ HTTP：账号、场次、大纲、视频/课程任务、成长画像
    │ WebSocket：问答流式回复、进度、取消与重试
    ▼
FastAPI 接口（backend/app.py）
    ├── 答辩/面试服务（backend/service.py）── SQLite 场次快照与事件日志
    ├── PPT 大纲与渲染（backend/slides.py → tools/deck/build_deck.js）
    ├── 视频任务（backend/video_jobs.py + video_history.py + tools/video_to_notes.py）
    ├── 课程任务（backend/course_jobs.py + tools/icourse163_to_notes.py）
    └── Agent 适配层（backend/agent_adapter.py）：面试对话、摘要卡、PPT 大纲、配图提示词
```

| 路径 | 职责 |
| --- | --- |
| `backend/app.py` | FastAPI 路由、鉴权中间件、限流、静态页面托管 |
| `backend/service.py` | 场次创建、轮次状态、固定题目流程、取消与重试 |
| `backend/sessions.py` | SQLite 存储、事件日志、配额与 PPT 使用记录 |
| `backend/agent_adapter.py` | 连接 Agent 运行时，整理上下文、摘要卡、PPT 大纲与评分 |
| `backend/slides.py` | PPT 大纲校验、主题、渲染与逐页预览 |
| `backend/video_jobs.py` / `backend/video_history.py` | 视频转笔记任务管理、分集持久化、URL 历史 |
| `backend/course_jobs.py` | 课程转笔记任务管理 |
| `backend/whisper_asr.py` | 本地 faster-whisper 语音识别与术语提示 |
| `backend/auth.py` / `backend/participants.py` | 账号、邀请码与管理员权限 |
| `frontend/src/App.tsx` | 首页设置、答辩/面试对话、历史与导航 |
| `frontend/src/components/` | 报告、摘要卡、PPT 大纲/预览/记录、视频转笔记、课程转笔记、成长画像、登录等页面 |
| `interview/bank.py` | 加载 `interview/data/*.json` 题库并检索 / 抽固定题 |
| `interview/scoring.py` | 证据校验、问答切分、评分报告 workflow |
| `interview/records.py` | 面试记录存档与历史列表 |
| `tools/video_to_notes.py` / `tools/video_platforms.py` | 视频链接/本地视频 → 字幕或 Whisper → Markdown 笔记；平台适配、播放列表与字幕轨道选择 |
| `tools/icourse163_to_notes.py` | 中国大学 MOOC 课程文档 → 笔记 |
| `tools/generate_questions_from_docs.py` | 固定流程：课程笔记 → 切块 → 出题 → 去重过滤 → 题库 JSON |
| `tools/deck/build_deck.js` / `themes.js` | pptxgenjs 原生 PPT 渲染器与主题定义 |
| `agent.py` / `runtime/` | Agent 运行时、工具、工作流、任务与会话能力（Web 与 CLI 共用配置） |
| `skills/` | 面试官、代码审查与接口使用技能 |
| `tests/` | 离线测试、真实 API 冒烟测试与 E2E |
| `documents/` | 开发台账、部署说明、Web 协议与历史进度记录 |
| `android/` | Android 原生练习端（Kotlin + Compose） |

## 数据与配置

### 数据位置

| 数据 | 位置 |
| --- | --- |
| Web 场次、报告、配额 | `.web-data/interviews.sqlite3` |
| 账号与登录 | `.web-data/auth.json`、`.web-data/auth_secret` |
| 邀请码参与者 | `.web-data/participants.sqlite3` |
| 视频任务元数据 / 笔记 / 历史 | `.web-data/video-jobs-meta/`、`.web-data/video-notes/`、`.web-data/video-history.json` |
| 课程任务 / 笔记 | `.web-data/course-jobs-meta/`、`.web-data/course-notes/` |
| PPT 大纲记录与配图资产 | `.web-data/` 下对应数据目录 |
| CLI 会话 | `.sessions/latest.json`、`.interviews/` |

运行数据、虚拟环境、前端依赖和构建产物均在 `.gitignore` 中。备份 Web 数据时可停止服务后复制 `.web-data/`；运行中备份使用 SQLite 在线备份。

### 常用配置

| 配置 | 作用 |
| --- | --- |
| `APP_ENV` | `prod` 关闭 `/docs`、`/redoc`、`/openapi.json`；默认开发模式保留 Swagger |
| `PROVIDER` | 模型提供商：`deepseek`（默认）、`kimi`、`custom`（Ollama / 兼容代理） |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` | 模型密钥；后者优先作为 Bearer token |
| `MODEL` / `AUX_MODEL` | 主模型与辅助模型请求名 |
| `ANTHROPIC_BASE_URL` | `PROVIDER=custom` 时的接口地址（如 `http://localhost:11434`） |
| `WEB_ALLOWED_ORIGINS` / `WEB_ALLOWED_HOSTS` | Web 允许来源与 Host；公网部署必须配置 |
| `AUTH_SECRET` / `AUTH_TTL_DAYS` | 登录 cookie 密钥（默认自动生成 `.web-data/auth_secret`）与有效期（默认 7 天） |
| `ADMIN_USERS` | 可查看全部场次的账号，逗号分隔 |
| `DAILY_REPORT_LIMIT` / `DAILY_SLIDES_LIMIT` | 每个账号每日报告 / PPT 生成配额，默认 10 |
| `TURN_MAX_CONCURRENT` / `REPORT_MAX_CONCURRENT` / `TRANSCRIBE_MAX_CONCURRENT` | 问答 / 报告 / 转写并发闸门 |
| `WEB_LLM_TIMEOUT` / `WEB_LLM_RETRIES` | Web 模型调用超时与重试（报告生成是分钟级，不建议调小） |
| `WEB_SPEECH` | 设 `off` 关闭语音转文字（装了依赖但不想用时） |
| `WHISPER_MODEL` / `WHISPER_DEVICE` / `WHISPER_PROMPT` | 语音模型、设备与领域术语提示 |
| `IMAGE_PROVIDER` / `IMAGE_API_KEY` / `IMAGE_MODEL` | PPT AI 配图服务（支持火山智能视觉 `volc_visual` 等） |
| `RATE_LIMIT_PER_MINUTE` / `RATE_LIMIT_SESSION_PER_HOUR` | API 限流 |
| `PROMPT_CACHE` / `THINKING` / `LOCAL_MODEL` | 本地模型兼容开关（关闭缓存/思考、缩短历史） |
| `VIDEO_PROXY` / `YTDLP_PROXY` | 访问 YouTube / TikTok 等新平台时使用的代理（B 站不走代理） |
| `YTDLP_JS_RUNTIME` | yt-dlp 使用的 JS 运行时（默认 `node`，也可设 `deno`/`bun`/`quickjs`） |
| `YTDLP_POT_SERVER_HOME` | 可选：YouTube 字幕 PO Token provider（bgutil）的 server 目录；不设时自动尝试仓库同级 `../bgutil-ytdlp-pot-provider/server` 或插件默认目录 |
| `VIDEO_NOTES_MODE` | 视频笔记摘要模式：`api`（默认，调用模型）/ `extract`（本地摘录）/ `qwen`（本地 llama.cpp 摘要） |

账号与邀请码管理：

```bash
# 创建账号（交互输入密码）
.venv/bin/python -m backend.auth add admin
.venv/bin/python -m backend.auth list

# 批量生成/撤销邀请码
.venv/bin/python -m backend.participants create --count 20 --channel campus
.venv/bin/python -m backend.participants list
.venv/bin/python -m backend.participants revoke <邀请码>
```

> 没有 `.web-data/auth.json` 时默认不启用登录，适合本地单用户；公网部署请配置账号、`WEB_ALLOWED_HOSTS` 与 HTTPS。

## 开发与测试

### 前后端开发

```powershell
# 终端 1：后端热重载
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload

# 终端 2：前端
cd frontend
npm run dev
```

访问 <http://127.0.0.1:5173>，Vite 会代理 `/api` 与 WebSocket 到后端 8000 端口。

### 验证命令

```powershell
# 完整测试（需安装 Web 与开发依赖；默认离线，不消耗真实密钥）
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest

# 真实 API 冒烟（会消耗模型 token）
.\.venv\Scripts\python.exe -m pytest -m slow

# 前端类型检查、测试与构建
cd frontend
npm run build
npm test
npm run lint
```

锁文件由 `python tools/lock_requirements.py` 从验证过的环境生成；升级依赖后重新生成并跑测试。浏览器冒烟测试（Playwright）可用 `pytest tests/e2e -m e2e -o addopts=""` 单独执行。

### 出题流水线

将 `视频转写内容` 下的 Markdown 课程笔记批量整理为题库候选 JSON：

```powershell
# 仅统计文件/分集/知识块，不调用模型
python tools/generate_questions_from_docs.py --input "D:/刘宇童/2026软件创新大赛/视频转写内容" --dry-run

# 按岗位生成题目（默认 2000 字/块、每块最多 10 题，自动去重与质量过滤）
python tools/generate_questions_from_docs.py --input "D:/刘宇童/2026软件创新大赛/视频转写内容/PHP" \
  --role auto --count 500 --output interview/data/php_video_docs.json
```

支持目录自动映射岗位（iOS / Android / 产品经理 / 算法工程师 / AI Agent / 数据工程师 / PHP / DevOps / Node.js 等）；对已入库文件重跑可用 `--ignore-source-prefix` 忽略旧来源去重。

## 题库与来源

当前题库 **15,788 道题**，按岗位分布：前端工程师 6160、Android 工程师 1312、数据工程师 1152、AI Agent 开发 815、算法工程师 777、AI 应用开发 748、PHP 工程师 705、iOS 工程师 691、DevOps 工程师 659、Node.js 工程师 619、产品经理 587、AI/ML Engineer 576、Data Scientist 495、后端开发工程师 492。

来源分三类，完整清单、每批题数与版权声明见 [`interview/data/ROLE_BANKS_SOURCE.md`](interview/data/ROLE_BANKS_SOURCE.md)：

- 公开题库仓库（MIT / Apache-2.0 / Unlicense / CC0-1.0，共 20 个仓库/数据集，只导入题目、不复制答案）；
- 明确 MIT 许可的知识文档生成题（数据处理、大模型、PHP 笔记）；
- 用户提供的 B 站课程转写笔记，经固定流水线生成的原创题目（9 个方向，每方向 500 题，共 4500 题；不照抄课程原句）。

主要公开来源包括：`haizlin/fe-interview`、`InterviewForge_GenDS`、`guocong-bincai/ai-interview-guide`、`lf2021/Front-End-Interview`、`lengyue1024/BAT_interviews`、`FEGuideTeam/FEGuide`、`bcefghj/ai-agent-interview-guide`、`bcefghj/learn-nanobot`、`aceliuchanghong/FAQ_Of_LLM_Interview`、`YaxeZhang/Just-Code`、`yongxinz/backend-interview`、`JsonChao/Awesome-Android-Interview`、`stormzhang/android-interview-questions-cn`、`amitshekhariitbhu/android-interview-questions`、`dashvlas/awesome-ios-interview`、`chassing/linux-sysadmin-interview-questions`、`landedjobs/ai-pm-interview-prep`、`SepidehHosseinian/MLOPs-Interview-Questions`、`colinlet/PHP-Interview-QA`、`Gauthamjm007/Backend-NodeJS-Golang-Interview_QA`。

题库检索在面试时建议带 `role` 过滤，避免某岗位题目淹没其他岗位；英文题库的 `level` 字段与中文题库不一致，检索时注意按题库语言选择关键词。

## 文档与许可

- [开发台账](documents/LEDGER.md)：按批次记录每次功能迭代、验证结果与待办
- [部署说明](documents/DEPLOYMENT.md)：服务器安装、账号、HTTPS（Cloudflare Tunnel / nginx）与上线检查
- [Web 前端说明](documents/WEB_FRONTEND.md)：文件修改清单、实时协议、语音接口与验证记录
- [试用与数据收集说明](documents/TRIAL.md)
- [YouTube / TikTok 视频转笔记开发指南](documents/VIDEO_PLATFORMS.md)
- [PPT 只读质检原型说明](documents/PPT_AUDIT.md)
- [杨哲评审说明](documents/YANGZHE_REVIEW.md)
- [题库来源与版权清单](interview/data/ROLE_BANKS_SOURCE.md)
- [面试官技能](skills/mock-interviewer/SKILL.md)：面试行为与评分约束

本项目代码采用 [MIT License](LICENSE)。题库中公开来源题目按各自原许可证保留署名（MIT / Apache-2.0 / Unlicense / CC0-1.0），课程笔记生成题仅作为本地学习题库使用，不复制课程原文答案；详见 `interview/data/ROLE_BANKS_SOURCE.md`。
