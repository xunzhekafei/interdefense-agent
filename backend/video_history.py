# -*- coding: utf-8 -*-
"""视频转笔记：按 URL 记住已经提交/转写过的视频，用于重复提交提示。

- 规范化 URL：B 站按 BV 号归一（忽略 ?p= / spm_id_from / vd_source 等参数）；
  YouTube 按视频 ID 归一；其他站点去掉常见跟踪参数并保留路径/查询；
- 每个账号（owner）+ 视频只保留最近一次记录，存 `.web-data/video-history.json`；
- 记录只用于提示，不阻止重复提交（用户可能就是想补跑某几集）。
"""
import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, parse_qs, urlencode, urlparse, urlsplit

from tools.video_platforms import detect_platform, normalize_url, youtube_ids

TRACKING_QUERY_KEYS = {
    "spm_id_from", "vd_source", "share_source", "share_medium", "share_plat",
    "share_session_id", "share_tag", "share_from", "from_spmid", "is_story_h5",
    "bbid", "ts", "unique_k", "mid", "plat_id", "up_id", "timestamp",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def canonical_key(url, parts="", video_id=""):
    from tools.video_to_notes import parse_parts

    url = normalize_url(url)
    parsed = urlsplit(url)
    platform = detect_platform(url)
    numbers = ",".join(map(str, parse_parts(parts)))
    if platform == "youtube":
        video, playlist = youtube_ids(url)
        if playlist and (numbers or not video):
            return f"youtube:playlist:{playlist}:{numbers}"
        if video_id or video:
            return "youtube:" + (video_id or video)
    if platform == "bilibili":
        found = re.search(r"/(BV[a-zA-Z0-9]+)", parsed.path)
        if found:
            part = numbers or parse_qs(parsed.query).get("p", ["1"])[0]
            return f"bilibili:{found[1]}:{part}"
    if platform in ("tiktok", "douyin", "vimeo"):
        found = re.search(r"/(?:video/)?(\d+)/?$", parsed.path)
        if video_id or found:
            return f"{platform}:{video_id or found[1]}"
    if platform == "ted" and parsed.path.startswith("/talks/"):
        return "ted:" + parsed.path.strip("/")
    return f"{parsed.hostname}{parsed.path.rstrip('/')}:{numbers}"

def canonical_video_key(url: str) -> str:
    """把视频链接归一成稳定 key；无法识别时返回空串。"""
    raw = str(url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    raw = normalize_url(raw)
    try:
        parsed = urlparse(raw)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if not host:
        return ""
    path = parsed.path or "/"

    # B 站：同一 BV 的不同分P/推荐参数都视为同一个视频
    platform = detect_platform(raw)
    if platform == "bilibili" and host != "b23.tv" and not host.endswith(".b23.tv"):
        match = re.search(r"/video/(BV[0-9A-Za-z]+)", path)
        if match:
            return "bilibili:" + match.group(1)
        match = re.search(r"/video/av(\d+)", path, re.I)
        if match:
            return "bilibili:av" + match.group(1)
        return "url:" + host + path.rstrip("/")
    if host == "b23.tv" or host.endswith(".b23.tv"):
        return "url:" + host + path.rstrip("/")

    # URL 历史按视频或整张列表提示，任务复用另加范围、语言与转写方式。
    if platform == "youtube":
        video_id, playlist = youtube_ids(raw)
        if video_id:
            return "youtube:" + video_id
        if playlist:
            return "youtube:playlist:" + playlist
    if platform in ("tiktok", "douyin", "vimeo", "ted"):
        return canonical_key(raw)
    # 通用 URL：去掉跟踪参数，排序查询参数
    pairs = [
        (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_QUERY_KEYS
    ]
    pairs.sort()
    query = urlencode(pairs)
    normalized_path = path.rstrip("/") or "/"
    return f"url:{host}{normalized_path}" + (f"?{query}" if query else "")


class VideoHistoryStore:
    def __init__(self, data_dir: Path):
        self.path = Path(data_dir) / "video-history.json"
        self.lock = threading.RLock()
        self.entries: dict[str, dict] = {}
        self._load()

    def _entry_key(self, owner: str, key: str) -> str:
        return f"{str(owner or '')}\x00{key}"

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        items = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            owner = str(item.get("owner") or "")
            key = str(item.get("key") or canonical_video_key(item.get("url") or ""))
            if not key:
                continue
            record = dict(item)
            record["owner"] = owner
            record["key"] = key
            self.entries[self._entry_key(owner, key)] = record

    def _save(self) -> None:
        payload = json.dumps({"entries": list(self.entries.values())},
                             ensure_ascii=False, indent=2)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(payload, encoding="utf-8")
            os.replace(temporary, self.path)
        except OSError:
            # 历史提示写失败不能影响转笔记主流程
            pass

    def record(self, *, job_id: str, owner: str, url: str, parts: str = "",
               title: str = "", status: str = "", total_parts: int = 0,
               done_parts: int = 0, updated_at: str = "") -> None:
        key = canonical_video_key(url)
        if not key:
            return
        now = str(updated_at or _now())
        with self.lock:
            entry_key = self._entry_key(owner, key)
            previous = self.entries.get(entry_key) or {}
            entry = {
                "owner": str(owner or ""),
                "key": key,
                "url": str(url or "")[:600],
                "title": (str(title or previous.get("title") or "").strip())[:200],
                "parts": str(parts or "")[:160],
                "status": str(status or previous.get("status") or ""),
                "total_parts": max(0, int(total_parts or 0)),
                "done_parts": max(0, int(done_parts or 0)),
                "last_job_id": str(job_id or previous.get("last_job_id") or ""),
                "first_seen": str(previous.get("first_seen") or now),
                "updated_at": now,
            }
            if not entry["title"]:
                entry["title"] = str(previous.get("title") or "")
            self.entries[entry_key] = entry
            self._save()

    def forget_job(self, job_id: str, owner: str) -> None:
        """删除任务时只清除仍指向它的历史，保留后来提交的同一视频。"""
        with self.lock:
            stale = [k for k, item in self.entries.items()
                     if item.get("owner") == owner and item.get("last_job_id") == job_id]
            for key in stale:
                del self.entries[key]
            if stale:
                self._save()

    def lookup(self, url: str, owner=None) -> dict | None:
        """owner=None 表示管理员/不限账号；否者只看该账号自己的历史。"""
        key = canonical_video_key(url)
        if not key:
            return None
        with self.lock:
            matches = [
                entry for entry in self.entries.values()
                if entry.get("key") == key
                and (owner is None or str(entry.get("owner") or "") == str(owner or ""))
            ]
            if not matches:
                return None
            latest = dict(max(matches, key=lambda item: str(item.get("updated_at") or "")))
            latest.pop("owner", None)
            return latest
