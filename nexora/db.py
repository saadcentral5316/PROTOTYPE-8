"""SQLite connection + versioned migration runner (with automatic pre-migration backup)."""
import os, re, shutil, sqlite3
from datetime import datetime, timezone

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect(path):
    c = sqlite3.connect(path, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c

def pending_migrations(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    files = sorted(f for f in os.listdir(MIGRATIONS_DIR) if re.match(r"^\d{4}_.+\.sql$", f))
    return [f for f in files if f not in done]

def migrate(path, backup_dir=None):
    """Apply pending migrations. Backs up an existing DB file first. Returns applied list."""
    existed = os.path.exists(path) and os.path.getsize(path) > 0
    conn = connect(path)
    todo = pending_migrations(conn)
    if todo and existed:
        backup_dir = backup_dir or os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        conn.commit()
        dest = os.path.join(backup_dir, f"{os.path.basename(path)}.pre-migrate-{stamp}")
        src = sqlite3.connect(path); dst = sqlite3.connect(dest)
        src.backup(dst); dst.close(); src.close()
    for f in todo:
        with open(os.path.join(MIGRATIONS_DIR, f), encoding="utf-8") as fh: sql = fh.read()
        try:
            conn.executescript("BEGIN;" + sql + ";")
            conn.execute("INSERT INTO schema_migrations VALUES(?,?)", (f, now()))
            conn.commit()
        except Exception:
            conn.rollback(); raise
    conn.close()
    return todo
