# PPT 生成优化接口草案

基线 `3c12de3` · 内容验收侧提案 · 待渲染侧确认。下文的新增字段和行为尚未上线。

## 建议先确认的三件事

1. 沿用 `bullets: string[]`，在字符串内用成对的 `**片段**` 标重点。每页最多 2 处，旧大纲不用迁移。学术标题建议不超过 20 字，只提醒。标题和备注不解析标记。
2. 每页可选 `background`，与现有正文配图 `image` 分开。缺省使用主题背景，`image.position=full` 优先于该页背景，不把正文配图当背景资产。背景图片只接收资产标识，沿用现有权限校验，不接受客户端路径。
3. 在归一化之前检查用户原稿。超限或标记不完整时说明页码、位置、原数量和可容纳数量，保留用户输入，等待用户精简或确认拆页。内容疑点仅提醒，不挡导出。需确认图表是否允许 8 项直接导出，或暂按 6 项提前提示。原版两端上限不一致。

```json
{
  "title": "课堂练习",
  "subtitle": "",
  "slides": [{
    "heading": "带编号组找对的人更多但用时更长",
    "bullets": ["带编号组有 **8 人** 找对", "中位用时为 **62 秒**"],
    "note": "带编号组有8人找对，中位用时为62秒。",
    "layout": "bullets",
    "background": {"type": "image", "asset_id": "asset_demo_01", "scrim": 0.55}
  }]
}
```

示例标识仅演示格式。`type` 取 `theme`（默认）、`gradient`、`image`。图片必需 `asset_id`，沿用 8–64 位字母、数字、下划线、连字符规则。`scrim` 为 0–1 的遮罩不透明度，省略则用主题值，0 表示透明。历史记录保存原始标记和可选字段，不保存渲染文件路径。表格、图表先解析结构和数值，再应用样式，不能让标记污染单元格、系列名称或数值。

## 推荐的主题配置示例

```json
{
  "backgrounds": {
    "cover": {"type": "image", "asset": "cover"},
    "section": {"type": "gradient", "colors": ["172C2C", "2F4A3D"]},
    "content": {"type": "solid", "color": "F7F8F5"},
    "end": {"type": "solid", "color": "172C2C"}
  },
  "scrim": {"color": "000000", "opacity": 0.55, "range": [0.35, 0.8]},
  "readability": {"minContrastBody": 4.5, "minContrastTitle": 3, "safeInsetInches": 0.6},
  "emphasis": {"color": "2F4A3D", "maxSpans": 2, "maxAreaRatio": 0.1}
}
```

以上为各主题现有字段以外的候选配置，数值待双方确认。建议高亮面积按高亮文字外接矩形的并集占整页比例统计。主题未扩展时回退原色板。背景缺失时提示并回退到可读纯色，保留编辑内容。

## 检查接口与分工

| 路径 | 负责方 | 约定 |
| --- | --- | --- |
| `backend/slides.py`、`backend/app.py` | 渲染侧 | 原始输入校验、历史兼容、资源权限、路由与提示 |
| `tools/deck/themes.js`、`build_deck.js`、内置素材 | 渲染侧 | 样式、布局、容量、可编辑导出以及丢项保护 |
| `OutlineView.tsx`、`SlidesView.tsx`、`LayoutGalleryView.tsx` 等共享页面 | 渲染侧 | 确认拆页、标题串读与提示交互 |
| `tools/ppt_content_review.py`、`qa-eval/ppt-optimization/` | 内容验收侧 | 离线只读检查、测试、基线样本、截图和验收记录 |
| `ppt-opt/INTERFACE.md` | 共同确认 | 先对齐字段与职责，再接入 |

`review(source: str, outline: dict) -> dict` 接受原始讲稿和未归一化的 JSON 对象。命令行以 UTF-8 输出 JSON。`ghost_deck` 只列标题，`pages` 另列备注定位，`issues` 列出复核理由。`page` 是含封面的预计成品页码，正文从 2 开始，0 表示全局。`index` 是大纲从 0 开始的下标。`source_lines` 是原文行号范围，始末均从 1 起算，找不到时为 null。`field` 内数组下标从 0 开始。仅在原始页与导出页一一对应时页码有效。

```json
{
  "version": 1,
  "ghost_deck": [{"page": 2, "index": 0, "heading": "结果"}],
  "pages": [{"page": 2, "source_lines": [3, 3]}],
  "issues": [{"page": 2, "field": "heading", "code": "heading.generic", "reason": "标题只有栏目名称，建议说明对象和发现。"}]
}
```

示例仅示意结构。脚本不写回内容、不发送讲稿、不代替事实裁决。确认后的共享容量规则由后端维护，检查端按验收版本复测。若字段、容量或可用预览方式变更，请提供分支、提交号和一个可保存再打开的最小样例。
