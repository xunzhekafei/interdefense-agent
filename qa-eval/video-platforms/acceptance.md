# YouTube 与 TikTok 视频转笔记 · 独立验收

2027-01-01　｜　interdefense-agent 2385820　｜　[总览](../README.md)

**YouTube 部分通过，TikTok 暂缓签收。** 在同一次真实播放列表任务中，第 2、3 集均通过 YouTube 英文人工字幕生成了带时间点的摘录笔记。匿名直连表现不稳定，不能承诺所有单条视频可用。TikTok 分享短链和长链均未取得足以核对的字幕或音频。以下是本次独立运行记录，未沿用开发者的成功次数。

## 1. 环境与边界

- 在独立副本中测试 `main` 的 `2385820` 版本。该版本包含 `5e0588b` 及后续平台更新。
- Windows、Python 3.14.6、Node 24.24.0、yt-dlp 2026.12.12、yt-dlp-ejs 0.9.0、faster-whisper 1.2.1、Whisper tiny CPU、Edge 159。环境与启动前提见[固定题报告](../fixed-practice/report.md)。
- 匿名公开访问，未提供个人 Cookie、未配置额外 PO Token 服务、未启用 MIT 发布方字幕替代。原生人工字幕的结论来自分集元数据及正文回读。采用 extract 模式验证字幕处理与笔记落地，不评价模型摘要质量。
- 网页、HTTP 任务接口和仓库公开的元数据探测入口分别测试。各行耗时为本次独立观测，任务耗时包括客户端轮询等待。部分任务运行中重复提交验证去重。首次高频轮询触发本地 429，后续按 2.5 秒间隔及 Retry-After 提示复核。同一视频以不同方式访问可能返回不同结果。

在已装好前后端依赖并构建前端的独立副本根目录运行以下命令。WHISPER_MODEL 指向已获授权的本地模型目录。网页选择视频转笔记，或在第二个终端提交示例任务。

```powershell
$env:VIDEO_NOTES_MODE = 'extract'
$env:WHISPER_DEVICE = 'cpu'
$env:WEB_ALLOWED_ORIGINS = 'http://127.0.0.1:8102'
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8102
```

```powershell
$base = 'http://127.0.0.1:8102/api/video-jobs'
$body = @{
  url = 'https://www.youtube.com/playlist?list=PLUl4u3cNGP63WbdFxL8giv4yhgdMGaZNA'
  parts = '2-3'
  language = 'en'
}
$job = Invoke-RestMethod -Uri $base -Method Post -Body $body
Invoke-RestMethod -Uri "$base/$($job.id)"
```

## 2. 真实链接与实测结果

| 编号与样本 | 操作及耗时 | 实际结果 | 判定与证据 |
|---|---|---|---|
| V01 [MIT 播放列表](https://www.youtube.com/playlist?list=PLUl4u3cNGP63WbdFxL8giv4yhgdMGaZNA) | 指定 2,4-5，0.92 秒 | 顺序返回 2、4、5，分别为 Shell vs. Editor、Bindings、2. Branching and Iteration | [通过](../evidence/PL.json) |
| V02 同一列表 | 不填范围 | HTTP 400，中文提示指定范围，如 1-3 | [通过](../evidence/PL.json) |
| V03 同一列表 [第 2 集](https://www.youtube.com/watch?v=Y6J8I056Ffw) 与 [第 3 集](https://www.youtube.com/watch?v=F-_PKUUM-qY) | 范围 2-3，英语，任务 9.90 秒 | 2/2 成功，共 176 秒，合并笔记 1,843 字符，均 manual、en、translated=false | [人工字幕路径通过](../evidence/playback.json) |
| V04 [第 2 集单链接](https://www.youtube.com/watch?v=Y6J8I056Ffw) | 探测 2.17 秒，独立提交 2.40 秒 | 探测要求真人验证，任务返回通用中文失败提示。同 ID 后续以列表方式成功 | [单条受阻](../evidence/YT1.json) |
| V05 [第 3 集单链接](https://www.youtube.com/watch?v=F-_PKUUM-qY) | 单条探测 1.85 秒 | 要求真人验证，和播放列表结果不一致 | [受阻](../evidence/more-probes.json) |
| V06 [编程课样本](https://www.youtube.com/watch?v=_uQrJ0TkZlc) | 首次探测 4.32 秒，后一次 4.02 秒 | 首次识别人工英文字幕，复核遇真人验证。未提交长视频任务 | [首次探测](../evidence/more-probes.json) · [复核受阻](../evidence/probe-metadata.json) |
| V07 [短视频样本](https://www.youtube.com/watch?v=jNQXAC9IVRw) | 首次探测 4.35 秒，任务遇本地 429。后一次探测 3.84 秒 | 首次出现人工英文轨，后一次要求真人验证。未核验成品 | [受阻，两次记录](../evidence/YT3.json) |
| V08 TikTok 分享短链（已隐去地址） | 探测 13.34 秒，任务 7.65 秒 | 中文提示视频不存在、已下架或链接不受支持。无法确认实际 ID、语言和字幕来源 | [受阻](../evidence/TT1.json) |
| V09 [TikTok NASA 长链](https://www.tiktok.com/@nasa/video/7715524278552235278) | 探测 1.23 秒，任务 1.78 秒 | 平台拒绝访问。尚未进入可核实的无字幕或 Whisper 流程 | [受阻](../evidence/TT2.json) |
| V10 本地 13 秒合成语音 | 上传 WAV，任务 2.54 秒 | Whisper 生成 178 字符、带 3 个时间标记的摘录。读取一致，删除 200，重读 404，历史消失 | [本地路径通过](../evidence/LOCAL.json) |

另以 [候选一](https://www.youtube.com/watch?v=YYXdXT2l-Gg)、[候选二](https://www.youtube.com/watch?v=rfscVS0vtbw)、[候选三](https://www.youtube.com/watch?v=kqtD5dpn9C8)、[候选四](https://www.youtube.com/watch?v=Z1Yd7upQsXY) 探测不同字幕来源，分别耗时 1.74、3.98、1.88、2.63 秒，均遇真人验证。它们的实际字幕类型未知。详见[第一份记录](../evidence/YT2.json)、[补充记录](../evidence/more-probes.json)、[探测日志](../evidence/probe-only.json)。本次未能确认仅自动字幕或确实无字幕的在线样本，均记阻塞。

## 3. 逐集内容和任务生命周期

| 集号 | 来源及内容抽核 | 正文回读 |
|---|---|---|
| 2 · Shell vs. Editor | 平台人工英语轨，时长 80 秒。00:22 的内容讨论编辑器运行类型与打印表达式时的输出，与该集主题相符 | 976 字符，7 个带时间标记的摘录，末处 01:14 |
| 3 · Python vs. Math | 平台人工英语轨，时长 96 秒。00:30 的内容说明可在课程使用的开发环境中验证表达式 | 881 字符，6 个带时间标记的摘录，末处 01:17 |

逐集正文和合并笔记使用不同标题及来源信息。逐集长度不直接求和。回读核对包括题名、语言、是否翻译、时间点顺序、主题抽查和正文摘要值，没有逐秒听写校对。未打包外站完整字幕或媒体。

| 验收点 | 实测 | 结论 |
|---|---|---|
| 运行中和完成后重复提交 | 同设置重复提交命中同一任务。首次完成后查询遇本地 429，等待后再次检测，duplicate=true、任务 ID 相同，正文摘要值不变 | [通过](../evidence/playback.json) |
| 历史提示和页面刷新 | 网页填入链接后提示已完成 2/2 集。再提交打开原任务。刷新后返回视频页，仍有两集标题和 881 字符的分集正文 | [截图](../evidence/duplicate.png) · [通过](../evidence/video-ui.json) |
| 已完成任务删除 | 在本次新建的音频任务上验证成功，未删除其他任务 | [本地通过](../evidence/LOCAL.json) |
| 失败集重试 | 无失败的任务请求重试返回 400 并提示无需重试。确有部分失败并成功重试只在仓库替身测试验证 | [空重试通过](../evidence/playback.json)，在线部分失败待测 |
| 只探测不提前保存媒体 | 两次单独探测在空目录记录媒体扩展名文件打开次数和遗留文件数，均为 0，但两次都遭遇真人验证。正常路径另有离线验证 | [探测一](../evidence/probe-only.json) · [探测二](../evidence/probe-metadata.json)。不足以证明所有在线路径均无媒体流量 |
| 自动字幕、翻译过滤、语言码 | 已运行仓库 test_youtube_single_original、test_tiktok_source 三组语言码和 test_no_caption_fallback 等模拟用例 | [离线通过](../evidence/suite.json)，在线仍阻塞 |

## 4. 问题与复测交接

**V-B01 · 中等 · YouTube 单条失败提示缺少可操作原因。** 选择 MIT 第 2 集，分别执行字幕探测和一次匿名转笔记。探测明确提示真人验证，另一笔任务仅建议检查链接、权限及工具版本。两次为独立网络请求，不能断言底层异常完全相同。建议在可控环境用同一限制响应检查用户文案是否保留具体原因，避免将受限误报为无字幕。[实测提示](../evidence/YT1.json)

**V-R01 · 高影响外部阻塞 · TikTok 两条样例未能验收。** 使用获准测试的新分享短链和 V09 长链分别提交，语言选英文，不强制转写。预期先核对短链内容与作者长链是否一致，再分别核验有字幕和无字幕路径。本次两个任务均在获取内容前失败，没有依据判断链接是否过期或适配器是否有缺陷。请提供仍公开且获准处理的样例，复测原轨与 MT 翻译轨并存、语言码、短链去重和无字幕自动转写。

**V-R02 · 高影响外部阻塞 · YouTube 仅自动字幕与无字幕路径。** 请提供已确认字幕状态的两条短样本，在团队可以正常访问的测试环境复查。记录人工或自动轨、语言、是否翻译、转写与时长。无法获取轨道时先记录限制原因，不能直接判为视频无字幕。

**复测建议** 先留存这两集成功笔记的输出记录作为对照。再补真实的部分失败分集、只重试失败集以及新平台任务删除。最后由负责人根据补测决定平台能否开放。本次没有变更服务器、共享文件、默认限额或团队凭据。
