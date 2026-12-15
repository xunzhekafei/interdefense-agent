"""Durable session snapshots and an ordered event log, independent of CLI state."""
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

# 库结构版本：新增列/表时递增；旧库在打开时自动补齐。
# v2：场次增加 owner，用于多用户隔离。
# v3：新增 usage_daily，按账号/邀请码统计每日报告与 PPT 次数。
# v4：新增 ppt_events，记录 PPT 大纲/预览/生成的轻量使用日志。
SCHEMA_VERSION = 4

# 列表页只需要这些字段；完整问答和报告留在 payload 里，按需读取。
SUMMARY_FIELDS = ("id", "candidate", "role", "created_at", "status",
                  "mode", "rounds", "pressure", "scene", "owner")


def _summary(session):
    summary = {key: session.get(key) for key in SUMMARY_FIELDS}
    summary["mode"] = session.get("mode") or "text"
    summary["rounds"] = session.get("rounds") or 15
    return summary


class SessionStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                summary TEXT, report TEXT, owner TEXT);
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS events_session ON events(session_id, seq);
            CREATE TABLE IF NOT EXISTS usage_daily (
                owner TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (owner, day, kind));
            CREATE TABLE IF NOT EXISTS ppt_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                action TEXT NOT NULL,
                theme TEXT NOT NULL DEFAULT '',
                pages INTEGER NOT NULL DEFAULT 0,
                title TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT '',
                chars INTEGER NOT NULL DEFAULT 0,
                bytes_size INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS ppt_events_time ON ppt_events(created_at);
            CREATE INDEX IF NOT EXISTS ppt_events_owner ON ppt_events(owner);
        """)
        # 旧库没有 summary / report / owner 列：就地补齐，旧行读取时回退解析 payload。
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(sessions)")}
        for name in ("summary", "report", "owner"):
            if name not in columns:
                self.db.execute(f"ALTER TABLE sessions ADD COLUMN {name} TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS sessions_owner ON sessions(owner)")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"数据库版本 {version} 高于当前代码支持的 {SCHEMA_VERSION}")
        if version < SCHEMA_VERSION:
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.db.commit()

    def schema_version(self) -> int:
        with self.lock:
            return int(self.db.execute("PRAGMA user_version").fetchone()[0])

    def writable(self) -> bool:
        """检查数据库可读且能开启写事务；立即回滚，不写入数据。"""
        with self.lock:
            try:
                row = self.db.execute("PRAGMA quick_check").fetchone()
                if not row or row[0] != "ok":
                    return False
                self.db.execute("BEGIN IMMEDIATE")
                self.db.rollback()
                return True
            except sqlite3.Error:
                return False

    # ---- 每日配额 ----

    def consume_quota(self, owner: str, kind: str, limit: int, day: str | None = None) -> bool:
        """占用一次当日配额；返回 False 表示已用完。

        owner 为空（本地无登录/管理员）时不限制。按服务器本地日期重置。
        """
        if not owner or limit <= 0:
            return True
        day = day or datetime.now().strftime("%Y-%m-%d")
        with self.lock, self.db:
            row = self.db.execute(
                "SELECT count FROM usage_daily WHERE owner=? AND day=? AND kind=?",
                (owner, day, kind)).fetchone()
            used = int(row[0]) if row else 0
            if used >= limit:
                return False
            self.db.execute(
                "INSERT INTO usage_daily(owner,day,kind,count) VALUES (?,?,?,1) "
                "ON CONFLICT(owner,day,kind) DO UPDATE SET count=count+1",
                (owner, day, kind))
            return True

    def refund_quota(self, owner: str, kind: str, day: str | None = None) -> None:
        """生图/生成失败时退回当天已占用的额度。"""
        if not owner:
            return
        day = day or datetime.now().strftime("%Y-%m-%d")
        with self.lock, self.db:
            self.db.execute(
                "UPDATE usage_daily SET count = MAX(0, count - 1) "
                "WHERE owner=? AND day=? AND kind=?", (owner, day, kind))

    def quota_used(self, owner: str, kind: str, day: str | None = None) -> int:
        if not owner:
            return 0
        day = day or datetime.now().strftime("%Y-%m-%d")
        with self.lock:
            row = self.db.execute(
                "SELECT count FROM usage_daily WHERE owner=? AND day=? AND kind=?",
                (owner, day, kind)).fetchone()
            return int(row[0]) if row else 0

    # ---- PPT 使用记录 ----

    def record_ppt_event(self, owner, action, *, theme="", pages=0, title="",
                         source="", chars=0, bytes_size=0) -> None:
        """记一条 PPT 使用日志：只存谁、何时、做了什么、多少页，不存大纲/讲稿正文。"""
        now = datetime.now().isoformat(timespec="seconds")
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO ppt_events(owner,created_at,action,theme,pages,title,source,chars,bytes_size) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (str(owner or ""), now, str(action or ""), str(theme or ""),
                 int(pages or 0), str(title or "")[:120], str(source or ""),
                 int(chars or 0), int(bytes_size or 0)))

    def ppt_events(self, owner=None, limit: int = 500) -> list[dict]:
        query = ("SELECT id, owner, created_at, action, theme, pages, title, source, "
                 "chars, bytes_size FROM ppt_events")
        params: list = []
        if owner is not None:
            query += " WHERE owner=?"
            params.append(owner)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        with self.lock:
            rows = self.db.execute(query, params).fetchall()
        keys = ("id", "owner", "created_at", "action", "theme", "pages",
                "title", "source", "chars", "bytes_size")
        return [dict(zip(keys, row)) for row in rows]

    def save(self, session, event_type=None, data=None, turn_id=None):
        with self.lock, self.db:
            event = None
            if event_type:
                event = dict(type=event_type, session_id=session["id"], turn_id=turn_id, data=data or {})
                cursor = self.db.execute("INSERT INTO events(session_id,payload) VALUES (?,?)",
                                         (session["id"], json.dumps(event, ensure_ascii=False)))
                session["seq"] = cursor.lastrowid
                event["seq"] = cursor.lastrowid
            report = session.get("report")
            # 老场次的 payload 里没有 owner：保存时沿用数据库列，避免被 None 覆盖。
            owner_value = session.get("owner")
            if "owner" not in session:
                current = self.db.execute(
                    "SELECT owner FROM sessions WHERE id=?", (session["id"],)).fetchone()
                owner_value = current[0] if current else None
            session.setdefault("owner", owner_value)
            self.db.execute(
                "INSERT OR REPLACE INTO sessions(id,payload,summary,report,owner) "
                "VALUES (?,?,?,?,?)",
                (session["id"], json.dumps(session, ensure_ascii=False),
                 json.dumps(_summary(session), ensure_ascii=False),
                 json.dumps(report, ensure_ascii=False) if report is not None else None,
                 owner_value))
            return event

    def get(self, session_id, owner=None):
        """owner 不为 None 时校验归属；越权与不存在都抛 KeyError，避免泄露场次是否存在。"""
        with self.lock:
            row = self.db.execute(
                "SELECT payload, owner FROM sessions WHERE id=?", (session_id,)).fetchone()
            if not row:
                raise KeyError(session_id)
            session = json.loads(row[0])
            if "owner" not in session:
                session["owner"] = row[1]
            if owner is not None and session.get("owner") != owner:
                raise KeyError(session_id)
            return session

    def exists(self, session_id):
        with self.lock:
            return self.db.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone() is not None

    def list(self):
        with self.lock:
            return [json.loads(row[0]) for row in self.db.execute("SELECT payload FROM sessions ORDER BY rowid DESC")]

    def summaries(self, owner=None):
        """列表页/删除校验用的轻量视图：不解析完整问答和报告。

        ``owner=None`` 表示管理员视图；普通用户必须传自己的 owner。
        """
        query = "SELECT summary, payload, owner FROM sessions"
        params: tuple = ()
        if owner is not None:
            query += " WHERE owner=?"
            params = (owner,)
        query += " ORDER BY rowid DESC"
        with self.lock:
            rows = self.db.execute(query, params).fetchall()
        result = []
        for summary, payload, row_owner in rows:
            item = json.loads(summary) if summary else _summary(json.loads(payload))
            item["owner"] = row_owner
            result.append(item)
        return result

    def list_reports(self, owner=None):
        """成长画像只关心报告本身；返回摘要 + report，仍不解析 messages。"""
        query = "SELECT summary, report, payload, owner FROM sessions"
        params: tuple = ()
        if owner is not None:
            query += " WHERE owner=?"
            params = (owner,)
        query += " ORDER BY rowid DESC"
        with self.lock:
            rows = self.db.execute(query, params).fetchall()
        result = []
        for summary, report, payload, row_owner in rows:
            if summary:
                item = json.loads(summary)
                item["report"] = json.loads(report) if report is not None else None
            else:
                session = json.loads(payload)
                item = _summary(session)
                item["report"] = session.get("report")
            item["owner"] = row_owner
            result.append(item)
        return result

    def delete(self, session_id):
        """删除场次快照和它的全部事件。返回是否真的删掉了。"""
        with self.lock, self.db:
            cursor = self.db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
            self.db.execute("DELETE FROM events WHERE session_id=?", (session_id,))
            return cursor.rowcount > 0

    def events(self, session_id, after):
        with self.lock:
            rows = self.db.execute("SELECT seq,payload FROM events WHERE session_id=? AND seq>? ORDER BY seq LIMIT 200",
                                   (session_id, after)).fetchall()
            return [{**json.loads(payload), "seq": seq} for seq, payload in rows]

    def prune_events(self, session_id, keep=200):
        """只保留每场最近 keep 条事件。

        新版每个回合只写几条聚合事件；旧版每个 token 一行，长面试能把 events 表撑到
        几万行。重连靠快照恢复，不依赖历史增量，因此清理是安全的。
        """
        with self.lock, self.db:
            cursor = self.db.execute(
                "DELETE FROM events WHERE session_id=? AND seq NOT IN "
                "(SELECT seq FROM events WHERE session_id=? ORDER BY seq DESC LIMIT ?)",
                (session_id, session_id, keep))
            return cursor.rowcount

    def prune_all_events(self, keep=200):
        """启动时收敛历史膨胀：每场只保留最近 keep 条事件。

        所有场次共用一个事务，避免启动时每场单独提交一次。
        """
        with self.lock, self.db:
            session_ids = [row[0] for row in self.db.execute("SELECT id FROM sessions")]
            removed = 0
            for session_id in session_ids:
                cursor = self.db.execute(
                    "DELETE FROM events WHERE session_id=? AND seq NOT IN "
                    "(SELECT seq FROM events WHERE session_id=? ORDER BY seq DESC LIMIT ?)",
                    (session_id, session_id, keep))
                removed += cursor.rowcount
            return removed

    def close(self):
        self.db.close()