import os, sys, tempfile, uuid, importlib
from nexora import db, security
from nexora.db import now

def fresh_db():
    d = tempfile.mkdtemp(); p = os.path.join(d, "t.db"); db.migrate(p); return p

def make_tenant(conn, slug, owner_email="owner@x.com", pw="correct-horse-battery"):
    tid = str(uuid.uuid4())
    conn.execute("INSERT INTO tenants VALUES(?,?,?, 'active', ?)", (tid, slug.title(), slug, now()))
    conn.execute("INSERT INTO users(tenant_id,email,name,password_hash,role,created_at) VALUES(?,?,?,?, 'owner', ?)",
                 (tid, owner_email, "Owner", security.hash_password(pw), now()))
    conn.commit(); return tid

def user(conn, tid, email):
    return conn.execute("SELECT * FROM users WHERE tenant_id=? AND email=?", (tid, email)).fetchone()

def legacy_db(tmp):
    """Build a REAL v4.1 database using the shipped v4.1 server.py schema code, then add sample rows."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "legacy_v4_1"))
    from pathlib import Path
    server = importlib.import_module("server"); server.DB = Path(tmp) / "nexora.db"
    c = server.db()
    t = "2026-01-01T00:00:00+00:00"
    c.execute("INSERT INTO clients(name,email,password_hash,created_at) VALUES('Acme','acme@c.com',?,?)", (server.hash_password("legacy-client-pass-1"), t))
    c.execute("INSERT INTO clients(name,email,password_hash,created_at) VALUES('Beta','beta@c.com',?,?)", (server.hash_password("legacy-client-pass-2"), t))
    c.execute("INSERT INTO employees(name,email,password_hash,role,status,permissions_json,created_at) VALUES('Dev One','dev@a.com',?, 'Developer','Active','[]',?)", (server.hash_password("legacy-dev-pass-123"), t))
    c.execute("INSERT INTO projects(client_id,title,created_at) VALUES(1,'Site',?)", (t,))
    c.execute("INSERT INTO projects(client_id,title,created_at) VALUES(2,'App',?)", (t,))
    c.execute("INSERT INTO tasks(project_id,title,assignee,created_at) VALUES(1,'Build','Dev One',?)", (t,))
    c.execute("INSERT INTO leads(name,email,message,created_at) VALUES('Lee','lee@l.com','hi',?)", (t,))
    c.execute("INSERT INTO invoices(client_id,project_id,invoice_number,description,amount,created_at) VALUES(1,1,'INV-1','Deposit',1234.56,?)", (t,))
    c.commit(); c.close(); return str(server.DB)
