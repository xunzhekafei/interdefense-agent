# -*- coding: utf-8 -*-
"""中国大学MOOC 课程文档转笔记后台任务（按小节合并生成 Markdown）。"""
import json
import logging
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from settings import env_int

logger = logging.getLogger(__name__)
KEEP_DAYS = 7


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class CourseJobManager:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        self.root = data_dir / "course-jobs"
        self.notes_dir = data_dir / "course-notes"
        self.meta_dir = data_dir / "course-jobs-meta"
        self.cookie_dir = data_dir / "course-cookies"
        self.cookie_file = self.cookie_dir / "icourse163.txt"
        self.upload_dir = self.cookie_dir / "jobs"
        for folder in (self.root, self.notes_dir, self.meta_dir, self.cookie_dir, self.upload_dir):
            folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.cancel_events: dict[str, threading.Event] = {}
        self.pause_events: dict[str, threading.Event] = {}
        self.cookie_state = {"status": "idle", "message": "", "updated_at": ""}
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, env_int("COURSE_MAX_CONCURRENT", 1)),
            thread_name_prefix="course")
        self._prune()
        self._load_persisted()

    def _prune(self) -> None:
        cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
        for folder in (self.root, self.notes_dir, self.meta_dir, self.upload_dir):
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
    def _public_lesson(lesson: dict, include_notes: bool = False) -> dict:
        result = {
            "index": int(lesson.get("index") or 0),
            "chapter": str(lesson.get("chapter") or ""),
            "lesson": str(lesson.get("lesson") or lesson.get("title") or ""),
            "title": str(lesson.get("title") or lesson.get("lesson") or ""),
            "status": str(lesson.get("status") or "pending"),
            "error": lesson.get("error"),
            "document_count": int(lesson.get("document_count") or 0),
            "documents": [str(item) for item in (lesson.get("documents") or [])],
            "file": str(lesson.get("file") or ""),
            "notes": str(lesson.get("notes") or "") if include_notes and lesson.get("status") == "done" else "",
        }
        return result

    @classmethod
    def _public(cls, job: dict, include_notes: bool = False) -> dict:
        return {
            "id": job["id"],
            "status": job["status"],
            "stage": job["stage"],
            "message": job["message"],
            "title": job.get("title") or "课程笔记",
            "course_title": job.get("course_title") or "",
            "url": job.get("url") or "",
            "term_id": job.get("term_id") or "",
            "chapters": int(job.get("chapters") or 0),
            "lessons_total": int(job.get("lessons_total") or 0),
            "lessons_with_documents": int(job.get("lessons_with_documents") or 0),
            "documents_total": int(job.get("documents_total") or 0),
            "skipped": dict(job.get("skipped") or {}),
            "lessons": [cls._public_lesson(item, include_notes)
                        for item in (job.get("lessons") or [])],
            "can_retry_failed": bool(
                job.get("url")
                and any(str(item.get("status")) == "error"
                        for item in (job.get("lessons") or []))),
            "error": job.get("error"),
            "created_at": job.get("created_at") or "",
            "updated_at": job.get("updated_at") or "",
        }

    def _update(self, job_id: str, **fields) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            job["updated_at"] = _now()

    # ---- 持久化 ----

    def _load_persisted(self) -> None:
        loaded: list[tuple[str, str, dict]] = []
        for path in sorted(self.meta_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            job_id = str(data.get("id") or path.stem)
            if job_id in self.jobs or str(data.get("status") or "") not in ("done", "error", "cancelled"):
                continue
            lessons = []
            for raw in data.get("lessons") or []:
                if not isinstance(raw, dict):
                    continue
                item = dict(raw)
                if item.get("status") == "done":
                    filename = str(item.get("file") or "")
                    notes_path = self.notes_dir / job_id / filename if filename else None
                    try:
                        item["notes"] = notes_path.read_text(encoding="utf-8") if notes_path and notes_path.is_file() else ""
                    except (OSError, UnicodeDecodeError):
                        item["notes"] = ""
                else:
                    item["notes"] = ""
                lessons.append(item)
            job = {
                "id": job_id,
                "owner": str(data.get("owner") or ""),
                "url": str(data.get("url") or ""),
                "status": str(data.get("status") or ""),
                "stage": str(data.get("stage") or ""),
                "message": str(data.get("message") or ""),
                "title": str(data.get("title") or "课程笔记"),
                "course_title": str(data.get("course_title") or ""),
                "term_id": str(data.get("term_id") or ""),
                "chapters": int(data.get("chapters") or 0),
                "lessons_total": int(data.get("lessons_total") or 0),
                "lessons_with_documents": int(data.get("lessons_with_documents") or 0),
                "documents_total": int(data.get("documents_total") or 0),
                "skipped": data.get("skipped") or {},
                "lessons": lessons,
                "error": data.get("error"),
                "created_at": str(data.get("created_at") or ""),
                "updated_at": str(data.get("updated_at") or ""),
                "workdir": "",
                "output_dir": str(self.notes_dir / job_id),
                "cookie_file": str(data.get("cookie_file") or ""),
                "lesson_indices": [int(value) for value in (data.get("lesson_indices") or [])],
            }
            loaded.append((job["created_at"] or job["updated_at"], job_id, job))
        loaded.sort(key=lambda item: (item[0], item[1]))
        for _created, _job_id, job in loaded:
            self.jobs[job["id"]] = job

    def _persist(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.get("status") not in ("done", "error", "cancelled"):
                return
            payload = {key: value for key, value in job.items()
                       if key not in ("workdir",) and not key.startswith("_")}
            payload["lessons"] = [
                {key: value for key, value in item.items() if key != "notes"}
                for item in (job.get("lessons") or [])
            ]
        try:
            (self.meta_dir / f"{job_id}.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            logger.warning("课程笔记任务元数据写入失败：%s", job_id)

    # ---- 提交与执行 ----

    def _submit_job(self, owner: str, url: str, cookie_path: str, term_id: str,
                    lesson_indices: list[int] | None = None) -> dict:
        job_id = uuid.uuid4().hex
        workdir = self.root / job_id
        workdir.mkdir(parents=True, exist_ok=True)
        output_dir = self.notes_dir / job_id
        output_dir.mkdir(parents=True, exist_ok=True)
        indices = sorted({int(index) for index in (lesson_indices or []) if int(index) > 0})
        job = {
            "id": job_id,
            "owner": str(owner or ""),
            "url": str(url),
            "term_id": str(term_id or ""),
            "status": "queued",
            "stage": "排队",
            "message": "已收到课程链接，等待解析…",
            "title": "课程笔记",
            "course_title": "",
            "chapters": 0,
            "lessons_total": 0,
            "lessons_with_documents": 0,
            "documents_total": 0,
            "skipped": {},
            "lessons": [],
            "error": None,
            "created_at": _now(),
            "updated_at": _now(),
            "workdir": str(workdir),
            "output_dir": str(output_dir),
            "cookie_file": str(cookie_path),
            "lesson_indices": indices,
        }
        with self.lock:
            self.jobs[job_id] = job
            self.cancel_events[job_id] = threading.Event()
            self.pause_events[job_id] = threading.Event()
        self.executor.submit(self._run, job_id, url, cookie_path, indices)
        return self._public(job)

    def submit_url(self, owner, url: str, cookies_bytes: bytes | None = None) -> dict:
        from tools.icourse163_to_notes import extract_term_id
        term_id = extract_term_id(url)
        job_id = uuid.uuid4().hex
        cookie_path = ""
        if cookies_bytes:
            self.upload_dir.mkdir(parents=True, exist_ok=True)
            path = self.upload_dir / f"{job_id}.txt"
            path.write_bytes(cookies_bytes)
            try:
                path.chmod(0o600)
            except OSError:
                pass
            cookie_path = str(path)
        elif self.cookie_file.is_file() and self.cookie_file.stat().st_size > 0:
            cookie_path = str(self.cookie_file)
        if not cookie_path:
            raise ValueError("请先扫码登录中国大学MOOC，或上传 cookies.txt")
        return self._submit_job(str(owner or ""), str(url), cookie_path, term_id)

    def _run(self, job_id: str, url: str, cookies_file: str,
             lesson_indices: list[int] | None = None) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            workdir = Path(job["workdir"])
            output_dir = Path(job["output_dir"])
            cancel_event = self.cancel_events.get(job_id) or threading.Event()
            pause_event = self.pause_events.get(job_id) or threading.Event()

        def progress(stage: str, message: str = "") -> None:
            if cancel_event.is_set() or pause_event.is_set():
                return
            self._update(job_id, status="running", stage=stage, message=message or stage)

        def on_plan(plan: dict) -> None:
            with self.lock:
                job = self.jobs.get(job_id)
                if not job:
                    return
                lessons = [{
                    "index": int(item.get("index") or 0),
                    "chapter": str(item.get("chapter") or ""),
                    "lesson": str(item.get("lesson") or ""),
                    "title": str(item.get("lesson") or ""),
                    "status": "pending",
                    "error": None,
                    "document_count": int(item.get("document_count") or 0),
                    "documents": [str(name) for name in (item.get("documents") or [])],
                    "notes": "",
                    "file": "",
                } for item in (plan.get("lessons") or [])]
                job.update({
                    "title": str(plan.get("course") or job.get("title") or "课程笔记")[:160],
                    "course_title": str(plan.get("course") or ""),
                    "chapters": int(plan.get("chapters") or 0),
                    "lessons_total": int(plan.get("lessons_total") or 0),
                    "lessons_with_documents": int(plan.get("lessons_with_documents") or 0),
                    "documents_total": int(plan.get("documents_total") or 0),
                    "skipped": dict(plan.get("skipped") or {}),
                    "lessons": lessons,
                    "updated_at": _now(),
                })

        def on_lesson(item: dict) -> None:
            with self.lock:
                job = self.jobs.get(job_id)
                if not job:
                    return
                lessons = job.get("lessons") or []
                index = int(item.get("index") or 0)
                existing = next((entry for entry in lessons if int(entry.get("index") or 0) == index), None)
                record = {
                    "index": index,
                    "chapter": str(item.get("chapter") or (existing or {}).get("chapter") or ""),
                    "lesson": str(item.get("lesson") or item.get("title") or (existing or {}).get("lesson") or ""),
                    "title": str(item.get("title") or item.get("lesson") or ""),
                    "status": str(item.get("status") or "done"),
                    "error": item.get("error"),
                    "document_count": int(item.get("document_count") or (existing or {}).get("document_count") or 0),
                    "documents": [str(name) for name in (item.get("documents") or (existing or {}).get("documents") or [])],
                    "notes": str(item.get("notes") or "") if item.get("status") != "error" else "",
                    "file": str(item.get("file") or ""),
                }
                if existing is not None:
                    existing.update(record)
                else:
                    lessons.append(record)
                    lessons.sort(key=lambda entry: int(entry.get("index") or 0))
                job["lessons"] = lessons
                job["updated_at"] = _now()

        if not pause_event.is_set():
            self._update(job_id, status="running", stage="开始", message="正在解析课程…")
        try:
            from tools import icourse163_to_notes
            result = icourse163_to_notes.process_course(
                url, cookies_file, output_dir,
                workdir=workdir, progress=progress, cancel_event=cancel_event,
                pause_event=pause_event, on_plan=on_plan, on_lesson=on_lesson,
                lesson_indices=lesson_indices or None)
            with self.lock:
                job = self.jobs.get(job_id)
                if job:
                    if cancel_event.is_set():
                        job.update(status="cancelled", stage="已取消", message="任务已取消",
                                   error=None, updated_at=_now())
                    else:
                        lessons = [{
                            "index": int(item.get("index") or 0),
                            "chapter": str(item.get("chapter") or ""),
                            "lesson": str(item.get("lesson") or item.get("title") or ""),
                            "title": str(item.get("title") or item.get("lesson") or ""),
                            "status": str(item.get("status") or "done"),
                            "error": item.get("error"),
                            "document_count": int(item.get("document_count") or 0),
                            "documents": [str(name) for name in (item.get("documents") or [])],
                            "notes": str(item.get("notes") or "") if item.get("status") != "error" else "",
                            "file": str(item.get("file") or ""),
                        } for item in (result.get("lessons") or [])]
                        job.update(
                            status="done", stage="完成",
                            message=f"课程笔记已生成（{result.get('done', 0)}/{result.get('total', 0)} 个小节）",
                            title=str(result.get("course") or result.get("title") or job.get("title") or "课程笔记")[:160],
                            course_title=str(result.get("course") or job.get("course_title") or ""),
                            chapters=int(result.get("chapters") or job.get("chapters") or 0),
                            lessons_total=int(result.get("lessons_total") or job.get("lessons_total") or 0),
                            documents_total=int(result.get("documents_total") or job.get("documents_total") or 0),
                            skipped=dict(result.get("skipped") or job.get("skipped") or {}),
                            lessons=lessons, error=None, updated_at=_now())
                self._persist(job_id)
        except Exception as error:
            if cancel_event.is_set() or isinstance(error, InterruptedError):
                self._update(job_id, status="cancelled", stage="已取消", message="任务已取消", error=None)
            else:
                logger.exception("课程文档转笔记失败：%s", job_id)
                message = str(error) if isinstance(error, (RuntimeError, ValueError)) else ""
                if not message:
                    message = "处理失败，请检查课程链接或稍后重试"
                self._update(job_id, status="error", stage="失败", message=message[:300], error=message[:300])
            self._persist(job_id)
        finally:
            with self.lock:
                self.cancel_events.pop(job_id, None)
                self.pause_events.pop(job_id, None)
            shutil.rmtree(workdir, ignore_errors=True)

    # ---- 查询与控制 ----

    def _find(self, job_id: str, owner=None) -> dict | None:
        job = self.jobs.get(str(job_id or ""))
        if not job:
            return None
        if owner is not None and job.get("owner") != str(owner or ""):
            return None
        return job

    def get(self, job_id: str, owner=None) -> dict | None:
        with self.lock:
            job = self._find(job_id, owner)
            return self._public(job) if job else None

    def list_jobs(self, owner=None, limit: int = 20) -> list[dict]:
        try:
            limit = max(1, min(int(limit or 20), 50))
        except (TypeError, ValueError):
            limit = 20
        with self.lock:
            jobs = list(reversed(list(self.jobs.values())))
            if owner is not None:
                jobs = [job for job in jobs if job.get("owner") == str(owner or "")]
            return [self._public(job) for job in jobs[:limit]]

    def get_lesson(self, job_id: str, index: int, owner=None) -> dict | None:
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            for item in job.get("lessons") or []:
                if int(item.get("index") or 0) == int(index):
                    return self._public_lesson(item, include_notes=True)
            return None

    def get_lessons(self, job_id: str, owner=None) -> list[dict] | None:
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            return [self._public_lesson(item, include_notes=True)
                    for item in (job.get("lessons") or [])]

    def retry_failed(self, job_id: str, owner=None) -> dict | None:
        """只重跑失败的小节：复用原课程链接和原 Cookie，新建任务。"""
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            url = str(job.get("url") or "")
            if not url:
                raise ValueError("这个任务没有课程链接，无法重试")
            failed = sorted({
                int(item.get("index") or 0)
                for item in (job.get("lessons") or [])
                if item.get("status") == "error" and int(item.get("index") or 0) > 0
            })
            if not failed:
                raise ValueError("这个课程任务没有失败的小节需要重试")
            cookie_path = str(job.get("cookie_file") or "")
            owner_value = str(job.get("owner") or "")
            term_id = str(job.get("term_id") or "")
        if not cookie_path or not Path(cookie_path).is_file():
            if self.cookie_file.is_file() and self.cookie_file.stat().st_size > 0:
                cookie_path = str(self.cookie_file)
            else:
                raise ValueError("登录 Cookie 已失效，请重新扫码登录中国大学MOOC或重新提交课程")
        if not term_id:
            from tools.icourse163_to_notes import extract_term_id
            term_id = extract_term_id(url)
        return self._submit_job(owner_value, url, cookie_path, term_id, failed)

    def cancel(self, job_id: str, owner=None) -> dict | None:
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            if job["status"] in ("queued", "running", "paused"):
                event = self.cancel_events.get(str(job_id))
                if event is not None:
                    event.set()
                job.update(status="cancelled", stage="已取消", message="任务已取消",
                           error=None, updated_at=_now())
            result = self._public(job)
        self._persist(str(job_id))
        return result

    def pause(self, job_id: str, owner=None) -> dict | None:
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            if job["status"] in ("queued", "running"):
                event = self.pause_events.get(str(job_id))
                if event is not None:
                    event.set()
                job["_paused_from"] = job["status"]
                job.update(status="paused", stage="已暂停",
                           message="任务已暂停，点击「继续任务」恢复", updated_at=_now())
            return self._public(job)

    def resume(self, job_id: str, owner=None) -> dict | None:
        with self.lock:
            job = self._find(job_id, owner)
            if not job:
                return None
            if job["status"] == "paused":
                event = self.pause_events.get(str(job_id))
                if event is not None:
                    event.clear()
                previous = job.pop("_paused_from", "running") or "running"
                job.update(status=previous if previous in ("queued", "running") else "running",
                           stage="继续处理", message="正在继续…", updated_at=_now())
            return self._public(job)

    # ---- 登录 Cookie ----

    def cookie_status(self) -> dict:
        with self.lock:
            state = dict(self.cookie_state)
        saved = self.cookie_file.is_file() and self.cookie_file.stat().st_size > 0
        saved_at = ""
        if saved:
            saved_at = datetime.fromtimestamp(self.cookie_file.stat().st_mtime).isoformat(timespec="seconds")
        return {**state, "saved": saved, "saved_at": saved_at}

    def start_cookie_login(self, start_url: str = "", timeout_seconds: int = 300) -> dict:
        with self.lock:
            if self.cookie_state.get("status") == "running":
                return self.cookie_status()
            self.cookie_state = {"status": "running", "message": "正在打开微信扫码登录窗口…",
                                 "updated_at": _now()}
        threading.Thread(
            target=self._run_cookie_login, args=(timeout_seconds, start_url),
            daemon=True, name="icourse163-cookie-login").start()
        return self.cookie_status()

    def _update_cookie(self, **fields) -> None:
        with self.lock:
            self.cookie_state.update(fields)
            self.cookie_state["updated_at"] = _now()

    def _run_cookie_login(self, timeout_seconds: int, start_url: str) -> None:
        try:
            from tools import icourse163_cookie_login
            result = icourse163_cookie_login.login_and_export(
                output=self.cookie_file, timeout_seconds=timeout_seconds,
                progress=lambda message: self._update_cookie(message=message),
                start_url=start_url)
            self._update_cookie(status="done",
                                message=f"已保存中国大学MOOC登录 Cookie（{result.get('count', 0)} 条）")
        except Exception as error:
            logger.exception("中国大学MOOC扫码登录失败")
            self._update_cookie(status="error", message=str(error)[:240] or "登录失败")

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
