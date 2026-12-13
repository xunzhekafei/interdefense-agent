# -*- coding: utf-8 -*-
"""把上传的讲稿文件提取成纯文本。

为什么放在服务端而不是浏览器里解析
--------------------------------
`.docx` / `.pptx` 是 zip + XML，浏览器端要引一个不小的解析库；而且同一份讲稿
在手机和电脑上解析结果必须一致。放在服务端只做一次解析，前端拿到的就是和
粘贴进来完全相同的文本，后面切分、回链、评分全都走同一条路。

安全边界
--------
上传文件是不可信输入：
- 按扩展名白名单，不认的格式直接拒绝（`.doc` / `.ppt` 旧二进制格式也拒绝，
  并提示另存为 `.docx`）；
- 读入前限大小，解析前检查 zip 里声明的解压后总大小与条目数，防 zip 炸弹；
- 不解压到磁盘、不执行任何内容，只在内存里解析；
- 提取出的文本限长（与 `SessionInput.script` 的上限一致），超了明确标记截断。

标题的处理
----------
Word 的「标题 1」样式、PPT 的幻灯片标题会转成 `## 标题`。陈述单元切分本来就
按 Markdown 标题分段，这样上传的讲稿和手写的讲稿得到同样的段落划分。
"""
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_UPLOAD_BYTES = 300 * 1024 * 1024         # PPT 上限（含图片/内嵌字体的答辩稿常见 100–300 MB）
MAX_NON_PPT_BYTES = 100 * 1024 * 1024        # 其他格式上限：PDF/Word 解析仍会整份读入内存
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024  # zip 声明解压总量上限；只读幻灯片 XML，不碰图片
MAX_ZIP_ENTRIES = 3000                        # zip 条目数上限（大 PPT 的图片/字体可能上千）
MAX_XML_BYTES = 20 * 1024 * 1024              # 单个幻灯片/备注 XML 上限
MAX_TEXT_CHARS = 20000                       # 与 SessionInput.script 的 max_length 一致

TEXT_SUFFIXES = (".txt", ".md", ".markdown")
SUPPORTED_SUFFIXES = (*TEXT_SUFFIXES, ".docx", ".pptx", ".pdf")
LEGACY_SUFFIXES = (".doc", ".ppt")

_KIND_LABELS = {".txt": "文本", ".md": "Markdown", ".markdown": "Markdown",
                ".docx": "Word", ".pptx": "PowerPoint", ".pdf": "PDF"}


class ScriptImportError(ValueError):
    """带用户可读原因的导入失败。"""


def _clean_filename(filename: str) -> str:
    """只留文件名本体：客户端可以带任何路径，不能让它进日志或界面。"""
    name = Path(str(filename or "")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:120] or "未命名文件"


def _check_zip_archive(archive: zipfile.ZipFile) -> None:
    """只看元数据，不解压：挡住条目爆炸和超大对象。"""
    infos = archive.infolist()
    if len(infos) > MAX_ZIP_ENTRIES:
        raise ScriptImportError("文档内部结构异常（文件过多），请重新导出后再试")
    total = sum(info.file_size for info in infos)
    if total > MAX_UNCOMPRESSED_BYTES:
        raise ScriptImportError("文档解压后体积过大，请只上传讲稿正文")
    if any(info.file_size > MAX_UNCOMPRESSED_BYTES for info in infos):
        raise ScriptImportError("文档内部有异常大的对象，请重新导出后再试")


def _check_zip(data: bytes) -> None:
    """解析前先看 zip 的元数据，挡住声明了几百 MB 的压缩包。"""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _check_zip_archive(archive)
    except zipfile.BadZipFile:
        raise ScriptImportError("文件已损坏，或不是有效的 Office 文档") from None


def _decode_text(data: bytes) -> str:
    """中文讲稿常见 UTF-8、GBK、UTF-16（记事本「Unicode」）；依次尝试。

    UTF-16 必须靠 BOM 先判：文件头是 FF FE / FE FF 时，按 gb18030 解出来是乱码
    而不会报错，模型会拿到一堆「烫烫烫」。gb18030 放最后，它对字节最宽容。
    """
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ScriptImportError("无法识别文本编码，请另存为 UTF-8 编码的 .txt 后重试")


def _docx_text(data: bytes) -> str:
    _check_zip(data)
    try:
        import docx
        document = docx.Document(io.BytesIO(data))
    except ScriptImportError:
        raise
    except Exception:
        raise ScriptImportError("无法读取这个 Word 文档，请另存为 .docx 后重试") from None

    lines = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        # Word 的标题样式 → Markdown 标题，切分时才会当成段标题而不是正文
        style = str(getattr(paragraph.style, "name", "") or "")
        if text and style.lower().startswith(("heading", "标题")):
            text = "## " + text
        lines.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines)


A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def _xml_text(element) -> str:
    """按段落收集文字；保留段落换行，不把整页压成一行。"""
    lines = []
    for paragraph in element.iter(f"{A_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{A_NS}t")).strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def _is_title_shape(shape) -> bool:
    placeholder = shape.find(f"{P_NS}nvSpPr/{P_NS}nvPr/{P_NS}ph")
    return placeholder is not None and placeholder.get("type") in ("title", "ctrTitle")


def _zip_member(archive: zipfile.ZipFile, name: str) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > MAX_XML_BYTES:
        raise ScriptImportError("PPT 内部的幻灯片内容异常大，请重新导出后再试")
    return archive.read(name)


def _pptx_notes(archive: zipfile.ZipFile, slide_name: str, names: set[str]) -> str:
    """通过 slide 的 rels 找 notesSlide，备注里往往才是真正的口播稿。"""
    base = posixpath.basename(slide_name)
    rels_name = f"ppt/slides/_rels/{base}.rels"
    if rels_name not in names:
        return ""
    try:
        rels = ET.fromstring(_zip_member(archive, rels_name))
    except ET.ParseError:
        return ""
    for rel in rels.iter():
        if not rel.tag.endswith("Relationship"):
            continue
        if not (rel.get("Type") or "").endswith("/notesSlide"):
            continue
        target = rel.get("Target") or ""
        path = (target.lstrip("/") if target.startswith("/")
                else posixpath.normpath(posixpath.join("ppt/slides", target)))
        if path not in names:
            return ""
        try:
            return _xml_text(ET.fromstring(_zip_member(archive, path)))
        except ET.ParseError:
            return ""
    return ""


def _pptx_blocks(archive: zipfile.ZipFile) -> str:
    names = set(archive.namelist())
    slides = []
    for name in names:
        match = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name)
        if match:
            slides.append((int(match.group(1)), name))
    slides.sort()
    if not slides:
        raise ScriptImportError("PPT 里没有找到幻灯片，请确认文件是否完整")

    blocks = []
    for index, (_, slide_name) in enumerate(slides, start=1):
        try:
            root = ET.fromstring(_zip_member(archive, slide_name))
        except ET.ParseError:
            raise ScriptImportError("无法读取这个 PPT 文档，请另存为 .pptx 后重试") from None
        title = ""
        body = []
        tree = root.find(f".//{P_NS}spTree")
        if tree is not None:
            for shape in list(tree):
                if shape.tag == f"{P_NS}sp":
                    text = _xml_text(shape)
                    if not text:
                        continue
                    if _is_title_shape(shape) and not title:
                        title = text
                    else:
                        body.append(text)
                elif shape.tag in (f"{P_NS}graphicFrame", f"{P_NS}grpSp"):
                    text = _xml_text(shape)
                    if text:
                        body.append(text)
        notes = _pptx_notes(archive, slide_name, names)
        heading = f"## {title}" if title else f"## 第 {index} 页"
        body_text = "\n".join(body)
        parts = [heading, *body]
        if notes and notes not in body_text and notes != title:
            parts.append(notes)
        blocks.append("\n".join(parts))
    return "\n\n".join(blocks)


def _pptx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _check_zip_archive(archive)
            return _pptx_blocks(archive)
    except zipfile.BadZipFile:
        raise ScriptImportError("文件已损坏，或不是有效的 PowerPoint 文档") from None


def _finish_result(name: str, raw: str, kind: str) -> dict:
    text = _normalize(raw)
    if not text:
        raise ScriptImportError(
            "文件里没有提取到文字——如果是扫描件或图片，请改上传文字版")
    truncated = len(text) > MAX_TEXT_CHARS
    if truncated:
        text = text[:MAX_TEXT_CHARS]
    return {
        "text": text,
        "filename": name,
        "kind": kind,
        "chars": len(text),
        "truncated": truncated,
    }


def extract_pptx_stream(filename: str, fileobj, size: int | None = None) -> dict:
    """上传接口专用：直接从临时文件读 zip，不把几百 MB 的 PPT 读进内存。"""
    name = _clean_filename(filename)
    if size is not None and size > MAX_UPLOAD_BYTES:
        raise ScriptImportError(
            f"文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB，请只上传讲稿正文")
    fileobj.seek(0)
    try:
        with zipfile.ZipFile(fileobj) as archive:
            _check_zip_archive(archive)
            raw = _pptx_blocks(archive)
    except zipfile.BadZipFile:
        raise ScriptImportError("文件已损坏，或不是有效的 PowerPoint 文档") from None
    return _finish_result(name, raw, "PowerPoint")


def _pdf_text(data: bytes) -> str:
    """PDF 只做文字层提取；扫描件没有文字层，会落到「没有提取到文字」。"""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages[:200]:
            parts.append((page.extract_text() or "").strip())
    except Exception:
        raise ScriptImportError("无法读取这个 PDF，请确认文件没有加密或损坏") from None
    return "\n\n".join(part for part in parts if part)


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract(filename: str, data: bytes) -> dict:
    """返回 ``{text, filename, kind, chars, truncated}``；失败抛 ScriptImportError。

    提取结果是给用户**确认和编辑**的初稿，不是最终提交内容——前端会把它填进
    输入框，学生可以改；这样「AI 读错了我的讲稿」在开始追问之前就能发现。
    """
    name = _clean_filename(filename)
    suffix = Path(name).suffix.lower()

    if not data:
        raise ScriptImportError("文件是空的")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ScriptImportError(
            f"文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB，请只上传讲稿正文")
    if suffix in LEGACY_SUFFIXES:
        raise ScriptImportError(
            f"暂不支持旧版 .{suffix[1:]} 格式，请在 Office / WPS 里「另存为」.docx / .pptx 后再上传")
    if suffix not in SUPPORTED_SUFFIXES:
        raise ScriptImportError("只支持 .docx / .pptx / .pdf / .txt / .md 格式")

    if suffix in TEXT_SUFFIXES:
        raw = _decode_text(data)
    elif suffix == ".docx":
        raw = _docx_text(data)
    elif suffix == ".pptx":
        raw = _pptx_text(data)
    else:
        raw = _pdf_text(data)
    return _finish_result(name, raw, _KIND_LABELS.get(suffix, suffix.lstrip(".")))

