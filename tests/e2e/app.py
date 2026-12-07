# -*- coding: utf-8 -*-
"""Playwright 冒烟测试专用的 FastAPI 应用：假模型 + 临时账号。"""
import os
from pathlib import Path

from backend.app import create_app
from backend.auth import add_user
from tests.e2e.fake_agent import FakeAgent

DATA_DIR = Path(os.environ.get("E2E_DATA_DIR", ".e2e-data"))
add_user(DATA_DIR, "e2e", "e2e-pass-123")
app = create_app(DATA_DIR, FakeAgent(), recognizer=None)
