"""兼容入口：WorkflowInputError 已收拢到 runtime.errors。"""

from runtime.errors import WorkflowInputError

__all__ = ["WorkflowInputError"]
