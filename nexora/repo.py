"""Tenant-scoped data access. EVERY function takes the acting user and derives tenant_id from it;
callers can never pass a tenant id, so a query without tenant scoping cannot be written by accident."""
from . import rbac
from .auth import audit, AuthError
from .db import now

def _need(user, module, action):
    if not rbac.can(user, module, action): raise AuthError("Forbidden", 403)

def _tid(user): return user["tenant_id"]

def create_client(conn, user, name, email, company=""):
    _need(user, "clients", "create")
    email = email.strip().lower()
    ex = conn.execute("SELECT id FROM clients WHERE tenant_id=? AND email=?", (_tid(user), email)).fetchone()
    if ex: return ex["id"], False                       # no duplicate client records
    cur = conn.execute("INSERT INTO clients(tenant_id,name,email,company,created_at) VALUES(?,?,?,?,?)", (_tid(user), name, email, company, now()))
    audit(conn, _tid(user), user["id"], "client.create", "client", cur.lastrowid); conn.commit()
    return cur.lastrowid, True

def list_clients(conn, user):
    _need(user, "clients", "view")
    return [dict(r) for r in conn.execute("SELECT id,name,email,company FROM clients WHERE tenant_id=? ORDER BY id", (_tid(user),))]

def create_lead(conn, user, name, email, **kw):
    _need(user, "crm", "create")
    cur = conn.execute("INSERT INTO leads(tenant_id,name,email,company,service,budget,message,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (_tid(user), name, email.strip().lower(), kw.get("company",""), kw.get("service",""), kw.get("budget",""), kw.get("message",""), now()))
    audit(conn, _tid(user), user["id"], "lead.create", "lead", cur.lastrowid); conn.commit(); return cur.lastrowid

def list_leads(conn, user):
    _need(user, "crm", "view")
    return [dict(r) for r in conn.execute("SELECT * FROM leads WHERE tenant_id=? ORDER BY id", (_tid(user),))]

def convert_lead(conn, user, lead_id):
    _need(user, "crm", "edit"); _need(user, "clients", "create")
    l = conn.execute("SELECT * FROM leads WHERE id=? AND tenant_id=?", (lead_id, _tid(user))).fetchone()
    if not l: raise AuthError("Not found", 404)
    cid, created = create_client(conn, user, l["name"], l["email"], l["company"])
    conn.execute("UPDATE leads SET status='Won', converted_client_id=? WHERE id=? AND tenant_id=?", (cid, lead_id, _tid(user)))
    audit(conn, _tid(user), user["id"], "lead.convert", "lead", lead_id, f"client={cid} created={created}"); conn.commit()
    return cid, created

def create_project(conn, user, client_id, title, **kw):
    _need(user, "projects", "create")
    if not conn.execute("SELECT 1 FROM clients WHERE id=? AND tenant_id=?", (client_id, _tid(user))).fetchone():
        raise AuthError("Client not found", 404)
    cur = conn.execute("INSERT INTO projects(tenant_id,client_id,title,service,summary,due_date,budget,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (_tid(user), client_id, title, kw.get("service",""), kw.get("summary",""), kw.get("due_date",""), kw.get("budget",""), now()))
    audit(conn, _tid(user), user["id"], "project.create", "project", cur.lastrowid); conn.commit(); return cur.lastrowid

def list_projects(conn, user):
    if user["role"] == "client":
        rows = conn.execute("SELECT * FROM projects WHERE tenant_id=? AND client_id=? ORDER BY id", (_tid(user), user["client_id"]))
    else:
        _need(user, "projects", "view")
        if user["role"] in rbac.PROJECT_SCOPED_ROLES:
            rows = conn.execute("SELECT p.* FROM projects p JOIN project_members m ON m.project_id=p.id AND m.user_id=? WHERE p.tenant_id=? ORDER BY p.id", (user["id"], _tid(user)))
        else:
            rows = conn.execute("SELECT * FROM projects WHERE tenant_id=? ORDER BY id", (_tid(user),))
    return [dict(r) for r in rows]

def get_project(conn, user, project_id):
    p = conn.execute("SELECT * FROM projects WHERE id=? AND tenant_id=?", (project_id, _tid(user))).fetchone()
    if not p or not rbac.can_project(conn, user, project_id, "view"): raise AuthError("Not found", 404)  # 404 hides existence
    return dict(p)

def assign_member(conn, user, project_id, member_user_id, access="view"):
    _need(user, "projects", "assign")
    ok = conn.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?", (project_id, _tid(user))).fetchone() and \
         conn.execute("SELECT 1 FROM users WHERE id=? AND tenant_id=? AND role!='client'", (member_user_id, _tid(user))).fetchone()
    if not ok: raise AuthError("Not found", 404)
    conn.execute("INSERT OR REPLACE INTO project_members(project_id,user_id,tenant_id,access) VALUES(?,?,?,?)", (project_id, member_user_id, _tid(user), access))
    audit(conn, _tid(user), user["id"], "project.assign", "project", project_id, f"user={member_user_id} access={access}"); conn.commit()

def create_task(conn, user, project_id, title, **kw):
    p = conn.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=?", (project_id, _tid(user))).fetchone()
    if not p or not rbac.can_project(conn, user, project_id, "view"): raise AuthError("Not found", 404)
    if not rbac.can_project(conn, user, project_id, "edit", module="tasks") or not rbac.can(user, "tasks", "create"):
        raise AuthError("Forbidden", 403)
    cur = conn.execute("INSERT INTO tasks(tenant_id,project_id,title,description,priority,due_date,created_at) VALUES(?,?,?,?,?,?,?)",
        (_tid(user), project_id, title, kw.get("description",""), kw.get("priority","Normal"), kw.get("due_date",""), now()))
    audit(conn, _tid(user), user["id"], "task.create", "task", cur.lastrowid); conn.commit(); return cur.lastrowid

def list_tasks(conn, user, project_id):
    get_project(conn, user, project_id)
    _need(user, "tasks", "view") if user["role"] != "client" else None
    return [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE tenant_id=? AND project_id=? ORDER BY id", (_tid(user), project_id))]

def list_audit(conn, user):
    _need(user, "audit", "view")
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log WHERE tenant_id=? ORDER BY id DESC LIMIT 200", (_tid(user),))]

def create_user(conn, user, email, name, role, password):
    _need(user, "team", "create")
    from . import security
    if role not in rbac.ROLE_DEFAULTS or (role == "owner" and user["role"] != "owner"): raise AuthError("Invalid role", 400)
    if len(password) < 12: raise AuthError("Password must be at least 12 characters", 400)
    cur = conn.execute("INSERT INTO users(tenant_id,email,name,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
        (_tid(user), email.strip().lower(), name, security.hash_password(password), role, now()))
    audit(conn, _tid(user), user["id"], "user.create", "user", cur.lastrowid, role); conn.commit(); return cur.lastrowid

def set_user_status(conn, user, target_id, status):
    _need(user, "team", "edit")
    if status not in ("active", "suspended"): raise AuthError("Invalid status", 400)
    r = conn.execute("UPDATE users SET status=? WHERE id=? AND tenant_id=?", (status, target_id, _tid(user)))
    if not r.rowcount: raise AuthError("Not found", 404)
    if status == "suspended": conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (target_id,))
    audit(conn, _tid(user), user["id"], "user." + status, "user", target_id); conn.commit()
