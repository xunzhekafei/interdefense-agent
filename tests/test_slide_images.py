# -*- coding: utf-8 -*-
"""PPT 配图后端：资产存储、提示词、生成/上传、鉴权读取与渲染前路径解析。"""
import io

from fastapi.testclient import TestClient

import backend.app as app_module
from backend.app import create_app
from backend.auth import add_user
from backend.slide_assets import SlideAssetError, SlideAssetStore


class FakeAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "问题"

    def report(self, session, emit, cancel, directory):
        return {"overall": 8}


def _png_bytes():
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), (40, 90, 80)).save(buffer, "PNG")
    return buffer.getvalue()


def test_asset_store_saves_resizes_and_checks_owner(tmp_path):
    store = SlideAssetStore(tmp_path)
    asset = store.save_bytes("guest:p1", _png_bytes(), prompt="测试", source="upload")
    assert asset["width"] == 64 and asset["height"] == 48
    assert asset["url"].endswith(asset["id"])
    path = store.file_path(asset["id"])
    assert path.is_file() and path.suffix == ".jpg"
    try:
        store.assert_owner(store.get(asset["id"]), "guest:p2")
        assert False, "跨账号读取应当失败"
    except SlideAssetError:
        pass
    outline = {"slides": [{"heading": "一", "bullets": [], "note": "",
                           "image": {"asset_id": asset["id"], "position": "side"}}]}
    resolved = store.resolve_outline(outline, "guest:p1")
    assert resolved["slides"][0]["image"]["path"] == str(path)
    store.close()


def test_asset_store_rejects_non_image(tmp_path):
    store = SlideAssetStore(tmp_path)
    try:
        store.save_bytes("u", b"not an image", source="upload")
        assert False, "非图片应当被拒绝"
    except SlideAssetError:
        pass
    store.close()


def test_image_prompt_falls_back_without_model(tmp_path):
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post("/api/slides/image-prompt", json={
            "heading": "项目定位",
            "bullets": ["服务 312 所学校", "覆盖 6 省"],
            "theme": "blue",
            "position": "side",
            "focus": "用两个并列的校园场景表现覆盖范围",
            "layout": "cards2",
        })
        assert response.status_code == 200
        body = response.json()
        assert "项目定位" in body["prompt"]
        assert "不要出现任何文字" in body["prompt"]
        assert "用两个并列的校园场景表现覆盖范围" in body["prompt"]
        assert body["alt"] == "项目定位"
        events = client.app.state.service.store.ppt_events()
        assert any(event["action"] == "image_prompt" for event in events)


def test_placeholder_generation_records_event_and_quota(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "placeholder")
    monkeypatch.setenv("DAILY_IMAGE_LIMIT", "1")
    add_user(tmp_path, "reviewer", "secret123")
    app = create_app(tmp_path, FakeAgent(), recognizer=None)
    with TestClient(app) as client:
        assert client.post("/api/login", json={"username": "reviewer",
                                               "password": "secret123"}).status_code == 200
        first = client.post("/api/slides/image", json={"prompt": "乡村学校科普课堂"})
        assert first.status_code == 200
        asset = first.json()["asset"]
        assert first.json()["remaining"] == 0
        image = client.get(asset["url"])
        assert image.status_code == 200
        assert image.content[:2] == b"\xff\xd8"
        second = client.post("/api/slides/image", json={"prompt": "再生成一张"})
        assert second.status_code == 429
        events = client.app.state.service.store.ppt_events(owner="reviewer")
        assert any(event["action"] == "image" for event in events)


def test_image_route_requires_provider_config(tmp_path, monkeypatch):
    monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post("/api/slides/image", json={"prompt": "测试"})
        assert response.status_code == 503
        assert "未配置文生图" in response.json()["detail"]


def test_upload_and_asset_owner_isolation(tmp_path):
    add_user(tmp_path, "reviewer", "secret123")
    add_user(tmp_path, "other", "secret123")
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        client.post("/api/login", json={"username": "reviewer", "password": "secret123"})
        uploaded = client.post("/api/slides/image-upload",
                               files={"file": ("pic.png", _png_bytes(), "image/png")})
        assert uploaded.status_code == 200
        asset_id = uploaded.json()["asset"]["id"]
        assert client.get(f"/api/slides/assets/{asset_id}").status_code == 200
        client.post("/api/logout")
        client.post("/api/login", json={"username": "other", "password": "secret123"})
        assert client.get(f"/api/slides/assets/{asset_id}").status_code == 404


def test_build_and_preview_resolve_asset_path(tmp_path, monkeypatch):
    captured = {}

    def fake_render(outline, theme):
        captured["build"] = outline
        return b"PK fake"

    def fake_preview(outline, theme):
        captured["preview"] = outline
        return [b"jpeg"]

    monkeypatch.setattr(app_module, "render_pptx", fake_render)
    monkeypatch.setattr(app_module, "preview_pages", fake_preview)
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        uploaded = client.post("/api/slides/image-upload",
                               files={"file": ("pic.png", _png_bytes(), "image/png")})
        asset_id = uploaded.json()["asset"]["id"]
        outline = {"title": "测试", "slides": [{
            "heading": "一", "bullets": ["要点"], "note": "", "layout": "bullets",
            "image": {"source": "upload", "asset_id": asset_id, "position": "side"},
        }]}
        built = client.post("/api/slides", json={"outline": outline, "theme": "classic"})
        assert built.status_code == 200
        path = captured["build"]["slides"][0]["image"]["path"]
        assert path.endswith(".jpg")
        preview = client.post("/api/slides/preview", json={"outline": outline, "theme": "classic"})
        assert preview.status_code == 200
        assert captured["preview"]["slides"][0]["image"]["path"] == path

        bad = {"title": "测试", "slides": [{
            "heading": "一", "bullets": ["要点"], "note": "", "layout": "bullets",
            "image": {"asset_id": "0" * 32, "position": "side"},
        }]}
        response = client.post("/api/slides", json={"outline": bad, "theme": "classic"})
        assert response.status_code == 400


def test_volc_visual_signer_and_response_parsing(monkeypatch):
    import base64
    import datetime
    import json
    from backend import image_provider

    headers = image_provider._volc_sign(
        "AK", "SK", b'{"a":1}',
        datetime.datetime(2026, 12, 15, 8, 0, 0, tzinfo=datetime.timezone.utc))
    assert headers["X-Date"] == "20261215T080000Z"
    assert headers["Host"] == "visual.volcengineapi.com"
    assert headers["Authorization"].startswith(
        "HMAC-SHA256 Credential=AK/20261215/cn-north-1/cv/request, "
        "SignedHeaders=content-type;host;x-content-sha256;x-date, Signature=")

    encoded = base64.b64encode(b"fake-image-bytes").decode()

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"code": 10000,
                               "data": {"binary_data_base64": [encoded]}}).encode()

    monkeypatch.setenv("IMAGE_PROVIDER", "volc_visual")
    monkeypatch.setenv("VOLC_ACCESS_KEY", "AK")
    monkeypatch.setenv("VOLC_SECRET_KEY", "SK")
    monkeypatch.setattr(image_provider.urllib.request, "urlopen",
                        lambda request, timeout=0: FakeResponse())
    assert image_provider.generate("测试画面", "1280x720") == b"fake-image-bytes"


def test_image_prompt_keeps_labels_for_native_overlay(tmp_path):
    """图中文字不再让文生图模型去画，而是作为 labels 返回、由 PPT 原生叠加。"""
    with TestClient(create_app(tmp_path, FakeAgent(), recognizer=None)) as client:
        response = client.post("/api/slides/image-prompt", json={
            "heading": "技术难点", "bullets": ["数字麦", "Wi-Fi 驱动", "屏幕触摸", "按键自启"],
            "labels": "数字麦、Wi-Fi驱动、屏幕触摸、按键自启",
        })
        assert response.status_code == 200
        body = response.json()
        assert body["labels"] == "数字麦、Wi-Fi驱动、屏幕触摸、按键自启"
        assert "不要出现任何文字" in body["prompt"]
        assert "逐字出现" not in body["prompt"]
