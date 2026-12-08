# -*- coding: utf-8 -*-
"""启动一个带假面试官的 uvicorn，供 Playwright 使用。"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        pytest.skip("没有 frontend/dist，先运行 npm run build")

    data_dir = tmp_path_factory.mktemp("e2e-data")
    port = _free_port()
    env = os.environ.copy()
    env.update({
        "E2E_DATA_DIR": str(data_dir),
        "WEB_ALLOWED_HOSTS": "127.0.0.1,localhost,testserver",
        "ANTHROPIC_API_KEY": "sk-test",
        "APP_ENV": "dev",
    })
    log_path = data_dir / "uvicorn.log"
    log = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.e2e.app:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT, text=True)
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 20
    try:
        while time.time() < deadline:
            if proc.poll() is not None:
                log.flush()
                raise RuntimeError(f"E2E 服务启动失败：\n{log_path.read_text(encoding='utf-8')[-2000:]}")
            try:
                with urllib.request.urlopen(base + "/api/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("E2E 服务 20 秒内没有就绪")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log.close()
