"""任务系统：JSON 文件存储、依赖图与任务工具。"""

import json
import pathlib
import re
import secrets
from dataclasses import asdict, dataclass

from anthropic import beta_tool


# ---------- Task System：可恢复的任务图（参考 learn-claude-code s10） ----------
# 与 todo（s05）的区别：todo 是当前会话的执行清单；task 是持久化到 .tasks/ 的任务系统——
# 有独立 ID、blockedBy 依赖图、owner 分工，程序退出后依然能恢复进度。
# 生命周期：pending --claim_task--> in_progress --complete_task--> completed
# 构建方式：两阶段——先 create_task 建所有节点，再用返回的 ID 调 update_task 加依赖边
#（一次回复里的多个工具调用是并行的，无法引用彼此还没生成的 ID）。

ROOT = pathlib.Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / ".tasks"
TASK_ID_PATTERN = re.compile(r"^task_[0-9a-f]{8}$")


@dataclass
class Task:
    id: str
    subject: str
    description: str
    status: str          # pending | in_progress | completed
    owner: str | None    # 负责执行该任务的 agent
    blockedBy: list[str] # 前置任务 ID，全部 completed 才能认领
    worktree: str | None = None  # 可选：任务绑定的工作目录名（s13）


class TaskStore:
    """.tasks/ 目录下的 JSON 文件存储，负责 ID 校验和读写。"""

    def __init__(self, directory: pathlib.Path, root: pathlib.Path | None = None):
        self.directory = directory
        self.root = (root or directory.parent).resolve()

    def _root(self, create: bool = False) -> pathlib.Path:
        if create:
            self.directory.mkdir(parents=True, exist_ok=True)
        root = self.directory.resolve()
        if not root.is_relative_to(self.root):
            raise ValueError("任务存储目录越界")
        return root

    def _path(self, task_id: str, create_root: bool = False) -> pathlib.Path:
        if not isinstance(task_id, str) or not TASK_ID_PATTERN.fullmatch(task_id):
            raise ValueError(f"非法的任务 ID：{task_id!r}")
        root = self._root(create=create_root)
        path = (root / f"{task_id}.json").resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"非法的任务 ID：{task_id!r}")
        return path

    def exists(self, task_id: str) -> bool:
        return self._path(task_id).is_file()

    def create(self, subject: str, description: str = "") -> Task:
        subject = subject.strip()
        if not subject:
            raise ValueError("任务标题不能为空")
        self._root(create=True)
        for _ in range(100):  # 排他写入，ID 撞了就换一个
            task = Task(
                id=f"task_{secrets.token_hex(4)}",
                subject=subject,
                description=description,
                status="pending",
                owner=None,
                blockedBy=[],
            )
            try:
                with self._path(task.id, create_root=True).open("x", encoding="utf-8") as f:
                    json.dump(asdict(task), f, ensure_ascii=False, indent=2)
                return task
            except FileExistsError:
                continue
        raise RuntimeError("无法分配到唯一任务 ID")

    def _depends_on(self, task_id: str, target_id: str) -> bool:
        """task_id 是否（传递地）依赖 target_id，用于环检测。"""
        pending = [task_id]
        visited: set[str] = set()
        while pending:
            current = pending.pop()
            if current == target_id:
                return True
            if current in visited:
                continue
            visited.add(current)
            pending.extend(self.load(current).blockedBy)
        return False

    def update_dependencies(self, task_id: str, add_blocked_by: list) -> Task:
        """给任务添加前置依赖（必须 pending 且未被认领；不允许自依赖和环）。"""
        if not isinstance(add_blocked_by, list):
            raise ValueError("addBlockedBy 必须是任务 ID 列表")
        task = self.load(task_id)
        if task.status != "pending" or task.owner is not None:
            raise ValueError(f"任务 {task_id} 只能在 pending 且无人认领时修改依赖")
        dependencies = list(dict.fromkeys(add_blocked_by))
        for dependency in dependencies:
            if dependency == task_id:
                raise ValueError("任务不能依赖自己")
            if not self.exists(dependency):
                raise ValueError(f"依赖的任务不存在：{dependency}")
            if dependency not in task.blockedBy and self._depends_on(dependency, task_id):
                raise ValueError(f"检测到依赖环：{task_id} -> {dependency}")
        task.blockedBy.extend(d for d in dependencies if d not in task.blockedBy)
        self.save(task)
        return task

    def save(self, task: Task) -> None:
        self._path(task.id, create_root=True).write_text(
            json.dumps(asdict(task), ensure_ascii=False, indent=2), encoding="utf-8")

    def load(self, task_id: str) -> Task:
        data = json.loads(self._path(task_id).read_text(encoding="utf-8"))
        task = Task(**data)
        if task.id != task_id:
            raise ValueError(f"任务文件 ID 与 {task_id} 不一致")
        if task.status not in ("pending", "in_progress", "completed"):
            raise ValueError(f"非法任务状态：{task.status}")
        return task

    def list(self) -> list:
        if not self.directory.exists():
            return []
        root = self._root()
        return [self.load(p.stem) for p in sorted(root.glob("task_*.json"))]


TASKS = TaskStore(TASKS_DIR)
_TASK_MARKS = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}


def _incomplete_dependencies(task: Task) -> list[str]:
    incomplete = []
    for dependency in task.blockedBy:
        try:
            if TASKS.load(dependency).status != "completed":
                incomplete.append(dependency)
        except (OSError, ValueError):
            incomplete.append(dependency)
    return incomplete


def _can_start(task_id: str) -> bool:
    return not _incomplete_dependencies(TASKS.load(task_id))


@beta_tool
def create_task(subject: str, description: str = "") -> str:
    """创建一个新任务（pending 状态），返回带运行时 ID 的完整任务信息。
    先创建所有任务节点，再用返回的 ID 调 update_task 添加依赖。

    Args:
        subject: 任务标题。
        description: 任务详细描述（可选）。
    """
    task = TASKS.create(subject, description)
    print(f"\n[task] 已创建 {task.id}：{task.subject}")
    return json.dumps(asdict(task), ensure_ascii=False, indent=2)


@beta_tool
def update_task(task_id: str, addBlockedBy: list) -> str:
    """给一个 pending 且无人认领的任务添加前置依赖（blockedBy）。

    Args:
        task_id: 要修改的任务 ID。
        addBlockedBy: 前置任务 ID 列表（这些任务全部 completed 后本任务才能被认领）。
    """
    task = TASKS.update_dependencies(task_id, addBlockedBy)
    return json.dumps(asdict(task), ensure_ascii=False, indent=2)


@beta_tool
def list_tasks() -> str:
    """列出 .tasks/ 里所有任务及其状态、负责人和依赖（一行一条摘要）。"""
    tasks = TASKS.list()
    if not tasks:
        return "（暂无任务）"
    lines = []
    for task in tasks:
        line = f"{_TASK_MARKS[task.status]} {task.id} {task.subject}"
        if task.owner:
            line += f"（负责人：{task.owner}）"
        if task.blockedBy:
            line += f"；依赖：{'、'.join(task.blockedBy)}"
        lines.append(line)
    return "\n".join(lines)


@beta_tool
def get_task(task_id: str) -> str:
    """查看某个任务的完整信息（JSON，含描述与依赖）。跨会话恢复进度时用。

    Args:
        task_id: 任务 ID。
    """
    return json.dumps(asdict(TASKS.load(task_id)), ensure_ascii=False, indent=2)


_claim_callback = None
_complete_callback = None
_current_teammate_callback = None


def configure(claim=None, complete=None, current_teammate=None) -> None:
    """由主运行时注入任务认领/完成逻辑，避免 tasks 反向依赖 team。"""
    global _claim_callback, _complete_callback, _current_teammate_callback
    _claim_callback = claim or _claim_callback
    _complete_callback = complete or _complete_callback
    _current_teammate_callback = current_teammate or _current_teammate_callback


@beta_tool
def claim_task(task_id: str, owner: str = "agent") -> str:
    """认领一个任务：状态 pending → in_progress，记录负责人。
    前置依赖全部 completed 才能认领，否则拒绝。

    Args:
        task_id: 任务 ID。
        owner: 认领人（默认 agent；队友调用时自动用自己的名字）。
    """
    if _claim_callback is None:
        return "错误：任务认领逻辑尚未初始化"
    current = _current_teammate_callback() if _current_teammate_callback else None
    return _claim_callback(task_id, current or owner)


@beta_tool
def complete_task(task_id: str, owner: str = "agent") -> str:
    """完成一个任务：状态 in_progress → completed，并解锁所有因此可开始的下游任务。

    Args:
        task_id: 任务 ID。
        owner: 认领时的负责人（不匹配则拒绝；队友调用时自动用自己的名字）。
    """
    if _complete_callback is None:
        return "错误：任务完成逻辑尚未初始化"
    current = _current_teammate_callback() if _current_teammate_callback else None
    return _complete_callback(task_id, current or owner)


# ---------- Cron Scheduler：定时闹钟（参考 learn-claude-code s12） ----------


TASK_TOOLS = [create_task, update_task, list_tasks, get_task, claim_task, complete_task]
