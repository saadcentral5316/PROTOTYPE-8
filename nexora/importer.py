"""Import a v4.1 SQLite database into a new tenant. Read-only on the source; source is copied to a backup first."""
import os, shutil, sqlite3, uuid
from datetime import datetime, timezone
from . import security
from .db import connect, migrate, now

ROLE_MAP = {"project manager": "project_manager", "developer": "developer", "designer": "designer",
            "sales": "sales", "accountant": "accountant", "support": "support"}

def import_legacy(legacy_path, target_path, tenant_name, tenant_slug, owner_email, owner_password):
    if len(owner_password) < 12: raise ValueError("owner password must be at least 12 characters")
    bdir = os.path.join(os.path.dirname(os.path.abspath(target_path)), "backups"); os.makedirs(bdir, exist_ok=True)
    shutil.copy2(legacy_path, os.path.join(bdir, "legacy-%s.db" % datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
    migrate(target_path)
    src = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(legacy_path), uri=True); src.row_factory = sqlite3.Row
    dst = connect(target_path)
    if dst.execute("SELECT 1 FROM tenants WHERE slug=?", (tenant_slug,)).fetchone():
        raise ValueError("tenant slug already exists; refusing to import twice")
    tid = str(uuid.uuid4()); counts = {}
    def has(t): return bool(src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())
    try:
        dst.execute("BEGIN")
        dst.execute("INSERT INTO tenants VALUES(?,?,?, 'active', ?)", (tid, tenant_name, tenant_slug, now()))
        dst.execute("INSERT INTO users(tenant_id,email,name,password_hash,role,created_at) VALUES(?,?,?,?,'owner',?)",
                    (tid, owner_email.lower(), "Owner", security.hash_password(owner_password), now()))
        cmap, pmap, umap = {}, {}, {}
        if has("clients"):
            for r in src.execute("SELECT * FROM clients"):
                cur = dst.execute("INSERT INTO clients(tenant_id,name,email,created_at,legacy_id) VALUES(?,?,?,?,?)", (tid, r["name"], r["email"].lower(), r["created_at"], r["id"]))
                cmap[r["id"]] = cur.lastrowid
                dst.execute("INSERT OR IGNORE INTO users(tenant_id,email,name,password_hash,role,client_id,created_at) VALUES(?,?,?,?,'client',?,?)",
                            (tid, r["email"].lower(), r["name"], r["password_hash"], cur.lastrowid, r["created_at"]))  # legacy hash still verifies; upgraded on next login
            counts["clients"] = len(cmap)
        if has("employees"):
            n = 0
            for r in src.execute("SELECT * FROM employees"):
                role = ROLE_MAP.get((r["role"] or "").lower(), "support")
                cur = dst.execute("INSERT OR IGNORE INTO users(tenant_id,email,name,password_hash,role,status,created_at) VALUES(?,?,?,?,?,?,?)",
                    (tid, r["email"].lower(), r["name"], r["password_hash"], role, "active" if r["status"] == "Active" else "suspended", r["created_at"]))
                if cur.rowcount: umap[r["name"].lower()] = cur.lastrowid; n += 1
            counts["employees"] = n
        if has("projects"):
            for r in src.execute("SELECT * FROM projects"):
                if r["client_id"] not in cmap: continue
                cur = dst.execute("INSERT INTO projects(tenant_id,client_id,title,service,summary,status,progress,due_date,budget,created_at,legacy_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, cmap[r["client_id"]], r["title"], r["service"], r["summary"], r["status"], r["progress"], r["due_date"], r["budget"], r["created_at"], r["id"]))
                pmap[r["id"]] = cur.lastrowid
            counts["projects"] = len(pmap)
        if has("leads"):
            n = 0
            for r in src.execute("SELECT * FROM leads"):
                dst.execute("INSERT INTO leads(tenant_id,name,email,company,service,budget,message,status,created_at,legacy_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (tid, r["name"], r["email"], r["company"], r["service"], r["budget"], r["message"], r["status"], r["created_at"], r["id"])); n += 1
            counts["leads"] = n
        if has("tasks"):
            n = 0
            for r in src.execute("SELECT * FROM tasks"):
                if r["project_id"] not in pmap: continue
                dst.execute("INSERT INTO tasks(tenant_id,project_id,title,description,assignee_user_id,priority,status,due_date,created_at,legacy_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (tid, pmap[r["project_id"]], r["title"], r["description"], umap.get((r["assignee"] or "").lower()), r["priority"], r["status"], r["due_date"], r["created_at"], r["id"])); n += 1
            counts["tasks"] = n
        if has("invoices"):
            n = 0
            for r in src.execute("SELECT * FROM invoices"):
                if r["client_id"] not in cmap: continue
                dst.execute("INSERT INTO invoices(tenant_id,client_id,project_id,number,description,amount_minor,currency,due_date,status,created_at,legacy_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, cmap[r["client_id"]], pmap.get(r["project_id"]), r["invoice_number"], r["description"], round(r["amount"] * 100), r["currency"], r["due_date"], r["status"], r["created_at"], r["id"])); n += 1
            counts["invoices"] = n
        dst.execute("INSERT INTO audit_log(tenant_id,action,entity,details,at) VALUES(?, 'legacy.import','tenant',?,?)", (tid, str(counts), now()))
        dst.commit()
    except Exception:
        dst.rollback(); raise
    finally:
        src.close()
    dst.close()
    return tid, counts
