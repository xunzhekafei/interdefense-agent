"""YouTube / TikTok adapters. Network access is limited to explicit user requests."""

import html
import json
import math
import os
import re
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.parse import parse_qs, urlsplit

_DOMAINS = {
    "youtube": ("youtube.com", "youtube-nocookie.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "bilibili": ("bilibili.com", "b23.tv"),
    "vimeo": ("vimeo.com",),
    "ted": ("ted.com",),
    "douyin": ("douyin.com", "iesdouyin.com"),
}
NEW_PLATFORMS = ("youtube", "tiktok")
_MAX_CAPTION_BYTES = 16 * 1024 * 1024


def detect_platform(url):
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    for key, domains in _DOMAINS.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return key
    return "generic"


def youtube_ids(url):
    parsed = urlsplit(url)
    fields = parse_qs(parsed.query)
    path = parsed.path.strip("/").split("/")
    video = fields.get("v", [""])[0] if path[0] == "watch" else ""
    if (parsed.hostname or "").split(".")[-2:] == ["youtu", "be"]:
        video = path[0]
    elif path[0] in {"shorts", "embed", "live"} and len(path) > 1:
        video = path[1]
    playlist = fields.get("list", [""])[0]
    return tuple(v if re.fullmatch(r"[\w-]+", v, re.ASCII) else "" for v in (video, playlist))


def public_source(url, parts=""):
    """Keep only the fields needed to reopen a submitted YouTube or TikTok link."""
    platform = detect_platform(url)
    if platform == "youtube":
        video_id, playlist = youtube_ids(url)
        if parts and playlist:
            return "https://www.youtube.com/playlist?list=" + playlist
        if video_id:
            return "https://www.youtube.com/watch?v=" + video_id
    if platform == "tiktok":
        parsed = urlsplit(url)
        return "https://" + parsed.hostname + parsed.path
    return url


def validate_url(url, parts=""):
    parsed = urlsplit(url)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("请使用不含登录信息的视频链接")
    platform = detect_platform(url)
    if platform == "youtube":
        video, playlist = youtube_ids(url)
        if parts and not playlist:
            raise ValueError("选择集数需要 YouTube 播放列表链接")
        if playlist and not video and not parts:
            raise ValueError("请指定播放列表范围，例如 1-3")
        if not video and not playlist:
            raise ValueError("请使用 YouTube 单视频或播放列表链接")
    elif platform == "tiktok":
        if parts:
            raise ValueError("TikTok 只支持单视频，请清空分集范围")
        path = parsed.path.rstrip("/")
        short = parsed.hostname in ("vm.tiktok.com", "vt.tiktok.com") and re.fullmatch(r"/[\w-]+", path)
        if not short and not re.fullmatch(r"/(?:@[^/]+/video/\d+|t/[\w-]+)", path):
            raise ValueError("请提供 TikTok 单视频或分享短链，不支持主页、合集或标签页")


_HUMAN_CHECK = "YouTube 要求真人验证，匿名访问受阻。可使用发布方提供的公开字幕或上传已获授权的视频"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _ocw_text(url):
    # Only called with validated MIT URLs. Never forward platform headers or cookies.
    with build_opener(_NoRedirect()).open(url, timeout=12) as response:
        raw = response.read(_MAX_CAPTION_BYTES + 1)
    if len(raw) > _MAX_CAPTION_BYTES:
        raise ValueError("caption size limit")
    return raw.decode("utf-8-sig")


def _ocw_caption(video_id, download):
    """Opt-in catalog of course pages. Verify both the embed and the track on the publisher site."""
    catalog = os.getenv("VIDEO_OCW_CATALOG")
    if not catalog or not re.fullmatch(r"[\w-]{11}", video_id, re.ASCII):
        return None
    try:
        with open(catalog, encoding="utf-8-sig") as f:
            entry = json.load(f).get(video_id)
        if not entry:
            return None
        page = entry["page"]
        course = re.fullmatch(r"https://ocw\.mit\.edu(/courses/[\w-]+/)(?:[\w-]+/)+", page, re.ASCII)
        if not course:
            raise ValueError
        body = _ocw_text(page)
        tracks = re.findall(r'<track\b[^>]*\bsrc="([^"]+)"', body)
        path = next(p for p in tracks if re.fullmatch(re.escape(course[1]) + r"[\da-f]{32}_" + video_id + r"\.vtt", p))
        if f'https://www.youtube.com/embed/{video_id}"' not in body:
            raise ValueError
        result = dict(
            title=entry["title"],
            video_id=video_id,
            duration=0,
            has_subtitle=True,
            lang="en",
            kind="publisher",
            key="en",
            translated=None,
            caption_source=page,
            error="",
        )
        if download:
            from tools.video_to_notes import parse_vtt_srt

            segments = parse_vtt_srt(_ocw_text("https://ocw.mit.edu" + path))
            if not segments:
                raise ValueError
            result.update(segments=segments, duration=segments[-1][1])
        return result
    except (OSError, ValueError, LookupError, TypeError, AttributeError, StopIteration, HTTPException):
        raise RuntimeError("YouTube 要求真人验证，且 MIT 课程页的对应字幕无法获取或核验") from None


def friendly_error(error):
    msg = str(error).lower()
    rules = [
        (("single video required",), "只支持已发布的单视频，不支持直播或合集"),
        (("caption size limit",), "字幕文件过大，请改用其他视频"),
        (("could not copy", "cookie database"), "无法读取浏览器 Cookie 数据库，请关闭浏览器后重试或上传 cookies.txt"),
        (
            ("private video", "private account", "members-only", "drm", "premium", "paywall"),
            "视频为私有、付费或受保护内容，无法处理",
        ),
        (("not a bot",), _HUMAN_CHECK),
        (("429", "too many requests"), "平台请求频率受限，请稍后重试"),
        (
            ("javascript runtime", "js runtime", "challenge solver", "ejs:"),
            "YouTube 脚本运行环境不可用，请检查 Node 和 yt-dlp 组件",
        ),
        (("po token", "po_token"), "平台要求额外授权，当前会话无法读取该视频"),
        (("geo restricted", "not available in your country", "not available in your region"), "该视频在当前地区不可用"),
        (
            ("sign in", "cookie", "login", "403", "401", "not a bot", "captcha"),
            "平台拒绝访问，请确认视频公开且当前账号有权限，必要时更新该平台 Cookie",
        ),
        (
            ("timeout", "timed out", "connection", "network", "reset", "proxy", "resolve", "ssl"),
            "无法连接视频平台，请检查本机网络或代理配置后重试",
        ),
        (("unavailable", "not found", "404", "removed", "unsupported url"), "视频不存在、已下架或链接格式不受支持"),
    ]
    return RuntimeError(
        next(
            (text for keys, text in rules if any(s in msg for s in keys)),
            "视频平台处理失败，请检查公开链接、访问权限和 yt-dlp 版本",
        )
    )


class _Quiet:
    # yt-dlp may include signed URLs in diagnostics. Do not log them.
    def debug(self, msg):
        pass

    warning = error = debug


def _published_only(info, *, incomplete=False):
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise ValueError("single video required")
    if info.get("availability") in ("private", "premium_only", "subscriber_only") or info.get("has_drm"):
        raise ValueError("private video")


def ytdlp_opts(platform, cookies_from_browser="", cookies_file=""):
    opts = dict(
        quiet=True,
        no_warnings=True,
        logger=_Quiet(),
        noplaylist=True,
        socket_timeout=15,
        retries=1,
        extractor_retries=1,
        fragment_retries=1,
    )
    if cookies_file:
        opts["cookiefile"] = str(cookies_file)
    elif cookies_from_browser:
        opts["cookiesfrombrowser"] = (cookies_from_browser,)
    if platform in NEW_PLATFORMS:
        opts["match_filter"] = _published_only
        proxy = os.getenv("VIDEO_PROXY") or os.getenv("YTDLP_PROXY")
        if proxy:
            opts["proxy"] = proxy
    if platform == "youtube":
        runtime, _, path = (os.getenv("YTDLP_JS_RUNTIME") or "node").partition(":")
        if runtime not in {"node", "deno", "bun", "quickjs"}:
            raise ValueError("YTDLP_JS_RUNTIME 应使用 node、deno、bun 或 quickjs")
        opts["js_runtimes"] = {runtime: {"path": path} if path else {}}
    return opts


def _client(opts):
    try:
        import yt_dlp
    except ImportError:
        raise RuntimeError("请先安装 requirements-video.txt 中的 yt-dlp") from None
    return yt_dlp.YoutubeDL(opts)


def _include_tiktok_sources(client):
    # yt-dlp may discard Source when reducing subtitleInfos to URL + format.
    # Keep the metadata on this client only, without another network request.
    from yt_dlp.extractor.tiktok import TikTokIE

    class WithSources(TikTokIE):
        @classmethod
        def ie_key(cls):
            return TikTokIE.ie_key()

        def _get_subtitles(self, detail, *args, **kwargs):
            tracks = super()._get_subtitles(detail, *args, **kwargs)
            video = detail.get("video") or {}
            items = list(video.get("subtitleInfos") or [])
            items.extend((video.get("cla_info") or {}).get("caption_infos") or [])
            sources = {
                i.get("Url") or i.get("url"): i.get("Source") or i.get("source") for i in items if isinstance(i, dict)
            }
            for entries in (tracks or {}).values():
                for rec in entries:
                    src = sources.get(rec.get("url")) if rec.get("url") else None
                    if src:
                        rec["Source"] = src
            return tracks

    client.add_info_extractor(WithSources())


def resolve_episodes(url, parts, cookies_from_browser="", cookies_file=""):
    from tools.video_to_notes import parse_parts, url_for_part

    numbers = parse_parts(parts)
    validate_url(url, parts)
    if not numbers:
        return [dict(index=1, title="", url=url)]
    platform = detect_platform(url)
    if platform != "youtube":
        return [dict(index=i, title="", url=url_for_part(url, i)) for i in numbers]
    _, playlist = youtube_ids(url)
    opts = ytdlp_opts(platform, cookies_from_browser, cookies_file)
    opts.update(
        noplaylist=False, extract_flat="in_playlist", skip_download=True, playlist_items=",".join(map(str, numbers))
    )
    try:
        with _client(opts) as client:
            info = client.extract_info("https://www.youtube.com/playlist?list=" + playlist, download=False)
            entries = list(info.get("entries") or [])
    except Exception as exc:
        raise friendly_error(exc) from None
    selected = {}
    for pos, entry in enumerate(entries):
        if not entry or pos >= len(numbers):
            continue
        # A short response may omit unavailable entries. Position alone is ambiguous.
        if not entry.get("playlist_index") and len(entries) != len(numbers):
            continue
        index = int(entry.get("playlist_index") or numbers[pos])
        video = str(entry.get("id") or "")
        if index in numbers and re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            selected[index] = dict(
                index=index,
                title=str(entry.get("title") or f"第 {index} 集"),
                url="https://www.youtube.com/watch?v=" + video,
            )
    missing = [str(n) for n in numbers if n not in selected]
    if missing:
        raise ValueError("播放列表中找不到这些集数，请检查范围与权限：" + ",".join(missing))
    return [selected[n] for n in numbers]


def normalize_lang(lang):
    code = re.sub(r"-orig$", "", lang.replace("_", "-"), flags=re.I)
    base = code.split("-")[0].lower()
    if base in ("zh", "cmn", "zho"):
        return "zh-Hant" if re.search(r"hant|tw|hk", code, re.I) else "zh-Hans"
    return {"eng": "en", "spa": "es", "jpn": "ja", "kor": "ko", "fra": "fr"}.get(base, base)


def select_track(info, platform):
    """Rank supported formats, keeping the exact chosen record (not a language regex)."""
    candidates = []
    audio_lang = normalize_lang(info.get("language") or "")
    for table, kind in (("subtitles", "manual"), ("automatic_captions", "auto")):
        for key, tracks in (info.get(table) or {}).items():
            if key.lower() in {"live_chat", "comments"}:
                continue
            for entry in tracks or []:
                if not isinstance(entry, dict):
                    continue
                ext = str(entry.get("ext") or "").lower()
                if ext not in ("json3", "vtt", "srt", "json") or not (entry.get("url") or entry.get("data")):
                    continue
                source = str(entry.get("Source") or entry.get("source") or "").upper()
                query = parse_qs(urlsplit(entry.get("url") or "").query)
                translated = (
                    source == "MT"
                    or bool(query.get("tlang"))
                    or bool(entry.get("translated"))
                    or bool(re.fullmatch(r"[a-z]{2,3}(?:-[A-Z][a-z]{3})?-[a-z]{2,3}(?:-[A-Z]{2})?", key))
                )
                if translated:
                    continue
                original = key.endswith("-orig")
                lang = normalize_lang(key)
                actual = kind
                if platform == "tiktok":
                    actual = {"ASR": "auto", "LC": "manual"}.get(source, "auto" if kind == "auto" else "unknown")
                preferred = {"zh-Hans": 0, "zh-Hant": 1, "en": 2}.get(lang, 3)
                score = (
                    actual != "manual",
                    not original,
                    actual == "unknown",
                    lang != audio_lang,
                    preferred,
                    ("json3", "vtt", "srt", "json").index(ext),
                )
                candidates.append(
                    (
                        score,
                        dict(
                            key=key,
                            lang=lang,
                            kind=actual,
                            translated=False if original or source in ("ASR", "LC") or actual == "manual" else None,
                            entry=entry,
                        ),
                    )
                )
    return min(candidates, key=lambda x: x[0])[1] if candidates else None


def parse_json3(text):
    obj = json.loads(text.lstrip("\ufeff"))
    if not isinstance(obj, dict):
        return []
    result = []
    for event in obj.get("events") or obj.get("utterances") or []:
        if not isinstance(event, dict):
            continue
        try:
            start = float(event.get("tStartMs", event.get("start_time"))) / 1000
            end = (
                float(event["end_time"]) / 1000
                if "end_time" in event
                else start + float(event.get("dDurationMs") or 2000) / 1000
            )
        except (ValueError, TypeError):
            continue
        if not math.isfinite(start + end) or start < 0 or end <= start:
            continue
        raw = event.get("text") or "".join(
            str(s.get("utf8") or "") for s in event.get("segs") or [] if isinstance(s, dict)
        )
        line = " ".join(html.unescape(raw).split())
        if not line:
            continue
        if result and result[-1][2] == line and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], end), line)
        else:
            result.append((start, end, line))
    return result


def _read(url, download, cookies_from_browser, cookies_file):
    from tools.video_to_notes import parse_vtt_srt

    platform = detect_platform(url)
    validate_url(url)
    opts = ytdlp_opts(platform, cookies_from_browser, cookies_file)
    opts.update(
        skip_download=True, writesubtitles=True, writeautomaticsub=True, subtitleslangs=["-all"], playlist_items="1"
    )
    try:
        with _client(opts) as client:
            if platform == "tiktok":
                _include_tiktok_sources(client)
            info = client.extract_info(url, download=False)
            if not info or info.get("_type") in ("playlist", "multi_video") or info.get("is_live"):
                raise ValueError("single video required")
            _published_only(info)
            track = select_track(info, platform)
            result = dict(
                title=info.get("title") or "视频笔记",
                duration=float(info.get("duration") or 0),
                video_id=str(info.get("id") or ""),
                has_subtitle=bool(track),
                error="",
                lang="",
                kind="",
                translated=None,
            )
            if track:
                result.update({k: track[k] for k in ("lang", "kind", "translated", "key")})
            if not download:
                return result
            result["segments"] = []
            if not track:
                return result
            entry = track["entry"]
            text = entry.get("data")
            if text is None:
                from yt_dlp.networking import Request

                request = Request(entry["url"], headers=entry.get("http_headers") or info.get("http_headers") or {})
                with client.urlopen(request) as stream:
                    data = stream.read(_MAX_CAPTION_BYTES + 1)
                if len(data) > _MAX_CAPTION_BYTES:
                    raise ValueError("caption size limit")
                text = data.decode("utf-8-sig", errors="replace")
            if entry["ext"].lower() in ("json3", "json"):
                result["segments"] = parse_json3(text)
            else:
                result["segments"] = parse_vtt_srt(text)
            return result
    except Exception as exc:
        error = friendly_error(exc)
        if platform == "youtube" and str(error) == _HUMAN_CHECK and not (cookies_from_browser or cookies_file):
            alternate = _ocw_caption(youtube_ids(url)[0], download)
            if alternate:
                return alternate
        raise error from None


def probe_subtitle(url, cookies_from_browser="", cookies_file=""):
    try:
        return _read(url, False, cookies_from_browser, cookies_file)
    except (RuntimeError, ValueError) as exc:
        return dict(
            title="", duration=0, video_id="", has_subtitle=False, lang="", kind="", translated=None, error=str(exc)
        )


def download_subtitle(url, workdir, cookies_from_browser="", cookies_file=""):
    # Keep a workdir argument for compatibility. Signed caption URLs stay in memory.
    return _read(url, True, cookies_from_browser, cookies_file)


def public_error(exc):
    """Do not expose signed URLs, filenames, credentials or raw downloader traces."""
    text = str(exc)
    if text.startswith("语音模型加载失败"):
        return "语音模型加载失败，请检查本机模型目录和下载网络"
    if isinstance(exc, (ValueError, RuntimeError)) and re.match(r"[\u4e00-\u9fff]", text):
        if not re.search(r"https?://|cookie=|token=|[a-z]:[\\/]", text, re.I):
            return text[:180]
    return str(friendly_error(exc))
