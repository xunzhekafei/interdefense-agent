"""工具注册表：各模块暴露工具，主运行时只组装一次。"""

from interview.bank import search_questions
from interview.records import list_interviews, save_interview_record

from runtime.cron import CRON_TOOLS
from runtime.mcp import MCP_TOOLS
from runtime.tasks import TASK_TOOLS
from runtime.workspace import WORKSPACE_TOOLS

BASE_TOOL_OBJECTS = [
    *WORKSPACE_TOOLS,
    *TASK_TOOLS,
    *CRON_TOOLS,
    *MCP_TOOLS,
    search_questions,
    save_interview_record,
    list_interviews,
]


def build_registry(extra=()) -> list:
    """基础工具 + 主运行时提供的工具（task/team/workflow）。"""
    return [*BASE_TOOL_OBJECTS, *extra]


def schemas(objects: list) -> list:
    return [tool.to_dict() for tool in objects]


def handlers(objects: list) -> dict:
    return {tool.name: tool.call for tool in objects}
