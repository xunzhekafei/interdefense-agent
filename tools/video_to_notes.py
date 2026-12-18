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
import time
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


def _wait_if_paused(pause_event=None, cancel_event=None) -> None:
    """暂停时阻塞当前工作线程，恢复后返回；取消优先于暂停。"""
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("任务已取消")
    while pause_event is not None and pause_event.is_set():
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("任务已取消")
        time.sleep(0.1)
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("任务已取消")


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
        real = {key: value for key, value in table.items()
                if "danmaku" not in str(key).lower()}
        for lang in PREFERRED_SUBTITLE_LANGS:
            if lang in real:
                return lang
        for lang in real:
            if str(lang).lower().startswith("zh"):
                return lang
        return next(iter(real), "") if real else ""

    lang = pick(manual)
    if lang:
        return lang, "manual"
    lang = pick(auto)
    if lang:
        return lang, "auto"
    return "", ""


def _friendly_ytdlp_error(error: Exception) -> Exception:
    message = str(error)
    if "Could not copy" in message and "cookie" in message.lower():
        return RuntimeError(
            "无法读取浏览器 Cookie 数据库：请完全关闭 Edge/Chrome 的所有窗口和后台进程"
            "（任务管理器结束 msedge.exe / chrome.exe），或改用 cookies.txt 上传")
    return error


ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def friendly_video_error(error) -> str:
    """把 yt-dlp / 网络异常整理成用户能看懂的一句话（去掉 ANSI 控制符和技术堆栈）。"""
    text = ANSI_ESCAPE_RE.sub("", str(error or "")).replace("\r", " ").strip()
    if not text:
        return "处理失败"
    low = text.lower()
    if "could not copy" in low and "cookie" in low:
        return "无法读取浏览器 Cookie 数据库：请完全关闭浏览器或改用 cookies.txt / 扫码登录"
    if ("failed to resolve" in low or "getaddrinfo failed" in low
            or "name or service not known" in low or "nodename nor servname" in low):
        return "网络连接失败：无法解析视频网站域名（DNS 失败或网络断开），请检查网络后重试"
    if "timed out" in low or "timeout" in low:
        return "请求超时：网络不稳定或平台响应过慢，请稍后重试"
    if "http error 412" in low or "status code 412" in low or " 412 " in text:
        return "平台拒绝了请求（HTTP 412）：访问可能被风控拦截，请稍后重试或更新 Cookie"
    if "http error 403" in low or "status code 403" in low:
        return "平台拒绝访问（HTTP 403）：可能需要登录 Cookie，或该分P受限"
    if "http error 404" in low or "status code 404" in low or "not found" in low and "video" in low:
        return "视频不存在或已下架（HTTP 404）"
    if ("got error" in low and "bytes read" in low or "incompleteread" in low
            or "connection reset" in low or "connection aborted" in low
            or "connection broken" in low):
        return "下载中断：网络连接不稳定，请重试"
    if "requested format is not available" in low:
        return "平台没有返回可用的音视频格式，请稍后重试或更新 yt-dlp"
    if "unsupported url" in low:
        return "这个链接暂不支持，请检查视频地址是否正确"
    if "没有得到可用的字幕" in text:
        return text[:200]
    # 去掉 yt-dlp 的 `ERROR: [BiliBili] BVxxx: ` 前缀，保留简明原因
    cleaned = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([^:：]{1,80}[:：]\s*)?", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return (cleaned or text)[:220]


def _cookie_opts(cookies_from_browser: str = "", cookies_file: str = "") -> dict:
    if cookies_file:
        return {"cookiefile": str(cookies_file)}
    if cookies_from_browser:
        return {"cookiesfrombrowser": (cookies_from_browser,)}
    return {}


def probe_video_subtitle(url: str, cookies_from_browser: str = "",
                         cookies_file: str = "") -> dict:
    """只探测该链接是否有可用平台字幕（不下载字幕/音频/video）。"""
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit(
            "处理 URL 需要 yt-dlp：先执行 pip install -r requirements-video.txt") from None
    cookie_opts = _cookie_opts(cookies_from_browser, cookies_file)
    info_opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                 "listsubtitles": True, **cookie_opts}
    try:
        with yt_dlp.YoutubeDL(info_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as error:
        raise _friendly_ytdlp_error(error) from error
    lang, kind = _pick_subtitle_lang(info)
    return {
        "title": str(info.get("title") or "").strip(),
        "duration": float(info.get("duration") or 0),
        "has_subtitle": bool(lang),
        "lang": lang,
        "kind": kind,
    }


def download_video_subtitle(url: str, workdir: Path, cookies_from_browser: str = "",
                            cookies_file: str = ""):
    """返回 (title, duration, subtitle_segments, language, kind)。无字幕返回 None。"""
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit(
            "处理 URL 需要 yt-dlp：先执行 pip install -r requirements-video.txt") from None
    cookie_opts = _cookie_opts(cookies_from_browser, cookies_file)
    # yt-dlp 默认只在需要时抓字幕元数据；不设 listsubtitles，extract_info 返回的
    # subtitles/automatic_captions 是空的，会误判「平台没有字幕」。
    info_opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                 "listsubtitles": True, **cookie_opts}
    try:
        with yt_dlp.YoutubeDL(info_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as error:
        raise _friendly_ytdlp_error(error) from error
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
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as error:
        raise _friendly_ytdlp_error(error) from error
    candidates = [p for p in workdir.glob("subtitle*")
                  if p.is_file() and p.suffix.lower() in (".vtt", ".srt", ".json")]
    for path in candidates:
        segments = parse_subtitle_file(path)
        if segments:
            return title, duration, segments, lang, f"平台字幕（{lang}，{kind}）"
    return title, duration, None, lang, ""


def download_audio(url: str, workdir: Path, cookies_from_browser: str = "",
                   cookies_file: str = "") -> tuple[Path, str, float]:
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit(
            "处理 URL 需要 yt-dlp：先执行 pip install -r requirements-video.txt") from None
    cookie_opts = _cookie_opts(cookies_from_browser, cookies_file)
    opts = {
        "quiet": True, "no_warnings": True,
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "audio.%(ext)s"),
        **cookie_opts,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as error:
        raise _friendly_ytdlp_error(error) from error
    title = str(info.get("title") or "视频笔记").strip()
    duration = float(info.get("duration") or 0)
    files = [p for p in workdir.glob("audio.*") if p.is_file()]
    if not files:
        raise SystemExit("yt-dlp 没有下载到音频文件")
    return files[0], title, duration


def transcribe_audio(path: Path, language: str = "zh", model_name: str = "",
                     cancel_event=None, pause_event=None) -> list[tuple[float, float, str]]:
    """用仓库已有的 faster-whisper 配置转写音视频文件（本地运行）。"""
    from backend.whisper_asr import ZH_PROMPT, WhisperRecognizer

    recognizer = WhisperRecognizer(model_name=model_name or None, language=language)
    recognizer.warmup()
    return recognizer.transcribe_file_segments(
        path, language=language, cancel_event=cancel_event, pause_event=pause_event)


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
                         transcript_kind: str, chunks: list[str], progress=None,
                         cancel_event=None, pause_event=None) -> str:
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
        _wait_if_paused(pause_event, cancel_event)
        if progress:
            progress("整理笔记", f"正在整理第 {index}/{len(chunks)} 段")
        body = summarize_chunk(chunk, index, len(chunks), title)
        sections.append(f"## 第 {index} 部分\n\n{body}\n")
    return "\n".join(header) + "\n" + "\n".join(sections)


def parse_parts(spec: str) -> list[int]:
    """解析分 P 范围：'1-10'、'1,3,5-7' 等；空串返回 []。"""
    text = str(spec or "").strip().replace("，", ",").replace("~", "-")
    if not text:
        return []
    parts: list[int] = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        if match:
            first, last = int(match.group(1)), int(match.group(2))
            if first < 1 or last < first:
                raise ValueError(f"分 P 范围不合法：{token}")
            parts.extend(range(first, last + 1))
        elif token.isdigit():
            value = int(token)
            if value < 1:
                raise ValueError(f"分 P 编号必须从 1 开始：{token}")
            parts.append(value)
        else:
            raise ValueError(f"分 P 范围格式应为 1-10 或 1,3,5-7：{token}")
    unique = list(dict.fromkeys(parts))
    if len(unique) > 500:
        raise ValueError("一次最多处理 500 集，请分段执行")
    return unique


def url_for_part(url: str, part: int) -> str:
    """B 站等以 ?p=N / &p=N 区分分 P 的链接，替换或追加 p 参数。"""
    if re.search(r"([?&])p=\d+", url):
        return re.sub(r"([?&]p=)\d+", lambda m: f"{m.group(1)}{part}", url, count=1)
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}p={part}"


def _strip_notes_header(markdown: str) -> str:
    lines = str(markdown or "").splitlines()
    while lines and (lines[0].startswith("# ") or lines[0].startswith(">")
                     or not lines[0].strip()):
        lines.pop(0)
    return "\n".join(lines).strip()


def _process_single(source: str, output: Path, *, language: str, model: str,
                    force_asr: bool, cookies_from_browser: str, cookies_file: str,
                    chunk_chars: int, transcript_output: Path | None,
                    progress, workdir: Path, cancel_event=None,
                    pause_event=None) -> dict:
    def check_cancel():
        _wait_if_paused(pause_event, cancel_event)

    def report(stage: str, message: str = ""):
        check_cancel()
        if progress:
            progress(stage, message)

    check_cancel()

    source_is_url = bool(re.match(r"^https?://", str(source)))
    title = Path(source).stem
    duration = 0.0
    segments = None
    transcript_kind = ""
    if source_is_url:
        if not force_asr:
            report("提取字幕", "检查平台字幕…")
            title, duration, segments, _lang, transcript_kind = download_video_subtitle(
                source, workdir, cookies_from_browser, cookies_file)
            if segments:
                report("提取字幕", f"已获取{transcript_kind}（{len(segments)} 段）")
        if not segments:
            check_cancel()
            report("下载音频", "下载音频中…")
            audio, title, duration = download_audio(
                source, workdir, cookies_from_browser, cookies_file)
            check_cancel()
            report("语音转写", "使用 faster-whisper 转写（首次会加载/下载模型）…")
            segments = transcribe_audio(audio, language, model,
                                        cancel_event=cancel_event, pause_event=pause_event)
            transcript_kind = f"Whisper（{model or '环境默认模型'}）"
    else:
        path = Path(source)
        if not path.is_file():
            raise RuntimeError(f"找不到本地文件：{path}")
        report("语音转写", "使用 faster-whisper 转写…")
        segments = transcribe_audio(path, language, model,
                                    cancel_event=cancel_event, pause_event=pause_event)
        transcript_kind = f"Whisper（{model or '环境默认模型'}）"
        title = path.stem

    if not segments:
        raise RuntimeError(
            "没有得到可用的字幕或转写内容（该集可能没有平台字幕，"
            "且下载到的音频近乎静音或无法识别，可稍后只重跑该集）")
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
    check_cancel()
    chunks = chunk_lines(lines, chunk_chars)
    report("整理笔记", f"共 {len(segments)} 段 / {len(chunks)} 个片段，开始整理…")
    markdown = build_notes_markdown(
        title, source, duration, transcript_kind, chunks, progress=progress,
        cancel_event=cancel_event, pause_event=pause_event)
    output.write_text(markdown, encoding="utf-8")
    return {
        "title": title,
        "duration": duration,
        "transcript_kind": transcript_kind,
        "notes": markdown,
        "output": str(output),
    }


def process_video(source: str, output: Path, *, language: str = "zh", model: str = "",
                  force_asr: bool = False, cookies_from_browser: str = "",
                  cookies_file: str = "", chunk_chars: int = 5000,
                  transcript_output: Path | None = None, parts: str = "",
                  progress=None, workdir: Path | None = None,
                  cancel_event=None, pause_event=None, on_part=None,
                  on_plan=None) -> dict:
    """完整流程：取字幕/转写 → 分段总结 → 写 Markdown。

    支持 B 站分 P 范围批量处理：每集完成时立即写出独立 Markdown 文件并回调
    ``on_part(episode)``；最后仍会汇总一份合并文档用于兼容。
    """
    def check_cancel():
        _wait_if_paused(pause_event, cancel_event)

    def report(stage: str, message: str = ""):
        check_cancel()
        print(f"[{stage}] {message}".strip(), flush=True)
        if progress:
            progress(stage, message)

    source_is_url = bool(re.match(r"^https?://", str(source)))
    part_numbers = parse_parts(parts) if source_is_url and str(parts or "").strip() else []
    owned_tmp = None
    if workdir is None:
        owned_tmp = tempfile.TemporaryDirectory(prefix="video-notes-")
        workdir = Path(owned_tmp.name)
    try:
        if not part_numbers:
            return _process_single(
                source, Path(output), language=language, model=model,
                force_asr=force_asr, cookies_from_browser=cookies_from_browser,
                cookies_file=cookies_file, chunk_chars=chunk_chars,
                transcript_output=transcript_output,
                progress=report, workdir=workdir, cancel_event=cancel_event,
                pause_event=pause_event)

        total = len(part_numbers)
        sections: list[str] = []
        episodes: list[dict] = []
        first_title = ""
        total_duration = 0.0
        kinds: set[str] = set()
        failed = 0
        out_suffix = output.suffix or ".md"

        def emit_part(episode: dict) -> None:
            episodes.append(episode)
            if on_part is not None:
                try:
                    on_part(episode)
                except Exception as callback_error:
                    print(f"[警告] 分集结果回调失败：{callback_error}", flush=True)

        # 多分 P 任务先探测字幕：有字幕的优先处理，需语音转写的排到最后，避免长视频
        # 一开始就卡在 Whisper 上，用户可以先拿到绝大部分有字幕分集的笔记。
        if not force_asr and len(part_numbers) > 1:
            report("检测字幕", f"开始检测 {total} 个分P是否有平台字幕（不下载视频）…")
            probe_rows: list[dict] = []
            for probe_index, part in enumerate(part_numbers, 1):
                check_cancel()
                report("检测字幕",
                       f"正在检测第 {probe_index}/{total} 个分P（P{part}）是否有平台字幕…")
                try:
                    info = probe_video_subtitle(
                        url_for_part(source, part), cookies_from_browser, cookies_file)
                    has_subtitle = bool(info.get("has_subtitle"))
                except Exception as probe_error:
                    if "Cookie 数据库" in str(probe_error):
                        raise RuntimeError(str(probe_error)) from probe_error
                    has_subtitle = None
                probe_rows.append({"part": part, "has_subtitle": has_subtitle})
            with_parts = [row["part"] for row in probe_rows if row["has_subtitle"] is True]
            without_parts = [row["part"] for row in probe_rows if row["has_subtitle"] is False]
            unknown_parts = [row["part"] for row in probe_rows if row["has_subtitle"] is None]
            subtitle_plan = {
                "total": len(part_numbers),
                "with_subtitle": len(with_parts),
                "without_subtitle": len(without_parts),
                "unknown": len(unknown_parts),
                "with_subtitle_parts": with_parts,
                "without_subtitle_parts": without_parts,
                "unknown_parts": unknown_parts,
            }
            if on_plan is not None:
                try:
                    on_plan(subtitle_plan)
                except Exception as callback_error:
                    print(f"[警告] 字幕检测结果回调失败：{callback_error}", flush=True)
            summary = (
                f"检测完成：有字幕 {len(with_parts)} 集，需语音转写 {len(without_parts)} 集"
                + (f"，检测失败/未知 {len(unknown_parts)} 集" if unknown_parts else "")
                + "；将先处理有字幕分集，语音转写分集排在最后"
            )
            print(f"[检测字幕] {summary}", flush=True)
            report("检测字幕", summary)
            part_numbers = with_parts + unknown_parts + without_parts
            total = len(part_numbers)

        for index, part in enumerate(part_numbers, 1):
            check_cancel()
            part_url = url_for_part(source, part)
            part_dir = workdir / f"p{part}"
            part_dir.mkdir(parents=True, exist_ok=True)

            def part_progress(stage: str, message: str = "", _index=index, _part=part):
                report(f"P{_part} · {stage}",
                       f"第 {_index}/{total} 个任务" + (f" · {message}" if message else ""))

            part_transcript = None
            if transcript_output:
                base = Path(transcript_output)
                part_transcript = base.with_name(
                    f"{base.stem}_p{part}{base.suffix or '.md'}")
            try:
                result = _process_single(
                    part_url, part_dir / "part.md", language=language, model=model,
                    force_asr=force_asr, cookies_from_browser=cookies_from_browser,
                    cookies_file=cookies_file, chunk_chars=chunk_chars,
                    transcript_output=part_transcript,
                    progress=part_progress, workdir=part_dir,
                    cancel_event=cancel_event, pause_event=pause_event)
                first_title = first_title or result["title"]
                total_duration += float(result.get("duration") or 0)
                if result.get("transcript_kind"):
                    kinds.add(result["transcript_kind"])
                body = _strip_notes_header(result["notes"])
                sections.append(
                    f"## 第 {part} 集 · {result['title']}\n\n{body}\n")
                part_output = output.with_name(f"{output.stem}_p{part}{out_suffix}")
                part_output.parent.mkdir(parents=True, exist_ok=True)
                part_output.write_text(result["notes"], encoding="utf-8")
                emit_part({
                    "part": part,
                    "title": result["title"],
                    "duration": float(result.get("duration") or 0),
                    "transcript_kind": result.get("transcript_kind") or "",
                    "status": "done",
                    "error": None,
                    "notes": result["notes"],
                    "output": str(part_output),
                })
            except Exception as error:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("任务已取消") from error
                if "Cookie 数据库" in str(error):
                    raise RuntimeError(str(error)) from error
                failed += 1
                friendly = friendly_video_error(error)
                report(f"P{part} · 失败", f"第 {index}/{total} 个任务 · {friendly}")
                sections.append(f"## 第 {part} 集\n\n> 处理失败：{friendly}\n")
                emit_part({
                    "part": part,
                    "title": f"第 {part} 集",
                    "duration": 0.0,
                    "transcript_kind": "",
                    "status": "error",
                    "error": friendly[:300],
                    "notes": "",
                    "output": "",
                })

        if failed == total:
            raise RuntimeError("所有分集都处理失败，请检查链接或 Cookie")
        title = first_title or Path(source).stem
        header = [
            f"# {title}（共 {total} 集）",
            "",
            f"> 来源：{source}",
            f"> 分集：{parts}",
            f"> 时长：{format_time(total_duration)}",
            f"> 转写方式：{'、'.join(sorted(kinds)) or '混合'}",
            "",
        ]
        markdown = "\n".join(header) + "\n" + "\n".join(sections)
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown, encoding="utf-8")
        return {
            "title": title,
            "duration": total_duration,
            "transcript_kind": f"分集处理（成功 {total - failed}/{total}）",
            "notes": markdown,
            "output": str(output),
            "parts": total,
            "failed": failed,
            "episodes": episodes,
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
    parser.add_argument("--cookies-file", default="",
                        help="Netscape 格式 cookies.txt 文件路径（与浏览器 cookie 二选一）")
    parser.add_argument("--parts", default="",
                        help="B 站分 P 范围，如 1-200 或 1,3,5-10；留空只处理当前链接")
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
        cookies_file=args.cookies_file, parts=args.parts,
        chunk_chars=args.chunk_chars, transcript_output=transcript_path)
    files = [item["output"] for item in (result.get("episodes") or [])
             if item.get("status") == "done" and item.get("output")]
    if files:
        for path in files:
            print(f"已生成分集笔记：{path}")
    else:
        print(f"已生成笔记：{output}")
    print("下一步可生成题目：")
    print(f"  python tools/generate_questions_from_docs.py --input \"{output}\" "
          f"--role \"<岗位>\" --source-name \"{result.get('title', '')}\" --license \"\" --count 30")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
