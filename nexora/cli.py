"""python -m nexora.cli <command>   (migrate | import-legacy | create-tenant | backup | restore)"""
import argparse, getpass, os, shutil, sqlite3, sys, uuid
from datetime import datetime, timezone
from . import db, security
from .importer import import_legacy

def main(argv=None):
    ap = argparse.ArgumentParser(prog="nexora"); ap.add_argument("--db", default=os.environ.get("NEXORA_DB", "nexora5.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    il = sub.add_parser("import-legacy"); il.add_argument("legacy_db"); il.add_argument("--name", required=True); il.add_argument("--slug", required=True); il.add_argument("--owner-email", required=True)
    ct = sub.add_parser("create-tenant"); ct.add_argument("--name", required=True); ct.add_argument("--slug", required=True); ct.add_argument("--owner-email", required=True)
    bk = sub.add_parser("backup"); bk.add_argument("--out", default="backups")
    rs = sub.add_parser("restore"); rs.add_argument("backup_file")
    a = ap.parse_args(argv)
    if a.cmd == "migrate": print("applied:", db.migrate(a.db) or "nothing pending")
    elif a.cmd == "import-legacy":
        _, counts = import_legacy(a.legacy_db, a.db, a.name, a.slug, a.owner_email, getpass.getpass("Owner password (12+ chars): ")); print("imported:", counts)
    elif a.cmd == "create-tenant":
        db.migrate(a.db); c = db.connect(a.db); tid = str(uuid.uuid4())
        c.execute("INSERT INTO tenants VALUES(?,?,?, 'active', ?)", (tid, a.name, a.slug, db.now()))
        c.execute("INSERT INTO users(tenant_id,email,name,password_hash,role,created_at) VALUES(?,?,?,?, 'owner', ?)",
                  (tid, a.owner_email.lower(), "Owner", security.hash_password(getpass.getpass("Owner password (12+ chars): ")), db.now())); c.commit(); print("created", a.slug)
    elif a.cmd == "backup":
        os.makedirs(a.out, exist_ok=True); dest = os.path.join(a.out, "nexora5-%s.db" % datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        s = sqlite3.connect(a.db); d = sqlite3.connect(dest); s.backup(d); d.close(); s.close(); print("backup:", dest)
    elif a.cmd == "restore":
        chk = sqlite3.connect(a.backup_file); ok = chk.execute("PRAGMA integrity_check").fetchone()[0]; chk.close()
        if ok != "ok": sys.exit("backup failed integrity check")
        if os.path.exists(a.db): shutil.copy2(a.db, a.db + ".before-restore")
        shutil.copy2(a.backup_file, a.db); print("restored (previous DB kept as %s.before-restore)" % a.db)
if __name__ == "__main__": main()
