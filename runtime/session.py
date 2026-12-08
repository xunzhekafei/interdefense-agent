"""会话存档：消息序列化后的 JSON 保存、恢复与清理。"""

import datetime
import json
import os
import pathlib

from runtime.compaction import _btype, _serialize_messages


def sanitize_session(messages: list) -> list:
    """清理崩溃残留：末尾没有 tool_result 收尾的 tool_use 回合要丢掉。"""
    while messages:
        last = messages[-1]
        content = last.get("content")
        has_tool_use = isinstance(content, list) and any(
            _btype(block) == "tool_use" for block in content)
        if last.get("role") == "assistant" and has_tool_use:
            messages.pop()
            continue
        break
    while messages and messages[0].get("role") != "user":  # 首条必须是 user
        messages.pop(0)
    return messages


def save_session(messages: list, directory: pathlib.Path, file: pathlib.Path,
                 quiet: bool = True) -> None:
    if not messages:
        return
    try:
        directory.mkdir(parents=True, exist_ok=True)
        payload = {
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "messages": _serialize_messages(messages),
        }
        tmp = directory / (file.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, file)
        if not quiet:
            size_kb = file.stat().st_size // 1024
            print(f"[Session] 已保存 {len(messages)} 条消息（{size_kb} KB）→ .sessions/latest.json")
    except Exception as error:
        print(f"[Session] 保存失败：{error}")


def load_session(file: pathlib.Path) -> list:
    """读取上次会话；损坏就忽略并从新会话开始（不阻塞启动）。"""
    if not file.is_file():
        return []
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
        messages = payload.get("messages", [])
        if not isinstance(messages, list):
            return []
        return sanitize_session(messages)
    except Exception as error:
        print(f"[Session] 上次会话读取失败（忽略，从新会话开始）：{error}")
        return []


def clear_session(file: pathlib.Path) -> list:
    try:
        file.unlink(missing_ok=True)
    except OSError:
        pass
    return []
