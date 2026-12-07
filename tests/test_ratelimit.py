# -*- coding: utf-8 -*-
"""接口限流：IP 分钟窗口、session 小时窗口、健康检查豁免。"""
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.ratelimit import RateLimiter


class DummyAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "好的"

    def report(self, session, emit, cancel, directory):
        return {}


def test_ip_limit_returns_429_and_retry_after(tmp_path):
    app = create_app(tmp_path, DummyAgent(), recognizer=None)
    app.state.rate_limiter = RateLimiter(per_minute=2, per_session_hour=100)
    with TestClient(app) as client:
        assert client.get("/api/sessions").status_code == 200
        assert client.get("/api/sessions").status_code == 200
        response = client.get("/api/sessions")
        assert response.status_code == 429
        assert int(response.headers["Retry-After"]) >= 1

        # 健康检查不占限流额度
        for _ in range(5):
            assert client.get("/api/health").status_code == 200


def test_session_limit_is_independent(tmp_path):
    app = create_app(tmp_path, DummyAgent(), recognizer=None)
    app.state.rate_limiter = RateLimiter(per_minute=100, per_session_hour=1)
    with TestClient(app) as client:
        sid = client.post("/api/sessions", json={"candidate": "甲", "role": "AI"}).json()["id"]
        assert client.get(f"/api/sessions/{sid}").status_code == 200
        response = client.get(f"/api/sessions/{sid}")
        assert response.status_code == 429
        assert int(response.headers["Retry-After"]) >= 1
