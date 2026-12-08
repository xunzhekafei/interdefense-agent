"""Cron 调度：任务模型、持久化、队列与工具。"""

import datetime
import json
import os
import pathlib
import secrets
import threading
from dataclasses import asdict, dataclass

from anthropic import beta_tool

from agent_core.cron_utils import cron_matches, validate_cron


# ---------- Cron Scheduler：定时闹钟（参考 learn-claude-code s12） ----------
# 让 agent 在指定时间自动跑一轮：调度线程每秒看本地时间，cron 匹配且本分钟未触发
# → 标记 pending_delivery 并入队；队列处理线程在 agent 空闲时把 [Scheduled] 任务
# 作为用户消息交给 agent_loop。durable 任务存 .scheduled_tasks.json，重启恢复定义
# 但不补跑停机期间错过的时刻。只在运行 CLI（chat_loop）时启动线程，导入模块不启动。
# 表达式：5 段（分 时 日 月 星期），支持 *、*/N、N、N-M、N,M，如 "0 9 * * *" 每天 9 点。

ROOT = pathlib.Path(__file__).resolve().parent.parent
CRON_FILE = ROOT / ".scheduled_tasks.json"

# cron 任务也走 agent_lock：定时回合和用户回合互斥，不会同时读写会话

@dataclass
class CronJob:
    id: str
    cron: str
    prompt: str
    recurring: bool
    durable: bool
    pending_delivery: bool = False
    last_fired: str | None = None


scheduled_jobs: dict[str, CronJob] = {}
cron_queue: list[CronJob] = []
cron_lock = threading.RLock()


# cron 表达式匹配/校验已移到 cron_utils.py（纯函数，无全局状态）。


def _new_cron_id() -> str:
    for _ in range(100):
        job_id = f"cron_{secrets.token_hex(4)}"
        if job_id not in scheduled_jobs:
            return job_id
    raise RuntimeError("无法分配定时任务 ID")


def _save_durable_jobs() -> None:
    """只把 durable 任务写入 .scheduled_tasks.json（临时文件 + 原子替换）。"""
    with cron_lock:
        payload = [asdict(j) for j in scheduled_jobs.values() if j.durable]
    tmp = CRON_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, CRON_FILE)


def _load_durable_jobs() -> None:
    if not CRON_FILE.is_file():
        return
    try:
        data = json.loads(CRON_FILE.read_text(encoding="utf-8"))
        for item in data:
            job = CronJob(**item)
            scheduled_jobs[job.id] = job
    except Exception as error:
        print(f"[cron] .scheduled_tasks.json 读取失败（已忽略，可手动检查）：{error}")


def _schedule_job(cron: str, prompt: str, recurring: bool = True, durable: bool = True) -> CronJob | str:
    """注册定时任务；返回任务或错误字符串。"""
    error = validate_cron(cron)
    if error:
        return error
    if not prompt.strip():
        return "任务描述不能为空"
    with cron_lock:
        job = CronJob(id=_new_cron_id(), cron=cron, prompt=prompt,
                      recurring=recurring, durable=durable)
        scheduled_jobs[job.id] = job
        try:
            if durable:
                _save_durable_jobs()
        except Exception:
            scheduled_jobs.pop(job.id, None)
            raise
    print(f"  [cron] 已注册 {job.id}：{cron} -> {prompt[:60]}")
    return job


def _cancel_job(job_id: str) -> str:
    with cron_lock:
        job = scheduled_jobs.get(job_id)
        if job is None:
            return f"找不到定时任务 {job_id}"
        previous_queue = list(cron_queue)
        scheduled_jobs.pop(job_id)
        cron_queue[:] = [q for q in cron_queue if q.id != job_id]
        try:
            if job.durable:
                _save_durable_jobs()
        except Exception:
            scheduled_jobs[job_id] = job
            cron_queue[:] = previous_queue
            raise
    print(f"  [cron] 已取消 {job_id}")
    return f"已取消 {job_id}"


def _enqueue_due_job(job: CronJob, minute_marker: str | None = None) -> None:
    """先持久化「已入队」状态再入队；失败则还原，不让内存任务暴露给处理线程。"""
    old_pending, old_last = job.pending_delivery, job.last_fired
    job.pending_delivery = True
    if minute_marker is not None:
        job.last_fired = minute_marker
    try:
        if job.durable:
            _save_durable_jobs()
    except Exception:
        job.pending_delivery, job.last_fired = old_pending, old_last
        raise
    cron_queue.append(job)


def poll_due_jobs(moment: datetime.datetime) -> None:
    """调度线程每秒调用：把到点且本分钟没触发过的任务入队。"""
    minute_marker = moment.strftime("%Y-%m-%d %H:%M")
    with cron_lock:
        for job in list(scheduled_jobs.values()):
            try:
                if job.pending_delivery or job.last_fired == minute_marker:
                    continue
                if cron_matches(job.cron, moment):
                    _enqueue_due_job(job, minute_marker)
                    print(f"  [cron] 到点 {job.id}：{job.prompt[:60]}")
            except Exception as error:
                print(f"  [cron] 无法入队 {job.id}：{error}")


def _consume_cron_queue() -> list[CronJob]:
    with cron_lock:
        jobs = list(cron_queue)
        cron_queue.clear()
    return jobs


def _acknowledge_cron_jobs(jobs: list[CronJob]) -> None:
    """模型已接收：周期任务清除 pending_delivery；一次性任务删除。失败则还原。"""
    changed: list[tuple[CronJob, bool]] = []
    removed: list[CronJob] = []
    with cron_lock:
        for delivered in jobs:
            current = scheduled_jobs.get(delivered.id)
            if current is None:
                continue
            changed.append((current, current.pending_delivery))
            if current.recurring:
                current.pending_delivery = False
            else:
                removed.append(current)
                scheduled_jobs.pop(current.id)
        try:
            if any(j.durable for j, _ in changed):
                _save_durable_jobs()
        except Exception:
            for job in removed:
                scheduled_jobs[job.id] = job
            for job, pending in changed:
                job.pending_delivery = pending
            queued_ids = {q.id for q in cron_queue}
            for job, _ in changed:
                if job.id not in queued_ids:
                    cron_queue.append(job)
            raise


def _has_cron_queue() -> bool:
    with cron_lock:
        return bool(cron_queue)


# ---------- cron 工具 ----------
@beta_tool
def schedule_cron(cron: str, prompt: str, recurring: bool = True, durable: bool = True) -> str:
    """注册一个定时任务：本地时间匹配 cron 表达式时，自动把 prompt 作为一条消息交给 agent 执行。

    Args:
        cron: 5 段 cron 表达式（分 时 日 月 星期），支持 *、*/N、N、N-M、N,M；
              例如 "0 9 * * *" 每天 9 点、"*/5 * * * *" 每 5 分钟。
        prompt: 到点后交给 agent 执行的任务描述（要足够明确）。
        recurring: True=周期重复执行；False=只触发一次后自动删除。
        durable: True=写入 .scheduled_tasks.json，进程重启后仍生效；False=仅本次进程内存。
    """
    result = _schedule_job(cron, prompt, recurring, durable)
    if isinstance(result, str):
        return f"错误：{result}"
    return (f"已注册定时任务 {result.id}：{result.cron} → {result.prompt}"
            + ("（持久化）" if result.durable else "（仅本次运行）"))


@beta_tool
def list_crons() -> str:
    """列出所有已注册的定时任务（id、表达式、重复/持久标记、状态、任务描述）。"""
    with cron_lock:
        if not scheduled_jobs:
            return "（没有定时任务）"
        return "\n".join(
            f"{job.id} | {job.cron} | 重复={job.recurring} | 持久={job.durable}"
            f"{' | 待送达' if job.pending_delivery else ''} | {job.prompt}"
            for job in scheduled_jobs.values()
        )


@beta_tool
def cancel_cron(cron_id: str) -> str:
    """取消一个已注册的定时任务。

    Args:
        cron_id: 任务 ID（schedule_cron 返回或 list_crons 列出）。
    """
    return _cancel_job(cron_id)




CRON_TOOLS = [schedule_cron, list_crons, cancel_cron]
