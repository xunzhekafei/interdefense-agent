# -*- coding: utf-8 -*-
"""视频转笔记的后台任务：上传文件 / URL → 字幕或转写 → 分段总结。

长视频转写可能几分钟到几十分钟，HTTP 请求不能一直挂着，所以拆成：
    POST /api/video-jobs 立刻返回 job_id → 后台线程执行 → GET 轮询状态。
单进程内串行执行（默认 1 路），避免 2C2G 服务器同时跑多个 Whisper。
"""
import json
import logging
import re
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from settings import env_int

from tools.video_platforms import NEW_PLATFORMS, detect_platform, normalize_url, public_error, public_source

from .video_history import VideoHistoryStore, canonical_key

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 500 * 1024 * 1024        # 视频/音频上传上限
KEEP_DAYS = 7


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _display_error(error) -> str | None:
    """给前端展示的错误文案：去掉 ANSI/堆栈，归类网络、平台限流、Cookie 等常见原因。"""
    if error is None:
        return None
    text = str(error).strip()
    if not text:
        return None
    try:
        from tools.video_to_notes import friendly_video_error
        return friendly_video_error(text)
    except Exception:
        cleaned = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
        return re.sub(r"\s+", " ", cleaned).strip()[:200] or "处理失败"


class VideoJobManager:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        self.root = data_dir / "video-jobs"
        self.notes_dir = data_dir / "video-notes"
        self.meta_dir = data_dir / "video-jobs-meta"
        self.cookie_dir = data_dir / "video-cookies"
        self.cookie_files = {
            "bilibili": self.cookie_dir / "bilibili.txt",
            "douyin": self.cookie_dir / "douyin.txt",
        }
        self.cookie_file = self.cookie_files["bilibili"]
        self._history_store = VideoHistoryStore(data_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        self.cookie_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.cancel_events: dict[str, threading.Event] = {}
        self.pause_events: dict[str, threading.Event] = {}
        self.cookie_states = {
            platform: {"status": "idle", "message": "", "updated_at": ""}
            for platform in self.cookie_files
        }
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, env_int("VIDEO_MAX_CONCURRENT", 1)),
            thread_name_prefix="video")
        self._prune()
        self._load_persisted()

    def _prune(self) -> None:
        cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
        for folder in (self.root, self.notes_dir, self.meta_dir):
            for item in folder.iterdir():
                try:
                    if datetime.fromtimestamp(item.stat().st_mtime) < cutoff:
                        if item.is_dir():
                            shutil.rmtree(item, ignore_errors=True)
                        else:
                            item.unlink(missing_ok=True)
                except OSError:
                    pass

    def _load_persisted(self) -> None:
        """启动时恢复最近已结束的任务（运行中的任务随进程结束无法恢复）。"""
        loaded: list[tuple[str, str, dict]] = []
        for path in sorted(self.meta_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            job_id = str(data.get("id") or path.stem)
            if job_id in self.jobs:
                continue
            status = str(data.get("status") or "")
            if status not in ("done", "error", "cancelled"):
                continue
            notes = ""
            if status == "done":
                notes_path = self.notes_dir / f"{job_id}.md"
                try:
                    notes = notes_path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    notes = str(data.get("notes") or "")
            created_at = str(data.get("created_at") or "")
            updated_at = str(data.get("updated_at") or "")
            episodes = []
            for raw_episode in data.get("episodes") or []:
                if not isinstance(raw_episode, dict):
                    continue
                ep_status = str(raw_episode.get("status") or "done")
                ep_notes = ""
                try:
                    ep_part = int(raw_episode.get("part") or 0)
                except (TypeError, ValueError):
                    ep_part = 0
                if ep_part and ep_status == "done":
                    ep_path = self.notes_dir / f"{job_id}_p{ep_part}.md"
                    try:
                        ep_notes = ep_path.read_text(encoding="utf-8")
                    except (OSError, UnicodeDecodeError):
                        ep_notes = ""
                episodes.append({
                    "part": ep_part,
                    "metadata": raw_episode.get("metadata") or {},
                    "title": str(raw_episode.get("title") or f"第 {ep_part} 集"),
                    "duration": float(raw_episode.get("duration") or 0),
                    "transcript_kind": str(raw_episode.get("transcript_kind") or ""),
                    "status": ep_status,
                    "error": _display_error(raw_episode.get("error")),
                    "notes": ep_notes,
                })
            source_url = str(data.get("source_url") or "")
            parts_spec = str(data.get("parts_spec") or "")
            if not source_url and notes:
                source_match = re.search(r"^>\s*来源\s*[:：]\s*(\S+)", notes, re.M)
                if source_match and source_match.group(1).startswith(("https://", "http://")):
                    source_url = source_match.group(1)
                parts_match = re.search(r"^>\s*分集\s*[:：]\s*(\S+)", notes, re.M)
                if parts_match and not parts_spec:
                    parts_spec = parts_match.group(1)
            metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            keys = set()
            try:
                platform = detect_platform(source_url) if source_url else "upload"
                if platform in NEW_PLATFORMS:
                    source_url = public_source(source_url, parts_spec)
                    keys.add(canonical_key(source_url, parts_spec))
                    if metadata.get("video_id"):
                        keys.add(canonical_key(source_url, parts_spec, str(metadata["video_id"])))
            except ValueError:
                # 旧链接或范围无效时仍可阅读笔记，但不复用或重试该链接。
                platform, source_url = "generic", ""
                keys.clear()
            if platform != "youtube":
                episodes.sort(key=lambda item: item.get("part", 0))
            loaded.append((created_at or updated_at, job_id, {
                "id": job_id,
                "owner": str(data.get("owner") or ""),
                "status": status,
                "stage": str(data.get("stage") or ""),
                "message": str(data.get("message") or ""),
                "title": str(data.get("title") or "视频笔记"),
                "notes": notes,
                "episodes": episodes,
                "subtitle_plan": data.get("subtitle_plan") or None,
                "error": _display_error(data.get("error")),
                "duration": float(data.get("duration") or 0),
                "transcript_kind": str(data.get("transcript_kind") or ""),
                "created_at": created_at,
                "updated_at": updated_at,
                "workdir": "",
                "platform": platform,
                "metadata": metadata,
                "_keys": keys,
                "source_url": source_url,
                "parts_spec": parts_spec,
                "expected_parts": max(len(episodes), int(data.get("expected_parts") or 0)),
                "language": str(data.get("language") or "zh"),
                "force_asr": bool(data.get("force_asr") or False),
                "cookies_from_browser": str(data.get("cookies_from_browser") or ""),
            }))
        # 按创建时间升序插入，list_jobs 倒序遍历时最新任务在最前
        loaded.sort(key=lambda item: (item[0], item[1]))
        for _created, _job_id, job in loaded:
            self.jobs[job["id"]] = job
            if job.get("source_url"):
                self._seed_history(job)

    def _persist(self, job_id: str) -> None:
        """已结束任务写一份轻量元数据，后端重启后仍能在「最近任务」里看到结果。"""
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.get("status") not in ("done", "error", "cancelled"):
                return
            payload = {key: value for key, value in job.items()
                       if key not in ("workdir", "notes") and not key.startswith("_")}
            if job.get("episodes"):
                payload["episodes"] = [
                    {key: value for key, value in episode.items()
                     if key not in ("notes", "output")}
                    for episode in job["episodes"]
                ]
            try:
                (self.meta_dir / f"{job_id}.json").write_text(
                    json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            except OSError:
                logger.warning("视频任务元数据写入失败：%s", job_id)

    @staticmethod
    def _public_episode(episode: dict) -> dict:
        return {
            "index": int(episode.get("part") or 0),
            "metadata": episode.get("metadata") or {},
            "part": int(episode.get("part") or 0),
            "title": str(episode.get("title") or ""),
            "duration": float(episode.get("duration") or 0),
            "transcript_kind": str(episode.get("transcript_kind") or ""),
            "status": str(episode.get("status") or "done"),
            "error": _display_error(episode.get("error")),
            "notes": "",
        }

    @classmethod
    def _public(cls, job: dict, include_notes: bool = True) -> dict:
        episodes = [cls._public_episode(item) for item in (job.get("episodes") or [])]
        return {
            "id": job["id"],
            "status": job["status"],
            "stage": job["stage"],
            "message": job["message"],
            "title": job["title"],
            "notes": (job["notes"] if include_notes and job["status"] == "done"
                      and (not episodes or job.get("platform") == "youtube") else ""),
            "platform": job.get("platform") or "upload",
            "parts": job.get("parts_spec", ""),
            "source_url": job.get("source_url", "") if job.get("platform") in NEW_PLATFORMS else "",
            "language": job.get("language", "zh"),
            "force_asr": job.get("force_asr", False),
            "metadata": job.get("metadata") or {},
            "failed": sum(item["status"] == "error" for item in episodes),
            "episodes": episodes,
            "subtitle_plan": job.get("subtitle_plan") or None,
            "can_retry_failed": bool(
                job.get("source_url")
                and any(item["status"] == "error" for item in episodes)),
            "error": _display_error(job.get("error")),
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
            self.pause_events[job_id] = threading.Event()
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
            self.cancel_events.pop(job_id, None)
            self.pause_events.pop(job_id, None)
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
        display_name = Path(job["title"]).name + path.suffix
        self.executor.submit(self._run, job_id, str(path), display_name, language,
                             force_asr, "", "", "")
        return self.get(job_id)  # type: ignore[return-value]

    def submit_url(self, owner, url: str, *, language="zh", force_asr=False,
                   title="", parts: str = "", cookies_from_browser: str = "",
                   cookies_bytes: bytes | None = None, repeat=False) -> dict:
        url = normalize_url(url)
        job_id = uuid.uuid4().hex
        workdir = self.root / job_id
        platform = detect_platform(url)
        key = canonical_key(url, parts) if platform in NEW_PLATFORMS else ""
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
            "source_url": public_source(url, parts) if platform in NEW_PLATFORMS else str(url),
            "platform": platform,
            "_keys": {key},
            "parts_spec": str(parts or ""),
            "expected_parts": self._expected_parts(parts),
            "language": str(language or "zh"),
            "force_asr": bool(force_asr),
            "cookies_from_browser": str(cookies_from_browser or ""),
        }
        # Reserve the task atomically. Platform and model work always runs outside the lock.
        with self.lock:
            if platform in NEW_PLATFORMS and not repeat:
                for old in reversed(self.jobs.values()):
                    if (old["owner"] == str(owner or "") and key in old.get("_keys", ())
                            and old["status"] in {"done", "queued", "running", "paused"}
                            and old.get("language") == language and old.get("force_asr") == force_asr):
                        return {**self._public(old), "duplicate": True}
            workdir.mkdir(parents=True, exist_ok=False)
            self.jobs[job_id] = job
            self.cancel_events[job_id] = threading.Event()
            self.pause_events[job_id] = threading.Event()
        try:
            cookies_path = ""
            if cookies_bytes:
                path = workdir / "cookies.txt"
                path.write_bytes(cookies_bytes)
                cookies_path = str(path)
            elif not cookies_from_browser and platform in ("bilibili", "douyin", *NEW_PLATFORMS):
                saved = self.cookie_dir / f"{platform}.txt"
                if saved.is_file() and saved.stat().st_size > 0:
                    cookies_path = str(saved)
            self.executor.submit(self._run, job_id, url, url, language, force_asr,
                                 parts, cookies_from_browser, cookies_path)
        except Exception:
            self.discard(job_id)
            raise
        self._sync_history(job_id)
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
            pause_event = self.pause_events.get(job_id) or threading.Event()
        notes_path = self.notes_dir / f"{job_id}.md"

        def progress(stage: str, message: str = "") -> None:
            if cancel_event.is_set() or pause_event.is_set():
                return
            self._update(job_id, status="running", stage=stage,
                         message=message or stage)

        def on_part(episode: dict) -> None:
            self._record_episode(job_id, episode)

        def on_plan(plan: dict) -> None:
            self._record_plan(job_id, plan)

        if not pause_event.is_set():
            self._update(job_id, status="running", stage="开始", message="正在处理…")
        self._sync_history(job_id)
        try:
            from tools import video_to_notes
            try:
                result = video_to_notes.process_video(
                    source, notes_path, language=language, force_asr=force_asr,
                    cookies_from_browser=cookies_from_browser, cookies_file=cookies_file,
                    parts=parts, workdir=workdir, progress=progress,
                    cancel_event=cancel_event, pause_event=pause_event, on_part=on_part,
                    on_plan=on_plan, display_name=source_name if source_name != source else "")
            except RuntimeError as error:
                source_platform = detect_platform(source)
                saved_file = self.cookie_files.get(source_platform)
                saved_cookie = bool(saved_file and saved_file.is_file()
                                    and saved_file.stat().st_size > 0)
                if ("Cookie 数据库" in str(error) and cookies_from_browser
                        and not cookies_file and saved_cookie
                        and source_platform in ("bilibili", "douyin")
                        and not cancel_event.is_set()):
                    # 页面里还选着手动浏览器 Cookie，但已扫码保存过平台 Cookie：
                    # 浏览器库读不出来时改用已保存的扫码 Cookie 重试一次。
                    label = "B 站" if source_platform == "bilibili" else "抖音"
                    self._update(job_id, message=f"浏览器 Cookie 读取失败，改用已保存的 {label} 扫码 Cookie 重试…")
                    result = video_to_notes.process_video(
                        source, notes_path, language=language, force_asr=force_asr,
                        cookies_from_browser="", cookies_file=str(saved_file),
                        parts=parts, workdir=workdir, progress=progress,
                        cancel_event=cancel_event, pause_event=pause_event,
                        on_part=on_part, on_plan=on_plan)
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
                        metadata = result.get("metadata") or {}
                        job["metadata"] = metadata
                        if metadata.get("video_id") and job.get("platform") in NEW_PLATFORMS:
                            job["_keys"].add(canonical_key(source, parts, metadata["video_id"]))
                        episodes = result.get("episodes")
                        if episodes:
                            job["episodes"] = [
                                {
                                    "part": int(item.get("part") or 0),
                                    "metadata": item.get("metadata") or {},
                                    "title": str(item.get("title") or ""),
                                    "duration": float(item.get("duration") or 0),
                                    "transcript_kind": str(item.get("transcript_kind") or ""),
                                    "status": str(item.get("status") or "done"),
                                    "error": item.get("error"),
                                    "notes": str(item.get("notes") or ""),
                                }
                                for item in episodes
                            ]
                        job.update(
                            status="done", stage="完成",
                            message=("部分分集失败，请查看详情" if any(
                                ep.get("status") == "error" for ep in episodes or [])
                                else "分集笔记已生成" if episodes else "笔记已生成"),
                            title=str(result.get("title") or job["title"])[:120],
                            notes=result.get("notes") or "",
                            duration=float(result.get("duration") or 0),
                            transcript_kind=result.get("transcript_kind") or "",
                            updated_at=_now())
                self._persist(job_id)
        except Exception as error:
            if cancel_event.is_set() or isinstance(error, InterruptedError):
                self._update(job_id, status="cancelled", stage="已取消",
                             message="任务已取消", error=None)
            else:
                logger.warning("视频转笔记失败：%s (%s)", job_id, type(error).__name__)
                message = (public_error(error) if detect_platform(source) in NEW_PLATFORMS
                           else _display_error(error)) or "处理失败，请检查文件格式或稍后重试"
                self._update(job_id, status="error", stage="失败", message=message,
                             error=message)
            self._persist(job_id)
        finally:
            with self.lock:
                self.cancel_events.pop(job_id, None)
                self.pause_events.pop(job_id, None)
            self._sync_history(job_id)
            shutil.rmtree(workdir, ignore_errors=True)

    def cancel(self, job_id: str, owner=None) -> dict | None:
        """取消排队/运行中的任务：设置取消标记，worker 在下一检查点退出。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            if job["status"] in ("uploading", "queued", "running", "paused"):
                event = self.cancel_events.get(str(job_id))
                if event is not None:
                    event.set()
                job.update(status="cancelled", stage="已取消",
                           message="任务已取消", error=None, updated_at=_now())
            result = self._public(job)
        self._persist(str(job_id))
        self._sync_history(str(job_id))
        return result

    def pause(self, job_id: str, owner=None) -> dict | None:
        """暂停排队/运行中的任务；worker 在下一个检查点阻塞，释放 CPU/GPU。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            if job["status"] in ("uploading", "queued", "running"):
                event = self.pause_events.get(str(job_id))
                if event is not None:
                    event.set()
                job["_paused_from"] = job["status"]
                job["_paused_stage"] = job.get("stage", "")
                job["_paused_message"] = job.get("message", "")
                job.update(status="paused", stage="已暂停",
                           message="任务已暂停，点击「继续任务」恢复",
                           updated_at=_now())
            result = self._public(job)
        self._sync_history(str(job_id))
        return result

    def resume(self, job_id: str, owner=None) -> dict | None:
        """恢复已暂停的任务；worker 从暂停的检查点继续执行。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            if job["status"] == "paused":
                event = self.pause_events.get(str(job_id))
                if event is not None:
                    event.clear()
                previous = job.pop("_paused_from", "running") or "running"
                stage = job.pop("_paused_stage", "") or "继续处理"
                message = job.pop("_paused_message", "") or "正在继续…"
                job.update(status=previous if previous in ("queued", "running") else "running",
                           stage=stage, message=message, updated_at=_now())
            result = self._public(job)
        self._sync_history(str(job_id))
        return result

    def list_jobs(self, owner=None, limit: int = 20) -> list[dict]:
        """按创建时间倒序列出任务（不带 notes 正文）；owner=None 为管理员视图。"""
        try:
            limit = max(1, min(int(limit or 20), 50))
        except (TypeError, ValueError):
            limit = 20
        with self.lock:
            jobs = list(reversed(list(self.jobs.values())))
            if owner is not None:
                jobs = [job for job in jobs if job.get("owner") == str(owner or "")]
            return [self._public(job, include_notes=False) for job in jobs[:limit]]

    def _record_plan(self, job_id: str, plan: dict) -> None:
        """记录分P字幕预检结果：哪些集有平台字幕、哪些需要语音转写。"""
        if not isinstance(plan, dict):
            return

        def int_list(values) -> list[int]:
            result = []
            for value in values or []:
                try:
                    number = int(value)
                except (TypeError, ValueError):
                    continue
                if number > 0:
                    result.append(number)
            return result

        try:
            total = int(plan.get("total") or 0)
            with_count = int(plan.get("with_subtitle") or 0)
            without_count = int(plan.get("without_subtitle") or 0)
            unknown_count = int(plan.get("unknown") or 0)
        except (TypeError, ValueError):
            return
        clean = {
            "total": total,
            "with_subtitle": with_count,
            "without_subtitle": without_count,
            "unknown": unknown_count,
            "with_subtitle_parts": int_list(plan.get("with_subtitle_parts")),
            "without_subtitle_parts": int_list(plan.get("without_subtitle_parts")),
            "unknown_parts": int_list(plan.get("unknown_parts")),
        }
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job["subtitle_plan"] = clean
            job["updated_at"] = _now()

    def _record_episode(self, job_id: str, episode: dict) -> None:
        """分集完成/失败时立刻写入任务状态，暂停或取消后已完成分集仍可查看。"""
        try:
            part = int(episode.get("part") or 0)
        except (TypeError, ValueError):
            return
        if not part:
            return
        item = {
            "part": part,
            "metadata": episode.get("metadata") or {},
            "title": str(episode.get("title") or f"第 {part} 集"),
            "duration": float(episode.get("duration") or 0),
            "transcript_kind": str(episode.get("transcript_kind") or ""),
            "status": str(episode.get("status") or "done"),
            "error": episode.get("error"),
            "notes": str(episode.get("notes") or "") if episode.get("status") != "error" else "",
        }
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            episodes = [ep for ep in (job.get("episodes") or [])
                        if int(ep.get("part") or 0) != part]
            episodes.append(item)
            if job.get("platform") != "youtube":
                episodes.sort(key=lambda ep: int(ep.get("part") or 0))
            job["episodes"] = episodes
            if item["status"] == "done" and job.get("title") in ("", "视频笔记"):
                job["title"] = item["title"][:120]
            job["updated_at"] = _now()
        self._sync_history(job_id)

    # ---- 历史记录（按 URL 提示是否处理过） ----

    @staticmethod
    def _expected_parts(parts: str) -> int:
        text = str(parts or "").strip()
        if not text:
            return 1
        try:
            from tools.video_to_notes import parse_parts
            return max(1, len(parse_parts(text)))
        except Exception:
            return 0

    def _seed_history(self, job: dict) -> None:
        """启动时把旧任务（从笔记头部解析出 URL）补进历史记录，只补空缺。"""
        url = str(job.get("source_url") or "")
        owner = str(job.get("owner") or "")
        if not url or self._history_store.lookup(url, owner) is not None:
            return
        episodes = job.get("episodes") or []
        done = sum(1 for item in episodes if item.get("status") == "done")
        total = max(int(job.get("expected_parts") or 0), len(episodes))
        if job.get("status") == "done" and not episodes:
            done, total = 1, 1
        self._history_store.record(
            job_id=str(job.get("id") or ""), owner=owner, url=url,
            parts=str(job.get("parts_spec") or ""), title=str(job.get("title") or ""),
            status=str(job.get("status") or ""), total_parts=total, done_parts=done,
            updated_at=str(job.get("updated_at") or ""))

    def _sync_history(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            url = str(job.get("source_url") or "")
            if not url:
                return
            episodes = job.get("episodes") or []
            done = sum(1 for item in episodes if item.get("status") == "done")
            total = max(int(job.get("expected_parts") or 0), len(episodes))
            status = str(job.get("status") or "")
            if status == "done" and not episodes:
                done, total = 1, 1
            title = str(job.get("title") or "")
            if title == "视频笔记" and episodes:
                title = next((str(item.get("title") or "") for item in episodes
                              if item.get("title")), title)
            snapshot = {
                "owner": str(job.get("owner") or ""), "url": url,
                "parts": str(job.get("parts_spec") or ""), "title": title,
                "status": status, "total_parts": total, "done_parts": done,
                "updated_at": str(job.get("updated_at") or ""),
            }
            self._history_store.record(job_id=job_id, **snapshot)

    @staticmethod
    def _format_parts_spec(parts: list[int]) -> str:
        numbers = sorted({int(part) for part in parts if int(part) > 0})
        if not numbers:
            return ""
        ranges: list[str] = []
        start = previous = numbers[0]
        for value in numbers[1:]:
            if value == previous + 1:
                previous = value
                continue
            ranges.append(str(start) if start == previous else f"{start}-{previous}")
            start = previous = value
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        return ",".join(ranges)

    def retry_failed(self, job_id: str, owner=None) -> dict | None:
        """只重跑失败分集：用原 URL、原参数和失败分P列表新建一个任务。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            source_url = str(job.get("source_url") or "")
            if not source_url:
                raise ValueError("这个任务不是链接任务，无法按分集重试")
            failed = sorted({
                int(episode.get("part") or 0)
                for episode in (job.get("episodes") or [])
                if episode.get("status") == "error" and int(episode.get("part") or 0) > 0
            })
            if not failed:
                raise ValueError("这个任务没有失败的分集需要重试")
            params = {
                "owner": str(job.get("owner") or ""),
                "language": str(job.get("language") or "zh"),
                "force_asr": bool(job.get("force_asr") or False),
                "title": str(job.get("title") or "视频笔记")[:120],
                "cookies_from_browser": str(job.get("cookies_from_browser") or ""),
            }
        return self.submit_url(
            params["owner"], source_url, language=params["language"],
            force_asr=params["force_asr"], title=params["title"],
            parts=self._format_parts_spec(failed),
            cookies_from_browser=params["cookies_from_browser"],
            cookies_bytes=None, repeat=True)

    def lookup_history(self, url: str, owner=None) -> dict | None:
        entry = self._history_store.lookup(url, owner)
        if entry:
            return entry
        try:
            if detect_platform(url) not in NEW_PLATFORMS:
                return None
            key = canonical_key(url)
        except ValueError:
            return None
        with self.lock:
            for job in reversed(self.jobs.values()):
                if owner is not None and job["owner"] != str(owner or ""):
                    continue
                if key in job.get("_keys", ()):
                    entry = self._history_store.lookup(job["source_url"], job["owner"])
                    if entry and entry["last_job_id"] == job["id"]:
                        return entry
        return None

    def get_all_episodes(self, job_id: str, owner=None) -> list[dict] | None:
        """一次返回某任务全部分集（含正文），供「下载全部」使用，避免 N 个请求触发限流。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            result = []
            for episode in job.get("episodes") or []:
                item = self._public_episode(episode)
                if item["status"] == "done":
                    item["notes"] = str(episode.get("notes") or "")
                result.append(item)
            return result

    def get_episode(self, job_id: str, part: int, owner=None) -> dict | None:
        """获取某一集已完成的笔记正文（分P批量任务用）。"""
        try:
            wanted = int(part)
        except (TypeError, ValueError):
            return None
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            for episode in job.get("episodes") or []:
                if int(episode.get("part") or 0) == wanted:
                    result = self._public_episode(episode)
                    result["notes"] = (str(episode.get("notes") or "")
                                       if result["status"] == "done" else "")
                    return result
            return None

    def get(self, job_id: str, owner=None) -> dict | None:
        """owner=None 表示管理员视图；否则只返回该账号自己的任务。"""
        with self.lock:
            job = self.jobs.get(str(job_id or ""))
            if not job:
                return None
            if owner is not None and job.get("owner") != str(owner or ""):
                return None
            return self._public(job)

    def history(self, owner):
        """Only the current owner's platform history. Do not send transcripts in the list."""
        with self.lock:
            fields = ("id", "title", "status", "created_at", "platform")
            return [dict({k: job[k] for k in fields}, parts=job["parts_spec"])
                    for job in reversed(self.jobs.values())
                    if job["owner"] == str(owner or "") and job.get("platform") in NEW_PLATFORMS][:30]

    def delete_finished(self, job_id, owner):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job["owner"] != str(owner or ""):
                return False
            if job["status"] not in {"done", "error", "cancelled"}:
                raise ValueError("请等待任务结束再删除")
            if job["status"] == "cancelled" and job_id in self.cancel_events:
                raise ValueError("请等待任务结束再删除")
            (self.notes_dir / f"{job_id}.md").unlink(missing_ok=True)
            for episode in job.get("episodes") or []:
                part = int(episode["part"])
                (self.notes_dir / f"{job_id}_p{part}.md").unlink(missing_ok=True)
            (self.meta_dir / f"{job_id}.json").unlink(missing_ok=True)
            self._history_store.forget_job(job_id, job["owner"])
            del self.jobs[job_id]
            return True

    def _check_cookie_platform(self, platform: str) -> str:
        value = str(platform or "bilibili").strip().lower()
        if value not in self.cookie_files:
            raise ValueError(f"不支持的扫码登录平台：{platform}")
        return value

    def cookie_status(self, platform: str = "bilibili") -> dict:
        platform = self._check_cookie_platform(platform)
        cookie_file = self.cookie_files[platform]
        with self.lock:
            state = dict(self.cookie_states[platform])
        saved = cookie_file.is_file() and cookie_file.stat().st_size > 0
        saved_at = ""
        if saved:
            saved_at = datetime.fromtimestamp(
                cookie_file.stat().st_mtime).isoformat(timespec="seconds")
        return {**state, "saved": saved, "saved_at": saved_at}

    def start_cookie_login(self, platform: str = "bilibili", timeout_seconds: int = 300) -> dict:
        """在本机打开浏览器窗口扫码登录平台，成功后保存到 data_dir/video-cookies。"""
        platform = self._check_cookie_platform(platform)
        with self.lock:
            if self.cookie_states[platform].get("status") == "running":
                return self.cookie_status(platform)
            self.cookie_states[platform] = {
                "status": "running", "message": "正在打开浏览器登录窗口…",
                "updated_at": _now(),
            }
        threading.Thread(target=self._run_cookie_login, args=(platform, timeout_seconds),
                         daemon=True, name=f"{platform}-cookie-login").start()
        return self.cookie_status(platform)

    def _update_cookie(self, platform: str, **fields) -> None:
        with self.lock:
            self.cookie_states[platform].update(fields)
            self.cookie_states[platform]["updated_at"] = _now()

    def _run_cookie_login(self, platform: str, timeout_seconds: int) -> None:
        label = "B 站" if platform == "bilibili" else "抖音"
        try:
            if platform == "bilibili":
                from tools import browser_cookie_login as login_tool
            else:
                from tools import douyin_cookie_login as login_tool
            result = login_tool.login_and_export(
                output=self.cookie_files[platform], timeout_seconds=timeout_seconds,
                progress=lambda message: self._update_cookie(platform, message=message))
            self._update_cookie(platform, status="done",
                                message=f"已保存 {label} Cookie（{result.get('count', 0)} 条）")
        except Exception as error:
            logger.exception("%s扫码登录失败", label)
            self._update_cookie(platform, status="error",
                                message=str(error)[:240] or "登录失败")

    def close(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
