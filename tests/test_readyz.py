# -*- coding: utf-8 -*-
"""就绪检查：区分进程活着和真的可用。"""
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.sessions import SessionStore


class DummyAgent:
    def __init__(self, configured=True):
        self._configured = configured

    def configured(self):
        return self._configured

    def reply(self, session, emit, cancel, directory=None):
        return "好的"

    def report(self, session, emit, cancel, directory):
        return {}


def test_readyz_reports_all_checks(tmp_path):
    with TestClient(create_app(tmp_path, DummyAgent(), recognizer=None)) as client:
        response = client.get("/readyz")
        assert response.status_code == 200
        body = response.json()
        assert body["ok"] is True
        assert body["checks"] == {
            "db_writable": True,
            "disk_free": True,
            "upstream_configured": True,
        }


def test_readyz_returns_503_without_upstream(tmp_path):
    with TestClient(create_app(tmp_path, DummyAgent(configured=False), recognizer=None)) as client:
        response = client.get("/readyz")
        assert response.status_code == 503
        assert response.json()["ok"] is False
        assert response.json()["checks"]["upstream_configured"] is False


def test_store_writable_detects_closed_db(tmp_path):
    store = SessionStore(tmp_path / "sessions.sqlite3")
    assert store.writable() is True
    store.close()
    assert store.writable() is False
