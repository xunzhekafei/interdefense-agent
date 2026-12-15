# -*- coding: utf-8 -*-
"""PPT 使用记录：大纲/预览/生成各记一条，统计能按人、按天汇总。"""
from fastapi.testclient import TestClient

import backend.app as app_module
from backend.app import create_app
from backend.auth import add_user
from backend.sessions import SessionStore
from tools.ppt_stats import summarize


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "问题"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8}


def test_slides_routes_record_owner_and_action(tmp_path, monkeypatch):
    add_user(tmp_path, "reviewer", "secret123")
    monkeypatch.setattr(app_module, "render_pptx", lambda outline, theme: b"PK fake pptx")
    monkeypatch.setattr(app_module, "preview_pages", lambda outline, theme: [b"jpeg"])
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        assert client.post("/api/login", json={"username": "reviewer",
                                               "password": "secret123"}).status_code == 200
        outline = client.post("/api/slides/outline", json={
            "text": "## 背景\n乡村学校缺少科普课程，覆盖 312 所学校。\n\n## 方法\n用轻量化教具开展课程。"}).json()["outline"]
        built = client.post("/api/slides", json={"outline": outline, "theme": "classic"})
        assert built.status_code == 200
        preview = client.post("/api/slides/preview", json={"outline": outline, "theme": "classic"})
        assert preview.status_code == 200

        events = client.app.state.service.store.ppt_events(owner="reviewer")
        assert {event["action"] for event in events} == {"outline", "build", "preview"}
        build = next(event for event in events if event["action"] == "build")
        assert build["pages"] == len(outline["slides"])
        assert build["bytes_size"] == len(b"PK fake pptx")
        outline_event = next(event for event in events if event["action"] == "outline")
        assert outline_event["source"] == "rules"
        assert outline_event["chars"] > 0


def test_ppt_stats_counts_users_and_excludes_admin(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "interviews.sqlite3")
    store.record_ppt_event("guest:p1", "outline", pages=5, title="甲", source="model", chars=100)
    store.record_ppt_event("guest:p1", "build", pages=5, title="甲", theme="classic", bytes_size=1000)
    store.record_ppt_event("guest:p2", "outline", pages=4, title="乙", source="rules", chars=80)
    store.record_ppt_event("admin", "build", pages=6, title="测试", theme="blue", bytes_size=900)
    events = store.ppt_events()
    text = summarize(events, {"guest:p1": "campus", "guest:p2": "campus"}, include_admin=False)
    assert "使用过 PPT 功能的人数：2 人" in text
    assert "生成过成品 PPT（build）：1 人 / 1 份" in text
    assert "只生成过大纲（outline）：1 人" in text
    assert "campus\t2\t1" in text
    full = summarize(events, {}, include_admin=True)
    assert "使用过 PPT 功能的人数：3 人" in full
    store.close()
