# -*- coding: utf-8 -*-
"""PPT 大纲与渲染。

分工和评分一样：**模型只出大纲，代码负责排版**。
- 大纲是结构化 JSON，前端可以逐页修改后再生成；
- 渲染用 pptxgenjs（Anthropic 官方 pptx skill 推荐的做法），生成的是可在
  PowerPoint 里继续编辑的原生文本，而不是图片化幻灯片；
- 「结构要求」交给模型，空着就按讲稿自然章节组织。
"""
import io
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK_DIR = ROOT / "tools" / "deck"
BUILD_SCRIPT = DECK_DIR / "build_deck.js"

MAX_SLIDES = 15
# 与 tools/deck/build_deck.js 支持的版式一致
LAYOUTS = ("bullets", "cards", "process", "stats", "section", "agenda")
MAX_BULLETS = 6
MAX_TITLE = 80
MAX_HEADING = 60
MAX_BULLET = 80
MAX_NOTE = 800
PPTX_MIME = ("application/vnd.openxmlformats-officedocument"
             ".presentationml.presentation")

# 与 tools/deck/themes.js 的键保持一致；未知主题回退默认，不报错
THEME_IDS = ("classic", "paper", "mono", "warm", "neon", "blue", "red")
DEFAULT_THEME = "classic"

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "subtitle": {"type": "string"},
        "slides": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "bullets": {"type": "array", "items": {"type": "string"}},
                    "note": {"type": "string"},
                    "layout": {
                        "type": "string",
                        "enum": list(LAYOUTS),
                    },
                },
                "required": ["heading", "bullets", "note"],
            },
        },
    },
    "required": ["title", "subtitle", "slides"],
}


class SlideError(ValueError):
    """给用户看的大纲/渲染错误。"""


def build_prompt(text, structure="", title="") -> str:
    structure = (structure or "").strip() or "无，按讲稿自然结构整理"
    return (
        "把下面的讲稿整理成答辩/汇报用的 PPT 大纲。要求：\n"
        f"- 8–{MAX_SLIDES} 页，优先按讲稿原有章节组织；\n"
        "- 每页标题简短（不超过 20 字），每页 2–4 条要点，每条不超过 40 字；\n"
        "- 只概括讲稿里写过的东西，不要编造数据、结论或对比；\n"
        "- note 写这一页对应的讲稿原句（1–3 句），会作为演讲者备注；\n"
        "- 第一页讲背景/问题，最后一页讲结论或局限；不要写「谢谢」页，系统会加。\n"
        f"- 用户的结构要求：{structure}\n"
        f"- 建议标题：{(title or '').strip() or '从讲稿推断'}\n\n"
        "讲稿：\n" + text
    )


def _text(value, limit) -> str:
    return str(value or "").strip()[:limit]


def normalize_outline(raw, title: str = "") -> dict:
    """把模型（或前端）给的大纲收敛成安全、有上限的结构；空则返回空 slides。"""
    if not isinstance(raw, dict):
        raw = {}
    slides = []
    for item in raw.get("slides") or []:
        if not isinstance(item, dict):
            continue
        heading = _text(item.get("heading"), MAX_HEADING)
        bullets = [
            _text(bullet, MAX_BULLET)
            for bullet in (item.get("bullets") or [])
            if _text(bullet, MAX_BULLET)
        ][:MAX_BULLETS]
        note = _text(item.get("note"), MAX_NOTE)
        layout = str(item.get("layout") or "").strip().lower()
        if layout not in LAYOUTS:
            layout = "bullets"
        if heading or bullets:
            slides.append({
                "heading": heading or f"第 {len(slides) + 1} 部分",
                "bullets": bullets,
                "note": note,
                "layout": layout,
            })
        if len(slides) >= MAX_SLIDES:
            break
    return {
        "title": _text(raw.get("title") or title, MAX_TITLE) or "答辩汇报",
        "subtitle": _text(raw.get("subtitle"), 120),
        "slides": slides,
    }


def fallback_outline(text: str, title: str = "") -> dict:
    """没有可用模型时，用陈述单元拼一份朴素大纲。

    质量不如模型，但保证功能可用，也方便离线测试。
    """
    from script_units import segment

    units = segment(text) if text.strip() else []
    if not units:
        raise SlideError("讲稿里没有可用的内容")

    grouped: list[tuple[str, list]] = []
    for unit in units:
        section = unit.get("section") or "内容"
        if grouped and grouped[-1][0] == section:
            grouped[-1][1].append(unit)
        else:
            grouped.append((section, [unit]))

    slides = []
    for section, items in grouped[:MAX_SLIDES]:
        bullets = []
        for unit in items:
            body = str(unit.get("text") or "").strip()
            first = body.split("。", 1)[0].strip()
            if first:
                bullets.append(first[:MAX_BULLET])
            if len(bullets) >= 4:
                break
        note = "".join(str(unit.get("text") or "") for unit in items)[:MAX_NOTE]
        slides.append({"heading": section[:MAX_HEADING], "bullets": bullets, "note": note})
    return normalize_outline({"title": title, "subtitle": "", "slides": slides}, title)


def strip_directory_entries(data: bytes) -> bytes:
    """去掉 zip 里的目录条目。

    pptxgenjs 会写入目录项；官方校验器提示这种包在部分云服务/协同编辑里会打开失败。
    重打包只保留文件条目，元数据不变。
    """
    source = zipfile.ZipFile(io.BytesIO(data))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            if info.is_dir():
                continue
            target.writestr(info, source.read(info.filename))
    return buffer.getvalue()


def _node_binary() -> str:
    candidate = os.environ.get("SLIDES_NODE") or shutil.which("node")
    if not candidate:
        raise SlideError("服务器未安装 Node.js，无法生成 PPTX")
    return candidate


def resolve_theme(theme: str = "") -> str:
    value = str(theme or "").strip().lower()
    return value if value in THEME_IDS else DEFAULT_THEME


def render_pptx(outline: dict, theme: str = DEFAULT_THEME, timeout: int = 120) -> bytes:
    """调用 Node 渲染器生成 .pptx；主题只影响配色与字体。"""
    if not BUILD_SCRIPT.is_file():
        raise SlideError("找不到 PPT 渲染脚本 tools/deck/build_deck.js")
    if not (DECK_DIR / "node_modules" / "pptxgenjs").is_dir():
        raise SlideError("服务端缺少 pptxgenjs，请在 tools/deck 下执行 npm install")
    payload = json.dumps(
        {**outline, "theme": resolve_theme(theme)}, ensure_ascii=False).encode("utf-8")
    handle, path = tempfile.mkstemp(suffix=".pptx")
    os.close(handle)
    try:
        result = subprocess.run(
            [_node_binary(), str(BUILD_SCRIPT), path],
            input=payload, cwd=str(DECK_DIR),
            capture_output=True, timeout=timeout,
        )
        if result.returncode != 0:
            detail = (result.stderr or b"").decode("utf-8", "ignore").strip()
            raise SlideError(f"生成 PPTX 失败：{detail[-500:] or result.returncode}")
        data = Path(path).read_bytes()
    except subprocess.TimeoutExpired:
        raise SlideError("生成 PPTX 超时，请减少页数后重试") from None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    if len(data) > 20 * 1024 * 1024:
        raise SlideError("生成的 PPTX 过大")
    return strip_directory_entries(data)
