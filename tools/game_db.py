"""SQLite persistence backend for the Whiteout Survival mock server.

One SQLite file (WAL mode) stores:

* ``snapshot``        – the authoritative full game-state JSON (single row)
* ``resource_ledger`` – append-only log of every resource change (before/after)
* ``audit_log``       – important player/system actions with before/after
* ``request_log``     – every handled client protocol request (code + duration)
* ``players``         – player summary row (nickname, power, furnace level, ...)
* ``backups``         – metadata of automatic backup files
* ``meta``            – schema version, JSON mirror mtime, etc.

All writes for one state save happen inside a single ``BEGIN IMMEDIATE``
transaction so the snapshot, the ledger rows and the audit rows are committed
atomically.  Connections are opened on demand and closed right after each
operation, so the database file is never left locked on Windows (temp-dir
cleanup, backups and external tools keep working).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshot (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    data           TEXT NOT NULL,
    updated_ts     INTEGER NOT NULL,
    rev            INTEGER NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS resource_ledger (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      INTEGER NOT NULL,
    uid     INTEGER NOT NULL DEFAULT 0,
    res_id  TEXT NOT NULL,
    delta   INTEGER NOT NULL,
    before  INTEGER NOT NULL,
    after   INTEGER NOT NULL,
    reason  TEXT NOT NULL DEFAULT '',
    ref     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_ledger_ts ON resource_ledger(ts);
CREATE INDEX IF NOT EXISTS idx_ledger_res ON resource_ledger(res_id, ts);
CREATE TABLE IF NOT EXISTS audit_log (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       INTEGER NOT NULL,
    uid      INTEGER NOT NULL DEFAULT 0,
    action   TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'game',
    before   TEXT,
    after    TEXT,
    result   TEXT NOT NULL DEFAULT 'ok',
    detail   TEXT,
    ref      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action, ts);
CREATE TABLE IF NOT EXISTS request_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      INTEGER NOT NULL,
    uid     INTEGER NOT NULL DEFAULT 0,
    conn_id INTEGER NOT NULL DEFAULT 0,
    proto   TEXT NOT NULL,
    session INTEGER,
    code    INTEGER,
    ms      REAL NOT NULL DEFAULT 0,
    ref     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_req_ts ON request_log(ts);
CREATE TABLE IF NOT EXISTS players (
    uid          INTEGER PRIMARY KEY,
    nickname     TEXT,
    power        INTEGER,
    furnace_lv   INTEGER,
    created_ts   INTEGER,
    last_seen_ts INTEGER,
    rev          INTEGER
);
CREATE TABLE IF NOT EXISTS backups (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     INTEGER NOT NULL,
    path   TEXT NOT NULL,
    bytes  INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT ''
);
"""


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    except Exception:  # noqa: BLE001
        return str(value)


class GameDB:
    """Transactional SQLite store (one connection per operation)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._uri = str(self.path)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._uri, timeout=30.0, isolation_level=None,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def close(self):
        """Nothing persistent to close (kept for API compatibility)."""
        return None

    # -- meta --------------------------------------------------------------
    def get_meta(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            finally:
                conn.close()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str):
        with self._lock:
            conn = self._connect()
            try:
                with _Tx(conn):
                    conn.execute(
                        "INSERT INTO meta(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, str(value)),
                    )
            finally:
                conn.close()

    # -- snapshot ----------------------------------------------------------
    def load_snapshot(self) -> tuple[dict, int, int] | None:
        """Return (data, updated_ts, rev) or None when no snapshot exists."""
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT data, updated_ts, rev FROM snapshot WHERE id=1"
                ).fetchone()
            finally:
                conn.close()
        if row is None:
            return None
        try:
            data = json.loads(row["data"])
        except Exception as e:  # noqa: BLE001
            print("[db] snapshot JSON could not be parsed: %r" % (e,), flush=True)
            return None
        if not isinstance(data, dict):
            return None
        return data, int(row["updated_ts"]), int(row["rev"])

    def save_snapshot(self, data: dict, res_changes: list[dict], audits: list[dict],
                      player: dict | None, ref: str, now: int,
                      rev: int | None = None,
                      meta_updates: dict[str, str] | None = None) -> int:
        """Persist snapshot + ledger + audit rows + player row atomically.

        ``res_changes`` items: {res_id, delta, before, after, reason, ref?}
        ``audits`` items:      {action, category?, before?, after?, result?,
                                detail?, ref?, ts?}
        Returns the new revision number.
        """
        uid = int((player or {}).get("uid") or 0)
        snapshot_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            conn = self._connect()
            try:
                with _Tx(conn):
                    cur = conn.execute("SELECT rev FROM snapshot WHERE id=1").fetchone()
                    cur_rev = int(cur["rev"]) if cur else 0
                    new_rev = int(rev) if rev is not None else cur_rev + 1
                    conn.execute(
                        "INSERT INTO snapshot(id, data, updated_ts, rev, schema_version) "
                        "VALUES(1, ?, ?, ?, ?) "
                        "ON CONFLICT(id) DO UPDATE SET data=excluded.data, "
                        "updated_ts=excluded.updated_ts, rev=excluded.rev, "
                        "schema_version=excluded.schema_version",
                        (snapshot_json, int(now), new_rev, SCHEMA_VERSION),
                    )
                    if res_changes:
                        conn.executemany(
                            "INSERT INTO resource_ledger(ts, uid, res_id, delta, before, after, reason, ref) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                            [(int(ch.get("ts") or now), uid, str(ch["res_id"]), int(ch["delta"]),
                              int(ch["before"]), int(ch["after"]), str(ch.get("reason") or ""),
                              str(ch.get("ref") or ref or "")) for ch in res_changes],
                        )
                    if audits:
                        conn.executemany(
                            "INSERT INTO audit_log(ts, uid, action, category, before, after, result, detail, ref) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            [(int(a.get("ts") or now), uid, str(a["action"]),
                              str(a.get("category") or "game"), _dumps(a.get("before")),
                              _dumps(a.get("after")), str(a.get("result") or "ok"),
                              _dumps(a.get("detail")), str(a.get("ref") or ref or ""))
                             for a in audits],
                        )
                    if player:
                        conn.execute(
                            "INSERT INTO players(uid, nickname, power, furnace_lv, created_ts, last_seen_ts, rev) "
                            "VALUES(?, ?, ?, ?, ?, ?, ?) "
                            "ON CONFLICT(uid) DO UPDATE SET nickname=excluded.nickname, power=excluded.power, "
                            "furnace_lv=excluded.furnace_lv, last_seen_ts=excluded.last_seen_ts, rev=excluded.rev",
                            (uid, str(player.get("nickname") or ""), int(player.get("power") or 0),
                             int(player.get("furnace_lv") or 0), int(player.get("created_ts") or now),
                             int(now), new_rev),
                        )
                    for k, v in (meta_updates or {}).items():
                        conn.execute(
                            "INSERT INTO meta(key, value) VALUES(?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                            (k, str(v)),
                        )
            finally:
                conn.close()
        return new_rev

    # -- append-only logs (own transactions) ------------------------------
    def add_audit(self, ts: int, uid: int, action: str, category: str = "game",
                  before: Any = None, after: Any = None, result: str = "ok",
                  detail: Any = None, ref: str = "") -> int:
        with self._lock:
            conn = self._connect()
            try:
                with _Tx(conn):
                    cur = conn.execute(
                        "INSERT INTO audit_log(ts, uid, action, category, before, after, result, detail, ref) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(ts), int(uid), str(action), str(category), _dumps(before), _dumps(after),
                         str(result), _dumps(detail), str(ref or "")),
                    )
                    return int(cur.lastrowid)
            finally:
                conn.close()

    def log_request(self, ts: int, uid: int, conn_id: int, proto: str,
                    session: int | None, code: int | None, ms: float, ref: str = ""):
        with self._lock:
            conn = self._connect()
            try:
                with _Tx(conn):
                    conn.execute(
                        "INSERT INTO request_log(ts, uid, conn_id, proto, session, code, ms, ref) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(ts), int(uid), int(conn_id), str(proto),
                         None if session is None else int(session),
                         None if code is None else int(code), float(ms), str(ref or "")),
                    )
            finally:
                conn.close()

    def log_backup(self, ts: int, path: str, size: int, reason: str = ""):
        with self._lock:
            conn = self._connect()
            try:
                with _Tx(conn):
                    conn.execute(
                        "INSERT INTO backups(ts, path, bytes, reason) VALUES(?, ?, ?, ?)",
                        (int(ts), str(path), int(size), str(reason or "")),
                    )
            finally:
                conn.close()

    # -- queries (tests / admin tooling) -----------------------------------
    def ledger(self, limit: int = 50, res_id: str | None = None) -> list[dict]:
        q = "SELECT * FROM resource_ledger"
        args: list[Any] = []
        if res_id is not None:
            q += " WHERE res_id=?"
            args.append(str(res_id))
        q += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(q, args).fetchall()
            finally:
                conn.close()
        return [dict(r) for r in rows]

    def audit(self, limit: int = 50, action: str | None = None) -> list[dict]:
        q = "SELECT * FROM audit_log"
        args: list[Any] = []
        if action is not None:
            q += " WHERE action=?"
            args.append(str(action))
        q += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(q, args).fetchall()
            finally:
                conn.close()
        return [dict(r) for r in rows]

    def requests(self, limit: int = 50, proto: str | None = None) -> list[dict]:
        q = "SELECT * FROM request_log"
        args: list[Any] = []
        if proto is not None:
            q += " WHERE proto=?"
            args.append(str(proto))
        q += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(q, args).fetchall()
            finally:
                conn.close()
        return [dict(r) for r in rows]

    def player(self, uid: int) -> dict | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM players WHERE uid=?", (int(uid),)).fetchone()
            finally:
                conn.close()
        return dict(row) if row else None

    def stats(self) -> dict:
        out: dict[str, Any] = {"path": str(self.path), "db_bytes": 0, "wal_bytes": 0}
        try:
            if self.path.exists():
                out["db_bytes"] = self.path.stat().st_size
            wal = Path(str(self.path) + "-wal")
            if wal.exists():
                out["wal_bytes"] = wal.stat().st_size
        except OSError:
            pass
        with self._lock:
            conn = self._connect()
            try:
                for table in ("snapshot", "resource_ledger", "audit_log", "request_log",
                              "players", "backups", "meta"):
                    try:
                        out[table] = int(conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0])
                    except sqlite3.Error:
                        out[table] = -1
                row = conn.execute("SELECT rev, updated_ts FROM snapshot WHERE id=1").fetchone()
                if row:
                    out["rev"] = int(row["rev"])
                    out["updated_ts"] = int(row["updated_ts"])
            finally:
                conn.close()
        return out

    # -- backup ------------------------------------------------------------
    def backup_to(self, dest: str | Path) -> int:
        """Consistent online copy of the database using SQLite's backup API."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            src = self._connect()
            try:
                target = sqlite3.connect(str(dest))
                try:
                    src.backup(target)
                finally:
                    target.close()
            finally:
                src.close()
        return dest.stat().st_size if dest.exists() else 0


class _Tx:
    """Context manager: BEGIN IMMEDIATE / COMMIT / ROLLBACK."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._open = False

    def __enter__(self):
        self.conn.execute("BEGIN IMMEDIATE")
        self._open = True
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        if not self._open:
            return False
        if exc_type is None:
            self.conn.execute("COMMIT")
        else:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        self._open = False
        return False


def _cli(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Inspect the mock server SQLite database")
    ap.add_argument("db", nargs="?", default="tools/mock_state.db")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--ledger", type=int, default=0, help="show last N resource ledger rows")
    ap.add_argument("--audit", type=int, default=0, help="show last N audit rows")
    ap.add_argument("--requests", type=int, default=0, help="show last N request rows")
    ap.add_argument("--res", default=None, help="filter ledger by resource id")
    args = ap.parse_args(argv)
    db = GameDB(args.db)
    if args.stats or not (args.ledger or args.audit or args.requests):
        st = db.stats()
        print(json.dumps(st, indent=2, ensure_ascii=False))
    if args.ledger:
        for r in reversed(db.ledger(args.ledger, args.res)):
            print("%(ts)d %(res_id)s %(delta)+d %(before)d->%(after)d %(reason)s %(ref)s" % r)
    if args.audit:
        for r in reversed(db.audit(args.audit)):
            print("%(ts)d [%(category)s] %(action)s %(result)s %(before)s -> %(after)s %(detail)s" % {
                k: ("" if r.get(k) is None else r.get(k)) for k in ("ts", "category", "action", "result", "before", "after", "detail")
            })
    if args.requests:
        for r in reversed(db.requests(args.requests)):
            print("%(ts)d conn%(conn_id)d %(proto)s s=%(session)s code=%(code)s %(ms).1fms" % {
                k: ("" if r.get(k) is None else r.get(k)) for k in ("ts", "conn_id", "proto", "session", "code", "ms")
            })


if __name__ == "__main__":
    _cli()
