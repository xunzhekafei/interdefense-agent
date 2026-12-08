# -*- coding: utf-8 -*-
"""结构化日志：JSON 字段与 request_id 透传。"""
import json
import logging

from fastapi.testclient import TestClient

from backend.app import create_app
from logging_setup import JsonFormatter, request_id_var


class DummyAgent:
    def configured(self):
        return True

    def reply(self, session, emit, cancel, directory=None):
        return "好的"

    def report(self, session, emit, cancel, directory):
        return {}


def test_json_formatter_includes_request_id():
    token = request_id_var.set("req-abc")
    try:
        record = logging.LogRecord(
            "test", logging.INFO, __file__, 1, "hello", (), None)
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert payload["msg"] == "hello"
    assert payload["request_id"] == "req-abc"
    assert payload["level"] == "INFO"


def test_response_echoes_request_id(tmp_path):
    with TestClient(create_app(tmp_path, DummyAgent(), recognizer=None)) as client:
        response = client.get("/api/health", headers={"X-Request-ID": "req-123"})
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "req-123"

        generated = client.get("/api/health")
        assert generated.headers["X-Request-ID"]
        assert len(generated.headers["X-Request-ID"]) <= 64
