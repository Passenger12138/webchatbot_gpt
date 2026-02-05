"""SQLite 持久化：sessions 与 messages 表。若磁盘不可写则回退到内存存储。"""
import os
import sqlite3
from pathlib import Path
from datetime import datetime

# 可通过环境变量 CHAT_DB_PATH 指定路径（如 NFS 环境用 /tmp/chat.db）；否则用项目目录
DB_PATH = Path(os.environ.get("CHAT_DB_PATH", str(Path(__file__).parent / "chat.db")))

# 当 SQLite 报 disk I/O error 时改为 True，使用内存 dict
_use_memory = False
_memory_sessions: list[dict] = []  # [{ id, title, created_at }] 按 created_at 倒序
_memory_messages: dict[str, list[dict]] = {}  # session_id -> [{ role, content, created_at }]
_memory_docs: dict[str, list[dict]] = {}  # session_id -> [{ filename, content }]


def _conn():
    return sqlite3.connect(str(DB_PATH))


def init_db():
    """创建表（若不存在）。若磁盘不可写则切换到内存存储。"""
    global _use_memory
    try:
        conn = _conn()
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, title TEXT, created_at TEXT)"
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS session_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                )"""
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        err = str(e).lower()
        if "disk" in err or "i/o" in err or "readonly" in err or "operationalerror" in err:
            _use_memory = True
            return
        raise


def _switch_to_memory():
    global _use_memory
    _use_memory = True


def ensure_session(session_id: str, title: str) -> None:
    """若会话不存在则插入。"""
    title = (title[:50] if title else "新会话").strip() or "新会话"
    now = datetime.utcnow().isoformat() + "Z"
    if _use_memory:
        if not any(s["id"] == session_id for s in _memory_sessions):
            _memory_sessions.insert(0, {"id": session_id, "title": title, "created_at": now})
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT OR IGNORE INTO sessions (id, title, created_at) VALUES (?, ?, ?)",
                (session_id, title, now),
            )
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        ensure_session(session_id, title)


def add_message(session_id: str, role: str, content: str) -> None:
    now = datetime.utcnow().isoformat() + "Z"
    if _use_memory:
        if session_id not in _memory_messages:
            _memory_messages[session_id] = []
        _memory_messages[session_id].append({"role": role, "content": content, "created_at": now})
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, content, now),
            )
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        add_message(session_id, role, content)


def list_sessions() -> list[dict]:
    """返回所有会话，按创建时间倒序。"""
    if _use_memory:
        return list(_memory_sessions)
    try:
        with _conn() as c:
            c.row_factory = sqlite3.Row
            rows = c.execute(
                "SELECT id, title, created_at FROM sessions ORDER BY created_at DESC"
            ).fetchall()
        return [{"id": r["id"], "title": r["title"], "created_at": r["created_at"]} for r in rows]
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        return list(_memory_sessions)


def get_messages(session_id: str) -> list[dict]:
    """返回该会话的所有消息。"""
    if _use_memory:
        return list(_memory_messages.get(session_id, []))
    try:
        with _conn() as c:
            c.row_factory = sqlite3.Row
            rows = c.execute(
                "SELECT role, content, created_at FROM messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [{"role": r["role"], "content": r["content"], "created_at": r["created_at"]} for r in rows]
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        return list(_memory_messages.get(session_id, []))


def add_session_doc(session_id: str, filename: str, content: str) -> None:
    """将会话关联的文档内容写入。"""
    now = datetime.utcnow().isoformat() + "Z"
    if _use_memory:
        if session_id not in _memory_docs:
            _memory_docs[session_id] = []
        _memory_docs[session_id].append({"filename": filename, "content": content, "created_at": now})
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO session_docs (session_id, filename, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, filename, content, now),
            )
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        add_session_doc(session_id, filename, content)


def get_session_docs(session_id: str) -> list[dict]:
    """返回该会话下所有上传文档的 filename 与 content。"""
    if _use_memory:
        return list(_memory_docs.get(session_id, []))
    try:
        with _conn() as c:
            c.row_factory = sqlite3.Row
            rows = c.execute(
                "SELECT filename, content FROM session_docs WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [{"filename": r["filename"], "content": r["content"]} for r in rows]
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        return list(_memory_docs.get(session_id, []))


def get_session_doc_names(session_id: str) -> list[str]:
    """仅返回该会话下所有文档的文件名列表，用于前端展示。"""
    if _use_memory:
        return [d["filename"] for d in _memory_docs.get(session_id, [])]
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT filename FROM session_docs WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [r[0] for r in rows]
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        return [d["filename"] for d in _memory_docs.get(session_id, [])]


def delete_session_doc(session_id: str, filename: str) -> bool:
    """删除该会话下指定文件名的文档，返回是否删除了记录。"""
    if _use_memory:
        if session_id not in _memory_docs:
            return False
        before = len(_memory_docs[session_id])
        _memory_docs[session_id] = [d for d in _memory_docs[session_id] if d["filename"] != filename]
        return len(_memory_docs[session_id]) < before
    try:
        with _conn() as c:
            cur = c.execute(
                "DELETE FROM session_docs WHERE session_id = ? AND filename = ?",
                (session_id, filename),
            )
            return cur.rowcount > 0
    except (sqlite3.OperationalError, OSError):
        _switch_to_memory()
        return delete_session_doc(session_id, filename)
