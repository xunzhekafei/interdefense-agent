# YouTube 与 TikTok 视频转笔记开发指南

在仓库根目录运行下文的命令。优先使用发布方或平台提供的字幕，缺少可用字幕时才下载音频并在本机转写。访问受限时应展示原因，避免把权限错误误判成无字幕。

## 1. 最小可用配置

已有项目环境可以直接执行测试。新环境先安装 Web 与视频依赖。下面使用 PowerShell，示例将输出写到仓库外。

```powershell
python -m pip install -r requirements-web.txt -r requirements-video.txt
$env:VIDEO_NOTES_MODE = "extract"
python tools/video_to_notes.py "https://www.tiktok.com/t/ZTMJFKMno/" --language en --output ../notes.md
```

这条公开短链可能失效。也可替换为允许处理的作者长链。使用 `extract` 只生成带时间点的原文摘录，适合验证抓取结果。真实访问需要网络。默认模式为 `api`，如需全程使用本机模型，请在启动服务前显式设置模式。

- 语音识别可使用 `python -m pip install "faster-whisper>=1.2,<2"`。设置 `WHISPER_DEVICE=cpu` 和 `WHISPER_MODEL` 为本地模型目录或模型名。后者首次使用可能下载权重。已准备好目录时可设置 `HF_HUB_OFFLINE=1`。
- 本机中文摘要使用 `VIDEO_NOTES_MODE=qwen`。将 `VIDEO_LLAMA_EXE` 和 `VIDEO_QWEN_MODEL` 分别设为 llama-completion 可执行文件与 Qwen3 GGUF 的绝对路径。`VIDEO_LLAMA_DEVICE` 选填，按本机设备配置。每段推理超时 180 秒。执行失败或输出缺少中文时该段回退原文摘录，不切到付费接口。
- 本次本地验证组合为 Python 3.11.18、yt-dlp 2026.12.12、yt-dlp-ejs 0.9.0、Node 24.19.0、faster-whisper 1.2.1、Whisper tiny、Qwen3-4B-Q4_K_M 与 llama.cpp b8119。以上是测试环境，项目依赖中的较早版本未全部验证。尤其应在升级 yt-dlp 后复测 TikTok 字幕来源保留逻辑。
- YouTube 默认使用 Node。可用 `YTDLP_JS_RUNTIME` 指定 node、deno、bun、quickjs，或使用 `node:可执行文件路径`。仅新平台读取 `VIDEO_PROXY`，其次为 `YTDLP_PROXY`。不要把代理值写入代码或测试日志。

## 2. 代码入口与数据流

| 入口 | 行为 |
| --- | --- |
| [平台适配](../tools/video_platforms.py) | detect_platform 按主机名识别。validate_url 校验链接与分集模式。resolve_episodes 返回按请求顺序排列的 index、title、url。probe_subtitle 只读取元数据。download_subtitle 返回时间单位为秒的 segments。 |
| [笔记生成](../tools/video_to_notes.py) | process_video 调用单条或分集处理，按字幕、音频、转写、摘要阶段报告进度，输出 Markdown。可用 --transcript-output 单独保存原文。 |
| [历史标识](../backend/video_history.py) | canonical_key 统一 YouTube 视频 ID、列表 ID 与有序范围，以及 TikTok 长链的数字 ID。 |
| [任务管理](../backend/video_jobs.py) | YouTube 和 TikTok 按用户、视频或有序选集、语言与 force_asr 复用排队中、运行中、暂停及已完成的任务。查重与登记在同一把锁内执行。解析和推理在线程池运行。 |
| [HTTP](../backend/app.py) · [网页](../frontend/src/components/VideoNotesView.tsx) | 表单提交、轮询、历史、失败集回填、复制与下载。前端编辑只影响当前页面的复制和下载，不会覆盖后台文件。 |

### 字幕选择

- 排除 live_chat、评论、明确的机器翻译轨和不支持的格式。优先人工字幕，其次在同类别中优先原始轨道、已知来源和音轨语言，再按语言与格式排序。支持 json3、VTT、SRT 和部分 JSON 字幕。
- TikTok 按平台 Source 字段识别 LC 人工、ASR 自动、MT 过滤。无充分证据时保留 unknown 或空值。工具在单个 yt-dlp 实例中补回可能丢失的 Source，不修改系统安装的库。
- 用户选的 `language` 用于语音识别，无法强制平台提供该语言的字幕。单集读取 `metadata.kind/lang/key/translated`，分集读取 `episodes[].metadata`。`summary_mode` 在本地模式下为 qwen、extract 或 mixed。时间点取自原文，模型摘要仍需复核。
- 自动字幕为空时使用 Whisper。显式 `force_asr=true` 直接走音频流程。遇到真人验证、限流、私有或受保护内容时检查错误提示，避免盲目重试。
- YouTube 2026 年起部分字幕轨道需要 PO Token：若当前环境没有配置 PO Token provider，yt-dlp 会丢弃字幕轨道，任务会按“无可用字幕”回退 Whisper。此时需要在环境中安装/运行 `bgutil-ytdlp-pot-provider` 等 provider，或用带有效登录态的方式重试；不能把这种情况当成视频没有字幕。
  - 可选配置：`pip install bgutil-ytdlp-pot-provider==2.0.2`，并按该插件文档克隆/构建 `server`（Node >= 22，`npm ci && npx tsc`）。脚本模式默认从 `%USERPROFILE%\bgutil-ytdlp-pot-provider\server` 加载；放在其他目录时设置 `YTDLP_POT_SERVER_HOME`。本项目也会自动探测仓库同级目录 `../bgutil-ytdlp-pot-provider/server`（需已构建 `build/main.js`）。
- 抖音链接支持标准视频页 `https://www.douyin.com/video/<id>` 以及带 `modal_id=<id>` 的页面（会自动归一成标准视频页）；抖音通过 `www.iesdouyin.com/share/video/<id>/` 的 SSR 数据解析视频信息与播放地址（不依赖 yt-dlp 的 web detail 签名接口），再下载媒体走 Whisper 转写；公开视频通常无需 Cookie，扫码登录/Cookie 作为可选能力保留。

### 可选的课程发布方字幕

默认关闭。仅在无浏览器来源和 Cookie、YouTube 提示真人验证且视频 ID 已登记时，才会核对 MIT OCW 公开课程页及对应 VTT。用 `VIDEO_OCW_CATALOG` 指向本地 UTF-8 JSON 文件。例如下列条目对应一段课程练习。

```json
{
  "Y6J8I056Ffw": {
    "title": "Shell vs. Editor",
    "page": "https://ocw.mit.edu/courses/6-0001-introduction-to-computer-science-and-programming-in-python-fall-2016/pages/in-class-questions-and-video-solutions/lecture-1-video-solutions/"
  }
}
```

结果标注 `kind=publisher` 和 `caption_source`。探测时长为 0，下载后使用字幕结束时间估计。此结果应单列，不能计为 YouTube 原生字幕直连通过。

## 3. 表单与接口

| 方法与路径 | 约定 |
| --- | --- |
| POST /api/video-jobs | multipart 表单。url 与 file 二选一，language 为 zh、en 或 auto，另可传 parts、force_asr、repeat。返回任务对象。复用已有任务时 duplicate 为 true。 |
| GET /api/video-jobs/{id} | status、stage、message、error、notes、source_url、metadata、episodes、failed 等。找不到任务返回 404。 |
| GET /api/video-jobs | 默认返回 `{"jobs": [...]}`，最近 20 项，可用 limit 调整。页面优先恢复进行中的任务。 |
| GET /api/video-jobs?scope=platforms | 返回当前身份最近 30 条 YouTube 或 TikTok 记录的数组，不含正文。 |
| GET /api/video-history?url=… | 查询链接历史。B 站按 BV 号提示，YouTube 视频和列表分别匹配。 |
| GET /api/video-jobs/{id}/episodes | 批量读取分集正文。单集可用 `/episodes/{part}`。分集编号 part 与 index 相同。 |
| POST /api/video-jobs/{id}/retry-failed | 用原链接、语言和转写方式新建任务，仅处理失败集。单次上传的 Cookie 不会被保留，需重新上传时请用页面回填。 |
| POST /api/video-jobs/{id}/pause、resume、cancel | 在任务 ID 后选择对应操作。暂停或取消后仍可查看已完成分集。 |
| DELETE /api/video-jobs/{id} | 只删除本身份已结束任务及对应笔记。进行中返回 409，记录不存在或不属于当前用户返回 404。 |

- YouTube 纯列表必须填范围，如 `2-3`、`2,4-5`。watch 链接带 list 而范围留空时只处理当前集。编号从 1 开始，按输入顺序去重，最多 500 集。列表缺项且其余条目缺少索引时拒绝猜测集号。部分失败会保留成功结果与失败集号，重试会产生新笔记。所有分集失败时返回首个错误。
- TikTok 仅支持单条和分享短链。短链成功后登记视频 ID，后续同设置的作者长链可复用。首次遇到的不同短链在解析前无法保证命中。需要重新生成时显式传 `repeat=true`。
- 本地服务未开启鉴权时，匿名访问共享同一身份。服务重启会从磁盘恢复保留期内已结束的任务及笔记，不续跑中断的进程。删除任务同时删除对应正文、分集文件、元数据和仍指向本任务的历史条目。
- 网页每次查询结束后等待 2.5 秒再轮询，连续 3 次失败停止查询并保留任务 ID，后台不会因此取消。刷新页面时先查找活跃任务，再尝试上次在本机打开的任务。
- 抖音可在视频页使用「扫码登录抖音」按钮保存 `.web-data/video-cookies/douyin.txt`，B 站对应 `.web-data/video-cookies/bilibili.txt`；两者也可通过 cookies.txt 上传或浏览器 Cookie 提供。
- 凭据优先级为单次上传的 cookies_file、明确选择的 cookies_from_browser、服务数据目录下 video-cookies 中的同平台文件。单次工作目录会清理，服务默认文件跨任务共享，请勿在多人环境放置个人凭据。新平台历史和笔记来源仅保留重开视频必需的链接信息。

## 4. 回归与验收

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests/test_video_history.py tests/test_video_notes.py tests/test_video_jobs.py tests/test_video_platforms.py -ra
python -m ruff check backend tests tools settings.py interview_spec.py cron_utils.py
Push-Location frontend
npm ci
npm test
npm run lint
npm run build
Pop-Location
git diff --check
git status --short --untracked-files=all
```

已有前端依赖时可以跳过 npm ci。离线测试包括 B 站分 P 与上传回归、字幕排序、翻译轨过滤、分集错误、并发、去重、身份隔离、公开链接导出与本机摘要回退。详见[平台用例](../tests/test_video_platforms.py)。缺少 yt-dlp 时部分用例会跳过，请核对测试摘要。

线上样例建议分别检查原生字幕、无字幕转写、短链跳转和播放列表，记录视频 ID、语言、来源、耗时与失败原因。检查回读内容与下载文件，随后只清理测试创建的记录。将平台访问、程序执行和内容准确性分开判定。严禁把真实凭据、模型权重、用户历史、下载媒体与签名字幕链接放进提交。
