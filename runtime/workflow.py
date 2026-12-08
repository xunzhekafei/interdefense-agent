"""Workflow 编排：journal、并发原语、注册表与 JSON Schema 校验。"""

import hashlib
import json
import logging
import os
import pathlib
import re
import threading

from .errors import WorkflowInputError


logger = logging.getLogger(__name__)
ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / ".runtime"
WORKFLOW_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
try:
    WORKFLOW_MAX_PARALLEL = max(1, int(os.environ.get("WORKFLOW_MAX_PARALLEL", "8")))
except ValueError:
    WORKFLOW_MAX_PARALLEL = 8
_MISS = object()

_default_call = None


def set_default_agent_call(callback):
    """由宿主注入 workflow 子 agent 的默认调用函数。"""
    global _default_call
    _default_call = callback


def _default_agent_call():
    if _default_call is None:
        raise RuntimeError("workflow 子 agent 调用函数尚未注入")
    return _default_call


# ---------- Workflow Runtime：脚本化编排 + 断点续跑（参考 learn-claude-code s16） ----------
# 有些任务重复固定流程（如代码审查：多维度审计 → 逐条验证 → 汇总），编排早就知道，
# 不必靠模型一轮轮在对话里现凑。这里的做法：
#   - 编排 = 宿主注册的可信脚本；模型只能给 name / args / resume_from_run_id，不能提交代码
#   - 一次 tool_use 启动整套编排：agent() 派子 agent、parallel() 等齐、pipeline() 流水线
#   - 子 agent 带 schema 时强制结构化输出（解析 + 校验，不合法重试一次），下游直接拿对象
#   - 每个 agent() 结果写进 journal；resume 时用「稳定调用键」命中缓存，未改动的步骤不重跑
# 说明：教程用 asyncio；本项目是同步代码，并行原语用线程实现（子 agent 是网络等待，够用）。

# 单次 parallel/pipeline 的并发上限。Kimi 按累计充值分档限制并发
# （Tier0 只有 1 路），低档账号可以设 WORKFLOW_MAX_PARALLEL=1 避免 429。


def _validate_workflow_meta(meta) -> dict:
    if not isinstance(meta, dict):
        raise WorkflowInputError("meta 必须是对象")
    if not meta.get("name") or not meta.get("description"):
        raise WorkflowInputError("meta 必须包含 name 和 description")
    if not isinstance(meta["name"], str) or not WORKFLOW_NAME_RE.fullmatch(meta["name"]):
        raise WorkflowInputError("meta.name 必须是 1-64 字符的安全 slug（字母/数字/._-）")
    if "phases" in meta and (not isinstance(meta["phases"], list)
                             or not all(isinstance(p, str) and p for p in meta["phases"])):
        raise WorkflowInputError("meta.phases 必须是非空字符串列表")
    return meta


def _stable_call_key(kind: str, label: str, prompt: str, schema) -> str:
    """按调用内容（不是完成顺序）算稳定键——并发顺序不确定，用序号做键会缓存错位。"""
    basis = f"{kind}|{label}|{prompt}|{json.dumps(schema, sort_keys=True, ensure_ascii=False)}"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:10]
    return f"{kind}-{int(digest, 16):010d}"


class WorkflowJournal:
    """一次运行的 journal：一条条记下每个 agent() 的结果，resume 时直接查缓存。"""

    def __init__(self, path: pathlib.Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.cache: dict[str, object] = {}
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    self.cache[item["key"]] = item["value"]
        self._file = path.open("a", encoding="utf-8")

    def cached(self, key: str):
        return self.cache.get(key, _MISS)

    def record(self, key: str, value) -> None:
        self._file.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
        self._file.flush()
        self.cache[key] = value

    def close(self) -> None:
        self._file.close()


def _validate_json_schema(value, schema, path: str = "$") -> str | None:
    """极简 JSON Schema 校验（object/array/string/number/boolean/enum），返回错误或 None。"""
    if not isinstance(schema, dict):
        return None
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            return f"{path} 应为对象"
        for key in schema.get("required", []):
            if key not in value:
                return f"{path} 缺少字段 {key}"
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                error = _validate_json_schema(value[key], sub, f"{path}.{key}")
                if error:
                    return error
        return None
    if expected == "array":
        if not isinstance(value, list):
            return f"{path} 应为数组"
        for index, item in enumerate(value):
            error = _validate_json_schema(item, schema.get("items", {}), f"{path}[{index}]")
            if error:
                return error
        return None
    if expected == "string" and not isinstance(value, str):
        return f"{path} 应为字符串"
    if expected == "number" and not isinstance(value, (int, float)):
        return f"{path} 应为数字"
    if expected == "boolean" and not isinstance(value, bool):
        return f"{path} 应为布尔值"
    if "enum" in schema and value not in schema["enum"]:
        return f"{path} 取值不在 {schema['enum']} 内"
    return None


def _extract_json_object(text: str) -> dict | None:
    decoder = json.JSONDecoder()
    for position, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[position:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None



class WorkflowTask:
    """一次运行的任务状态：进度事件 + agent/token 统计（SDK 风格的生命周期）。"""

    def __init__(self, run_id: str, name: str) -> None:
        self.run_id = run_id
        self.name = name
        self.status = "running"
        self.stats = {"agents": 0, "tokens": 0}
        self.progress: list[dict] = []

    def event(self, event_type: str, **data) -> None:
        self.progress.append({"type": event_type, **data})
        hint = data.get("title") or data.get("message") or data.get("label") or ""
        print(f"  [workflow] {event_type}: {hint}")


class WorkflowContext:
    """脚本拿到的编排上下文：只暴露编排原语，不直接读写文件、不跑 shell。"""

    def __init__(self, journal: WorkflowJournal, task: WorkflowTask, agent_call=None) -> None:
        self.journal = journal
        self.task = task
        self._agent_call = agent_call or _default_agent_call()

    def phase(self, title: str) -> None:
        self.task.event("phase", title=title)

    def log(self, message: str) -> None:
        self.task.event("log", message=message)

    def agent(self, prompt: str, schema: dict | None = None, label: str = "", phase: str = ""):
        if phase:
            self.phase(phase)
        key = _stable_call_key("agent", label, prompt, schema)
        cached = self.journal.cached(key)
        if cached is not _MISS:
            self.task.event("workflow_agent", label=label, status="cached")
            return cached
        self.task.event("workflow_agent", label=label, status="running")
        value = self._agent_call(prompt, schema, label, self.task.stats)
        self.journal.record(key, value)
        return value

    def _gather(self, functions: list, on_done=None) -> list:
        """并行跑完所有任务再一起返回（等齐屏障）；异常原样抛回主调用方。

        on_done(index, value)：每完成一个就回调一次，用于边算边推给前端。
        运行在各自的工作线程里，**回调抛错不能影响评分**——它只是展示层。
        """
        if len(functions) > WORKFLOW_MAX_PARALLEL:
            raise WorkflowInputError(f"单次并发数超过上限 {WORKFLOW_MAX_PARALLEL}")
        results: list = [None] * len(functions)
        errors: list = [None] * len(functions)

        def run(index: int, function) -> None:
            try:
                results[index] = function()
            except Exception as exc:
                errors[index] = exc
                return
            if on_done is not None:
                try:
                    on_done(index, results[index])
                except Exception:
                    # 回调只负责展示（例如逐题推报告），不能影响评分
                    logger.debug("workflow on_done 回调失败", exc_info=True)

        threads = [threading.Thread(target=run, args=(i, fn))
                   for i, fn in enumerate(functions)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        for error in errors:
            if error is not None:
                raise error
        return results

    def parallel(self, thunks: list) -> list:
        """等齐屏障：所有任务并行跑完，结果顺序与输入一致。"""
        return self._gather(list(thunks))

    def pipeline(self, items: list, *stages, on_done=None) -> list:
        """每个 item 独立走完所有 stage；item 之间并行，不等齐。

        on_done(item_index, value)：某个 item 评完就回调，用于流式展示。
        """
        def run_item(pair):
            index, item = pair
            value = item
            for stage in stages:
                value = stage(value, item, index)
            return value
        return self._gather([lambda p=pair: run_item(p) for pair in enumerate(items)],
                            on_done=on_done)


WORKFLOWS: dict[str, tuple[dict, object]] = {}


def register_workflow(meta: dict, script) -> None:
    """注册一个保存好的 workflow（宿主代码，模型不能提交）。"""
    WORKFLOWS[_validate_workflow_meta(meta)["name"]] = (meta, script)


