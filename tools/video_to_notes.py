# -*- coding: utf-8 -*-
"""把视频整理成 Markdown 学习笔记（用于后续从文档出题）。

流程：
    URL（yt-dlp）或本地视频
        ├─ 能拿到平台字幕 → 直接用字幕（快、免费）
        └─ 没有字幕 / --force-asr → faster-whisper 转写（带时间戳）
    转写 → 按段调用文本模型整理成章节化 Markdown → 输出笔记文件

用法：
    python tools/video_to_notes.py "https://www.bilibili.com/video/BVxxxx" \
        --output notes/xxx.md
    python tools/video_to_notes.py D:/videos/lecture.mp4 --output notes/lecture.md

URL 需要安装 yt-dlp（requirements-video.txt）；本地视频只需 faster-whisper（已有）。
之后可用 tools/generate_questions_from_docs.py 把生成的 Markdown 变成候选题。
"""
import argparse
import html
import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MARKDOWN_SCHEMA = {
    "type": "object",
    "properties": {"markdown": {"type": "string"}},
    "required": ["markdown"],
}

PREFERRED_SUBTITLE_LANGS = (
    "zh-Hans", "zh-CN", "zh", "ai-zh", "zh-Hant", "zh-TW", "en",
)


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds or 0))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _parse_clock(text: str) -> float:
    text = text.strip().replace(",", ".")
    parts = text.split(":")
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return 0.0
    if len(numbers) == 3:
        return numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
    if len(numbers) == 2:
        return numbers[0] * 60 + numbers[1]
    return numbers[0] if numbers else 0.0


def parse_vtt_srt(text: str) -> list[tuple[float, float, str]]:
    """解析 VTT / SRT 为 [(start, end, text)]，合并自动字幕的重复行。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.lstrip().startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    # 去掉 WEBVTT 头、NOTE、STYLE
    text = re.sub(r"(?im)^WEBVTT.*?(?:\n\n|\Z)", "", text, count=1)
    text = re.sub(r"(?ims)^(?:NOTE|STYLE|REGION)\b.*?\n\n", "", text)
    stamp = r"(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{1,3}"
    pattern = re.compile(rf"({stamp})\s*-->\s*({stamp})[^\n]*\n(.*?)(?=\n\s*\n|\Z)", re.S)
    segments: list[tuple[float, float, str]] = []
    for match in pattern.finditer(text):
        start, end, body = match.groups()
        lines = []
        for line in body.splitlines():
            cleaned = re.sub(r"<[^>]+>", "", line).strip()
            if cleaned:
                lines.append(html.unescape(cleaned))
        content = " ".join(lines).strip()
        if not content:
            continue
        # YouTube 自动字幕常见：上一段末尾重复出现在下一段开头
        if segments and content == segments[-1][2]:
            old_start, _, old_text = segments[-1]
            segments[-1] = (old_start, _parse_clock(end), old_text)
        else:
            segments.append((_parse_clock(start), _parse_clock(end), content))
    return segments


def parse_bilibili_json(text: str) -> list[tuple[float, float, str]]:
    data = json.loads(text)
    body = data.get("body") if isinstance(data, dict) else None
    if not isinstance(body, list):
        return []
    segments = []
    for item in body:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        start = float(item.get("from") or 0)
        end = float(item.get("to") or start + 2)
        segments.append((start, end, content))
    return segments


def parse_subtitle_file(path: Path) -> list[tuple[float, float, str]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    suffix = path.suffix.lower()
    if suffix == ".json" or text.lstrip().startswith("{"):
        try:
            segments = parse_bilibili_json(text)
            if segments:
                return segments
        except (ValueError, TypeError):
            pass
    return parse_vtt_srt(text)


def _pick_subtitle_lang(info: dict) -> tuple[str, str]:
    """返回 (语言键, 类型 manual/auto)。优先平台人工字幕，其次自动字幕。"""
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}

    def pick(table: dict) -> str:
        if not isinstance(table, dict):
            return ""
        for lang in PREFERRED_SUBTITLE_LANGS:
            if lang in table:
                return lang
        for lang in table:
            if str(lang).lower().startswith("zh"):
                return lang
        return next(iter(table), "") if table else ""

    lang = pick(manual)
    if lang:
        return lang, "manual"
    lang = pick(auto)
    if lang:
        return lang, "auto"
    return "", ""


def download_video_subtitle(url: str, workdir: Path, cookies_from_browser: str = ""):
    """返回 (title, duration, subtitle_segments, language, kind)。无字幕返回 None。"""
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit(
            "处理 URL 需要 yt-dlp：先执行 pip install -r requirements-video.txt") from None
    cookie_opts = {}
    if cookies_from_browser:
        cookie_opts = {"cookiesfrombrowser": (cookies_from_browser,)}
    info_opts = {"quiet": True, "no_warnings": True, "skip_download": True, **cookie_opts}
    with yt_dlp.YoutubeDL(info_opts) as ydl:
        info = ydl.extract_info(url, download=False)
    title = str(info.get("title") or "视频笔记").strip()
    duration = float(info.get("duration") or 0)
    lang, kind = _pick_subtitle_lang(info)
    if not lang:
        return title, duration, None, "", ""
    opts = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "writesubtitles": True, "writeautomaticsub": True,
        "subtitleslangs": [lang], "subtitlesformat": "vtt/srt/json/best",
        "outtmpl": str(workdir / "subtitle"), **cookie_opts,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    candidates = [p for p in workdir.glob("subtitle*")
                  if p.is_file() and p.suffix.lower() in (".vtt", ".srt", ".json")]
    for path in candidates:
        segments = parse_subtitle_file(path)
        if segments:
            return title, duration, segments, lang, f"平台字幕（{lang}，{kind}）"
    return title, duration, None, lang, ""


def download_audio(url: str, workdir: Path, cookies_from_browser: str = "") -> tuple[Path, str, float]:
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit(
            "处理 URL 需要 yt-dlp：先执行 pip install -r requirements-video.txt") from None
    cookie_opts = {"cookiesfrombrowser": (cookies_from_browser,)} if cookies_from_browser else {}
    opts = {
        "quiet": True, "no_warnings": True,
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "audio.%(ext)s"),
        **cookie_opts,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    title = str(info.get("title") or "视频笔记").strip()
    duration = float(info.get("duration") or 0)
    files = [p for p in workdir.glob("audio.*") if p.is_file()]
    if not files:
        raise SystemExit("yt-dlp 没有下载到音频文件")
    return files[0], title, duration


def transcribe_audio(path: Path, language: str = "zh", model_name: str = "") -> list[tuple[float, float, str]]:
    """用仓库已有的 faster-whisper 配置转写音视频文件（本地运行）。"""
    from backend.whisper_asr import ZH_PROMPT, WhisperRecognizer

    lang = None if str(language).lower() in ("auto", "") else language
    recognizer = WhisperRecognizer(model_name=model_name or None, language=language)
    recognizer.warmup()
    model = recognizer._model
    if model is None:
        raise SystemExit("无法加载 Whisper 模型")
    segments, _info = model.transcribe(
        str(path), language=lang, vad_filter=True, beam_size=5,
        initial_prompt=ZH_PROMPT if str(language) == "zh" else None,
    )
    result = []
    for segment in segments:
        text = (segment.text or "").strip()
        if text:
            result.append((float(segment.start or 0), float(segment.end or 0), text))
    return result


def segments_to_lines(segments: list[tuple[float, float, str]]) -> list[str]:
    return [f"[{format_time(start)}] {text}" for start, _end, text in segments]


def chunk_lines(lines: list[str], max_chars: int = 5000) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in lines:
        if current and size + len(line) + 1 > max_chars:
            chunks.append("\n".join(current))
            current = []
            size = 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


def summarize_chunk(chunk: str, index: int, total: int, title: str) -> str:
    import agent

    prompt = (
        f"你是课程视频笔记整理助手。下面是《{title}》的转写片段（第 {index}/{total} 段，带时间戳）。"
        "请把它整理成 Markdown 学习笔记：\n"
        "- 用 ### 或 #### 小标题按主题组织内容，不要按时间逐句翻译；\n"
        "- 提炼核心概念、原理解释、步骤/流程、对比、例子；重要时间点保留为 [MM:SS]；\n"
        "- 只根据转写内容写，不要补充资料外的事实；听不清或明显识别错误的地方标注（不确定）或省略；\n"
        "- 不要写成问答，不要写套话；中文输出；\n"
        "- 只返回 JSON：{\"markdown\": \"...\"}。\n\n"
        f"转写片段：\n{chunk}"
    )
    try:
        result = agent._workflow_agent_call(
            prompt, MARKDOWN_SCHEMA, f"video-notes:{index}",
            {"agents": 0, "tokens": 0})
        markdown = str((result or {}).get("markdown") or "").strip()
        if markdown:
            return markdown
    except Exception as error:
        print(f"[警告] 第 {index}/{total} 段总结失败：{error}")
    return "### 转写片段（未总结）\n\n" + "\n".join(
        line for line in chunk.splitlines() if line.strip())


def build_notes_markdown(title: str, source: str, duration: float,
                         transcript_kind: str, chunks: list[str], progress=None) -> str:
    header = [
        f"# {title}",
        "",
        f"> 来源：{source}",
        f"> 时长：{format_time(duration)}",
        f"> 转写方式：{transcript_kind}",
        "",
    ]
    sections = []
    for index, chunk in enumerate(chunks, 1):
        if progress:
            progress("整理笔记", f"正在整理第 {index}/{len(chunks)} 段")
        body = summarize_chunk(chunk, index, len(chunks), title)
        sections.append(f"## 第 {index} 部分\n\n{body}\n")
    return "\n".join(header) + "\n" + "\n".join(sections)


def process_video(source: str, output: Path, *, language: str = "zh", model: str = "",
                  force_asr: bool = False, cookies_from_browser: str = "",
                  chunk_chars: int = 5000, transcript_output: Path | None = None,
                  progress=None, workdir: Path | None = None) -> dict:
    """完整流程：取字幕/转写 → 分段总结 → 写 Markdown；供 CLI 和 Web 后台任务复用。"""
    def report(stage: str, message: str = ""):
        print(f"[{stage}] {message}".strip(), flush=True)
        if progress:
            progress(stage, message)

    source_is_url = bool(re.match(r"^https?://", str(source)))
    owned_tmp = None
    if workdir is None:
        owned_tmp = tempfile.TemporaryDirectory(prefix="video-notes-")
        workdir = Path(owned_tmp.name)
    try:
        title = Path(source).stem
        duration = 0.0
        segments = None
        transcript_kind = ""
        if source_is_url:
            if not force_asr:
                report("提取字幕", "检查平台字幕…")
                title, duration, segments, _lang, transcript_kind = download_video_subtitle(
                    source, workdir, cookies_from_browser)
                if segments:
                    report("提取字幕", f"已获取{transcript_kind}（{len(segments)} 段）")
            if not segments:
                report("下载音频", "下载音频中…")
                audio, title, duration = download_audio(source, workdir, cookies_from_browser)
                report("语音转写", "使用 faster-whisper 转写（首次会加载/下载模型）…")
                segments = transcribe_audio(audio, language, model)
                transcript_kind = f"Whisper（{model or '环境默认模型'}）"
        else:
            path = Path(source)
            if not path.is_file():
                raise RuntimeError(f"找不到本地文件：{path}")
            report("语音转写", "使用 faster-whisper 转写…")
            segments = transcribe_audio(path, language, model)
            transcript_kind = f"Whisper（{model or '环境默认模型'}）"
            title = path.stem

        if not segments:
            raise RuntimeError("没有得到可用的字幕或转写内容")
        lines = segments_to_lines(segments)
        if not duration:
            duration = segments[-1][1] if segments else 0
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if transcript_output:
            transcript_path = Path(transcript_output)
            transcript_path.parent.mkdir(parents=True, exist_ok=True)
            transcript_path.write_text(
                f"# {title} 转写\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
        chunks = chunk_lines(lines, chunk_chars)
        report("整理笔记", f"共 {len(segments)} 段 / {len(chunks)} 个片段，开始整理…")
        markdown = build_notes_markdown(
            title, source, duration, transcript_kind, chunks, progress=progress)
        output.write_text(markdown, encoding="utf-8")
        return {
            "title": title,
            "duration": duration,
            "transcript_kind": transcript_kind,
            "notes": markdown,
            "output": str(output),
        }
    finally:
        if owned_tmp is not None:
            owned_tmp.cleanup()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="把视频整理成 Markdown 学习笔记")
    parser.add_argument("input", help="视频 URL 或本地视频/音频文件路径")
    parser.add_argument("--output", required=True, help="输出 Markdown 文件路径")
    parser.add_argument("--language", default="zh", help="识别语言，默认 zh；auto 自动检测")
    parser.add_argument("--model", default="", help="Whisper 模型名，默认沿用现有环境配置")
    parser.add_argument("--force-asr", action="store_true", help="即使有平台字幕也强制转写")
    parser.add_argument("--cookies-from-browser", default="",
                        help="浏览器 cookies（如 chrome / edge），用于需要登录的视频")
    parser.add_argument("--chunk-chars", type=int, default=5000)
    parser.add_argument("--transcript-output", default="",
                        help="可选：把带时间戳的完整转写另存到该路径")
    args = parser.parse_args(argv)
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    transcript_path = None
    if args.transcript_output:
        transcript_path = Path(args.transcript_output)
        if not transcript_path.is_absolute():
            transcript_path = ROOT / transcript_path
    result = process_video(
        args.input, output, language=args.language, model=args.model,
        force_asr=args.force_asr, cookies_from_browser=args.cookies_from_browser,
        chunk_chars=args.chunk_chars, transcript_output=transcript_path)
    print(f"已生成笔记：{output}")
    print("下一步可生成题目：")
    print(f"  python tools/generate_questions_from_docs.py --input \"{output}\" "
          f"--role \"<岗位>\" --source-name \"{result.get('title', '')}\" --license \"\" --count 30")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
