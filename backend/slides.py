# -*- coding: utf-8 -*-
"""PPT 大纲与渲染。

分工和评分一样：**模型只出大纲，代码负责排版**。
- 大纲是结构化 JSON，前端可以逐页修改后再生成；
- 渲染用 pptxgenjs（Anthropic 官方 pptx skill 推荐的做法），生成的是可在
  PowerPoint 里继续编辑的原生文本，而不是图片化幻灯片；
- 「结构要求」交给模型，空着就按讲稿自然章节组织。
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import zipfile
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECK_DIR = ROOT / "tools" / "deck"
BUILD_SCRIPT = DECK_DIR / "build_deck.js"

MAX_SLIDES = 15
# 与 tools/deck/build_deck.js 支持的版式一致
LAYOUTS = (
    "bullets", "cards", "cards2", "cards3", "cards4",
    "columns2", "columns3", "columns4",
    "process", "timeline", "stats", "icon", "center",
    "compare", "table", "chart", "quote", "section", "agenda",
)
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
IMAGE_POSITIONS = ("side", "full")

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
    lines = [
        "把下面的讲稿整理成答辩/汇报用的 PPT 大纲。要求：",
        f"- 8–{MAX_SLIDES} 页，优先按讲稿原有章节组织；",
        "- 每页标题简短（不超过 20 字），每页 2–4 条要点，每条不超过 40 字；",
        "- 只概括讲稿里写过的东西，不要编造数据、结论或对比；",
        "- note 写这一页对应的讲稿原句（1–3 句），会作为演讲者备注；",
        "- 第一页讲背景/问题，最后一页讲结论或局限；不要写「谢谢」页，系统会加。",
        "- 每页必须给 layout 字段，从下列版式里选最贴切的一种：",
        "  * bullets：普通要点（默认）；",
        "  * cards / cards2 / cards3 / cards4：2–4 个并列模块，每条「标题：说明」；",
        "  * columns2 / columns3 / columns4：2–4 段长文，每条「小标题：正文」；",
        "  * process：先后步骤（2–4 步），每条「步骤名：说明」；",
        "  * timeline：阶段时间线（2–5 条），每条「阶段：发生了什么」；",
        "  * stats：2–4 个关键数字，每条「8.1 分：平均报告评分」；",
        "  * icon：2–3 个带图标模块，每条「标题：说明」；",
        "  * center：中心辐射，第一条是中心模块，后 2–4 条是分支「标题：说明」；",
        "  * compare：两项对比，每条「对比项：方案A｜方案B」（至少 2 条）；",
        "  * table：表格，每行用 | 分隔，第一条是表头；",
        "  * chart：柱状图，每条「标签：数值」（至少 2 条）；",
        "  * quote：金句页，bullets 第一条是要强调的原话；",
        "  * section：章节分隔页，bullets 放一句引导语或留空；",
        "  * agenda：目录页，每条一个章节名（可「章节：说明」）。",
        "- 按内容选：并列模块用 cards，长文用 columns，步骤用 process，阶段用 timeline，",
        "  指标用 stats，对比用 compare，有数字序列用 chart；章节开头用 section，",
        "  开头可加一页 agenda。",
        "- 保守选择：不确定时用 bullets；quote 只在整页就是一句金句时用；",
        "  cards/columns/process/timeline 至少 2 条；stats/chart 必须有数字；agenda 只用作目录页。",
        f"- 用户的结构要求：{structure}",
        f"- 建议标题：{(title or '').strip() or '从讲稿推断'}",
        "",
        "讲稿：",
        text,
    ]
    return chr(10).join(lines)


def _text(value, limit) -> str:
    return str(value or "").strip()[:limit]


def _normalize_image(value, allow_draft: bool = False):
    """只保留服务端可校验的字段；path 等字段一律不接收，由后端渲染前解析。

    allow_draft=True 用于保存大纲历史：还没生成图片时的提示词/要点也要留下；
    渲染/预览时默认 False，空 asset_id 的配图会被丢弃。
    """
    if not isinstance(value, dict):
        return None
    asset_id = str(value.get("asset_id") or "").strip()
    valid_id = bool(re.fullmatch(r"[A-Za-z0-9_-]{8,64}", asset_id))
    if not valid_id:
        if not allow_draft:
            return None
        asset_id = ""
    position = str(value.get("position") or "side").strip().lower()
    if position not in IMAGE_POSITIONS:
        position = "side"
    source = "upload" if str(value.get("source") or "") == "upload" else "ai"
    return {
        "source": source,
        "prompt": _text(value.get("prompt"), 800),
        "focus": _text(value.get("focus"), 300),
        "labels": _text(value.get("labels"), 200),
        "asset_id": asset_id,
        "position": position,
        "alt": _text(value.get("alt"), 120),
    }


def normalize_outline(raw, title: str = "", allow_image_draft: bool = False) -> dict:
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
            slide = {
                "heading": heading or f"第 {len(slides) + 1} 部分",
                "bullets": bullets,
                "note": note,
                "layout": layout,
            }
            image = _normalize_image(item.get("image"), allow_image_draft)
            if image:
                slide["image"] = image
            slides.append(slide)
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
        # 单元之间必须有分隔：英文句子直接拼接会变成 hands.Annotate 这种情况。
        note = "\n".join(str(unit.get("text") or "") for unit in items)[:MAX_NOTE]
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




# ---------------- 页面预览 ----------------
# 预览需要真正的渲染器：Windows 上用本机 PowerPoint（COM），Linux 上要求
# LibreOffice + poppler。都没有时明确报错，前端隐藏/提示，而不是伪造一张图。

_PREVIEW_CACHE: "OrderedDict[str, list[bytes]]" = OrderedDict()
_PREVIEW_CACHE_MAX = 3


def _jpeg(path: Path, width: int = 1280, height: int = 720) -> bytes:
    from PIL import Image

    with Image.open(path) as image:
        image = image.convert("RGB").resize((width, height), Image.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=82, optimize=True)
        return buffer.getvalue()


def _preview_powerpoint(deck: Path, workdir: Path, count: int) -> list[bytes]:
    script = (
        "$ErrorActionPreference='Stop';"
        "$app=New-Object -ComObject PowerPoint.Application;"
        f"$pres=$app.Presentations.Open('{deck}', $true, $false, $false);"
        "for($i=1;$i -le " + str(count) + ";$i++){"
        "$pres.Slides.Item($i).Export((Join-Path '" + str(workdir)
        + "' ('slide'+$i+'.png')),'PNG',1600,900)};"
        "$pres.Close();$app.Quit()"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, timeout=240,
    )
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "ignore").strip()
        raise SlideError(f"PowerPoint 导出预览失败：{detail[-400:]}")
    pages = []
    for index in range(1, count + 1):
        path = workdir / f"slide{index}.png"
        if not path.is_file():
            raise SlideError(f"PowerPoint 没有导出第 {index} 页")
        pages.append(_jpeg(path))
    return pages


def _preview_soffice(deck: Path, workdir: Path) -> list[bytes]:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    pdftoppm = shutil.which("pdftoppm")
    if not (soffice and pdftoppm):
        raise SlideError(
            "页面预览需要 Windows 的 PowerPoint，或 Linux 上的 LibreOffice 与 poppler-utils")
    result = subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(workdir), str(deck)],
        capture_output=True, timeout=240,
    )
    if result.returncode != 0:
        raise SlideError("LibreOffice 转换 PDF 失败")
    pdf = workdir / (deck.stem + ".pdf")
    if not pdf.is_file():
        raise SlideError("LibreOffice 没有生成 PDF")
    subprocess.run(
        [pdftoppm, "-jpeg", "-r", "110", str(pdf), str(workdir / "page")],
        capture_output=True, timeout=240, check=False,
    )
    files = sorted(workdir.glob("page-*.jpg"))
    if not files:
        raise SlideError("pdftoppm 没有生成页面图片")
    return [_jpeg(path) for path in files]


def preview_pages(outline: dict, theme: str = DEFAULT_THEME,
                  max_pages: int = 30) -> list[bytes]:
    """把同一份大纲渲染成逐页 JPEG；结果做少量缓存（最近 3 份）。"""
    payload = json.dumps({**outline, "theme": resolve_theme(theme)}, ensure_ascii=False)
    key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    cached = _PREVIEW_CACHE.get(key)
    if cached is not None:
        _PREVIEW_CACHE.move_to_end(key)
        return cached

    data = render_pptx(outline, theme)
    from pptx import Presentation

    count = min(len(Presentation(io.BytesIO(data)).slides), max_pages)
    workdir = Path(tempfile.mkdtemp(prefix="slides-preview-"))
    try:
        deck = workdir / "deck.pptx"
        deck.write_bytes(data)
        if sys.platform == "win32":
            pages = _preview_powerpoint(deck, workdir, count)
        else:
            pages = _preview_soffice(deck, workdir)
        _PREVIEW_CACHE[key] = pages
        while len(_PREVIEW_CACHE) > _PREVIEW_CACHE_MAX:
            _PREVIEW_CACHE.popitem(last=False)
        return pages
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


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
