# -*- coding: utf-8 -*-
"""邀请码参与者：试用者输码即开户，不需要账号密码。

设计取舍
--------
- 一人一码：码本身就是身份，重复输入同一码会回到同一个参与者（换设备也能继续）。
- 码只用于**邀请制试用**，不是公开注册；管理员用 CLI 批量生成、按渠道分发。
- 参与者和场次归属分开存：场次表只记 `owner`（`guest:<id>`），这里记渠道、同意时间、
  最后访问时间，方便导出时按渠道统计。
- 数据文件 `participants.sqlite3` 与面试库同级，都在 `.web-data/` 下，不进 git。
"""
import argparse
import secrets
import sqlite3
import string
import threading
from datetime import datetime
from pathlib import Path

ALPHABET = string.ascii_uppercase.replace("I", "").replace("O", "") + "23456789"
CODE_LENGTH = 8


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _canonical(code: str) -> str:
    """用户可能输入小写、空格或连字符；统一成大写字母数字。"""
    return "".join(ch for ch in str(code or "").upper() if ch.isalnum())


class ParticipantStore:
    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "participants.sqlite3"
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS participants (
                id TEXT PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                label TEXT,
                channel TEXT,
                created_at TEXT NOT NULL,
                redeemed_at TEXT,
                last_seen_at TEXT,
                consent_at TEXT,
                revoked INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS participants_code ON participants(code);
        """)
        self.db.commit()

    @staticmethod
    def _new_code() -> str:
        return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))

    def create(self, count: int = 1, channel: str = "", label_prefix: str = "") -> list[dict]:
        """批量生成邀请码；返回 id/code/channel，码只在这一次输出里出现。"""
        created = []
        with self.lock, self.db:
            for index in range(max(1, int(count))):
                while True:
                    code = self._new_code()
                    exists = self.db.execute(
                        "SELECT 1 FROM participants WHERE code=?", (code,)).fetchone()
                    if not exists:
                        break
                participant_id = "p_" + secrets.token_hex(5)
                label = f"{label_prefix}{index + 1:02d}" if label_prefix else ""
                self.db.execute(
                    "INSERT INTO participants(id,code,label,channel,created_at) "
                    "VALUES (?,?,?,?,?)",
                    (participant_id, code, label, channel.strip(), _now()))
                created.append({"id": participant_id, "code": code,
                                "label": label, "channel": channel.strip()})
        return created

    def redeem(self, code: str, consent: bool = True) -> dict | None:
        """校验邀请码并记录同意时间；无效/已撤销返回 None。"""
        canonical = _canonical(code)
        if not canonical:
            return None
        now = _now()
        with self.lock, self.db:
            row = self.db.execute(
                "SELECT * FROM participants WHERE code=? AND revoked=0",
                (canonical,)).fetchone()
            if row is None:
                return None
            self.db.execute(
                "UPDATE participants SET last_seen_at=?, "
                "redeemed_at=COALESCE(redeemed_at, ?), "
                "consent_at=COALESCE(consent_at, ?) WHERE id=?",
                (now, now, now if consent else None, row["id"]))
            updated = self.db.execute(
                "SELECT * FROM participants WHERE id=?", (row["id"],)).fetchone()
            return dict(updated)

    def get(self, participant_id: str) -> dict | None:
        with self.lock:
            row = self.db.execute(
                "SELECT * FROM participants WHERE id=?", (participant_id,)).fetchone()
            return dict(row) if row else None

    def list(self, channel: str = "") -> list[dict]:
        with self.lock:
            if channel:
                rows = self.db.execute(
                    "SELECT * FROM participants WHERE channel=? ORDER BY created_at",
                    (channel,)).fetchall()
            else:
                rows = self.db.execute(
                    "SELECT * FROM participants ORDER BY created_at").fetchall()
            return [dict(row) for row in rows]

    def revoke(self, code: str) -> bool:
        with self.lock, self.db:
            cursor = self.db.execute(
                "UPDATE participants SET revoked=1 WHERE code=?",
                (_canonical(code),))
            return cursor.rowcount > 0

    def close(self) -> None:
        with self.lock:
            self.db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="邀请码参与者管理")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="批量生成邀请码")
    create.add_argument("--count", type=int, default=1)
    create.add_argument("--channel", default="", help="渠道，例如 campus / xiaohongshu")
    create.add_argument("--prefix", default="", help="标签前缀，例如 C")
    create.add_argument("--data-dir", default=".web-data")

    listing = sub.add_parser("list", help="列出参与者与使用状态")
    listing.add_argument("--channel", default="")
    listing.add_argument("--data-dir", default=".web-data")

    revoke = sub.add_parser("revoke", help="撤销一个邀请码")
    revoke.add_argument("code")
    revoke.add_argument("--data-dir", default=".web-data")

    args = parser.parse_args()
    store = ParticipantStore(Path(args.data_dir))
    try:
        if args.command == "create":
            rows = store.create(args.count, args.channel, args.prefix)
            print("邀请码\t渠道\t标签\t参与者ID")
            for row in rows:
                print(f"{row['code']}\t{row['channel'] or '-'}\t"
                      f"{row['label'] or '-'}\t{row['id']}")
        elif args.command == "list":
            print("邀请码\t渠道\t标签\t参与者ID\t同意时间\t最后访问\t状态")
            for row in store.list(args.channel):
                print(f"{row['code']}\t{row['channel'] or '-'}\t{row['label'] or '-'}\t"
                      f"{row['id']}\t{row['consent_at'] or '-'}\t"
                      f"{row['last_seen_at'] or '-'}\t"
                      f"{'已撤销' if row['revoked'] else '可用'}")
        else:
            print("已撤销" if store.revoke(args.code) else "没有找到这个邀请码")
    finally:
        store.close()


if __name__ == "__main__":
    main()
