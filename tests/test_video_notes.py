# -*- coding: utf-8 -*-
"""视频转笔记工具：字幕解析、时间格式与分段。"""
from pathlib import Path
from tools.video_to_notes import (
    chunk_lines,
    format_time,
    parse_bilibili_json,
    parse_parts,
    parse_vtt_srt,
    process_video,
    segments_to_lines,
    url_for_part,
)


def test_parse_vtt_and_merge_duplicate_lines():
    vtt = """WEBVTT

00:00:01.000 --> 00:00:03.000
大家好，今天讲 RAG。

00:00:03.000 --> 00:00:05.000
大家好，今天讲 RAG。

00:01:05.500 --> 00:01:10.000
先看检索阶段。
"""
    segments = parse_vtt_srt(vtt)
    assert len(segments) == 2
    assert segments[0][2] == "大家好，今天讲 RAG。"
    assert segments[0][1] == 5.0
    assert segments[1][0] == 65.5


def test_parse_srt_with_index_lines():
    srt = """1
00:00:00,500 --> 00:00:02,000
第一条

2
00:00:02,000 --> 00:00:04,000
第二条
"""
    segments = parse_vtt_srt(srt)
    assert [item[2] for item in segments] == ["第一条", "第二条"]


def test_parse_bilibili_json():
    raw = '{"body":[{"from":1.5,"to":3.0,"content":"字幕一"},'\
          '{"from":3.0,"to":5.0,"content":"字幕二"}]}'
    segments = parse_bilibili_json(raw)
    assert segments == [(1.5, 3.0, "字幕一"), (3.0, 5.0, "字幕二")]


def test_format_time_and_chunks():
    assert format_time(65) == "01:05"
    assert format_time(3661) == "1:01:01"
    lines = segments_to_lines([(0, 2, "a"), (65, 70, "b")])
    assert lines == ["[00:00] a", "[01:05] b"]
    chunks = chunk_lines(["[00:00] " + "x" * 20] * 5, max_chars=50)
    assert len(chunks) > 1
    assert all(len(chunk) <= 70 for chunk in chunks)


def test_parse_parts_and_url_for_part():
    assert parse_parts("1-3,5") == [1, 2, 3, 5]
    assert parse_parts(" 2 ") == [2]
    assert parse_parts("") == []
    base = "https://www.bilibili.com/video/BV1YH4y1w7cQ/?spm_id_from=1&p=4"
    assert "&p=1" in url_for_part(base, 1)
    assert "&p=200" in url_for_part(base, 200)
    assert url_for_part("https://www.bilibili.com/video/BV1YH4y1w7cQ/", 3).endswith("?p=3")


def test_process_video_batch_merges_parts(tmp_path, monkeypatch):
    calls = []

    def fake_single(source, output, **kwargs):
        calls.append(source)
        part = source.split("p=")[-1]
        notes = f"# 第{part}集标题\n\n> 来源：{source}\n\n## 第 1 部分\n\n- 知识点{part}"
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(notes, encoding="utf-8")
        return {"title": f"第{part}集标题", "duration": 60,
                "transcript_kind": "平台字幕（zh，auto）", "notes": notes,
                "output": str(output)}

    monkeypatch.setattr("tools.video_to_notes.probe_video_subtitle",
                        lambda url, *args, **kwargs: {"has_subtitle": True,
                                                      "title": "", "duration": 0})
    monkeypatch.setattr("tools.video_to_notes._process_single", fake_single)
    output = tmp_path / "all.md"
    result = process_video(
        "https://www.bilibili.com/video/BV1YH4y1w7cQ/?p=4", output,
        parts="1-2", workdir=tmp_path / "work")
    assert len(calls) == 2 and "p=1" in calls[0] and "p=2" in calls[1]
    assert "共 2 集" in result["notes"]
    assert "## 第 1 集" in result["notes"] and "## 第 2 集" in result["notes"]
    assert "知识点1" in result["notes"] and "知识点2" in result["notes"]
    assert output.is_file()


def test_write_netscape_cookies(tmp_path):
    from tools.browser_cookie_login import write_netscape_cookies
    path = write_netscape_cookies(tmp_path / "cookies.txt", [
        {"domain": ".bilibili.com", "path": "/", "secure": True,
         "expires": 1800000000, "name": "SESSDATA", "value": "abc"},
        {"domain": "www.bilibili.com", "path": "/", "secure": False,
         "expires": -1, "name": "bili_jct", "value": "def"},
    ])
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Netscape HTTP Cookie File")
    assert ".bilibili.com	TRUE	/	TRUE	1800000000	SESSDATA	abc" in text
    assert "www.bilibili.com	FALSE	/	FALSE	0	bili_jct	def" in text


def test_build_notes_markdown_waits_while_paused(monkeypatch):
    import threading
    import time

    from tools import video_to_notes

    called = threading.Event()

    def fake_summarize(chunk, index, total, title):
        called.set()
        return "### 已整理"

    monkeypatch.setattr(video_to_notes, "summarize_chunk", fake_summarize)
    pause_event = threading.Event()
    pause_event.set()
    output = []

    def work():
        output.append(video_to_notes.build_notes_markdown(
            "标题", "来源", 10, "Whisper", ["第一段"], pause_event=pause_event))

    thread = threading.Thread(target=work)
    thread.start()
    time.sleep(0.2)
    assert thread.is_alive()
    assert not called.is_set()
    assert output == []
    pause_event.clear()
    thread.join(2)
    assert not thread.is_alive()
    assert called.is_set()
    assert "### 已整理" in output[0]


def test_process_video_batch_writes_separate_episode_files(tmp_path, monkeypatch):
    seen = []

    def fake_single(source, output, **kwargs):
        part = source.split("p=")[-1]
        notes = f"# 第{part}集标题\n\n> 来源：{source}\n\n## 第 1 部分\n\n- 知识点{part}"
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(notes, encoding="utf-8")
        return {"title": f"第{part}集标题", "duration": 30,
                "transcript_kind": "平台字幕", "notes": notes,
                "output": str(output)}

    monkeypatch.setattr("tools.video_to_notes.probe_video_subtitle",
                        lambda url, *args, **kwargs: {"has_subtitle": True,
                                                      "title": "", "duration": 0})
    monkeypatch.setattr("tools.video_to_notes._process_single", fake_single)
    output = tmp_path / "series.md"
    result = process_video(
        "https://www.bilibili.com/video/BV1test", output,
        parts="1-2", workdir=tmp_path / "work",
        on_part=lambda episode: seen.append(dict(episode)))
    assert [item["part"] for item in seen] == [1, 2]
    assert all(item["status"] == "done" for item in seen)
    assert len(result["episodes"]) == 2
    part1 = tmp_path / "series_p1.md"
    part2 = tmp_path / "series_p2.md"
    assert part1.is_file() and part2.is_file()
    assert "知识点1" in part1.read_text(encoding="utf-8")
    assert "知识点2" not in part1.read_text(encoding="utf-8")
    assert "知识点2" in part2.read_text(encoding="utf-8")
    assert "知识点1" not in part2.read_text(encoding="utf-8")


def test_pick_subtitle_lang_ignores_danmaku():
    from tools.video_to_notes import _pick_subtitle_lang

    assert _pick_subtitle_lang({"subtitles": {"danmaku": [{}]}, "automatic_captions": {}}) == ("", "")
    assert _pick_subtitle_lang({
        "subtitles": {"danmaku": [{}]},
        "automatic_captions": {"ai-zh": [{}]},
    }) == ("ai-zh", "auto")


def test_preflight_orders_subtitle_parts_first(tmp_path, monkeypatch):
    calls = []
    plans = []

    def fake_probe(url, *args, **kwargs):
        part = int(url.split("p=")[-1])
        return {"has_subtitle": part in (2, 4), "title": "", "duration": 0}

    def fake_single(source, output, **kwargs):
        part = int(source.split("p=")[-1])
        calls.append(part)
        notes = f"# 第{part}集标题\n\n- 知识点{part}"
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(notes, encoding="utf-8")
        return {"title": f"第{part}集标题", "duration": 10,
                "transcript_kind": "平台字幕", "notes": notes, "output": str(output)}

    monkeypatch.setattr("tools.video_to_notes.probe_video_subtitle", fake_probe)
    monkeypatch.setattr("tools.video_to_notes._process_single", fake_single)
    result = process_video(
        "https://www.bilibili.com/video/BV1test", tmp_path / "out.md",
        parts="1-4", workdir=tmp_path / "work",
        on_plan=lambda plan: plans.append(dict(plan)))
    assert calls == [2, 4, 1, 3]
    plan = plans[0]
    assert plan["total"] == 4
    assert plan["with_subtitle_parts"] == [2, 4]
    assert plan["without_subtitle_parts"] == [1, 3]
    assert plan["with_subtitle"] == 2 and plan["without_subtitle"] == 2
    assert plan["unknown"] == 0
    assert len(result["episodes"]) == 4


def test_friendly_video_error_maps_common_failures():
    from tools.video_to_notes import friendly_video_error

    dns = ("\x1b[0;31mERROR:\x1b[0m [BiliBili] BV1x: Unable to download webpage: "
           "Failed to resolve 'www.bilibili.com' ([Errno 11001] getaddrinfo failed)")
    assert "网络连接失败" in friendly_video_error(dns)
    assert "\x1b" not in friendly_video_error(dns)
    assert "Cookie" in friendly_video_error(
        RuntimeError("无法读取浏览器 Cookie 数据库：Could not copy Chrome cookie database"))
    assert "超时" in friendly_video_error(RuntimeError("Read timed out"))
    assert "HTTP 412" in friendly_video_error(RuntimeError("ERROR: HTTP Error 412: Precondition Failed"))
    assert "下载中断" in friendly_video_error(RuntimeError("ERROR: [download] Got error: 10 bytes read, 20 more expected"))


def test_bilibili_direct_subtitle_and_probe_retry(monkeypatch):
    from tools import video_to_notes

    calls = {"player": 0}

    def fake_json(url, params, cookies_file=""):
        if "web-interface/view" in url:
            return {"code": 0, "data": {
                "title": "DevOps课程", "aid": 100,
                "pages": [{"page": 1, "cid": 11, "part": "第一讲", "duration": 120}],
            }}
        if "player/v2" in url:
            calls["player"] += 1
            if calls["player"] < 3:
                return {"code": 0, "data": {"subtitle": {"subtitles": []}}}
            return {"code": 0, "data": {"subtitle": {"subtitles": [{
                "lan": "ai-zh", "subtitle_url": "//aisubtitle.example/sub.json",
            }]}}}
        raise AssertionError(url)

    def fake_text(url, cookies_file=""):
        assert url.startswith("https://aisubtitle.example/")
        return '{"body":[{"from":0.5,"to":2.5,"content":"课程字幕内容"}]}'

    monkeypatch.setattr(video_to_notes, "_bilibili_get_json", fake_json)
    monkeypatch.setattr(video_to_notes, "_bilibili_get_text", fake_text)
    monkeypatch.setattr(video_to_notes.time, "sleep", lambda *_a: None)

    url = "https://www.bilibili.com/video/BV1dummy/?spm_id_from=333&p=1"
    info = video_to_notes.probe_video_subtitle(url, cookies_file="cookies.txt")
    assert info["has_subtitle"] is True
    assert info["lang"] == "ai-zh" and info["kind"] == "auto"
    assert calls["player"] == 3

    direct = video_to_notes._bilibili_direct_subtitle(url, "cookies.txt")
    assert direct["has_subtitle"] is True
    assert direct["segments"] == [(0.5, 2.5, "课程字幕内容")]


def test_bilibili_new_subtitle_proto_detection(monkeypatch):
    from tools import video_to_notes

    def varint(value):
        out = bytearray()
        while True:
            byte = value & 0x7F
            value >>= 7
            if value:
                out.append(byte | 0x80)
            else:
                out.append(byte)
                return bytes(out)

    def field_bytes(number, data):
        return varint((number << 3) | 2) + varint(len(data)) + data

    entry = (field_bytes(3, b"ai-zh")
             + field_bytes(5, b"//subtitle.bilibili.com/encrypted"))
    inner = field_bytes(3, entry)
    raw = field_bytes(1, inner)
    assert video_to_notes._parse_bilibili_subtitle_proto(raw) == [
        ("ai-zh", b"//subtitle.bilibili.com/encrypted")]

    monkeypatch.setattr(video_to_notes, "_bilibili_view_data", lambda bvid, cookies_file="": {
        "title": "DevOps", "aid": 1, "duration": 100,
        "pages": [{"page": 1, "cid": 11, "part": "第一讲", "duration": 100}],
    })
    monkeypatch.setattr(video_to_notes, "_bilibili_wbi_key", lambda cookies_file="": "k" * 32)
    monkeypatch.setattr(video_to_notes, "_bilibili_get_bytes", lambda *a, **k: raw)
    monkeypatch.setattr(video_to_notes, "_bilibili_wait_slot", lambda *_a, **_k: None)
    monkeypatch.setattr(video_to_notes, "_bilibili_sign_params", lambda params, key: dict(params))
    video_to_notes._BILIBILI_NEW_SUB_CACHE.clear()
    info = video_to_notes._bilibili_new_subtitle_info(
        "https://www.bilibili.com/video/BV1newtest/?p=1", "cookies.txt")
    assert info["has_subtitle"] is True and info["lang"] == "ai-zh"
    assert info["title"].startswith("DevOps")
