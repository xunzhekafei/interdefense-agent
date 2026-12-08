# -*- coding: utf-8 -*-
"""Prometheus 文本指标：请求计数、延迟与 session 路径归一化。"""
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.metrics import normalize_path


class DummyAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "好的"

    def report(self, session, emit, cancel, directory):
        return {}


def test_normalize_session_path():
    assert normalize_path("/api/sessions/abc") == "/api/sessions/{id}"
    assert normalize_path("/api/sessions/abc/report") == "/api/sessions/{id}/report"
    assert normalize_path("/api/health") == "/api/health"


def test_metrics_render_requests_and_latency(tmp_path):
    with TestClient(create_app(tmp_path, DummyAgent(), recognizer=None)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/sessions/not-found").status_code == 404
        body = client.get("/metrics").text

    assert ('interdefense_http_requests_total{method="GET",path="/api/health",status="200"} 1'
            in body)
    assert ('interdefense_http_requests_total{method="GET",path="/api/sessions/{id}",'
            'status="404"} 1' in body)
    assert ('interdefense_http_request_duration_seconds_count{method="GET",'
            'path="/api/health"} 1' in body)
    assert "interdefense_uptime_seconds" in body
