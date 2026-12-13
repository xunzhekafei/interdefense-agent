# -*- coding: utf-8 -*-
"""并发闸门：占满时明确拒绝，而不是把请求堆到内存耗尽。"""
import asyncio

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.service import InterviewService


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "请介绍你的项目。"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8}


class FakeRecognizer:
    def ready(self):
        return True

    def warmup(self):
        return None

    async def transcribe(self, audio, *, mime_type):
        from backend.speech import Transcript
        yield Transcript("文字", True, "u1")


def test_finish_is_rejected_when_report_slots_are_full(tmp_path):
    service = InterviewService(tmp_path, FakeAgent())
    session = service.create("甲", "答辩", "")
    session["messages"].append({
        "id": "m1", "turn_id": "t1", "role": "user", "text": "回答",
        "status": "completed", "input_mode": "text", "created_at": "2026-12-13",
    })
    service.store.save(session)

    assert service.report_slots.acquire(blocking=False)
    assert service.report_slots.acquire(blocking=False)
    try:
        with pytest.raises(ValueError, match="报告较多"):
            service.submit(session["id"], "finish", request_id="req-123456")
    finally:
        service.report_slots.release()
        service.report_slots.release()
        service.close()


def test_transcribe_returns_503_when_busy(tmp_path):
    app = create_app(tmp_path, FakeAgent(), recognizer=FakeRecognizer())

    class BusySemaphore:
        async def acquire(self):
            await asyncio.sleep(5)
            return True

        def release(self):
            return None

    app.state.transcribe_slots = BusySemaphore()
    with TestClient(app) as client:
        session = client.post("/api/sessions", json={"candidate": "甲", "role": "答辩"}).json()
        response = client.post(
            f"/api/sessions/{session['id']}/transcribe",
            content=b"fake-audio",
            headers={"content-type": "audio/webm"},
        )
        assert response.status_code == 503
        assert "正在处理" in response.json()["detail"]


def test_preview_returns_503_when_busy(tmp_path):
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    app.state.preview_slots.acquire()
    try:
        with TestClient(app) as client:
            response = client.post("/api/slides/preview", json={
                "outline": {"title": "测试", "slides": [
                    {"heading": "一", "bullets": ["a"], "note": ""}]},
                "theme": "classic",
            })
            assert response.status_code == 503
            assert "预览" in response.json()["detail"]
    finally:
        app.state.preview_slots.release()


def test_daily_quota_counts_per_owner_and_resets_by_day(tmp_path):
    from backend.sessions import SessionStore
    store = SessionStore(tmp_path / "interviews.sqlite3")
    assert store.consume_quota("guest:p1", "reports", 2, day="2026-12-13")
    assert store.consume_quota("guest:p1", "reports", 2, day="2026-12-13")
    assert store.consume_quota("guest:p1", "reports", 2, day="2026-12-13") is False
    assert store.consume_quota("guest:p2", "reports", 2, day="2026-12-13")
    assert store.consume_quota("guest:p1", "slides", 2, day="2026-12-13")
    # 换一天重新计数
    assert store.consume_quota("guest:p1", "reports", 2, day="2026-12-14")
    store.close()


def test_report_quota_is_enforced_per_owner(tmp_path, monkeypatch):
    monkeypatch.setenv("DAILY_REPORT_LIMIT", "1")
    service = InterviewService(tmp_path, FakeAgent())
    session = service.create("甲", "答辩", "", owner="trial")
    session["messages"].append({
        "id": "m1", "turn_id": "t1", "role": "user", "text": "回答",
        "status": "completed", "input_mode": "text", "created_at": "2026-12-13",
    })
    service.store.save(session)
    assert service.store.consume_quota("trial", "reports", 1)
    try:
        with pytest.raises(ValueError, match="次数已用完"):
            service.submit(session["id"], "finish", request_id="req-123456")
    finally:
        service.close()


def test_slides_quota_is_enforced_for_guest(tmp_path):
    from backend.auth import add_user
    add_user(tmp_path, "reviewer", "secret123")
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        created = client.app.state.participants.create(1)[0]
        joined = client.post("/api/join", json={"code": created["code"],
                                                "consent": True}).json()
        user = joined["user"]
        store = client.app.state.service.store
        for _ in range(10):
            assert store.consume_quota(user, "slides", 10)
        response = client.post("/api/slides", json={
            "outline": {"title": "测试", "slides": [
                {"heading": "一", "bullets": ["a"], "note": ""}]},
            "theme": "classic",
        })
        assert response.status_code == 429
        assert "次数已用完" in response.json()["detail"]
