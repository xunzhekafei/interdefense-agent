# 本地复现

[查看结论](README.md) · [接口草案](../../ppt-opt/INTERFACE.md)

在项目仓库根目录执行。压缩包是验收材料，未附项目依赖、虚拟环境、完整题库或生产数据。需要复跑时，将 `tools/ppt_content_review.py` 和 `qa-eval/ppt-optimization/` 放在待测项目的对应位置，保留原项目其他文件。已有结果请保留，重跑使用新输出目录。

## 只看内容

脚本只需 Python 3.10 以上的标准库。`--ghost-only` 只输出标题和页号。去掉该选项会再输出原稿行号、页码与复查原因。未提供有效 JSON 时退出码为 2，发现内容疑点仍正常返回。大纲应使用归一化之前的输入。

```powershell
$qa = 'qa-eval/ppt-optimization'
python -B tools/ppt_content_review.py --source "$qa/samples/S3/source.txt" --outline "$qa/samples/S3/outline.json"
python -B tools/ppt_content_review.py --source "$qa/samples/S2/source.txt" --outline "$qa/samples/S2/outline.json" --ghost-only
python -B "$qa/test_review.py"
```

- 内容按原大纲顺序编号，封面为 1，正文从 2 开始。空页或自动拆页会改变实际页码，需要重新映射。
- 备注忽略空白后做连续原句匹配，重复命中时标出首处，不做语义推断。
- 支持比较阿拉伯数字、常见单位、百分数、千位分隔、正负数与小数。图表裸值只比较数值。汉字数词、换算、漏写全部数字、主体互换与因果方向仍需人核对。
- 否定词规则只核对局部相似短语，不能全面识别双重否定和同义改写。没有提醒不代表事实正确。建议先独立读标题，再看证据。
- 重点标记以成对 `**` 为提案。容量阈值依据 `3c12de3` 的旧实现，后续按确认的接口更新。

## 重建样例与版面证据

本次使用 Windows、PowerPoint 16.0、微软雅黑、Python 3.12.16、Node 24.24.0。准备独立 Python 环境后执行，不需要端口或云模型。输入以四份固定编辑稿为准。另输出四份兜底大纲供检查。表格、图表和原生文字由现有渲染器生成。所有历史写入临时数据库，配图使用项目自带图标。

```powershell
$qa = 'qa-eval/ppt-optimization'
$run = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
git rev-parse HEAD
python -m pip install power-pptx==2.16.1 python-pptx==1.0.2 Pillow==13.1.0
npm.cmd ci --prefix tools/deck --ignore-scripts --no-audit --no-fund
python -B "$qa/baseline.py" $run
python -B tools/deck/audit_pptx.py "$run/decks" --crosscheck --out "$run/audit.json"
& "$qa/export_preview.ps1" -Run $run
python -B "$qa/summarize.py" $run "$run/evidence"
```

脚本会在写盘前清理 PPTX 图片说明中的自动路径和文件属性，`local_descriptions_removed` 记录原路径命中数。检查新版时还需确认该计数变为 0。PowerPoint 另存逐页 PNG 的计时不含网页传输，也没有自动关闭已有的 PowerPoint 窗口。重跑时若新版主动拒绝超限大纲，应先记录原因，再用确认拆页后的另一个副本导出，避免将预期拦截误报成渲染失败。

项目已有回归需要另外安装项目的 Web 和开发依赖，在独立测试环境执行。

```powershell
python -m pip install -r requirements-web.txt -r requirements-dev.txt
python -B -m pytest -p no:cacheprovider -q tests/test_slides.py tests/test_slide_images.py tests/test_slide_projects.py -m "not e2e and not slow"
```
