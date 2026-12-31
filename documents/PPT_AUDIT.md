# PPT 生成后的只读质检

本分支只添加独立原型和复现实例。现有导出接口、生成器、模板与在线服务保持原样。建议先在生成前核对输入容量，再在生成后按页提示排版问题。两种检查应分别展示。

## 在仓库根目录复现

在独立的 Python 3.11 环境运行。需要 Node.js 和项目已有的 pptxgenjs 依赖。若 tools/deck 已安装依赖，可以省略 npm ci。下例用 PowerShell，将生成的文件放在系统临时目录。

```powershell
python -m pip install power-pptx==2.16.1
npm ci --prefix tools/deck
$out = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $out | Out-Null
python -c "import pathlib,subprocess,sys; out=pathlib.Path(sys.argv[1]); [subprocess.run(['node','tools/deck/build_deck.js',str(out/(f.stem+'.pptx'))],input=f.read_bytes(),check=True) for f in sorted(pathlib.Path('examples/ppt-audit').glob('*.json'))]" $out
python -B tools/deck/audit_pptx.py $out --crosscheck --out "$out/audit.json"
```

[五份大纲](../examples/ppt-audit/)覆盖短讲稿、长文本、原生表格、原生图表及配图。表格的内容取自项目准备阶段，仅作为当时的排版样例。配图复用仓库图标。全套 5 份共 20 页，无需在线模型。样例直接经过生成器，刻意保留超长输入。

[检查脚本](../tools/deck/audit_pptx.py)调用 power-pptx 的 audit(prs)。--crosscheck 另跑逐页 lint，页号从 1 开始。默认只报告，加 --fail-on-error 后遇到错误级问题返回 1。读取失败、逐页结果不符或命令参数有误返回 2。输出 JSON 需指定新文件名。

## 本地结果与限制

- 基线 b9b0891，Windows，微软雅黑，classic 主题。5 份的 audit 和 lint 结果一致。PowerPoint 独立测量了 76 个普通文本框，发现 1 处纵向溢出，工具命中 1 处，其余 75 处均无此告警。样本无法代表其他主题、表格单元格或图表坐标轴。
- 长文本第 3 页正文为 18 pt 时超出 28.8 pt。另存副本后手动调用 text_frame.fit_text 缩到 16 pt，正文不变，余量 4.8 pt，但出现了中文标点落在行首的情况。暂不建议自动改稿。
- 三个独立缺陷副本分别触发 ShapeCollision、MinFontSize 和 LowContrast。原稿还有 30 条重复的低对比度提示，可按主题合并。字体名单提示需要对照实际字体环境核实。
- 初次读取首份约 1.54 秒。各份随后 5 轮中位数约 17.8–24.2 毫秒。仅统计读取、audit 和转换，未计入 PowerPoint。
- 图表第 3 页直接生成有 8 项，合计 480 秒。基线后端 normalize_outline 先截到 6 项，合计 305 秒。另测 7、9 项亦只保留 6 项。单条正文输入 79、80、81 字符时分别保留 79、80、80 字符。只检查 PPTX 无法恢复已截断的内容。

建议优先在截断前报告页号、输入条数、上限和缺值位置，让用户确认是否拆页。借鉴 Presenton 的版式字段校验和 PPT Master 的参考稿样式分析，两项均为只读调研，未引入第三方工程代码。
