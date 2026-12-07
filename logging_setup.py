# -*- coding: utf-8 -*-
"""结构化日志：JSON 行 + 每个请求的 request_id。

应用日志统一走 root logger；uvicorn 自己的 access/error logger 仍用默认格式。
"""
import json
import logging
import uuid
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def new_request_id(value: str | None = None) -> str:
    """沿用上游 request id；没有就生成 12 位十六进制。"""
    candidate = (value or "").strip()[:64]
    return candidate or uuid.uuid4().hex[:12]


def setup(level: int = logging.INFO) -> None:
    """幂等地给 root logger 加一个 JSON handler，不覆盖 pytest/uvicorn 已有 handler。"""
    if getattr(setup, "_configured", False):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    setup._configured = True
