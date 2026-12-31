# -*- coding: utf-8 -*-
"""视频转笔记后台任务：上传/链接提交、轮询状态与错误校验。"""
import time
from pathlib import Path

from fastapi.testclient import TestClient

import backend.app as app_module
import tools.video_to_notes as video_to_notes
from backend.app import create_app


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "问题"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8}


def _wait_done(client, job_id, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/video-jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.02)
    raise AssertionError("任务超时")


def test_upload_video_job_and_poll(tmp_path, monkeypatch):
    seen = {}

    def fake_process(source, output, **kwargs):
        seen["source"] = source
        seen["force_asr"] = kwargs.get("force_asr")
        kwargs["progress"]("整理笔记", "正在整理第 1/1 段")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 测试视频\n\n## 第 1 部分\n\n- 知识点", encoding="utf-8")
        return {"title": "课堂录像", "duration": 125.0,
                "transcript_kind": "平台字幕（zh-Hans，manual）",
                "notes": output.read_text(encoding="utf-8")}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post(
            "/api/video-jobs",
            data={"force_asr": "true", "language": "zh"},
            files={"file": ("lecture.mp4", b"fake-video-bytes", "video/mp4")},
        )
        assert response.status_code == 200
        job_id = response.json()["id"]
        job = _wait_done(client, job_id)
        assert job["status"] == "done"
        assert job["title"] == "课堂录像"
        assert job["duration"] == 125.0
        assert "知识点" in job["notes"]
        assert seen["force_asr"] is True
        assert seen["source"].endswith("input.mp4")


def test_url_video_job_and_validation(tmp_path, monkeypatch):
    seen = {}

    def fake_process(source, output, **kwargs):
        seen.update(kwargs)
        kwargs["progress"]("提取字幕", "检查平台字幕…")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 链接视频", encoding="utf-8")
        return {"title": "链接视频", "duration": 60,
                "transcript_kind": "平台字幕（zh，auto）", "notes": "# 链接视频"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/video-jobs",
                              data={"url": "https://example.com/video",
                                    "parts": "1-2", "cookies_from_browser": "edge"})
        assert created.status_code == 200
        job = _wait_done(client, created.json()["id"])
        assert job["status"] == "done"
        assert job["notes"] == "# 链接视频"
        assert seen.get("parts") == "1-2"
        assert seen.get("cookies_from_browser") == "edge"
        assert client.post("/api/video-jobs",
                           data={"url": "https://example.com/video",
                                 "parts": "abc"}).status_code == 400

        assert client.post("/api/video-jobs",
                           data={"url": "http://127.0.0.1/secret"}).status_code == 400
        assert client.post("/api/video-jobs",
                           data={"url": "ftp://example.com/a"}).status_code == 400
        assert client.post("/api/video-jobs", data={}).status_code == 400


def test_video_upload_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "VIDEO_MAX_UPLOAD_BYTES", 10)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post(
            "/api/video-jobs",
            files={"file": ("big.mp4", b"x" * 11, "video/mp4")},
        )
        assert response.status_code == 413


def test_saved_bilibili_cookie_is_used_automatically(tmp_path, monkeypatch):
    seen = {}

    def fake_process(source, output, **kwargs):
        seen.update(kwargs)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# B站笔记", encoding="utf-8")
        return {"title": "B站视频", "duration": 10,
                "transcript_kind": "平台字幕", "notes": "# B站笔记"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        manager = client.app.state.video_jobs
        manager.cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        created = client.post("/api/video-jobs",
                              data={"url": "https://www.bilibili.com/video/BV1test"})
        assert created.status_code == 200
        job = _wait_done(client, created.json()["id"])
        assert job["status"] == "done"
        assert seen.get("cookies_file", "").endswith("bilibili.txt")
        assert client.get("/api/video-cookies/status").json()["saved"] is True


def test_bilibili_cookie_login_endpoint(tmp_path, monkeypatch):
    import tools.browser_cookie_login as login_tool

    def fake_login(output=None, timeout_seconds=300, progress=None):
        progress and progress("正在打开浏览器登录窗口…")
        Path(output).write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        return {"output": str(output), "count": 2}

    monkeypatch.setattr(login_tool, "login_and_export", fake_login)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        started = client.post("/api/video-cookies/bilibili/login")
        assert started.status_code == 200
        deadline = time.monotonic() + 5
        status = {}
        while time.monotonic() < deadline:
            status = client.get("/api/video-cookies/status").json()
            if status["status"] in ("done", "error"):
                break
            time.sleep(0.02)
        assert status["status"] == "done"
        assert status["saved"] is True


def test_saved_cookie_used_when_browser_cookie_fails(tmp_path, monkeypatch):
    calls = []

    def fake_process(source, output, **kwargs):
        calls.append(dict(kwargs))
        if kwargs.get("cookies_from_browser") == "edge" and not kwargs.get("cookies_file"):
            raise RuntimeError("无法读取浏览器 Cookie 数据库：请完全关闭 Edge/Chrome")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 重试成功", encoding="utf-8")
        return {"title": "B站视频", "duration": 10,
                "transcript_kind": "平台字幕", "notes": "# 重试成功"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        manager = client.app.state.video_jobs
        manager.cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        created = client.post("/api/video-jobs", data={
            "url": "https://www.bilibili.com/video/BV1test",
            "cookies_from_browser": "edge",
        })
        assert created.status_code == 200
        job = _wait_done(client, created.json()["id"])
        assert job["status"] == "done"
        assert len(calls) == 2
        assert calls[1]["cookies_from_browser"] == ""
        assert calls[1]["cookies_file"].endswith("bilibili.txt")


def test_cancel_running_video_job(tmp_path, monkeypatch):
    import threading

    started = threading.Event()

    def fake_process(source, output, **kwargs):
        cancel_event = kwargs.get("cancel_event")
        started.set()
        for _ in range(200):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("任务已取消")
            time.sleep(0.01)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 不应完成", encoding="utf-8")
        return {"title": "x", "duration": 1, "transcript_kind": "x", "notes": "# x"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        job_id = client.post("/api/video-jobs",
                             data={"url": "https://example.com/video"}).json()["id"]
        assert started.wait(2)
        cancelled = client.post(f"/api/video-jobs/{job_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        deadline = time.monotonic() + 3
        status = ""
        while time.monotonic() < deadline:
            status = client.get(f"/api/video-jobs/{job_id}").json()["status"]
            if status == "cancelled":
                break
            time.sleep(0.02)
        assert status == "cancelled"


def test_list_video_jobs_returns_recent_without_notes(tmp_path, monkeypatch):
    def fake_process(source, output, **kwargs):
        output.parent.mkdir(parents=True, exist_ok=True)
        title = "# 第一条" if "first" in source else "# 第二条"
        output.write_text(title, encoding="utf-8")
        return {"title": title.strip("# "), "duration": 5,
                "transcript_kind": "平台字幕", "notes": title}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        first = client.post("/api/video-jobs",
                            data={"url": "https://example.com/first"}).json()["id"]
        assert _wait_done(client, first)["status"] == "done"
        second = client.post("/api/video-jobs",
                             data={"url": "https://example.com/second"}).json()["id"]
        assert _wait_done(client, second)["status"] == "done"

        listed = client.get("/api/video-jobs").json()["jobs"]
        assert [item["id"] for item in listed[:2]] == [second, first]
        assert all(item["notes"] == "" for item in listed)
        full = client.get(f"/api/video-jobs/{first}").json()
        assert full["notes"] == "# 第一条"


def test_list_video_jobs_filters_owner(tmp_path):
    from backend.video_jobs import VideoJobManager

    manager = VideoJobManager(tmp_path)
    try:
        alice = manager.create_upload_job("alice", "a.mp4")
        bob = manager.create_upload_job("bob", "b.mp4")
        assert [job["id"] for job in manager.list_jobs("alice")] == [alice["id"]]
        assert [job["id"] for job in manager.list_jobs("bob")] == [bob["id"]]
        assert {job["id"] for job in manager.list_jobs(None)} == {alice["id"], bob["id"]}
    finally:
        manager.close()


def test_finished_video_job_survives_manager_restart(tmp_path, monkeypatch):
    def fake_process(source, output, **kwargs):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 重启后还在", encoding="utf-8")
        return {"title": "持久化测试", "duration": 12,
                "transcript_kind": "平台字幕", "notes": "# 重启后还在"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    first_app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(first_app) as client:
        job_id = client.post("/api/video-jobs",
                             data={"url": "https://example.com/persist"}).json()["id"]
        assert _wait_done(client, job_id)["status"] == "done"

    second_app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(second_app) as client:
        listed = client.get("/api/video-jobs").json()["jobs"]
        assert listed and listed[0]["id"] == job_id
        assert listed[0]["status"] == "done"
        restored = client.get(f"/api/video-jobs/{job_id}").json()
        assert restored["title"] == "持久化测试"
        assert restored["notes"] == "# 重启后还在"


def test_pause_and_resume_video_job(tmp_path, monkeypatch):
    import threading

    started = threading.Event()
    allow_finish = threading.Event()
    paused_seen = threading.Event()

    def fake_process(source, output, **kwargs):
        pause_event = kwargs.get("pause_event")
        cancel_event = kwargs.get("cancel_event")
        kwargs["progress"]("语音转写", "正在转写第 1 段")
        started.set()
        while not allow_finish.is_set():
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("任务已取消")
            if pause_event is not None and pause_event.is_set():
                paused_seen.set()
                time.sleep(0.02)
                continue
            time.sleep(0.01)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 暂停后继续完成", encoding="utf-8")
        return {"title": "暂停测试", "duration": 8,
                "transcript_kind": "Whisper", "notes": "# 暂停后继续完成"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        job_id = client.post("/api/video-jobs",
                             data={"url": "https://example.com/pause"}).json()["id"]
        assert started.wait(2)
        paused = client.post(f"/api/video-jobs/{job_id}/pause")
        assert paused.status_code == 200
        assert paused.json()["status"] == "paused"
        assert paused_seen.wait(2)
        time.sleep(0.1)
        assert client.get(f"/api/video-jobs/{job_id}").json()["status"] == "paused"

        resumed = client.post(f"/api/video-jobs/{job_id}/resume")
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "running"
        # 幂等：重复暂停/恢复不会报错
        assert client.post(f"/api/video-jobs/{job_id}/resume").json()["status"] == "running"
        allow_finish.set()
        job = _wait_done(client, job_id)
        assert job["status"] == "done"
        assert job["notes"] == "# 暂停后继续完成"


def test_cancel_paused_video_job(tmp_path, monkeypatch):
    import threading

    started = threading.Event()
    paused_seen = threading.Event()

    def fake_process(source, output, **kwargs):
        pause_event = kwargs.get("pause_event")
        cancel_event = kwargs.get("cancel_event")
        started.set()
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("任务已取消")
            if pause_event is not None and pause_event.is_set():
                paused_seen.set()
            time.sleep(0.01)

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        job_id = client.post("/api/video-jobs",
                             data={"url": "https://example.com/paused-cancel"}).json()["id"]
        assert started.wait(2)
        assert client.post(f"/api/video-jobs/{job_id}/pause").json()["status"] == "paused"
        assert paused_seen.wait(2)
        cancelled = client.post(f"/api/video-jobs/{job_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if client.get(f"/api/video-jobs/{job_id}").json()["status"] == "cancelled":
                break
            time.sleep(0.02)
        assert client.get(f"/api/video-jobs/{job_id}").json()["status"] == "cancelled"


def test_multipart_episodes_are_available_while_paused_and_after_cancel(tmp_path, monkeypatch):
    import threading

    started = threading.Event()
    paused_seen = threading.Event()

    def fake_process(source, output, **kwargs):
        on_part = kwargs.get("on_part")
        pause_event = kwargs.get("pause_event")
        cancel_event = kwargs.get("cancel_event")
        part1_notes = "# 第 1 集\n\n- 第一集知识点"
        part1_file = Path(output).with_name(Path(output).stem + "_p1.md")
        part1_file.parent.mkdir(parents=True, exist_ok=True)
        part1_file.write_text(part1_notes, encoding="utf-8")
        if on_part:
            on_part({"part": 1, "title": "第 1 集", "duration": 30,
                     "transcript_kind": "平台字幕", "status": "done",
                     "error": None, "notes": part1_notes, "output": str(part1_file)})
        started.set()
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("任务已取消")
            if pause_event is not None and pause_event.is_set():
                paused_seen.set()
            time.sleep(0.01)

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    app1 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app1) as client:
        job_id = client.post("/api/video-jobs", data={
            "url": "https://www.bilibili.com/video/BV1test",
            "parts": "1-2",
        }).json()["id"]
        assert started.wait(2)
        assert client.post(f"/api/video-jobs/{job_id}/pause").json()["status"] == "paused"
        assert paused_seen.wait(2)

        paused_job = client.get(f"/api/video-jobs/{job_id}").json()
        assert paused_job["status"] == "paused"
        assert [ep["part"] for ep in paused_job["episodes"]] == [1]
        assert paused_job["episodes"][0]["notes"] == ""  # 列表/轮询不携带大段正文
        episode = client.get(f"/api/video-jobs/{job_id}/episodes/1").json()
        assert episode["status"] == "done"
        assert "第一集知识点" in episode["notes"]
        assert client.get(f"/api/video-jobs/{job_id}/episodes/2").status_code == 404

        cancelled = client.post(f"/api/video-jobs/{job_id}/cancel")
        assert cancelled.json()["status"] == "cancelled"
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if client.get(f"/api/video-jobs/{job_id}").json()["status"] == "cancelled":
                break
            time.sleep(0.02)
        after_cancel = client.get(f"/api/video-jobs/{job_id}").json()
        assert [ep["part"] for ep in after_cancel["episodes"]] == [1]
        assert "第一集知识点" in client.get(
            f"/api/video-jobs/{job_id}/episodes/1").json()["notes"]

    # 重启后端后，已取消任务的分集笔记仍能从磁盘恢复
    app2 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app2) as client:
        restored = client.get(f"/api/video-jobs/{job_id}").json()
        assert restored["status"] == "cancelled"
        assert [ep["part"] for ep in restored["episodes"]] == [1]
        assert "第一集知识点" in client.get(
            f"/api/video-jobs/{job_id}/episodes/1").json()["notes"]


def test_multipart_done_job_exposes_episode_metadata(tmp_path, monkeypatch):
    def fake_process(source, output, **kwargs):
        on_part = kwargs.get("on_part")
        episodes = []
        for part in (1, 2):
            notes = f"# 第 {part} 集\n\n- 知识点{part}"
            path = Path(output).with_name(Path(output).stem + f"_p{part}.md")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(notes, encoding="utf-8")
            episode = {"part": part, "title": f"第 {part} 集", "duration": 20,
                       "transcript_kind": "平台字幕", "status": "done",
                       "error": None, "notes": notes, "output": str(path)}
            episodes.append(episode)
            if on_part:
                on_part(episode)
        combined = "# 合并笔记"
        Path(output).write_text(combined, encoding="utf-8")
        return {"title": "第 1 集", "duration": 40, "transcript_kind": "分集处理",
                "notes": combined, "episodes": episodes}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        job_id = client.post("/api/video-jobs", data={
            "url": "https://www.bilibili.com/video/BV1test",
            "parts": "1-2",
        }).json()["id"]
        job = _wait_done(client, job_id)
        assert job["status"] == "done"
        assert job["notes"] == ""  # 分集任务不再把合并正文放进轮询结果
        assert [ep["part"] for ep in job["episodes"]] == [1, 2]
        assert [ep["status"] for ep in job["episodes"]] == ["done", "done"]
        assert all(ep["notes"] == "" for ep in job["episodes"])
        assert "知识点1" in client.get(f"/api/video-jobs/{job_id}/episodes/1").json()["notes"]
        assert "知识点2" in client.get(f"/api/video-jobs/{job_id}/episodes/2").json()["notes"]
        all_episodes = client.get(f"/api/video-jobs/{job_id}/episodes").json()["episodes"]
        assert [ep["part"] for ep in all_episodes] == [1, 2]
        assert "知识点1" in all_episodes[0]["notes"]
        assert "知识点2" in all_episodes[1]["notes"]


def test_subtitle_plan_is_exposed_and_restored(tmp_path, monkeypatch):
    def fake_process(source, output, **kwargs):
        on_plan = kwargs.get("on_plan")
        if on_plan:
            on_plan({
                "total": 4, "with_subtitle": 2, "without_subtitle": 2, "unknown": 0,
                "with_subtitle_parts": [1, 3], "without_subtitle_parts": [2, 4],
                "unknown_parts": [],
            })
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 笔记", encoding="utf-8")
        return {"title": "课程", "duration": 10, "transcript_kind": "平台字幕",
                "notes": "# 笔记"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    app1 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app1) as client:
        job_id = client.post("/api/video-jobs", data={
            "url": "https://www.bilibili.com/video/BV1test", "parts": "1-4",
        }).json()["id"]
        job = _wait_done(client, job_id)
        assert job["status"] == "done"
        plan = job["subtitle_plan"]
        assert plan["with_subtitle_parts"] == [1, 3]
        assert plan["without_subtitle_parts"] == [2, 4]
        assert plan["with_subtitle"] == 2 and plan["without_subtitle"] == 2

    app2 = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app2) as client:
        restored = client.get(f"/api/video-jobs/{job_id}").json()
        assert restored["subtitle_plan"]["without_subtitle_parts"] == [2, 4]


def test_retry_failed_episodes_creates_new_job_with_friendly_errors(tmp_path, monkeypatch):
    calls = []

    def fake_process(source, output, **kwargs):
        parts_spec = kwargs.get("parts", "")
        calls.append(parts_spec)
        on_part = kwargs.get("on_part")
        output.parent.mkdir(parents=True, exist_ok=True)
        if parts_spec == "1-2":
            episodes = [
                {"part": 1, "title": "第一集", "duration": 10,
                 "transcript_kind": "平台字幕", "status": "done",
                 "error": None, "notes": "# 第1集"},
                {"part": 2, "title": "第 2 集", "duration": 0,
                 "transcript_kind": "", "status": "error",
                 "error": "\x1b[0;31mERROR:\x1b[0m [BiliBili] BV1x: Failed to resolve "
                          "'www.bilibili.com' ([Errno 11001] getaddrinfo failed)",
                 "notes": ""},
            ]
        else:
            episodes = [{"part": 2, "title": "第二集", "duration": 12,
                         "transcript_kind": "平台字幕", "status": "done",
                         "error": None, "notes": "# 第2集"}]
        if on_part:
            for episode in episodes:
                on_part(episode)
        output.write_text("# 合并", encoding="utf-8")
        return {"title": "第一集", "duration": 20, "transcript_kind": "分集处理",
                "notes": "# 合并", "episodes": episodes}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/video-jobs", data={
            "url": "https://www.bilibili.com/video/BV1retrytest",
            "parts": "1-2", "language": "zh",
        }).json()
        job = _wait_done(client, created["id"])
        assert job["status"] == "done"
        assert job["can_retry_failed"] is True
        error = job["episodes"][1]["error"]
        assert "Failed to resolve" not in error
        assert "getaddrinfo" not in error
        assert "网络连接失败" in error
        assert "\x1b" not in error

        retried = client.post(f"/api/video-jobs/{created['id']}/retry-failed")
        assert retried.status_code == 200
        retry_job = retried.json()
        assert retry_job["id"] != created["id"]
        assert retry_job["status"] in ("queued", "running")
        finished = _wait_done(client, retry_job["id"])
        assert finished["status"] == "done"
        assert [ep["part"] for ep in finished["episodes"]] == [2]
        episode = client.get(f"/api/video-jobs/{retry_job['id']}/episodes/2").json()
        assert "第2集" in episode["notes"]
        assert calls == ["1-2", "2"]


def test_douyin_cookie_login_endpoint(tmp_path, monkeypatch):
    import tools.douyin_cookie_login as login_tool

    def fake_login(output=None, timeout_seconds=300, progress=None):
        progress and progress("正在打开浏览器登录窗口…")
        Path(output).write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        return {"output": str(output), "count": 3}

    monkeypatch.setattr(login_tool, "login_and_export", fake_login)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        started = client.post("/api/video-cookies/douyin/login")
        assert started.status_code == 200
        deadline = time.monotonic() + 5
        status = {}
        while time.monotonic() < deadline:
            status = client.get("/api/video-cookies/status?platform=douyin").json()
            if status["status"] in ("done", "error"):
                break
            time.sleep(0.02)
        assert status["status"] == "done"
        assert status["saved"] is True
        assert client.get("/api/video-cookies/status?platform=nope").status_code == 400


def test_saved_douyin_cookie_is_used_automatically(tmp_path, monkeypatch):
    seen = {}

    def fake_process(source, output, **kwargs):
        seen.update(kwargs, source=source)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("# 抖音笔记", encoding="utf-8")
        return {"title": "抖音视频", "duration": 10,
                "transcript_kind": "语音转写", "notes": "# 抖音笔记"}

    monkeypatch.setattr(video_to_notes, "process_video", fake_process)
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        manager = client.app.state.video_jobs
        manager.cookie_files["douyin"].write_text(
            "# Netscape HTTP Cookie File\n", encoding="utf-8")
        created = client.post("/api/video-jobs", data={
            "url": "https://www.douyin.com/jingxuan/search/x?modal_id=7626399604887637290"})
        assert created.status_code == 200
        job = _wait_done(client, created.json()["id"])
        assert job["status"] == "done"
        assert seen.get("source") == "https://www.douyin.com/video/7626399604887637290"
        assert seen.get("cookies_file", "").endswith("douyin.txt")
