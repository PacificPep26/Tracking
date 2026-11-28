"""Hàng đợi offline (SQLite) — dữ liệu không mất khi mất mạng hoặc server tạm dừng."""
import json
import sqlite3
import threading
from pathlib import Path


class LocalStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS shots (id INTEGER PRIMARY KEY, path TEXT, taken_at TEXT,
                                                  app TEXT, title TEXT);
                CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
            """)
            self._db.commit()

    # ---- events ----
    def add_event(self, ev: dict):
        with self._lock:
            self._db.execute("INSERT INTO events(body) VALUES (?)", (json.dumps(ev, ensure_ascii=False),))
            self._db.commit()

    def pending_events(self, limit: int = 500) -> list[tuple[int, dict]]:
        with self._lock:
            rows = self._db.execute("SELECT id, body FROM events ORDER BY id LIMIT ?", (limit,)).fetchall()
        return [(r[0], json.loads(r[1])) for r in rows]

    def delete_events(self, ids: list[int]):
        if not ids:
            return
        with self._lock:
            self._db.execute(f"DELETE FROM events WHERE id IN ({','.join('?' * len(ids))})", ids)
            self._db.commit()

    def trim_events(self, keep: int = 200_000):
        """Giới hạn kích thước hàng đợi nếu mất kết nối quá lâu."""
        with self._lock:
            self._db.execute("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT ?)",
                             (keep,))
            self._db.commit()

    # ---- screenshots ----
    def add_shot(self, path: str, taken_at: str, app: str, title: str):
        with self._lock:
            self._db.execute("INSERT INTO shots(path, taken_at, app, title) VALUES (?,?,?,?)",
                             (path, taken_at, app, title))
            self._db.commit()

    def pending_shots(self, limit: int = 20):
        with self._lock:
            return self._db.execute("SELECT id, path, taken_at, app, title FROM shots ORDER BY id LIMIT ?",
                                    (limit,)).fetchall()

    def delete_shot(self, shot_id: int):
        with self._lock:
            self._db.execute("DELETE FROM shots WHERE id=?", (shot_id,))
            self._db.commit()

    # ---- key/value ----
    def get(self, k: str, default=None):
        with self._lock:
            row = self._db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, k: str, v):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO kv(k, v) VALUES (?,?)", (k, json.dumps(v)))
            self._db.commit()
