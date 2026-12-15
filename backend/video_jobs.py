# -*- coding: utf-8 -*-
"""视频转笔记的后台任务：上传文件 / URL → 字幕或转写 → 分段总结。

长视频转写可能几分钟到几十分钟，HTTP 请求不能一直挂着，所以拆成：
    POST /api/video-jobs 立刻返回 job_id → 后台线程执行 → GET 轮询状态。
单进程内串行执行（默认 1 路），避免 2C2G 服务器同时跑多个 Whisper。
"""
import logging
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from settings import env_int

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 500 * 1024 * 1024        # 视频/音频上传上限
KEEP_DAYS = 7


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class VideoJobManager:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        self.root = data_dir / "video-jobs"
        self.notes_dir = data_dir / "video-notes"
        self.cookie_dir = data_dir / "video-cookies"
        self.cookie_file = self.cookie_dir / "bilibili.txt"
        self.root.mkdir(parents=True, exist_ok=True)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.cookie_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.cancel_events: dict[str, threading.Event] = {}
        self.cookie_state = {"status": "idle", "message": "", "updated_at": ""}
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, env_int("VIDEO_MAX_CONCURRENT", 1)),
            thread_name_prefix="video")
        self._prune()

    def _prune(self) -> None:
        cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
        for folder in (self.root, self.notes_dir):
            for item in folder.iterdir():
                try:
                    if datetime.fromtimestamp(item.stat().st_mtime) < cutoff:
                        if item.is_dir():
                            shutil.rmtree(item, ignore_errors=True)
                        else:
                            item.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _public(job: dict) -> dict:
        return {
            "id": job["id"],
            "status": job["status"],
            "stage": job["stage"],
            "message": job["message"],
            "title": job["title"],
            "notes": job["notes"] if job["status"] == "done" else "",
            "error": job["error"],
            "duration": job["duration"],
            "transcript_kind": job["transcript_kind"],
            "created_at": job["created_at"],
            "updated_at": job["updated_at"],
        }

    def _update(self, job_id: str, **fields) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            job["updated_at"] = _now()

    def create_upload_job(self, owner, filename: str = "") -> dict:
        job_id = uuid.uuid4().hex
        workdir = self.root / job_id
        workdir.mkdir(parents=True, exist_ok=True)
        title = Path(str(filename or "视频笔记")).stem or "视频笔记"
        job = {
            "id": job_id,
            "owner": str(owner or ""),
            "status": "uploading",
            "stage": "上传",
            "message": "正在上传文件…",
            "title": title,
            "notes": "",
            "error": None,
            "duration": 0.0,
            "transcript_kind": "",
            "created_at": _now(),
            "updated_at": _now(),
            "workdir": str(workdir),
        }
        with self.lock:
            self.jobs[job_id] = job
            self.cancel_events[job_id] = threading.Event()
        return self._public(job)

    def input_path(self, job_id: str, filename: str) -> Path:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise KeyError(job_id)
            workdir = Path(job["workdir"])
        suffix = Path(str(filename or "")).suffix.lower()
        if not suffix or len(suffix) > 10:
            suffix = ".mp4"
        return workdir / ("input" + suffix)

    def discard(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.pop(job_id, None)
        if job:
            shutil.rmtree(Path(job["workdir"]), ignore_errors=True)

    def start_upload_job(self, job_id: str, path: Path, *, language="zh",
                         force_asr=False, title="") -> dict:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise KeyError(job_id)
            if job.get("status") == "cancelled":
                shutil.rmtree(Path(job["workdir"]), ignore_errors=True)
                return self._public(job)
        if title:
            self._update(job_id, title=title[:120])
        self._update(job_id, status="queued", stage="排队",
                     message="已收到文件，等待处理…", error=None)
        self.executor.submit(self._run, job_id, str(path), path.name, language,
                             force_asr, "", "", "")
        return self.get(job_id)  # type: ignore[return-value]

    def submit_url(self, owner, url: str, *, language="zh", force_asr=False,
                   title="", parts: str = "", cookies_from_browser: str = "",
                   cookies_bytes: bytes | None = None) -> dict:
        job_id = uuid.uuid4().hex
        workdir = self.root / job_id
        workdir.mkdir(parents=True, exist_ok=True)
        job = {
            "id": job_id,
            "owner": str(owner or ""),
            "status": "queued",
            "stage": "排队",
            "message": "已收到链接，等待处理…",
            "title": str(title or "视频笔记")[:120],
            "notes": "",
            "error": None,
            "duration": 0.0,
            "transcript_kind": "",
            "created_at": _now(),
            "updated_at": _now(),
            "workdir": str(workdir),
        }
        cookies_path = ""
        if cookies_bytes:
            path = workdir / "cookies.txt"
            path.write_bytes(cookies_bytes)
            cookies_path = str(path)
        elif (not cookies_from_browser and "bilibili.com" in url.lower()
              and self.cookie_file.is_file() and self.cookie_file.stat().st_size > 0):
            # 之前通过「扫码登录 B 站」保存过 Cookie，B 站链接默认自动使用。
            cookies_path = str(self.cookie_file)
        with self.lock:
            self.jobs[job_id] = job
            self.cancel_events[job_id] = threading.Event()
        self.executor.submit(self._run, job_id, url, url, language, force_asr,
                             parts, cookies_from_browser, cookies_path)
        return self._public(job)

    def _run(self, job_id: str, source: str, source_name: str,
             language: str, force_asr: bool, parts: str = "",
             cookies_from_browser: str = "", cookies_file: str = "") -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            workdir = Path(job["workdir"])
            cancel_event = self.cancel_events.get(job_id) or threading.Event()
        notes_path = self.notes_dir / f"{job_id}.md"

        def progress(stage: str, message: str = "") -> None:
            if cancel_event.is_set():
                return
            self._update(job_id, status="running", stage=stage,
                         message=message or stage)

        self._update(job_id, status="running", stage="开始", message="正在处理…")
        try:
            from tools import video_to_notes
            try:
                result = video_to_notes.process_video(
                    source, notes_path, language=language, force_asr=force_asr,
                    cookies_from_browser=cookies_from_browser, cookies_file=cookies_file,
                    parts=parts, workdir=workdir, progress=progress,
                    cancel_event=cancel_event)
            except RuntimeError as error:
                saved_cookie = (self.cookie_file.is_file()
                                and self.cookie_file.stat().st_size > 0)
                if ("Cookie 数据库" in str(error) and cookies_from_browser
                        and not cookies_file and saved_cookie
                        and "bilibili.com" in str(source).lower()
                        and not cancel_event.is_set()):
                    # 页面里还选着手动浏览器 Cookie，但已扫码保存过 B 站 Cookie：
                    # 浏览器库读不出来时改用已保存的扫码 Cookie 重试一次。
                    self._update(job_id, message="浏览器 Cookie 读取失败，改用已保存的 B 站扫码 Cookie 重试…")
                    result = video_to_notes.process_video(
                        source, notes_path, language=language, force_asr=force_asr,
                        cookies_from_browser="", cookies_file=str(self.cookie_file),
                        parts=parts, workdir=workdir, progress=progress,
                        cancel_event=cancel_event)
                else:
                    raise
            with self.lock:
                job = self.jobs.get(job_id)
                if job:
                    if cancel_event.is_set():
                        job.update(status="cancelled", stage="已取消",
                                   message="任务已取消", notes="", error=None,
                                   updated_at=_now())
                    else:
                        job.update(
                            status="done", stage="完成", message="笔记已生成",
                            title=str(result.get("title") or job["title"])[:120],
                            notes=result.get("notes") or "",
                            duration=float(result.get("duration") or 0),
                            transcript_kind=result.get("transcript_kind") or "",
                            updated_at=_now())
        except Exception as error:
            if cancel_event.is_set() or isinstance(error, InterruptedError):
                self._update(job_id, status="cancelled", stage="已取消",
                             message="任务已取消", error=None)
            else:
                logger.exception("视频转笔记失败：%s", job_id)
                message = str(error) if isinstance(error, (RuntimeError, ValueError)) else ""
                if not message:
                    message = "处理失败，请检查文件格式或稍后重试"
                self._update(job_id, status="error", stage="失败", message=message,
                             error=message)
        finally:
            with self.lock:
                self.cancel_events.pop(job_id, None)
            shutil.rmtree(workdir, ignore_errors=True)

    def cancel(self, job_id: str, owner=None) -> dict | None:
        """取消排队/运行中的任务：设置取消标记，worker 在下一检查点退出。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            if job["status"] in ("uploading", "queued", "running"):
                event = self.cancel_events.get(str(job_id))
                if event is not None:
                    event.set()
                job.update(status="cancelled", stage="已取消",
                           message="任务已取消", error=None, updated_at=_now())
            return self._public(job)

    def get(self, job_id: str, owner=None) -> dict | None:
        """owner=None 表示管理员视图；否则只返回该账号自己的任务。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            return self._public(job)

    def cookie_status(self) -> dict:
        with self.lock:
            state = dict(self.cookie_state)
        saved = self.cookie_file.is_file() and self.cookie_file.stat().st_size > 0
        saved_at = ""
        if saved:
            saved_at = datetime.fromtimestamp(
                self.cookie_file.stat().st_mtime).isoformat(timespec="seconds")
        return {**state, "saved": saved, "saved_at": saved_at}

    def start_cookie_login(self, timeout_seconds: int = 300) -> dict:
        """在本机打开浏览器窗口扫码登录 B 站，成功后保存到 data_dir/video-cookies。"""
        with self.lock:
            if self.cookie_state.get("status") == "running":
                return self.cookie_status()
            self.cookie_state = {"status": "running", "message": "正在打开浏览器登录窗口…",
                                 "updated_at": _now()}
        threading.Thread(target=self._run_cookie_login, args=(timeout_seconds,),
                         daemon=True, name="bili-cookie-login").start()
        return self.cookie_status()

    def _update_cookie(self, **fields) -> None:
        with self.lock:
            self.cookie_state.update(fields)
            self.cookie_state["updated_at"] = _now()

    def _run_cookie_login(self, timeout_seconds: int) -> None:
        try:
            from tools import browser_cookie_login
            result = browser_cookie_login.login_and_export(
                output=self.cookie_file, timeout_seconds=timeout_seconds,
                progress=lambda message: self._update_cookie(message=message))
            self._update_cookie(status="done",
                                message=f"已保存 B 站 Cookie（{result.get('count', 0)} 条）")
        except Exception as error:
            logger.exception("B 站扫码登录失败")
            self._update_cookie(status="error", message=str(error)[:240] or "登录失败")

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
