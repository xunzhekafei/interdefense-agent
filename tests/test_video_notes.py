# -*- coding: utf-8 -*-
"""视频转笔记工具：字幕解析、时间格式与分段。"""
from tools.video_to_notes import (
    chunk_lines,
    format_time,
    parse_bilibili_json,
    parse_vtt_srt,
    segments_to_lines,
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
