"""持久队友运行时：独立消息历史、WORK/IDLE 循环。

依赖由主运行时通过 TeamDeps 注入，模块本身不反向 import agent。
"""

from dataclasses import dataclass


@dataclass
class TeamDeps:
    tasks: object
    task_lock: object
    team_lock: object
    bus: object
    active_teammates: dict
    plan_gates: dict
    teammate_assignments: dict
    teammate_threads: dict
    plan_request_ids: dict
    model_call: object
    tools: list
    run_tool: object
    btype: object
    last_assistant_text: object
    apply_shutdown_request: object
    apply_plan_response: object
    release_assignment: object
    owner_in_progress: object
    can_start: object
    claim_task: object
    task_worktree_cwd: object
    idle_scan_interval: float = 2.0


class TeammateRuntime:
    """一个持久队友：独立消息历史，认领任务后干活，空闲时等消息/找 ready task。"""

    def __init__(self, name: str, role: str, prompt: str,
                 task_id: str, require_plan: bool, deps: TeamDeps) -> None:
        self.name = name
        self.deps = deps
        self.system = (
            f"你是队友「{name}」，角色：{role}。用工具完成指派给你的任务，"
            "完成后调用 complete_task，并给出一段简明的结果汇报。"
            "如果第一条用户消息里包含 [Assigned task]，那个任务已经认领过了，不要再 claim。"
            "被要求先交计划时，用 submit_plan 提交并等待批准，批准前不要改文件或跑命令。"
            "文件与命令工具在你的任务目录里执行；该目录不是沙箱。"
            "运行时会把你的最终文本交给 Lead；需要中途协调时才用 send_message，对 Lead 用名字 'lead'。"
        )
        self.messages: list = [{"role": "user", "content": prompt}]
        if task_id:
            task = deps.tasks.load(task_id)
            cwd, _ = deps.task_worktree_cwd(task)
            self.messages[0]["content"] += (
                f"\n\n[Assigned task {task.id}] {task.subject}\n{task.description}\n"
                f"工作目录：{cwd}"
            )
        if require_plan:
            self.messages[0]["content"] += (
                "\n\n[需要先交计划] 先 submit_plan 等 Lead 批准，再动文件或跑命令。"
            )

    def work(self) -> str:
        """跑一个模型回合。返回 continue / idle / stop。"""
        if self._handle_inbox(self.deps.bus.read_inbox(self.name)):
            return "stop"
        with self.deps.team_lock:
            self.deps.active_teammates[self.name] = "working"
        try:
            response = self.deps.model_call(self.system, self.messages, self.deps.tools)
        except Exception as exc:
            self.deps.bus.send(self.name, "lead", f"{type(exc).__name__}: {exc}", "error")
            return "stop"

        self.messages.append({"role": "assistant", "content": response.content})
        tool_calls = [b for b in response.content if self.deps.btype(b) == "tool_use"]
        if tool_calls:
            results = []
            for block in tool_calls:
                output = self.deps.run_tool(self.name, block)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output})
            self.messages.append({"role": "user", "content": results})
            return "continue"

        summary = self.deps.last_assistant_text(response.content)
        gate = self.deps.plan_gates.get(self.name, "not_required")
        if gate == "pending":
            with self.deps.team_lock:
                self.deps.active_teammates[self.name] = "waiting_approval"
            return "idle"
        if summary:
            self.deps.bus.send(self.name, "lead", summary, "result")
        self.deps.bus.send(self.name, "lead", "等待新任务。", "idle_notification")
        self.deps.release_assignment(self.name)
        with self.deps.team_lock:
            self.deps.active_teammates[self.name] = "idle"
        return "idle"

    def _handle_inbox(self, inbox: list[dict]) -> bool:
        """处理收件箱；返回 True 表示收到有效关机请求（队友应退出）。"""
        work_messages = []
        for message in inbox:
            msg_type = message.get("type", "message")
            if msg_type == "shutdown_request":
                accepted, notice = self.deps.apply_shutdown_request(self.name, message)
                if not accepted:
                    work_messages.append(notice)
                    continue
                self.deps.bus.send(self.name, "lead", "已确认关机。", "shutdown_response",
                                   {"request_id": notice, "approve": True})
                return True
            if msg_type == "plan_approval_response":
                _, notice = self.deps.apply_plan_response(self.name, message)
                work_messages.append(notice)
                continue
            if msg_type == "plan_request":
                work_messages.append(f"[Lead 要求先交计划] {message['content']}")
                continue
            work_messages.append(f"[来自 {message['from']} 的消息] {message['content']}")
        if work_messages:
            self.messages.append({"role": "user", "content": "\n".join(work_messages)})
        return False

    def wait_for_work(self) -> bool:
        """IDLE：先看消息（优先），再看任务板上的 ready task。返回 False 表示该退出了。"""
        while True:
            inbox = self.deps.bus.wait_for_messages(self.name, self.deps.idle_scan_interval)
            if inbox:
                before = len(self.messages)
                if self._handle_inbox(inbox):
                    return False
                if len(self.messages) > before:
                    return True
                continue

            task = self._claim_next_task()
            if not task:
                continue
            cwd, _ = self.deps.task_worktree_cwd(task)
            self.messages.append({
                "role": "user",
                "content": (f"[Auto-claimed task {task.id}] {task.subject}\n"
                            f"{task.description}\n工作目录：{cwd}"),
            })
            print(f"  [idle] {self.name} 认领了 {task.id}：{task.subject}")
            return True

    def _claim_next_task(self):
        with self.deps.task_lock:
            if (self.deps.teammate_assignments.get(self.name)
                    or self.deps.owner_in_progress(self.name)):
                return None
        for task in self.deps.tasks.list():
            if task.status != "pending" or task.owner is not None or not self.deps.can_start(task.id):
                continue
            _, error = self.deps.task_worktree_cwd(task)
            if error:
                continue
            if self.deps.claim_task(task.id, self.name).startswith("已认领"):
                return self.deps.tasks.load(task.id)
        return None

    def run(self) -> None:
        try:
            state = "continue"
            while state != "stop":
                if state == "idle" and not self.wait_for_work():
                    break
                state = self.work()
        except Exception as exc:
            try:
                self.deps.bus.send(self.name, "lead", f"{type(exc).__name__}: {exc}", "error")
            except Exception:
                pass
        finally:
            try:
                self.deps.release_assignment(self.name, return_to_board=True)
            except Exception:
                pass
            with self.deps.team_lock:
                self.deps.active_teammates.pop(self.name, None)
                self.deps.plan_gates.pop(self.name, None)
                self.deps.plan_request_ids.pop(self.name, None)
                self.deps.teammate_threads.pop(self.name, None)
            print(f"  [teammate] {self.name} 已退出")
