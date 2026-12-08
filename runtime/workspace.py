"""基础工作区工具：文件、命令、后台任务、todo 与技能加载。"""

import datetime
import pathlib
import subprocess
import threading

from anthropic import beta_tool


_cwd_getter = None
_skill_loader_getter = None


def configure(cwd_getter=None, skill_loader_getter=None) -> None:
    global _cwd_getter, _skill_loader_getter
    if cwd_getter is not None:
        _cwd_getter = cwd_getter
    if skill_loader_getter is not None:
        _skill_loader_getter = skill_loader_getter


def _cwd() -> pathlib.Path:
    if _cwd_getter is None:
        raise RuntimeError("workspace 工作目录尚未注入")
    return _cwd_getter()


def _skill_loader():
    if _skill_loader_getter is None:
        raise RuntimeError("workspace 技能加载器尚未注入")
    return _skill_loader_getter()


# ---------- 工具 ----------
# 每个工具 = 一个 @beta_tool 函数，函数签名自动生成 schema。
# 注意：工具函数**必须返回字符串**（DeepSeek 兼容接口的要求，返回数字会报 400）。

@beta_tool
def add(a: int, b: int) -> str:
    """把两个整数相加。

    Args:
        a: 第一个整数。
        b: 第二个整数。
    """
    return str(a + b)


@beta_tool
def get_time() -> str:
    """获取当前的日期和时间。"""
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _safe_path(path: str) -> pathlib.Path:
    """解析路径并确保它落在当前工作目录内，超出就拒绝（队友→其任务目录）。"""
    base = _cwd().resolve()
    p = (base / path).resolve()
    if not p.is_relative_to(base):
        raise ValueError(f"路径超出工作目录，已拒绝：{path}")
    return p


@beta_tool
def read_file(path: str, limit: int = 2000, offset: int = 0) -> str:
    """读取文本文件的内容（支持分页）。大文件必须用 offset/limit 分页读，不要一次读完。

    Args:
        path: 相对于项目目录的文件路径，例如 README.md 或 notes/a.txt。
        limit: 本次最多返回的行数（默认 2000）。
        offset: 从第几行开始读（0 起，默认从头）——被截断时按返回提示里的 offset 继续。
    """
    p = _safe_path(path)
    if not p.exists():
        return f"错误：文件不存在：{path}"
    if p.is_dir():
        return f"错误：{path} 是一个目录，不是文件"
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return f"错误：{path} 不是文本文件（可能是二进制文件）"
    total = len(lines)
    start = max(0, int(offset))
    window = lines[start:start + max(1, int(limit))]
    if start + limit < total:
        window.append(f"...（共 {total} 行，本次显示第 {start + 1}-{start + len(window)} 行；"
                      f"继续读用 offset={start + limit}）")
    elif start > 0:
        window.append(f"...（共 {total} 行，已到文件末尾）")
    return "\n".join(window)


@beta_tool
def write_file(path: str, content: str) -> str:
    """把内容写入文件（UTF-8）。文件不存在会创建，已存在会覆盖。执行前可能需用户确认。

    Args:
        path: 相对于项目目录的文件路径。
        content: 要写入的完整内容。
    """
    p = _safe_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"已写入 {path}（{len(content)} 个字符）"


@beta_tool
def edit_file(path: str, old_text: str, new_text: str) -> str:
    """把文件中的一段旧文本替换成新文本。执行前可能需用户确认。

    Args:
        path: 相对于项目目录的文件路径。
        old_text: 要查找的原文（必须唯一匹配，否则拒绝修改）。
        new_text: 替换成的新文本。
    """
    p = _safe_path(path)
    if not p.exists():
        return f"错误：文件不存在：{path}"
    text = p.read_text(encoding="utf-8")
    count = text.count(old_text)
    if count == 0:
        return f"错误：在 {path} 中找不到：{old_text}"
    if count > 1:
        return f"错误：{path} 中有 {count} 处匹配，请把 old_text 写得更具体"
    p.write_text(text.replace(old_text, new_text, 1), encoding="utf-8")
    return f"已修改 {path}"


@beta_tool
def glob(pattern: str) -> str:
    """按通配符模式查找项目目录里的文件。

    Args:
        pattern: 支持递归匹配，例如 *.py 或 **/*.md。
    """
    base = _cwd().resolve()
    matches = []
    for p in base.rglob(pattern):
        if not p.is_file():
            continue
        if any(part in ("__pycache__", ".venv", ".git") for part in p.parts):
            continue
        matches.append(str(p.relative_to(base)))
    matches.sort()
    shown = matches[:200]
    if len(matches) > 200:
        shown.append(f"...（共 {len(matches)} 个，只显示了前 200 个）")
    return "\n".join(shown) if shown else f"没有找到匹配 {pattern} 的文件"


def _run_command(command: str, timeout: int) -> tuple[int, str]:
    """执行一条命令，返回 (退出码, 输出文本)。同步和后台执行共用这个核心。"""
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=_cwd(),  # 队友在自己的任务目录里执行命令
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return -1, f"命令执行超过 {timeout} 秒，已强制终止"
    except OSError as e:
        return -2, f"无法执行命令：{e}"
    raw = result.stdout + result.stderr
    try:
        output = raw.decode("utf-8")
    except UnicodeDecodeError:
        output = raw.decode("gbk", errors="replace")  # Windows 命令经常输出 GBK
    output = output.strip()
    if len(output) > 10000:
        output = output[:10000] + f"\n...（输出过长已截断，共 {len(output)} 个字符）"
    return result.returncode, output


# ---------- 后台任务（参考 learn-claude-code s11） ----------
# 慢操作（装依赖、跑测试）放后台线程执行，主循环不阻塞：
#   1. bash 的 run_in_background=True → start() 立刻返回 bg_id（daemon 线程执行命令）
#   2. 主循环继续处理其他工作
#   3. 后续每一轮开始前 collect() 取出已完成的结果，以 <task_notification> 注入对话
# 注意：后台任务不会主动打断/唤醒 agent，只在下一轮开始时被收集到。

class BackgroundManager:
    """后台命令管理器：登记任务 → daemon 线程执行 → 完成队列由 collect() 取回。"""

    def __init__(self) -> None:
        self._tasks: dict[str, dict] = {}
        self._ready: list[tuple[str, str, str]] = []  # (bg_id, status, 结果文本)
        self._lock = threading.Lock()
        self._counter = 0

    def start(self, command: str, timeout: int) -> str:
        with self._lock:
            self._counter += 1
            bg_id = f"bg_{self._counter:04d}"
            self._tasks[bg_id] = {"command": command, "status": "running"}
        print(f"[后台任务] {bg_id} 已启动：{command}")
        threading.Thread(
            target=self._run, args=(bg_id, command, timeout), daemon=True
        ).start()
        return bg_id

    def _run(self, bg_id: str, command: str, timeout: int) -> None:
        code, output = _run_command(command, timeout)
        status = "completed" if code == 0 else "failed"
        body = output or f"（退出码 {code}，无输出）"
        text = f"后台任务 {bg_id} 已结束（{status}，退出码 {code}）。命令：{command}\n输出：\n{body}"
        with self._lock:
            self._tasks[bg_id]["status"] = status
            self._ready.append((bg_id, status, text))

    def collect(self) -> list[tuple[str, str, str]]:
        """取出所有已完成的任务（调用后清空队列）。"""
        with self._lock:
            ready = list(self._ready)
            self._ready.clear()
        return ready

    def has_running(self) -> bool:
        with self._lock:
            return any(info["status"] == "running" for info in self._tasks.values())

    def status(self) -> str:
        with self._lock:
            if not self._tasks:
                return "（没有后台任务）"
            return "\n".join(
                f"{bg_id}: {info['status']} - {info['command']}"
                for bg_id, info in self._tasks.items()
            )


BACKGROUND = BackgroundManager()


def _inject_background_results(messages: list) -> None:
    """每轮开始前调用：把已完成的后台任务结果以通知形式追加进对话。"""
    ready = BACKGROUND.collect()
    if not ready:
        return
    blocks = [
        {"type": "text",
         "text": f"<task_notification>{text}</task_notification>"}
        for _, _, text in ready
    ]
    messages.append({"role": "user", "content": blocks})
    print(f"\n[后台任务] {len(ready)} 个任务完成，结果已注入对话")


@beta_tool
def bash(command: str, timeout: int = 30, run_in_background: bool = False) -> str:
    """在项目目录下执行一条 Windows 命令行命令并返回输出。部分命令执行前可能需用户确认。
    耗时长（装依赖、跑完整测试等）的命令可以设 run_in_background=True 放到后台执行：
    立刻返回任务编号，agent 可以继续做别的事，完成后的结果会在后续回合以通知形式收到。

    Args:
        command: 要执行的命令，例如 dir、type README.md、python -m py_compile agent.py。
        timeout: 超时秒数，防止命令卡死（默认 30 秒；后台任务会自动放宽到 600 秒）。
        run_in_background: 是否放到后台线程执行。
    """
    if run_in_background:
        bg_timeout = timeout if timeout != 30 else 600  # 后台跑长命令默认放宽超时
        bg_id = BACKGROUND.start(command, bg_timeout)
        return (f"[后台任务 {bg_id} 已启动] 我会继续处理其他工作，"
                f"命令完成后的结果稍后会自动以通知形式给我。")

    code, output = _run_command(command, timeout)
    if output:
        return f"退出码：{code}\n{output}"
    return f"执行完成（退出码 {code}，无输出）"


# ---------- 工具 8：todo（任务清单，参考 learn-claude-code s05） ----------
# todo 不给 agent 增加任何「执行」能力，增加的是「规划」能力：
# 复杂任务先列步骤（全 pending）→ 做一步改成 in_progress → 做完改成 completed。
# 计划同时打印到终端，用户也能看到 agent 打算做什么。

class TodoManager:
    """内存中的任务清单，负责校验和渲染。"""

    MAX_ITEMS = 20

    def __init__(self) -> None:
        self.items: list[dict] = []

    def update(self, todos: list) -> str:
        """用新列表整体替换当前清单（校验后）。"""
        if not isinstance(todos, list):
            return "错误：todos 必须是列表"
        if len(todos) > self.MAX_ITEMS:
            return f"错误：一次最多 {self.MAX_ITEMS} 项"
        validated: list[dict] = []
        in_progress_count = 0
        for item in todos:
            if not isinstance(item, dict):
                return "错误：每一项必须是 {'content': ..., 'status': ...} 对象"
            content = str(item.get("content", "")).strip()
            if not content:
                return "错误：每项任务必须有非空 content"
            status = item.get("status", "pending")
            if status not in ("pending", "in_progress", "completed"):
                return f"错误：无效状态 {status}（可选 pending / in_progress / completed）"
            if status == "in_progress":
                in_progress_count += 1
            validated.append({"content": content, "status": status})
        if in_progress_count > 1:
            return "错误：同一时间只能有一项 in_progress"
        self.items = validated
        return self.render()

    def render(self) -> str:
        if not self.items:
            return "（任务清单为空）"
        marks = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}
        return "\n".join(
            f"{i}. {marks[item['status']]} {item['content']}"
            for i, item in enumerate(self.items, 1)
        )


TODO = TodoManager()


def set_todo(manager: TodoManager) -> None:
    global TODO
    TODO = manager


@beta_tool
def todo(todos: list) -> str:
    """创建或更新任务清单（整体替换）。复杂任务先列步骤再执行，每完成一步就更新状态。

    Args:
        todos: 任务列表，每项是 {"content": "任务描述", "status": "pending"|"in_progress"|"completed"}。
    """
    output = TODO.update(todos)
    print(f"\n--- 任务清单 ---\n{output}")  # 同步打印到终端，让用户看到计划
    return output


@beta_tool
def load_skill(name: str) -> str:
    """按名称读取一个技能的完整说明。任务匹配某个技能时，先读它再执行。

    Args:
        name: 技能名称（看系统提示词里的「可用技能」列表）。
    """
    return _skill_loader().load(name)


@beta_tool
def compact() -> str:
    """主动压缩上下文：让模型总结此前的对话历史并替换为摘要，为后续工作腾出空间。
    适合在完成一个大阶段、判断后续不再需要早期细节时调用（本批工具会先执行完再压缩）。"""
    return "已请求压缩，压缩会在本批工具执行完后进行。"



WORKSPACE_TOOLS = [add, get_time, read_file, write_file, edit_file, glob, bash, todo, load_skill, compact]

