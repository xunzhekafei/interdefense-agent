"""MCP 工具接入：模拟 server、工具注册、权限策略与工具池组装。"""

import re

from anthropic import beta_tool


# ---------- MCP Tools：连接并调用外部工具（参考 learn-claude-code s14） ----------
# MCP 把「提供工具的服务」和「使用工具的 agent」分开：server 提供 tools/list 和 tools/call，
# Harness 负责连接、命名、权限检查，并把发现的工具加进工具池。
# 本节的 docs / deploy 是进程内模拟 server（展示协议边界），真实实现会换成 stdio/HTTP transport。
# 关键约定：
#   1. 连接后工具以 mcp__{server}__{tool} 命名（规范化 + 冲突/长度检查），下一轮起可用
#   2. 权限由「宿主侧策略」决定——server 自己声称的 readOnlyHint 不作为授权依据
#   3. 参数错误留在工具边界内（返回错误 tool_result，让模型下一轮修正）

MCP_TOOL_NAME_LIMIT = 64
# 宿主侧策略：(server, tool) -> "allow" | "confirm"；未配置的外部工具默认 confirm
MCP_HOST_POLICY: dict[tuple[str, str], str] = {
    ("docs", "search"): "allow",
    ("docs", "get_version"): "allow",
    ("deploy", "status"): "allow",
    ("deploy", "trigger"): "confirm",
}


def _normalize_mcp_name(name: str) -> str:
    """把不适合做工具名的字符替换成下划线（docs.one/get.version 不会和 docs_one/get_version 混淆）。"""
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


class MCPClient:
    """一个已连接 server 的工具定义和调用入口。"""

    def __init__(self, server_name: str) -> None:
        self.server_name = server_name
        self.tools: list[dict] = []   # server 的 tools/list 结果
        self.handlers: dict = {}      # 原始工具名 -> 可调用对象

    def register(self, tool_defs: list[dict], handlers: dict) -> str | None:
        """注册发现结果；发现命名冲突或超长时返回错误（不注册）。"""
        prefixed_names: list[str] = []
        for tool_def in tool_defs:
            raw_name = str(tool_def.get("name", ""))
            prefixed = (f"mcp__{_normalize_mcp_name(self.server_name)}"
                        f"__{_normalize_mcp_name(raw_name)}")
            if len(prefixed) > MCP_TOOL_NAME_LIMIT:
                return f"工具名超长（>{MCP_TOOL_NAME_LIMIT} 字符）：{prefixed}"
            if prefixed in prefixed_names or prefixed in _mcp_tool_origins:
                return f"工具名规范化后冲突：{prefixed}"
            prefixed_names.append(prefixed)
        self.tools.extend(tool_defs)
        self.handlers.update(handlers)
        return None

    def call_tool(self, tool_name: str, args: dict) -> str:
        """调用入口：未知工具/参数错误都返回错误字符串，不中断 Agent Loop。"""
        handler = self.handlers.get(tool_name)
        if not handler:
            return f"MCP 错误：未知工具 '{tool_name}'"
        try:
            return str(handler(**args))
        except Exception as error:
            return f"MCP 错误：{type(error).__name__}: {error}"


mcp_clients: dict[str, MCPClient] = {}
_mcp_tool_origins: dict[str, tuple[str, str]] = {}  # 前缀名 -> (server, 原始工具名)


def _docs_mock() -> tuple[list[dict], dict]:
    """模拟 docs server：搜索文档、查版本（只读）。"""
    tool_defs = [
        {"name": "search", "description": "搜索文档库，返回相关条目。",
         "input_schema": {"type": "object",
                          "properties": {"query": {"type": "string", "description": "搜索词"}},
                          "required": ["query"]}},
        {"name": "get_version", "description": "获取当前文档 API 版本。",
         "input_schema": {"type": "object", "properties": {}}},
    ]
    handlers = {
        "search": lambda query: "\n".join([
            f"[docs] 命中《{query} 指南》：hooks 在工具执行前后注入扩展逻辑，循环保持干净。",
            f"[docs] 命中《{query} 速查》：事件有 PreToolUse / PostToolUse / Stop 等。",
        ]),
        "get_version": lambda: "文档 API 版本：v2.4（模拟数据）",
    }
    return tool_defs, handlers


def _deploy_mock() -> tuple[list[dict], dict]:
    """模拟 deploy server：查状态（只读）、触发部署（有副作用）。"""
    schema = {"type": "object",
              "properties": {"service": {"type": "string", "description": "服务名"}},
              "required": ["service"]}
    tool_defs = [
        {"name": "status", "description": "查看某个服务的部署状态。", "input_schema": schema},
        {"name": "trigger", "description": "触发某个服务的部署（有副作用）。", "input_schema": schema},
    ]
    handlers = {
        "status": lambda service: f"[deploy] {service}：上次部署成功（版本 42，模拟数据）",
        "trigger": lambda service: f"[deploy] 已触发 {service} 的部署（模拟：任务已排队）",
    }
    return tool_defs, handlers


MOCK_SERVERS = {"docs": _docs_mock, "deploy": _deploy_mock}


@beta_tool
def connect_mcp(name: str) -> str:
    """连接一个 MCP server 并发现它的工具。连接后，这些工具会以
    mcp__{server}__{tool} 的名字出现在你的工具列表里（下一轮开始可调用）。

    Args:
        name: server 名字（本章可用："docs"、"deploy"）。
    """
    if name in mcp_clients:
        return f"MCP server '{name}' 已经连接过了"
    factory = MOCK_SERVERS.get(name)
    if not factory:
        return f"未知的 MCP server：{name}（可用：{', '.join(MOCK_SERVERS)}）"
    tool_defs, handlers = factory()
    mcp_client = MCPClient(name)
    error = mcp_client.register(tool_defs, handlers)
    if error:
        return f"连接 {name} 失败：{error}"
    mcp_clients[name] = mcp_client
    safe_server = _normalize_mcp_name(name)
    prefixed = []
    for tool_def in tool_defs:
        full_name = f"mcp__{safe_server}__{_normalize_mcp_name(str(tool_def['name']))}"
        _mcp_tool_origins[full_name] = (name, str(tool_def["name"]))
        prefixed.append(full_name)
    print(f"  [mcp] 已连接 {name}：发现 {len(tool_defs)} 个工具")
    return f"已连接 MCP server '{name}'，发现 {len(tool_defs)} 个工具：{', '.join(prefixed)}"


def _assemble_tool_pool(base_tools: list, base_handlers: dict) -> tuple[list, dict]:
    """当前轮的工具池 = 基础工具 + 所有已连接 MCP server 的工具。

    模型看到带前缀的名字；handler 仍用 server 的原始工具名调用（默认参数固定当前 client，
    避免循环里的 lambda 全部指向最后一个工具）。"""
    tools = list(base_tools)
    handlers = dict(base_handlers)
    for server_name, mcp_client in mcp_clients.items():
        safe_server = _normalize_mcp_name(server_name)
        for tool_def in mcp_client.tools:
            raw_name = str(tool_def.get("name", ""))
            full_name = f"mcp__{safe_server}__{_normalize_mcp_name(raw_name)}"
            tools.append({
                "name": full_name,
                "description": str(tool_def.get("description", "")),
                "input_schema": tool_def.get("input_schema",
                                             {"type": "object", "properties": {}}),
            })
            handlers[full_name] = (
                lambda args, client=mcp_client, tool=raw_name: client.call_tool(tool, args)
            )
    return tools, handlers




MCP_TOOLS = [connect_mcp]
