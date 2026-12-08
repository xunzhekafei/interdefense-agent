"""团队通信基础设施：文件收件箱与关机/计划审批协议。"""

import json
import pathlib
import re
import secrets
import threading
import time
from dataclasses import dataclass, field


ROOT = pathlib.Path(__file__).resolve().parent.parent
MAILBOX_DIR = ROOT / ".mailboxes"
AGENT_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RESERVED_NAMES = {"lead", "agent"}
team_lock = threading.RLock()
pending_requests: dict[str, "ProtocolState"] = {}


def _new_request_id() -> str:
    while True:
        request_id = f"req_{secrets.token_hex(4)}"
        if request_id not in pending_requests:
            return request_id


# -------- MessageBus：文件收件箱（把通信放在模型上下文之外） --------
class MessageBus:
    """每个 agent 一个 .mailboxes/<名字>.jsonl 收件箱；读取即删除（破坏性读）。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)

    def _path(self, agent: str) -> pathlib.Path:
        if not AGENT_NAME_PATTERN.fullmatch(agent):
            raise ValueError(f"非法收件人名字：{agent!r}")
        return (MAILBOX_DIR / f"{agent}.jsonl").resolve()

    def _read_unlocked(self, agent: str) -> list[dict]:
        inbox = self._path(agent)
        if not inbox.exists():
            return []
        messages = [json.loads(line) for line in
                    inbox.read_text(encoding="utf-8").splitlines() if line.strip()]
        inbox.unlink()
        return messages

    def send(self, from_agent: str, to_agent: str, content: str,
             msg_type: str = "message", metadata: dict | None = None) -> None:
        message = {"from": from_agent, "to": to_agent, "content": content,
                   "type": msg_type, "ts": time.time(), "metadata": metadata or {}}
        with self._changed:
            MAILBOX_DIR.mkdir(parents=True, exist_ok=True)
            with self._path(to_agent).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(message, ensure_ascii=False) + "\n")
            self._changed.notify_all()
        print(f"  [bus] {from_agent} → {to_agent}（{msg_type}）：{content[:50]}")

    def read_inbox(self, agent: str) -> list[dict]:
        with self._lock:
            return self._read_unlocked(agent)

    def peek(self, agent: str) -> bool:
        with self._lock:
            inbox = self._path(agent)
            return inbox.exists() and inbox.stat().st_size > 0

    def wait_for_messages(self, agent: str, timeout: float | None = None) -> list[dict]:
        """阻塞等待消息到达或超时（IDLE 用短超时轮询任务板）。"""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._changed:
            while not self.peek(agent):
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    return []
                self._changed.wait(remaining)
            return self._read_unlocked(agent)


BUS = MessageBus()


# -------- 类型化协议：关机 / 计划审批 --------
@dataclass
class ProtocolState:
    request_id: str
    type: str            # shutdown | plan_approval
    sender: str
    target: str
    status: str          # pending | approved | rejected
    payload: str
    work_version: int | None = None
    task_id: str | None = None
    created_at: float = field(default_factory=time.time)


def _match_response(response_type: str, request_id: str, approve: bool,
                    from_agent: str, to_agent: str) -> bool:
    """Lead 侧：把一条响应匹配回 pending 的请求（类型/方向/状态都要对）。"""
    with team_lock:
        state = pending_requests.get(request_id)
        if not state:
            print(f"  [protocol] 未知 request_id：{request_id}")
            return False
        expected = {"shutdown": "shutdown_response",
                    "plan_approval": "plan_approval_response"}[state.type]
        if response_type != expected or from_agent != state.target or to_agent != state.sender:
            print(f"  [protocol] {request_id} 响应不匹配")
            return False
        if state.status != "pending":
            print(f"  [protocol] {request_id} 已经是 {state.status}")
            return False
        state.status = "approved" if approve else "rejected"
    print(f"  [protocol] {request_id} → {state.status}")
    return True


def _consume_lead_inbox() -> list[dict]:
    """Lead 的唯一收件箱消费者：先更新协议状态，再交给模型。"""
    messages = BUS.read_inbox("lead")
    for message in messages:
        metadata = message.get("metadata", {})
        request_id = metadata.get("request_id", "")
        if request_id and str(message.get("type", "")).endswith("_response"):
            _match_response(message["type"], request_id,
                            bool(metadata.get("approve", False)),
                            message.get("from", ""), message.get("to", ""))
    return messages


def _format_team_events(messages: list[dict]) -> str:
    lines = []
    for message in messages:
        metadata = message.get("metadata", {})
        request_id = metadata.get("request_id")
        suffix = f" request_id={request_id}" if request_id else ""
        lines.append(f"[{message['type']}{suffix}] {message['from']}: {message['content']}")
    return "[Team events]\n" + "\n".join(lines)


