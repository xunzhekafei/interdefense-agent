# -*- coding: utf-8 -*-
"""轻量 Prometheus 指标：HTTP 请求计数/延迟 + 进程运行时间。

不引入 prometheus_client；单实例评审场景只需要最基本的文本格式。
"""
import re
import threading
import time
from collections import defaultdict

_SESSION_PATH = re.compile(r"^/api/sessions/[^/]+")


def normalize_path(path: str) -> str:
    """把 /api/sessions/<id> 收敛成 /api/sessions/{id}，避免指标基数爆炸。"""
    if _SESSION_PATH.match(path):
        return _SESSION_PATH.sub("/api/sessions/{id}", path)
    return path


def _label(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


class Metrics:
    def __init__(self):
        self.started = time.monotonic()
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str, str], int] = defaultdict(int)
        self._durations: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0])

    def record(self, method: str, path: str, status: int, seconds: float) -> None:
        method = method.upper()
        path = normalize_path(path)
        with self._lock:
            self._counts[(method, path, str(status))] += 1
            duration = self._durations[(method, path)]
            duration[0] += max(0.0, seconds)
            duration[1] += 1

    def render(self) -> str:
        lines = [
            "# HELP interdefense_http_requests_total HTTP requests by method/path/status.",
            "# TYPE interdefense_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, status), count in sorted(self._counts.items()):
                lines.append(
                    f'interdefense_http_requests_total{{method="{_label(method)}",'
                    f'path="{_label(path)}",status="{_label(status)}"}} {count}')
            lines.extend([
                "# HELP interdefense_http_request_duration_seconds HTTP request duration.",
                "# TYPE interdefense_http_request_duration_seconds summary",
            ])
            for (method, path), (total, count) in sorted(self._durations.items()):
                labels = f'method="{_label(method)}",path="{_label(path)}"'
                lines.append(
                    f"interdefense_http_request_duration_seconds_sum{{{labels}}} {total:.6f}")
                lines.append(
                    f"interdefense_http_request_duration_seconds_count{{{labels}}} {count}")
            uptime = time.monotonic() - self.started
        lines.extend([
            "# HELP interdefense_uptime_seconds Process uptime in seconds.",
            "# TYPE interdefense_uptime_seconds gauge",
            f"interdefense_uptime_seconds {uptime:.3f}",
        ])
        return "\n".join(lines) + "\n"
