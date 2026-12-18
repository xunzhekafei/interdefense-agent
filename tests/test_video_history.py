# -*- coding: utf-8 -*-
"""视频转笔记 URL 历史：归一化、持久化、按账号隔离与接口查询。"""
import time
from pathlib import Path

from fastapi.testclient import TestClient

import tools.video_to_notes as video_to_notes
from backend.app import create_app
from backend.video_history import VideoHistoryStore, canonical_video_key


class FakeAgent:
    def configured(self):
        return True


def test_canonical_video_key_normalizes_bilibili_and_youtube():
    base = "https://www.bilibili.com/video/BV1YH4y1w7cQ/"
    assert canonical_video_key(base) == "bilibili:BV1YH4y1w7cQ"
    assert canonical_video_key(base + "?spm_id_from=333.337&vd_source=abc&p=9") == "bilibili:BV1YH4y1w7cQ"
    assert canonical_video_key("https://m.bilibili.com/video/BV1YH4y1w7cQ?p=4") == "bilibili:BV1YH4y1w7cQ"
    assert canonical_video_key("https://www.bilibili.com/video/BV1other") != canonical_video_key(base)
    assert canonical_video_key("https://youtu.be/abc123?t=10") == "youtube:abc123"
    assert canonical_video_key("https://www.youtube.com/watch?v=abc123&utm_source=x") == "youtube:abc123"
    generic_a = canonical_video_key("https://example.com/course/1/?utm_source=a&b=2&a=1")
    generic_b = canonical_video_key("https://example.com/course/1?a=1&b=2")
    assert generic_a == generic_b


def test_video_history_store_persists_and_is_owner_scoped(tmp_path):
    store = VideoHistoryStore(tmp_path)
    url = "https://www.bilibili.com/video/BV1test?p=1"
    store.record(job_id="j1", owner="alice", url=url, parts="1-4", title="课程A",
                 status="done", total_parts=4, done_parts=3)
    store.record(job_id="j2", owner="bob", url=url, parts="", title="Bob的视频",
                 status="error", total_parts=1, done_parts=0)
    found_alice = store.lookup("https://www.bilibili.com/video/BV1test?p=9", "alice")
    assert found_alice["title"] == "课程A"
    assert found_alice["done_parts"] == 3 and found_alice["total_parts"] == 4
    assert "owner" not in found_alice
    assert store.lookup(url, "bob")["title"] == "Bob的视频"
    assert store.lookup(url, "charlie") is None

    reloaded = VideoHistoryStore(tmp_path)
    assert reloaded.lookup(url, "alice")["last_job_id"] == "j1"


def _wait_done(client, job_id, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/video-jobs/{job_id}").json()
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.02)
    raise AssertionError("任务超时")


def test_video_history_api_records_submitted_url(tmp_path, monkeypatch):
    def fake_process(source, output, **kwargs):
        on_plan = kwargs.get("on_plan")
        if on_plan:
            on_plan({"total": 2, "with_subtitle": 2, "without_subtitle": 0,
                     "unknown": 0, "with_subtitle_parts": [1, 2],
                     "without_subtitle_parts": [], "unknown_parts": []})
        on_part = kwargs.get("on_part")
        if on_part:
            on_part({"part": 1, "title": "第一集", "duration": 10,
                     "transcript_kind": "平台字幕", "status": "done",
                     "error": None, "notes": "# 第一集"})
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 课程笔记", encoding="utf-8")
        return {"title": "第一集", "duration": 20, "transcript_kind": "平台字幕",
                "notes": "# 课程笔记", "episodes": [{
                    "part": 1, "title": "第一集", "duration": 10,
                    "transcript_kind": "平台字幕", "status": "done",
                    "error": None, "notes": "# 第一集"}]}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    url = "https://www.bilibili.com/video/BV1histtest/?p=1"
    app1 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app1) as client:
        not_found = client.get("/api/video-history", params={"url": url}).json()
        assert not_found["found"] is False and not_found["entry"] is None

        created = client.post("/api/video-jobs", data={"url": url, "parts": "1-2"})
        assert created.status_code == 200
        job_id = created.json()["id"]
        assert _wait_done(client, job_id)["status"] == "done"

        found = client.get("/api/video-history", params={
            "url": "https://www.bilibili.com/video/BV1histtest?spm_id_from=x&p=2",
        }).json()
        assert found["found"] is True
        entry = found["entry"]
        assert entry["status"] == "done"
        assert entry["total_parts"] == 2
        assert entry["done_parts"] == 1
        assert entry["last_job_id"] == job_id
        assert entry["parts"] == "1-2"
        assert entry["title"] == "第一集"

        other = client.get("/api/video-history", params={
            "url": "https://www.bilibili.com/video/BV1different",
        }).json()
        assert other["found"] is False

    app2 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app2) as client:
        restored = client.get("/api/video-history", params={"url": url}).json()
        assert restored["found"] is True
        assert restored["entry"]["last_job_id"] == job_id
