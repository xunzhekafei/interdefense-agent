# -*- coding: utf-8 -*-
"""PPT 配图资产：保存、鉴权读取、过期清理。

- 文件放在 `<data_dir>/slide-assets/<owner 哈希>/<asset_id>.jpg`；
- 元数据放 `<data_dir>/slide_assets.sqlite3`，只记所属账号、尺寸、来源，不记讲稿；
- 生成或上传的图统一转成 JPEG（最长边 1280），避免原图过大把 PPTX 撑爆；
- 大纲里只保存 asset_id；真正渲染前由 resolve_outline 换成后端校验过的本地路径，
  前端不能直接传路径。
"""
import hashlib
import io
import logging
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from settings import env_int

logger = logging.getLogger(__name__)

MAX_UPLOAD_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_SIDE = 1280


class SlideAssetError(ValueError):
    """配图不存在、过期或不属于当前账号。"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class SlideAssetStore:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        self.root = data_dir / "slide-assets"
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(data_dir / "slide_assets.sqlite3", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL,
                width INTEGER NOT NULL DEFAULT 0,
                height INTEGER NOT NULL DEFAULT 0,
                bytes INTEGER NOT NULL DEFAULT 0,
                prompt TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'ai',
                created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS assets_owner ON assets(owner);
            CREATE INDEX IF NOT EXISTS assets_time ON assets(created_at);
        """)
        self.db.commit()

    @staticmethod
    def _owner_key(owner) -> str:
        return hashlib.sha256(str(owner or "").encode("utf-8")).hexdigest()[:16]

    def save_bytes(self, owner, raw: bytes, *, prompt: str = "", source: str = "ai") -> dict:
        if not raw:
            raise SlideAssetError("图片内容是空的")
        if len(raw) > MAX_UPLOAD_IMAGE_BYTES:
            raise SlideAssetError(
                f"图片超过 {MAX_UPLOAD_IMAGE_BYTES // (1024 * 1024)} MB，请压缩后再试")
        try:
            from PIL import Image, ImageOps
            with Image.open(io.BytesIO(raw)) as opened:
                if opened.format not in ("JPEG", "PNG", "WEBP"):
                    raise SlideAssetError("只支持 JPG / PNG / WEBP 图片")
                image = ImageOps.exif_transpose(opened)
                if image.mode in ("RGBA", "LA", "P"):
                    image = image.convert("RGBA")
                    background = Image.new("RGB", image.size, (255, 255, 255))
                    background.paste(image, mask=image.split()[-1])
                    image = background
                else:
                    image = image.convert("RGB")
                image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.LANCZOS)
                buffer = io.BytesIO()
                image.save(buffer, "JPEG", quality=85, optimize=True)
                final = buffer.getvalue()
                width, height = image.size
        except SlideAssetError:
            raise
        except Exception:
            raise SlideAssetError("无法读取这张图片，请换一张 JPG / PNG / WEBP") from None

        asset_id = uuid.uuid4().hex
        owner_key = self._owner_key(owner)
        folder = self.root / owner_key
        folder.mkdir(parents=True, exist_ok=True)
        relative = f"{owner_key}/{asset_id}.jpg"
        path = self.root / relative
        path.write_bytes(final)
        created_at = _now()
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO assets(id,owner,filename,width,height,bytes,prompt,source,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (asset_id, str(owner or ""), relative, width, height, len(final),
                 str(prompt or "")[:800], str(source or "ai"), created_at))
        return {
            "id": asset_id, "url": f"/api/slides/assets/{asset_id}",
            "width": width, "height": height, "bytes": len(final),
            "source": source, "prompt": str(prompt or "")[:800], "created_at": created_at,
        }

    def get(self, asset_id: str) -> dict | None:
        with self.lock:
            row = self.db.execute(
                "SELECT id,owner,filename,width,height,bytes,prompt,source,created_at "
                "FROM assets WHERE id=?", (str(asset_id or ""),)).fetchone()
            return dict(row) if row else None

    def file_path(self, asset_id: str) -> Path:
        row = self.get(asset_id)
        if not row:
            raise SlideAssetError("配图不存在或已过期")
        path = (self.root / row["filename"]).resolve()
        root = self.root.resolve()
        if root not in path.parents or not path.is_file():
            raise SlideAssetError("配图不存在或已过期")
        return path

    def assert_owner(self, asset: dict, owner, allow_admin: bool = False) -> None:
        if allow_admin:
            return
        if asset.get("owner") != str(owner or ""):
            raise SlideAssetError("配图不存在或已过期")

    def resolve_outline(self, outline: dict, owner, allow_admin: bool = False) -> dict:
        """把大纲里的 image.asset_id 换成后端确认过的本地路径（不改原对象）。"""
        result = {**outline, "slides": []}
        for slide in outline.get("slides") or []:
            item = dict(slide)
            image = item.get("image")
            if isinstance(image, dict) and image.get("asset_id"):
                asset = self.get(image["asset_id"])
                if not asset:
                    raise SlideAssetError("配图不存在或已过期，请重新生成")
                self.assert_owner(asset, owner, allow_admin)
                path = self.file_path(asset["id"])
                item["image"] = {**image, "path": str(path)}
            result["slides"].append(item)
        return result

    def delete(self, asset_id: str) -> bool:
        row = self.get(asset_id)
        if not row:
            return False
        with self.lock, self.db:
            self.db.execute("DELETE FROM assets WHERE id=?", (asset_id,))
        try:
            (self.root / row["filename"]).unlink(missing_ok=True)
        except OSError:
            logger.warning("删除配图文件失败：%s", row["filename"])
        return True

    def prune(self, max_age_days: int | None = None, keep_ids=None) -> int:
        days = env_int("SLIDE_ASSET_TTL_DAYS", 7) if max_age_days is None else max_age_days
        cutoff = (datetime.now() - timedelta(days=max(1, days))).isoformat(timespec="seconds")
        keep = {str(item) for item in (keep_ids or set())}
        with self.lock:
            rows = self.db.execute(
                "SELECT id, filename FROM assets WHERE created_at < ?", (cutoff,)).fetchall()
        removed = 0
        for row in rows:
            if row["id"] in keep:
                continue
            try:
                (self.root / row["filename"]).unlink(missing_ok=True)
            except OSError:
                pass
            with self.lock, self.db:
                self.db.execute("DELETE FROM assets WHERE id=?", (row["id"],))
            removed += 1
        return removed

    def close(self) -> None:
        with self.lock:
            self.db.close()
