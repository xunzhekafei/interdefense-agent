# 固定题目练习 · 逐项测试用例

**46 项中通过 34 项，失败 11 项，阻塞 1 项。** 15 类按任务规划第 6.2 节排列，拆成可独立判断的操作。状态按本次实际观察判定。失败用例后的编号对应[缺陷清单](bugs.md)，其中含本机模型和题库问题。视频结果另列于[平台验收](../video-platforms/acceptance.md)。

前置条件与版本见[测试报告](report.md)。固定题默认使用求职面试、目标岗位和文字作答。编号 F08 的配额与并发使用隔离实例和可控评分替身，F10 为临时测试身份。其余用例中的模型报告由本机 Qwen3-4B 生成。判断“通过”只覆盖该行预期。

| 编号 | 操作 | 预期 | 实测 | 判定 | 证据 |
|---|---|---|---|---|---|
| F01 | 重启隔离服务，读取 25 个 JSON 并对照岗位接口 | 题量相符、无空岗重名、降序 | 14 岗 15,788 条，逐岗吻合，9 个指定岗位相符 | 通过 | [bank](../evidence/bank.json) |
| F02a | 从求职面试切到固定模式，再切回自由 | 动态岗位显示题量，默认第一个 | 自由列表 13 项，固定列表 14 项，默认前端工程师 6,160 题 | 通过 | [ui-text](../evidence/ui-text.json) · [截图 form](../evidence/form.png) |
| F02b | 依次选 PHP、切回自由、切固定再选 Node.js | 新场次不残留前一岗位的题 | 新会话为 Node.js 工程师，首题与本场抽样一致 | 通过 | [ui-text](../evidence/ui-text.json) · [截图 mic](../evidence/mic.png) |
| F03a | 创建 1、10、50 题场次 | 返回 201，题量足且题干唯一 | 三次分别返回 1、10、50 个不同题干，全部来自目标岗位 | 通过 | [boundary](../evidence/boundary.json) |
| F03b | 用 0、51 创建 | 拒绝越界 | 两次 422，返回上下界约束，原始校验信息为英文 | 通过 | [boundary](../evidence/boundary.json) |
| F03c | 创建不存在的岗位 | 中文拒绝，不能进入空场次 | 400，提示换一个岗位 | 通过 | [boundary](../evidence/boundary.json) |
| F03d | 临时样本 3 条含一对重复，请求 10 题 | 返回可用唯一题，不重复或越界 | 实际分配 2 题。列表显示原始 3 条，建议显示去重后数量 | 通过 | [few](../evidence/few.json) |
| F04a | 连接后发送 start，检查首题和后续顺序 | 立即呈现本场题库首题 | 11.58 毫秒出现首题，之后的 49 道与抽样顺序相符 | 通过 | [invalid](../evidence/invalid.json) · [long](../evidence/long.json) |
| F04b | 用计数替身观察固定题开场及回答 | 评分前不调用模型出题或追问 | 结束前调用列表为空，评分时才出现 report | 通过 | [quota](../evidence/quota.json) |
| F05a | 按顺序正常答题，刷新前后核对消息 | 一答一题，进度正确 | 网页答 2 题有 5 条消息，答满显示完成，50 题另逐项比对 | 通过 | [ui-text](../evidence/ui-text.json) · [截图 done](../evidence/done.png) · [long](../evidence/long.json) |
| F05b | 首题提交空白 | 拒绝且进度不变 | 返回字数约束，仍 1 条消息 | 通过 | [invalid](../evidence/invalid.json) |
| F05c | 复制原题提交 | 识别误触 | 提示回答与题目相同，仍 1 条消息 | 通过 | [invalid](../evidence/invalid.json) |
| F05d | 仅答“你好” | 拒绝问候 | 提示需直接回答，仍 1 条消息 | 通过 | [invalid](../evidence/invalid.json) |
| F05e | 网页答满 5 题再发一次，接口以 1 题交叉验证 | 答满后禁止新增答案 | 网页保存 6 答，接口 1 题存 2 答 | 失败 B01 | [截图 extra](../evidence/extra.png) · [extra](../evidence/extra.json) · [ui-text](../evidence/ui-text.json) |
| F05f | 原 request_id 重发同一回答 | 不重复写入 | 累计只保留 1 答，不等同于换新请求号的超答 | 通过 | [quota](../evidence/quota.json) |
| F06a | 纯语音模式打开固定首题，观测语音接口和消息 | 系统朗读当前题 | 5.2 秒内未调用 speak，首题只有快照，没有 reply.completed | 失败 B03 | [ui-voice](../evidence/ui-voice.json) · [截图 voice](../evidence/voice.png) |
| F06b | 网页拒绝麦克风权限 | 清楚告知恢复方式 | 提示到站点设置允许麦克风 | 通过 | [截图 mic](../evidence/mic.png) · [ui-text](../evidence/ui-text.json) |
| F06c | 以模拟麦克风送入本地 WAV，录音后提交 | 转写可提交，下一题出现 | 录音至答案全链路通过，输入标记为 voice。识别有同音错字 | 通过 | [media](../evidence/media.json) · [截图 media](../evidence/media.png) · [voice](../evidence/voice.json) |
| F07a | 首题不答直接结束 | 拒绝且保存状态 | 提示至少回答一次，消息数不变 | 通过 | [invalid](../evidence/invalid.json) |
| F07b | 10 题只答 1 题结束，读取报告及导出 | 只评价已答题，允许导出 | 逐题对应、证据核验为真，少于 3 题未给总分。JSON、Markdown、PDF 均 200 | 通过 | [score-part](../evidence/score-part.json) |
| F07c | 1 题答完查看提示，匿名首次评分错误后重试 | 保留问答，重试可出反馈 | 首次输出缺字段，重试 8.28 秒成功，原问答未变。质量另见 F07d | 通过 | [score-full](../evidence/score-full.json) · [retry-score](../evidence/retry-score.json) |
| F07d | 比较重试报告中的给分依据与原答 | 证据来自回答，给分可追溯 | 证据原样引用题干，核验标记为假，技术正确性仍给 9 分 | 失败 B06 | [score-full](../evidence/score-full.json) · [retry-score](../evidence/retry-score.json) |
| F07e | 3 题全部作答，生成报告并重试一次 | 返回 3 份可核对的逐题评价 | 首次 34.35 秒失败，手动重试仍缺字段，未得到报告 | 失败 B05 | [three](../evidence/three.json) · [three-retry](../evidence/three-retry.json) · [model-errors](../evidence/model-errors.json) |
| F08a | 当日限 1 份，首次强制模型失败后重试 | 未得报告可恢复，不重复占额度 | 仅调用过 1 次评分，重试即提示今日用完 | 失败 B02 | [quota](../evidence/quota.json) |
| F08b | 限同时出 1 份，先占满再释放 | 占满提示稍候，释放后能重试 | 第二场被拒，名额释放后该场成功 | 通过 | [quota](../evidence/quota.json) |
| F08c | 已成功用满额度再生成，管理员作对照 | 普通用户受限，管理员豁免，已完成场次不重出 | 普通用户看到 1 场/天提示，管理员两次成功，重复完成被拒 | 通过 | [quota](../evidence/quota.json) |
| F09a | 网页答两题刷新，再在历史重开 | 恢复题号、已答内容和模式 | 刷新前后同场同题同答，详情保留固定题目标记 | 通过 | [ui-text](../evidence/ui-text.json) |
| F09b | 在练习记录里区分固定题和自由面试 | 列表标出固定题目 | 列表仅显示求职面试和轮数，摘要无 practice_mode，点开详情才显示 | 失败 B04 | [截图 history](../evidence/history.png) · [ui-text](../evidence/ui-text.json) · [score-part](../evidence/score-part.json) |
| F09c | 从接口重新读取已完成报告 | 报告与生成结果相同 | 部分答题报告回读一致，PDF 文件头有效 | 通过 | [score-part](../evidence/score-part.json) |
| F09d | 删除自建录音练习 | 列表消失且详情 404 | 删除 200，详情 404，历史不再列出 | 通过 | [delete](../evidence/delete.json) |
| F10a | 鉴权实例下用两枚临时邀请码建立不同身份 | 甲能读取，乙无法读取或删除 | 甲读取 200，乙列表为空，读删均 404 | 通过 | [access](../evidence/access.json) |
| F10b | 模拟匿名、普通账号及管理员查看该场次 | 匿名拒绝，普通账号隔离，管理员可查看 | 分别返回 401、404、200，管理员看到 1 场 | 通过 | [access](../evidence/access.json) |
| F11a | 打开最长英文题，检查中英文字符、滚动与两种宽度 | 全文出现，不截断不横溢 | 第 38 题 1,068 字符，正文去空白核对一致，两种视口的消息区均无横向溢出 | 通过 | [long-question](../evidence/long-question.json) · [截图 mobile-long](../evidence/mobile-long.png) · [截图 desktop-long](../evidence/desktop-long.png) |
| F11b | 分别核对题目分类、难度和同场完全重复题 | 能读取不同元数据，同场题干唯一 | 英文 Level 3 样本和两难度临时样本可读，实测 50 题字符串唯一 | 通过 | [long-question](../evidence/long-question.json) · [few](../evidence/few.json) · [long](../evidence/long.json) |
| F12 | 50 题逐条提交，第 25 题后重连，完成后网页重载 | 逐题一一对应，顺序不乱 | 恢复第 26 题，50 问 50 答和 1 条结束提示，重载可见末答 | 通过 | [long](../evidence/long.json) · [mobile](../evidence/mobile.json) · [截图 mobile50](../evidence/mobile50.png) |
| F13a | 自由面试启动并回答自我介绍 | 围绕回答追问 | 首轮 4.45 秒，下一轮询问读书会应用职责。另见后台记忆告警 | 通过 | [regression](../evidence/regression.json) · [model-errors](../evidence/model-errors.json) |
| F13b | 答辩提交自拟讲稿并开场 | 围绕讲稿自然提问 | 返回含模型标记与工具参数的字符串，未形成可用问题 | 失败 B07 | [regression](../evidence/regression.json) |
| F13c | 课程汇报接口提交同稿并开场 | 针对材料发问 | 回复要求用户先提问，未锚定讲稿。新建页未见课程汇报选项 | 失败 B07 | [regression](../evidence/regression.json) · [截图 form](../evidence/form.png) |
| F13d | 按后端开发工程师搜索“缓存”，上限 3 | 同岗位命中，结果条数受限 | 匹配 5 道，返回 3 道，均为后端开发工程师 | 通过 | [search](../evidence/search.json) |
| F14a | 热缓存连续读取岗位接口 12 次 | 记录本地延迟，无异常响应 | 中位 11.63 毫秒，最大 28.22 毫秒，均返回有效列表 | 通过 | [bank](../evidence/bank.json) |
| F14b | 390×844 打开 50 题历史，加载更早消息再滚动 | 消息区能上下滚动、无横向挤出 | 消息区宽 364，内容高从 4,191 增至 10,182 像素，滚动跨度 9,709 像素 | 通过 | [mobile](../evidence/mobile.json) · [截图 mobile50](../evidence/mobile50.png) |
| F14c | 未启用鉴权时页面启动遇到用户状态接口 429 | 提示稍后重试，避免误导登录 | 一次真实限流及一次单接口模拟均显示邀请码页，响应恢复后刷新正常 | 失败 B08 | [limited](../evidence/limited.json) · [截图 rate](../evidence/rate.png) |
| F14d | 实际手机硬件与扬声器复测 | 触控、键盘与播音均在真机验证 | 仅有本机浏览器竖屏与虚拟音频输入，未连接真实手机 | 阻塞 | [mobile](../evidence/mobile.json) · [media](../evidence/media.json) |
| F15a | 扫描空题、空岗位、空分类 | 必需字段非空 | 三类均 0 条 | 通过 | [bank](../evidence/bank.json) |
| F15b | 按同岗题干比对重复，去符号后抽核近似项 | 题库计数反映不同的可练题目 | 4 对精确重复。25 组归一化候选中有语义重复及误命中 | 失败 B09 | [bank](../evidence/bank.json) · [exact](../evidence/exact.json) |
| F15c | 检查指图、指代码及陈述句题干 | 材料齐全，题意独立 | 至少 6 条指代候选，另抽到直接给出结论的题干 | 失败 B09 | [bank](../evidence/bank.json) · [three](../evidence/three.json) |

## 读数口径

复核提示　[手机宽度截图](../evidence/mobile50.png)左上角的导航文字与图标疑似重叠。F11a 和 F14b 只核查题干与消息区，建议真机补测顶部导航的可读性和触控。

- “题库条数”保留原始重复项。“同场不重复”在实际抽取的题单上逐项核对，并不表示整个题库无重复。
- F03 的 1 与 50 为接口边界。网页固定题选项只有 5、10、15、20。50 题连续作答经 WebSocket 完成，网页用于刷新、回看及滚动。
- F06 记录浏览器调用与语音识别结果，未采集实际麦克风。F11 去掉换行和空白后比较完整题干。F14 给出采样值，未按单次结果推断全站吞吐或真机帧率。
- 证据表中的 B01 到 B09 是本次独立验收编号。同一缺陷可对应多个失败用例，不能将 11 个失败直接理解为 11 个独立代码错误。
