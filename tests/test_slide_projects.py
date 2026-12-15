# -*- coding: utf-8 -*-
"""PPT 大纲历史：生成自动保存、编辑更新、账号隔离与删除。"""
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.auth import add_user
from backend.slide_assets import SlideAssetStore


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "问题"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8}


SCRIPT = "## 背景\n乡村学校缺少科普课程，覆盖 312 所学校。\n\n## 方法\n用轻量化教具开展课程。"


def test_outline_saves_project_and_can_be_updated_and_deleted(tmp_path):
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/slides/outline", json={
            "text": SCRIPT, "title": "三航科普", "theme": "blue"}).json()
        project_id = created["project_id"]
        assert project_id
        outline = created["outline"]

        listed = client.get("/api/slides/projects").json()
        assert len(listed) == 1
        assert listed[0]["id"] == project_id
        assert listed[0]["title"] == "三航科普"
        assert listed[0]["theme"] == "blue"
        assert listed[0]["slide_count"] == len(outline["slides"])

        detail = client.get(f"/api/slides/projects/{project_id}").json()
        assert detail["script"] == SCRIPT
        assert detail["outline"]["title"] == outline["title"]

        changed = {
            **detail["outline"],
            "slides": [{**detail["outline"]["slides"][0], "heading": "改过的标题"},
                       *detail["outline"]["slides"][1:]],
        }
        updated = client.put(f"/api/slides/projects/{project_id}", json={
            "outline": changed, "theme": "red"})
        assert updated.status_code == 200
        again = client.get(f"/api/slides/projects/{project_id}").json()
        assert again["outline"]["slides"][0]["heading"] == "改过的标题"
        assert again["theme"] == "red"

        assert client.delete(f"/api/slides/projects/{project_id}").status_code == 200
        assert client.get("/api/slides/projects").json() == []


def test_projects_are_isolated_per_user(tmp_path):
    add_user(tmp_path, "alice", "secret123")
    add_user(tmp_path, "bob", "secret123")
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as alice, TestClient(app) as bob:
        alice.post("/api/login", json={"username": "alice", "password": "secret123"})
        bob.post("/api/login", json={"username": "bob", "password": "secret123"})
        created = alice.post("/api/slides/outline", json={"text": SCRIPT}).json()
        project_id = created["project_id"]
        assert len(alice.get("/api/slides/projects").json()) == 1
        assert bob.get("/api/slides/projects").json() == []
        assert bob.get(f"/api/slides/projects/{project_id}").status_code == 404
        assert bob.put(f"/api/slides/projects/{project_id}", json={
            "title": "抢改"}).status_code == 404
        assert bob.delete(f"/api/slides/projects/{project_id}").status_code == 404


def test_prune_keeps_assets_referenced_by_projects(tmp_path):
    store = SlideAssetStore(tmp_path)
    from PIL import Image
    import io
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 20, 30)).save(buffer, "PNG")
    kept = store.save_bytes("u", buffer.getvalue(), source="upload")
    other = store.save_bytes("u", buffer.getvalue(), source="upload")
    # 把两张都改成很早以前
    with store.lock, store.db:
        store.db.execute("UPDATE assets SET created_at='2000-01-01T00:00:00'")
    removed = store.prune(max_age_days=7, keep_ids={kept["id"]})
    assert removed == 1
    assert store.get(kept["id"]) is not None
    assert store.get(other["id"]) is None
    store.close()


def test_project_update_keeps_image_draft_before_generation(tmp_path):
    """配图还没生成时（只有提示词/要点），自动保存不能把它丢掉。"""
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        created = client.post("/api/slides/outline", json={"text": SCRIPT}).json()
        project_id = created["project_id"]
        outline = created["outline"]
        draft = {
            **outline,
            "slides": [{**outline["slides"][0], "image": {
                "source": "ai", "prompt": "四个技术难点的小场景", "focus": "四个并列场景",
                "asset_id": "", "position": "side", "alt": "技术难点",
            }}, *outline["slides"][1:]],
        }
        assert client.put(f"/api/slides/projects/{project_id}",
                          json={"outline": draft}).status_code == 200
        loaded = client.get(f"/api/slides/projects/{project_id}").json()
        image = loaded["outline"]["slides"][0]["image"]
        assert image["prompt"] == "四个技术难点的小场景"
        assert image["focus"] == "四个并列场景"
        assert image["asset_id"] == ""
