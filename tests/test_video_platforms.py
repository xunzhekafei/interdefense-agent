"""Offline tests: no network, real credentials, model files or external API."""

import io
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.video_history import canonical_key
from backend.video_jobs import VideoJobManager
from tools import video_platforms as vp
from tools import video_to_notes as notes

Y = "https://www.youtube.com/watch?v=abcdefghijk"
P = "https://www.youtube.com/playlist?list=PLexample"
T = "https://www.tiktok.com/@demo/video/12345"
SHORT = "https://vm.tiktok.com/Zabc/"
JSON3 = """{"events":[{"tStartMs":1500,"dDurationMs":2100,"segs":[{"utf8":"one "},{"utf8":"&amp; two"}]},
          {"tStartMs":3600,"segs":[{"utf8":"\\n"}]},{"tStartMs":"bad"},{"tStartMs":4000,"segs":[{"utf8":"结束"}]}]}"""
SRT = "1\n00:00:00,250 --> 00:00:02,000\n测试字幕\n"


class Stub:
    def __init__(self, info):
        self.info = info
        self.calls, self.requests, self.options = [], [], []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def extract_info(self, url, download):
        self.calls.append((url, download))
        if isinstance(self.info, Exception):
            raise self.info
        return self.info

    def urlopen(self, request):
        self.requests.append(request.url)
        return io.BytesIO(JSON3.encode())


def mock_client(monkeypatch, info):
    stub = Stub(info)

    def factory(opts):
        stub.options.append(opts)
        return stub

    monkeypatch.setattr(vp, "_client", factory)
    monkeypatch.setattr(vp, "_include_tiktok_sources", lambda c: None)
    return stub


@pytest.mark.parametrize(
    "url,expected",
    [
        (Y, "youtube"),
        ("https://youtu.be/abcdefghijk", "youtube"),
        (SHORT, "tiktok"),
        ("https://www.bilibili.com/video/BV1", "bilibili"),
        ("https://youtube.com.invalid/video", "generic"),
        ("https://abc.test/?foo=bilibili.com", "generic"),
    ],
)
def test_hosts(url, expected):
    assert vp.detect_platform(url) == expected


def test_keys():
    assert canonical_key(Y) == canonical_key("https://youtu.be/abcdefghijk?t=2")
    assert canonical_key(Y) == canonical_key("https://youtube.com/shorts/abcdefghijk")
    assert canonical_key(Y) == canonical_key("https://youtube.com/embed/abcdefghijk")
    assert canonical_key(Y + "&list=PLexample") == canonical_key(Y)
    assert canonical_key(P, "1-3") == canonical_key(Y + "&list=PLexample", "1,2,3")
    assert canonical_key(P, "1") != canonical_key(P, "2")
    assert canonical_key(T) == canonical_key(SHORT, video_id="12345")
    assert canonical_key(T) == canonical_key(T + "?share_id=9")
    assert canonical_key("https://vimeo.com/123") == canonical_key("https://player.vimeo.com/video/123")
    assert canonical_key("https://www.bilibili.com/video/BV1X?p=2") == "bilibili:BV1X:2"


@pytest.mark.parametrize(
    "url,parts",
    [
        (P, ""),
        (T, "2"),
        (Y, "1"),
        ("https://www.tiktok.com/@abc", ""),
        ("https://youtube.com/@channel", ""),
        ("https://me:pass@youtube.com/watch?v=abc", ""),
    ],
)
def test_invalid_modes(url, parts):
    with pytest.raises(ValueError):
        vp.validate_url(url, parts)


def test_bounds():
    for spec in ("0", "1-99999999999", "4-2", ",", "1-501"):
        with pytest.raises(ValueError):
            notes.parse_parts(spec)


def test_json3(tmp_path):
    f = tmp_path / "a.json3"
    f.write_text(JSON3, encoding="utf8")
    assert notes.parse_subtitle_file(f) == [(1.5, 3.6, "one & two"), (4.0, 6.0, "结束")]
    assert vp.parse_json3('{"utterances":[{"start_time":500,"end_time":1400,"text":"hello"}]}') == [(0.5, 1.4, "hello")]
    assert vp.parse_json3('{"events":[{"segs":[]},null]}') == []


def test_vtt_rolling():
    data = "WEBVTT\n\n00:00.000 --> 00:01.000\nA\nB\n\n00:01.000 --> 00:02.000\nB\n<c>C</c>\n"
    assert [s[2] for s in notes.parse_vtt_srt(data)] == ["A B", "C"]


def test_youtube_single_original(monkeypatch, tmp_path):
    pytest.importorskip("yt_dlp")
    info = {
        "title": "Lesson",
        "duration": 10,
        "id": "abcdefghijk",
        "subtitles": {"live_chat": [{"ext": "json"}]},
        "automatic_captions": {
            "zh-Hans": [{"ext": "vtt", "url": "https://example.org/?tlang=zh"}],
            "en-de-DE": [{"ext": "json3", "data": JSON3}],
            "en": [{"ext": "vtt", "data": SRT}],
            "en-orig": [{"ext": "vtt"}, {"ext": "json3", "url": "https://example.org/en"}],
        },
    }
    stub = mock_client(monkeypatch, info)
    probe = vp.probe_subtitle(Y)
    assert probe["lang"] == "en" and probe["kind"] == "auto" and probe["key"] == "en-orig"
    assert not stub.requests and all(not flag for _, flag in stub.calls)
    assert stub.options[0]["skip_download"] and stub.options[0]["noplaylist"]
    result = vp.download_subtitle(Y, tmp_path)
    assert result["segments"][0][2] == "one & two" and result["translated"] is False
    assert stub.requests == ["https://example.org/en"]
    assert notes._pick_subtitle_lang(dict(info, extractor_key="Youtube")) == ("en-orig", "auto")


def test_manual_before_auto():
    info = {
        "subtitles": {"fr": [{"ext": "srt", "data": SRT}]},
        "automatic_captions": {"en-orig": [{"ext": "json3", "data": JSON3}]},
    }
    assert vp.select_track(info, "youtube")["kind"] == "manual"


@pytest.mark.parametrize("key,expected", [("eng-US", "en"), ("cmn-Hans-CN", "zh-Hans"), ("spa-ES", "es")])
def test_tiktok_source(monkeypatch, tmp_path, key, expected):
    stub = mock_client(
        monkeypatch,
        {
            "id": "12345",
            "subtitles": {
                key: [
                    {"ext": "srt", "Source": "MT", "data": SRT.replace("测试", "错")},
                    {"ext": "srt", "Source": "ASR", "data": SRT},
                ]
            },
        },
    )
    result = vp.download_subtitle(SHORT, tmp_path)
    assert result["lang"] == expected and result["kind"] == "auto"
    assert result["segments"][0][2] == "测试字幕" and not stub.requests
    assert stub.options[0]["writesubtitles"]


def test_extractor_preserves_source(monkeypatch):
    pytest.importorskip("yt_dlp")
    from yt_dlp.extractor.tiktok import TikTokIE

    captured = []
    vp._include_tiktok_sources(SimpleNamespace(add_info_extractor=captured.append))
    assert captured[0].ie_key() == TikTokIE.ie_key()
    detail = {
        "video": {
            "subtitleInfos": [
                {"Url": "https://test.example/file", "LanguageCodeName": "eng-US", "Source": "MT", "Format": "webvtt"}
            ]
        }
    }
    table = captured[0]._get_subtitles(detail, "123", None)
    assert table["eng-US"][0]["Source"] == "MT"
    assert not vp.select_track({"subtitles": table}, "tiktok")


def test_episodes(monkeypatch):
    stub = mock_client(
        monkeypatch,
        {
            "entries": [
                {"id": "abcdefghijk", "playlist_index": 2, "title": "B"},
                {"id": "01234567890", "playlist_index": 4, "title": "D"},
            ]
        },
    )
    items = vp.resolve_episodes(Y + "&list=PLexample", "2,4")
    assert [i["index"] for i in items] == [2, 4] and items[0]["url"] == Y
    assert stub.calls == [(P, False)] and stub.options[0]["playlist_items"] == "2,4"
    assert stub.options[0]["extract_flat"] == "in_playlist"
    with pytest.raises(ValueError, match="5"):
        vp.resolve_episodes(P, "2,4,5")


def test_partial(monkeypatch, tmp_path):
    mock_client(
        monkeypatch, {"entries": [{"id": "abcdefghijk", "title": "First"}, {"id": "01234567890", "title": "Second"}]}
    )

    def fake(source, output, **kwargs):
        if source == Y:
            return dict(title="First", notes="# First\n\n- test", duration=4, transcript_kind="auto")
        raise RuntimeError("https://test.example?token=secret")

    monkeypatch.setattr(notes, "_process_single", fake)
    result = notes.process_video(P, tmp_path / "out.md", parts="1-2", workdir=tmp_path)
    assert result["failed"] == 1 and result["duration"] == 4
    assert result["episodes"][1]["title"] == "Second" and "secret" not in result["notes"]


@pytest.mark.parametrize("url", [T, Y])
def test_no_caption_fallback(monkeypatch, tmp_path, url):
    mock_client(monkeypatch, {"subtitles": {"en": [{"ext": "srt", "Source": "MT", "data": SRT}]}})
    seen = []
    monkeypatch.setattr(notes, "download_audio", lambda *a, **kw: (tmp_path / "a.mp4", "demo", 10))
    monkeypatch.setattr(notes, "transcribe_audio", lambda path, lang, model, **kwargs: seen.append(lang) or [(0, 2, "你好")])
    monkeypatch.setattr(notes, "summarize_chunk", lambda chunk, *args: chunk)
    result = notes.process_video(url, tmp_path / "a.md", workdir=tmp_path, language="auto")
    assert "Whisper" in result["notes"] and "你好" in result["notes"] and seen == ["auto"]


def test_access_error_never_becomes_missing_subtitles(monkeypatch, tmp_path):
    mock_client(monkeypatch, RuntimeError("HTTP Error 429 https://bad?token=secret"))
    monkeypatch.setattr(notes, "download_audio", lambda *a, **kw: pytest.fail("ASR"))
    probe = vp.probe_subtitle(Y)
    assert "频率" in probe["error"] and "secret" not in probe["error"]
    with pytest.raises(RuntimeError, match="频率"):
        notes.process_video(Y, tmp_path / "out.md", workdir=tmp_path)


@pytest.mark.parametrize(
    "msg,hint",
    [("private video", "私有"), ("timed out", "网络"), ("HTTP 403", "权限"), ("DRM", "受保护"), ("js runtime", "Node")],
)
def test_errors(msg, hint):
    assert hint in str(vp.friendly_error(Exception(msg)))


def test_config(monkeypatch):
    monkeypatch.setenv("VIDEO_PROXY", "http://localhost:3128")
    monkeypatch.setenv("YTDLP_JS_RUNTIME", "node:D:/node.exe")
    opts = vp.ytdlp_opts("youtube", "edge", "youtube.txt")
    assert opts["cookiefile"] == "youtube.txt" and "cookiesfrombrowser" not in opts
    assert opts["js_runtimes"]["node"]["path"] == "D:/node.exe"
    assert opts["proxy"] == vp.ytdlp_opts("tiktok")["proxy"]
    assert "proxy" not in vp.ytdlp_opts("bilibili")
    monkeypatch.setenv("YTDLP_POT_SERVER_HOME", "D:/pot/server")
    pot = vp.ytdlp_opts("youtube")["extractor_args"]["youtubepot-bgutilscript"]
    assert pot["server_home"] == ["D:/pot/server"]


def wait_for(manager, job):
    for _ in range(200):
        item = manager.get(job["id"])
        if item["status"] in ("done", "error"):
            return item
        time.sleep(0.02)
    pytest.fail("job did not finish")


def test_cookie_and_identity(tmp_path, monkeypatch):
    manager = VideoJobManager(tmp_path)
    calls = []

    def fake(source, output, **kwargs):
        calls.append(kwargs["cookies_file"])
        return dict(title="test", notes="ok", metadata={"video_id": "12345"})

    monkeypatch.setattr(notes, "process_video", fake)
    try:
        for name in ["youtube", "bilibili", "tiktok"]:
            (manager.cookie_dir / (name + ".txt")).write_text("test", encoding="ascii")
        first = wait_for(manager, manager.submit_url("a", SHORT))
        assert Path(calls[0]).name == "tiktok.txt"
        assert manager.submit_url("a", T)["duplicate"]
        assert not manager.get(first["id"], "b") and not manager.history("b")
        assert not manager.delete_finished(first["id"], "b")
        assert manager.delete_finished(first["id"], "a") and not manager.get(first["id"])
        wait_for(manager, manager.submit_url("a", Y))
        assert Path(calls[-1]).name == "youtube.txt"
        wait_for(manager, manager.submit_url("a", "https://example.org/?host=bilibili.com"))
        assert calls[-1] == ""
    finally:
        manager.close()


def test_job_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "process_video", lambda *a, **kw: {"notes": "foo", "title": "title"})
    app = create_app(tmp_path, recognizer=None)
    with TestClient(app) as c:
        assert c.post("/api/video-jobs", data={"url": T, "parts": "2"}).status_code == 400
        assert c.post("/api/video-jobs", data={"url": P}).status_code == 400
        created = c.post("/api/video-jobs", data={"url": Y}).json()
        wait_for(app.state.video_jobs, created)
        route = "/api/video-jobs/" + created["id"]
        assert c.get(route).json()["notes"] == "foo"
        assert c.get("/api/video-jobs").json()["jobs"][0]["id"] == created["id"]
        assert c.get("/api/video-jobs?scope=platforms").json()[0]["id"] == created["id"]
        assert c.post("/api/video-jobs", data={"url": Y}).json()["duplicate"]
        repeat = c.post("/api/video-jobs", data={"url": Y, "repeat": "true"}).json()
        assert repeat["id"] != created["id"]
        assert c.delete(route).status_code == 200 and c.get(route).status_code == 404


def test_translation_fallback_and_chat():
    info = {
        "subtitles": {"live_chat": [{"ext": "json", "data": "{}"}]},
        "automatic_captions": {
            "en-de-DE": [{"ext": "json3", "data": JSON3}],
            "zh-Hans": [{"ext": "srt", "url": "https://test.example/?tlang=zh"}],
        },
    }
    assert vp.select_track(info, "youtube") is None


def test_subtitle_route_no_audio(monkeypatch, tmp_path):
    info = {
        "title": "教程",
        "id": "12345",
        "duration": 2,
        "subtitles": {"cmn-Hans-CN": [{"ext": "srt", "data": SRT, "Source": "LC"}]},
    }
    mock_client(monkeypatch, info)
    monkeypatch.setattr(notes, "download_audio", lambda *a, **kw: pytest.fail("should not download audio"))
    monkeypatch.setattr(notes, "summarize_chunk", lambda chunk, *args: chunk)
    result = notes.process_video(T, tmp_path / "t.md", workdir=tmp_path)
    assert result["metadata"]["kind"] == "manual"
    assert result["metadata"]["video_id"] == "12345"
    assert "测试字幕" in result["notes"] and "人工" in result["transcript_kind"]


def test_guard():
    opts = vp.ytdlp_opts("youtube")
    for info in ({"availability": "private"}, {"has_drm": True}, {"is_live": True}):
        with pytest.raises(ValueError):
            opts["match_filter"](info)


def test_no_cookie_path_in_error():
    assert "secret" not in vp.public_error(RuntimeError("语音模型加载失败：D:/secret"))


def test_ocw_match(monkeypatch, tmp_path):
    mock_client(monkeypatch, RuntimeError("Sign in to confirm you’re not a bot"))
    page = "https://ocw.mit.edu/courses/python/resources/intro/"
    path = "/courses/python/" + "a" * 32 + "_abcdefghijk.vtt"
    catalog = tmp_path / "catalog.json"
    catalog.write_text('{"abcdefghijk":{"title":"Intro","page":"' + page + '"}}', encoding="utf8")
    monkeypatch.setenv("VIDEO_OCW_CATALOG", str(catalog))
    pages = {
        page: f'"https://www.youtube.com/embed/abcdefghijk"<track src="{path}">',
        "https://ocw.mit.edu" + path: SRT,
    }
    monkeypatch.setattr(vp, "_ocw_text", pages.__getitem__)
    monkeypatch.setattr(notes, "summarize_chunk", lambda *a: "### Hello")
    monkeypatch.setattr(notes, "download_audio", lambda *a, **kw: pytest.fail("ASR"))
    assert vp.probe_subtitle(Y)["kind"] == "publisher"
    result = notes.process_video(Y, tmp_path / "notes.md", workdir=tmp_path)
    assert result["metadata"]["caption_source"] == page
    assert page in result["notes"] and "字幕截止" in result["notes"] and result["duration"] == 2
    assert "真人验证" in vp.probe_subtitle(Y, cookies_file="example")["error"]
    assert "真人验证" in vp.probe_subtitle(Y.replace("abcdefghijk", "abcdefghijl"))["error"]
    for bad in (
        pages[page].replace("embed/a", "embed/b"),
        pages[page].replace("_a", "_b"),
        pages[page].replace('src="/', 'src="https://other.example/'),
    ):
        pages[page] = bad
        assert "核验" in vp.probe_subtitle(Y)["error"]
    catalog.write_text(catalog.read_text().replace("ocw.mit.edu", "other.example"))
    monkeypatch.setattr(vp, "_ocw_text", lambda url: pytest.fail("unexpected request"))
    assert "核验" in vp.probe_subtitle(Y)["error"]


@pytest.mark.parametrize("reason", ["private video", "HTTP 403", "DRM", "429", "sign in"])
def test_no_publisher_for_denied_content(monkeypatch, reason):
    mock_client(monkeypatch, RuntimeError(reason))
    monkeypatch.setattr(vp, "_ocw_caption", lambda *a: pytest.fail("unexpected lookup"))
    assert vp.probe_subtitle(Y)["error"]


def test_extract_never_imports_agent(monkeypatch):
    import sys

    monkeypatch.setenv("VIDEO_NOTES_MODE", "extract")
    monkeypatch.setitem(sys.modules, "agent", None)
    chunk = "[00:01] The following content is provided under a Creative\n[00:03] Commons license.\n"
    chunk += "[00:12] 为什么屏幕没有显示结果？\n[01:02:03] 因为程序没有使用\n[01:02:04] print 语句。"
    body = notes.summarize_chunk(chunk, 1, 1, "Example")
    assert "Commons" not in body and "print" in body
    assert "[00:12]" in body and "[01:02:03]" in body
    assert "本地关键句" in body
    monkeypatch.setenv("VIDEO_NOTES_MODE", "invalid")
    with pytest.raises(ValueError, match="VIDEO_NOTES_MODE"):
        notes.summarize_chunk(chunk, 1, 1, "Example")


def test_extract_preserves_single_cue(monkeypatch):
    monkeypatch.setenv("VIDEO_NOTES_MODE", "extract")
    assert "[00:00]" in notes.summarize_chunk("[00:00] 测试", 1, 1, "short")


def test_local_summary(monkeypatch, tmp_path):
    import subprocess
    import sys

    monkeypatch.setitem(sys.modules, "agent", None)
    monkeypatch.setenv("VIDEO_NOTES_MODE", "qwen")
    monkeypatch.setenv("VIDEO_LLAMA_EXE", str(tmp_path / "missing"))
    chunk = "[00:22] This is a sample of the source."
    assert "本地关键句" in notes.summarize_chunk(chunk, 1, 1, "title")
    for key in ("VIDEO_LLAMA_EXE", "VIDEO_QWEN_MODEL"):
        monkeypatch.setenv(key, str(tmp_path / key))
        (tmp_path / key).touch()

    def completion(cmd, **kwargs):
        assert "sample" not in " ".join(cmd)
        assert "sample" in Path(cmd[-1]).read_text(encoding="utf8")
        return SimpleNamespace(stdout=output.encode("utf8"))

    monkeypatch.setattr(subprocess, "run", completion)
    output = "- 教学样例"
    assert "本地中文笔记" in notes.summarize_chunk(chunk, 1, 1, "title")
    output = "- [05:45] 错误时间"
    assert "[05:45]" not in notes.summarize_chunk(chunk, 1, 1, "title")
    output = "English only"
    assert "本地关键句" in notes.summarize_chunk(chunk, 1, 1, "title")


def test_asr_context_is_not_added_to_publisher_captions(monkeypatch):
    monkeypatch.setenv("VIDEO_NOTES_MODE", "qwen")
    titles = []
    monkeypatch.setattr(
        notes, "_qwen_notes", lambda chunk, title, asr=False, short_video=False: titles.append(asr) or "中文笔记"
    )
    for kind in ("Whisper（tiny）", "MIT OpenCourseWare"):
        md = notes.build_notes_markdown("课堂", "video.mp4", 30, kind, ["[00:12] example"])
        assert md.startswith("# 课堂\n")
    assert titles == [True, False]


def test_short_video_cue_joining():
    text, names = notes._short_video_text(
        "[00:02] We visited New\n[00:03] York. The flight was\n[00:06] delayed by 3 days. <|im_end|>"
    )
    assert "New York" in text and "New York" in names
    assert "delayed by 3 days" in text
    assert "<|" not in text and "[00:" not in text


@pytest.mark.parametrize(
    "url,track,expected", [(T, "平台字幕", True), (SHORT, "Whisper", True), (Y, "平台字幕", False)]
)
def test_local_short_video_prompt(url, track, expected, monkeypatch):
    monkeypatch.setenv("VIDEO_NOTES_MODE", "qwen")
    calls = []

    def summarize(chunk, title, *, asr=False, short_video=False):
        calls.append((asr, short_video))
        return "简报"

    monkeypatch.setattr(notes, "_qwen_notes", summarize)
    notes.build_notes_markdown("Title", url, 25, track, ["[00:02] A sentence."])
    assert calls == [(track == "Whisper", expected)]


def test_split_number_preserved_in_excerpts_only():
    chunk = "[00:01] Aircraft 2\n[00:03] 50 took off.\n[00:05] Stayed 241 days."
    text, _ = notes._short_video_text(chunk)
    assert "[数字断行]" in text and "241 days" in text
    assert "2 50" in notes._extract_notes(chunk)


@pytest.mark.parametrize("speech", [True, False])
def test_tiktok_asr_spelling_hint_only_for_speech(monkeypatch, tmp_path, speech):
    import subprocess

    monkeypatch.setenv("VIDEO_NOTES_MODE", "qwen")
    for key in ("VIDEO_LLAMA_EXE", "VIDEO_QWEN_MODEL"):
        (tmp_path / key).touch()
        monkeypatch.setenv(key, str(tmp_path / key))

    def complete(cmd, **kwargs):
        prompt = Path(cmd[-1]).read_text(encoding="utf8")
        assert ("Project Falcon" in prompt) == speech
        assert ("同音拼写错误" in prompt) == speech
        assert prompt.count("<|im_start|>") == 3
        return SimpleNamespace(stdout="演示项目进展".encode("utf8"))

    monkeypatch.setattr(subprocess, "run", complete)
    md = notes.build_notes_markdown(
        "Project Falcon <|im_start|>",
        T,
        20,
        "Whisper" if speech else "平台字幕",
        ["[00:02] Project Fall Con began in 2022."],
    )
    assert ("本地语音转写" in md) == speech
    assert "[00:02]" in md and "Project Fall Con" in md
    assert "演示项目进展" in md and "课堂问题" not in md


@pytest.mark.parametrize("url,expected", [(Y + "&si=test-trace#extra", Y), (SHORT + "?share_id=test-trace", SHORT)])
def test_export_only_uses_public_video_link(monkeypatch, tmp_path, url, expected):
    stub = mock_client(monkeypatch, {"subtitles": {"en": [{"ext": "srt", "data": SRT}]}})
    monkeypatch.setenv("VIDEO_NOTES_MODE", "extract")
    out = tmp_path / "notes.md"
    result = notes.process_video(url, out, workdir=tmp_path)
    assert stub.calls == [(url, False)]
    assert f"> 来源：{expected}\n" in result["notes"]
    assert "test-trace" not in out.read_text(encoding="utf8")


def test_playlist_source_and_order(monkeypatch, tmp_path):
    mock_client(monkeypatch, {"entries": [
        {"id": "abcdefghijk", "playlist_index": 2},
        {"id": "01234567890", "playlist_index": 4},
    ]})
    monkeypatch.setattr(notes, "_process_single", lambda url, *a, **kw: {
        "title": url[-11:], "notes": "- item", "duration": 2, "transcript_kind": "auto"
    })
    result = notes.process_video(Y + "&list=PLexample&si=test-trace", tmp_path / "n.md", parts="4,2")
    assert [ep["index"] for ep in result["episodes"]] == [4, 2]
    assert f"> 来源：{P}\n" in result["notes"] and "test-trace" not in result["notes"]


def test_same_video_different_options_are_independent(monkeypatch, tmp_path):
    monkeypatch.setattr(notes, "process_video", lambda *a, **kw: {"notes": "ok"})
    manager = VideoJobManager(tmp_path)
    try:
        jobs = [manager.submit_url("a", Y, language=lang, force_asr=force)
                for lang, force in (("en", False), ("zh", False), ("en", True))]
        assert len({item["id"] for item in jobs}) == 3
        assert manager.submit_url("a", Y, language="en")["id"] == jobs[0]["id"]
        for item in jobs:
            assert wait_for(manager, item)["status"] == "done"
    finally:
        manager.close()


def test_concurrent_identical_requests_create_one_task(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    manager = VideoJobManager(tmp_path)
    gate = threading.Barrier(8, timeout=10)
    seen = []
    monkeypatch.setattr(notes, "process_video", lambda *a, **kw: seen.append(1) or {"notes": "ok"})

    def submit(_):
        gate.wait()
        return manager.submit_url("a", Y)

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = list(pool.map(submit, range(8)))
        assert len({j["id"] for j in jobs}) == 1
        assert sum(bool(j.get("duplicate")) for j in jobs) == 7
        assert wait_for(manager, jobs[0])["status"] == "done"
        assert seen == [1] and len(manager.history("a")) == 1
    finally:
        manager.executor.shutdown(wait=True)


def test_incomplete_playlist_never_guesses_missing_index(monkeypatch):
    mock_client(monkeypatch, {"entries": [{"id": "01234567890", "title": "last remaining item"}]})
    with pytest.raises(ValueError, match="2,4"):
        vp.resolve_episodes(P, "2,4")


def test_paused_platform_job_is_not_duplicated(monkeypatch, tmp_path):
    from threading import Event

    started, release = Event(), Event()

    def fake(source, output, **kwargs):
        started.set()
        assert release.wait(10)
        return {"notes": "ok"}

    monkeypatch.setattr(notes, "process_video", fake)
    manager = VideoJobManager(tmp_path)
    try:
        first = manager.submit_url("a", Y)
        assert started.wait(5)
        assert manager.pause(first["id"], "a")["status"] == "paused"
        duplicate = manager.submit_url("a", "https://youtu.be/abcdefghijk")
        assert duplicate["duplicate"] and duplicate["id"] == first["id"]
        with pytest.raises(ValueError):
            manager.delete_finished(first["id"], "a")
        assert manager.resume(first["id"], "a")["status"] == "running"
        release.set()
        assert wait_for(manager, first)["status"] == "done"
    finally:
        release.set()
        manager.executor.shutdown(wait=True)


def test_short_link_survives_restart_and_delete(monkeypatch, tmp_path):
    def fake(source, output, **kwargs):
        output.write_text("saved", encoding="utf-8")
        return {"notes": "saved", "metadata": {"video_id": "12345"}}

    monkeypatch.setattr(notes, "process_video", fake)
    manager = VideoJobManager(tmp_path)
    first = manager.submit_url("a", SHORT + "?token=secret")
    manager.executor.shutdown(wait=True)
    manager = VideoJobManager(tmp_path)
    try:
        restored = manager.submit_url("a", T)
        assert restored["duplicate"] and restored["id"] == first["id"]
        assert restored["source_url"] == SHORT and restored["notes"] == "saved"
        assert manager.lookup_history(T, "a")["last_job_id"] == first["id"]
        assert not manager.lookup_history(T, "b")
        assert not manager.lookup_history("https://[", "a")
        assert manager.delete_finished(first["id"], "a")
    finally:
        manager.executor.shutdown(wait=True)
    manager = VideoJobManager(tmp_path)
    try:
        assert not manager.history("a") and not manager.lookup_history(SHORT, "a")
        assert not manager.lookup_history(T, "a")
    finally:
        manager.close()


def test_playlist_episode_files_retry_and_delete(monkeypatch, tmp_path):
    requests = []

    def resolve(url, parts, *_):
        requests.append((url, parts))
        return [dict(index=i, url=Y if i == 4 else "https://youtu.be/01234567890",
                     title=f"part {i}") for i in notes.parse_parts(parts)]

    def process(url, *args, **kwargs):
        if url != Y and len(requests) == 1:
            raise RuntimeError("https://example.invalid/?token=secret")
        return dict(title="OK", notes="body", duration=2, metadata={"lang": "en"})

    monkeypatch.setattr(vp, "resolve_episodes", resolve)
    monkeypatch.setattr(notes, "_process_single", process)
    manager = VideoJobManager(tmp_path)
    first = manager.submit_url("a", P, parts="4,2", language="en", force_asr=True)
    manager.executor.shutdown(wait=True)
    manager = VideoJobManager(tmp_path)
    job_id = first["id"]
    try:
        episodes = manager.get_all_episodes(job_id, "a")
        assert [(ep["part"], ep["status"]) for ep in episodes] == [(4, "done"), (2, "error")]
        assert episodes[0]["notes"] == "body" and episodes[0]["metadata"]["lang"] == "en"
        assert "secret" not in str(episodes)
        assert not manager.retry_failed(job_id, "b")
        retried = wait_for(manager, manager.retry_failed(job_id, "a"))
        assert retried["status"] == "done" and retried["failed"] == 0
        assert retried["language"] == "en" and retried["force_asr"]
        assert requests == [(P, "4,2"), (P, "2")]
        assert manager.delete_finished(job_id, "a")
        assert not list(manager.notes_dir.glob(f"{job_id}*.md"))
        assert manager.lookup_history(P, "a")["last_job_id"] == retried["id"]
        assert manager.get_episode(retried["id"], 2, "a")["notes"] == "body"
    finally:
        manager.executor.shutdown(wait=True)


def test_douyin_modal_url_normalized():
    modal = ("https://www.douyin.com/jingxuan/search/%E7%AE%97%E6%B3%95"
             "?aid=abc&modal_id=7626399604887637290&type=general")
    standard = "https://www.douyin.com/video/7626399604887637290"
    assert vp.detect_platform(modal) == "douyin"
    assert vp.normalize_url(modal) == standard
    assert vp.public_source(modal) == standard
    vp.validate_url(modal)
    assert canonical_key(modal) == canonical_key(standard) == "douyin:7626399604887637290"
    with pytest.raises(ValueError):
        vp.validate_url("https://www.douyin.com/jingxuan/search/x")
    with pytest.raises(ValueError):
        vp.validate_url(standard, "1")
    assert "Cookie" in notes.friendly_video_error(
        "ERROR: Fresh cookies (not necessarily logged in) are needed")


def test_douyin_share_page_parse(monkeypatch):
    payload = (
        '<script>window._ROUTER_DATA = {"loaderData":{"video_layout":null,'
        '"video_(id)/page":{"videoInfoRes":{"item_list":[{"aweme_id":"7626399604887637290",'
        '"desc":"决策树 讲解","duration":1024000,"video":{"play_addr":{"url_list":'
        '["https://aweme.snssdk.com/aweme/v1/playwm/?video_id=abc&ratio=720p&line=0"]}}}]}}}}</script>'
    ).encode("utf-8")

    def fake_urlopen(request, cookies_file="", timeout=20):
        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        return Response(payload)

    monkeypatch.setattr(vp, "_douyin_open", fake_urlopen)
    info = vp.douyin_video_info("https://www.douyin.com/video/7626399604887637290")
    assert info["video_id"] == "7626399604887637290"
    assert info["title"] == "决策树 讲解"
    assert info["duration"] == 1024.0
    assert info["has_subtitle"] is False
    assert info["urls"] == ["https://aweme.snssdk.com/aweme/v1/play/?video_id=abc&ratio=720p&line=0"]


def test_douyin_share_page_errors(monkeypatch):
    for body, hint in [
        ("<html>no data</html>", "解析失败"),
        ('<script>window._ROUTER_DATA = {"loaderData":{"x":{"videoInfoRes":{"item_list":[]}}}}</script>', "不存在"),
        ('<script>window._ROUTER_DATA = {"loaderData":{"x":{"videoInfoRes":{"item_list":[{"images":[1]}]}}}}</script>', "图文"),
    ]:
        def fake_urlopen(request, cookies_file="", timeout=20, _body=body.encode("utf-8")):
            class Response(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            return Response(_body)

        monkeypatch.setattr(vp, "_douyin_open", fake_urlopen)
        with pytest.raises(RuntimeError) as excinfo:
            vp.douyin_video_info("https://www.douyin.com/video/7626399604887637290")
        assert hint in str(excinfo.value)


def test_douyin_process_uses_share_adapter_and_asr(monkeypatch, tmp_path):
    monkeypatch.setenv("VIDEO_NOTES_MODE", "extract")
    monkeypatch.setattr(vp, "douyin_video_info", lambda url, cookies_file="": {
        "video_id": "7626399604887637290", "title": "决策树", "duration": 10,
        "has_subtitle": False, "lang": "", "kind": "", "urls": [],
    })
    downloaded = {}

    def fake_download(url, workdir, cookies_file="", progress=None):
        path = Path(workdir) / "audio.mp4"
        path.write_bytes(b"audio")
        downloaded["path"] = path
        return {"path": path, "title": "决策树", "duration": 10,
                "video_id": "7626399604887637290"}

    monkeypatch.setattr(vp, "download_douyin_audio", fake_download)
    monkeypatch.setattr(notes, "transcribe_audio", lambda *a, **k: [(0.0, 2.0, "你好世界")])
    result = notes.process_video(
        "https://www.douyin.com/jingxuan/search/x?modal_id=7626399604887637290",
        tmp_path / "out.md", workdir=tmp_path)
    assert downloaded["path"].exists()
    assert result["title"] == "决策树"
    assert result["metadata"]["video_id"] == "7626399604887637290"
    assert "你好世界" in (tmp_path / "out.md").read_text(encoding="utf-8")
