import json, os, tempfile, time, unittest, io
from nexora import auth, repo, security, rbac, db
from nexora.auth import AuthError
from nexora.importer import import_legacy
from nexora.app import make_app
from tests.helpers import fresh_db, make_tenant, user, legacy_db

class Security(unittest.TestCase):
    def test_password_roundtrip(self):
        h = security.hash_password("a-long-password")
        self.assertEqual(security.verify_password("a-long-password", h), (True, False))
        self.assertFalse(security.verify_password("wrong", h)[0]); self.assertNotIn("a-long-password", h)
    def test_totp_rfc6238_vector(self):   # RFC 6238 SHA1 test vector, 8 digits at T=59 -> 94287082
        import base64
        sec = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(security.totp_code(sec, at=59, digits=8), "94287082")
        self.assertTrue(security.verify_totp(sec, security.totp_code(sec)))
        self.assertFalse(security.verify_totp(sec, "000000", at=59))
        self.assertFalse(security.verify_totp(sec, security.totp_code(sec, at=59), at=59 + 300))   # outside window

class Auth(unittest.TestCase):
    def setUp(self):
        self.p = fresh_db(); self.c = db.connect(self.p); self.t = make_tenant(self.c, "acme")
    def test_login_and_session(self):
        tok, csrf, u = auth.login(self.c, "acme", "OWNER@x.com", "correct-horse-battery")
        self.assertEqual(auth.session_user(self.c, tok)[0]["id"], u["id"])
        auth.logout(self.c, tok); self.assertEqual(auth.session_user(self.c, tok), (None, None))
    def test_session_expiry(self):
        tok, *_ = auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery")
        self.c.execute("UPDATE sessions SET expires_at='2000-01-01T00:00:00+00:00'"); self.c.commit()
        self.assertEqual(auth.session_user(self.c, tok), (None, None))
    def test_bruteforce_lockout(self):
        for _ in range(auth.MAX_FAILS):
            with self.assertRaises(AuthError): auth.login(self.c, "acme", "owner@x.com", "bad")
        with self.assertRaises(AuthError) as cm: auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery")
        self.assertEqual(cm.exception.status, 429)
    def test_suspended_user_blocked_and_sessions_revoked(self):
        o = user(self.c, self.t, "owner@x.com")
        uid = repo.create_user(self.c, o, "d@x.com", "D", "developer", "developer-pass-123")
        tok, *_ = auth.login(self.c, "acme", "d@x.com", "developer-pass-123")
        repo.set_user_status(self.c, o, uid, "suspended")
        self.assertEqual(auth.session_user(self.c, tok), (None, None))
        with self.assertRaises(AuthError): auth.login(self.c, "acme", "d@x.com", "developer-pass-123")
    def test_two_factor(self):
        o = user(self.c, self.t, "owner@x.com"); secret, _ = auth.totp_begin(self.c, o)
        auth.totp_confirm(self.c, o, security.totp_code(secret))
        with self.assertRaises(AuthError): auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery")
        with self.assertRaises(AuthError): auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery", "000000")
        tok, *_ = auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery", security.totp_code(secret))
        self.assertTrue(tok)
    def test_password_change_revokes_sessions(self):
        tok, _, u = auth.login(self.c, "acme", "owner@x.com", "correct-horse-battery")
        auth.change_password(self.c, u, "correct-horse-battery", "brand-new-password-1")
        self.assertEqual(auth.session_user(self.c, tok), (None, None))

class TenantIsolation(unittest.TestCase):
    def setUp(self):
        self.p = fresh_db(); self.c = db.connect(self.p)
        self.ta = make_tenant(self.c, "a", "o@a.com"); self.tb = make_tenant(self.c, "b", "o@b.com")
        self.oa, self.ob = user(self.c, self.ta, "o@a.com"), user(self.c, self.tb, "o@b.com")
        self.ca, _ = repo.create_client(self.c, self.oa, "ClientA", "c@a.com")
        self.cb, _ = repo.create_client(self.c, self.ob, "ClientB", "c@b.com")
        self.pa = repo.create_project(self.c, self.oa, self.ca, "PA"); self.pb = repo.create_project(self.c, self.ob, self.cb, "PB")
    def test_lists_only_own(self):
        self.assertEqual([x["name"] for x in repo.list_clients(self.c, self.oa)], ["ClientA"])
        self.assertEqual([x["title"] for x in repo.list_projects(self.c, self.ob)], ["PB"])
    def test_cross_tenant_get_is_404(self):
        with self.assertRaises(AuthError) as cm: repo.get_project(self.c, self.oa, self.pb)
        self.assertEqual(cm.exception.status, 404)
    def test_cross_tenant_writes_blocked(self):
        with self.assertRaises(AuthError): repo.create_project(self.c, self.oa, self.cb, "evil")
        with self.assertRaises(AuthError): repo.create_task(self.c, self.oa, self.pb, "evil")
        with self.assertRaises(AuthError): repo.assign_member(self.c, self.oa, self.pb, self.ob["id"])
        with self.assertRaises(AuthError): repo.set_user_status(self.c, self.oa, self.ob["id"], "suspended")
    def test_login_requires_right_workspace(self):
        with self.assertRaises(AuthError): auth.login(self.c, "b", "o@a.com", "correct-horse-battery")
    def test_audit_is_tenant_scoped(self):
        self.assertTrue(all(r["tenant_id"] == self.ta for r in repo.list_audit(self.c, self.oa)))

class Permissions(unittest.TestCase):
    def setUp(self):
        self.p = fresh_db(); self.c = db.connect(self.p); self.t = make_tenant(self.c, "a")
        self.o = user(self.c, self.t, "owner@x.com")
        self.cid, _ = repo.create_client(self.c, self.o, "Cl", "cl@x.com")
        self.p1 = repo.create_project(self.c, self.o, self.cid, "P1"); self.p2 = repo.create_project(self.c, self.o, self.cid, "P2")
        for r, e in (("developer", "dev@x.com"), ("accountant", "acc@x.com"), ("sales", "s@x.com")):
            repo.create_user(self.c, self.o, e, r, r, "password-123456")
        self.dev, self.acc, self.sales = (user(self.c, self.t, e) for e in ("dev@x.com", "acc@x.com", "s@x.com"))
    def test_module_restrictions(self):
        with self.assertRaises(AuthError): repo.list_leads(self.c, self.dev)
        with self.assertRaises(AuthError): repo.list_audit(self.c, self.sales)
        with self.assertRaises(AuthError): repo.create_user(self.c, self.acc, "z@x.com", "z", "support", "password-123456")
        self.assertEqual(repo.list_leads(self.c, self.sales), [])
    def test_project_level_access(self):
        self.assertEqual(repo.list_projects(self.c, self.dev), [])
        with self.assertRaises(AuthError): repo.get_project(self.c, self.dev, self.p1)
        repo.assign_member(self.c, self.o, self.p1, self.dev["id"], "view")
        self.assertEqual([p["title"] for p in repo.list_projects(self.c, self.dev)], ["P1"])
        with self.assertRaises(AuthError): repo.get_project(self.c, self.dev, self.p2)
        with self.assertRaises(AuthError): repo.create_task(self.c, self.dev, self.p1, "t")   # view-only
        repo.assign_member(self.c, self.o, self.p1, self.dev["id"], "edit")
        self.assertTrue(repo.create_task(self.c, self.dev, self.p1, "t"))
    def test_per_user_override(self):
        import json as j
        self.c.execute("UPDATE users SET permissions_json=? WHERE id=?", (j.dumps({"crm": ["view"]}), self.dev["id"])); self.c.commit()
        d = user(self.c, self.t, "dev@x.com"); self.assertEqual(repo.list_leads(self.c, d), [])
        with self.assertRaises(AuthError): repo.create_lead(self.c, d, "x", "x@x.com")
    def test_client_sees_only_own_projects(self):
        c2, _ = repo.create_client(self.c, self.o, "Other", "o@x.com"); p3 = repo.create_project(self.c, self.o, c2, "Other proj")
        self.c.execute("INSERT INTO users(tenant_id,email,name,password_hash,role,client_id,created_at) VALUES(?,?,?,?,?,?,?)",
                       (self.t, "cl@x.com", "Cl", security.hash_password("client-password-1"), "client", self.cid, db.now())); self.c.commit()
        cu = user(self.c, self.t, "cl@x.com")
        self.assertEqual([p["title"] for p in repo.list_projects(self.c, cu)], ["P1", "P2"])
        with self.assertRaises(AuthError): repo.get_project(self.c, cu, p3)
        with self.assertRaises(AuthError): repo.list_clients(self.c, cu)
        with self.assertRaises(AuthError): repo.create_task(self.c, cu, self.p1, "no")

class CRM(unittest.TestCase):
    def test_lead_conversion_no_duplicates(self):
        p = fresh_db(); c = db.connect(p); t = make_tenant(c, "a"); o = user(c, t, "owner@x.com")
        l1 = repo.create_lead(c, o, "Lee", "Lee@L.com"); l2 = repo.create_lead(c, o, "Lee Again", "lee@l.com")
        a, new1 = repo.convert_lead(c, o, l1); b, new2 = repo.convert_lead(c, o, l2)
        self.assertEqual((a, new1, new2), (b, True, False)); self.assertEqual(len(repo.list_clients(c, o)), 1)

class Migrations(unittest.TestCase):
    def test_idempotent_and_backup(self):
        p = fresh_db(); self.assertEqual(db.migrate(p), [])
        c = db.connect(p); t = make_tenant(c, "a"); c.close()
        d = tempfile.mkdtemp(); 
        # simulate a future pending migration to prove backup-before-migrate
        import shutil; extra = os.path.join(db.MIGRATIONS_DIR, "9999_test.sql"); open(extra, "w").write("CREATE TABLE zz(x);"); 
        try:
            self.assertEqual(db.migrate(p, backup_dir=d), ["9999_test.sql"])
            self.assertEqual(len(os.listdir(d)), 1)
            b = db.connect(os.path.join(d, os.listdir(d)[0])); self.assertEqual(b.execute("SELECT COUNT(*) FROM tenants").fetchone()[0], 1)
            self.assertIsNone(b.execute("SELECT name FROM sqlite_master WHERE name='zz'").fetchone())
        finally: os.remove(extra)

class LegacyImport(unittest.TestCase):
    def test_import_real_v41_database(self):
        tmp = tempfile.mkdtemp(); lp = legacy_db(tmp); tp = os.path.join(tmp, "new.db")
        before = os.path.getsize(lp)
        tid, counts = import_legacy(lp, tp, "Nexora", "nexora", "admin@nexora.com", "owner-password-123")
        self.assertEqual(counts, {"clients": 2, "employees": 1, "projects": 2, "leads": 1, "tasks": 1, "invoices": 1})
        c = db.connect(tp)
        self.assertEqual(c.execute("SELECT amount_minor FROM invoices").fetchone()[0], 123456)
        self.assertEqual(c.execute("SELECT assignee_user_id IS NOT NULL FROM tasks").fetchone()[0], 1)
        self.assertTrue(any(f.startswith("legacy-") for f in os.listdir(os.path.join(tmp, "backups"))))
        tok, *_ = auth.login(c, "nexora", "acme@c.com", "legacy-client-pass-1")     # legacy password still works
        self.assertTrue(c.execute("SELECT password_hash FROM users WHERE email='acme@c.com'").fetchone()[0].startswith("scrypt$"))  # upgraded
        auth.login(c, "nexora", "dev@a.com", "legacy-dev-pass-123")
        acme = user(c, tid, "acme@c.com"); self.assertEqual([p["title"] for p in repo.list_projects(c, acme)], ["Site"])
        with self.assertRaises(ValueError): import_legacy(lp, tp, "Nexora", "nexora", "a@b.com", "owner-password-123")   # no double import
        self.assertEqual(os.path.getsize(lp), before)   # source untouched

def call(app, method, path, body=None, cookie="", csrf=""):
    raw = json.dumps(body or {}).encode(); out = {}
    env = {"REQUEST_METHOD": method, "PATH_INFO": path, "wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw)),
           "HTTP_COOKIE": cookie, "HTTP_X_CSRF_TOKEN": csrf, "REMOTE_ADDR": "1.2.3.4"}
    def sr(s, h): out["s"], out["h"] = int(s[:3]), dict(h)
    data = b"".join(app(env, sr)); return out["s"], json.loads(data), out["h"]

class HTTP(unittest.TestCase):
    def setUp(self):
        self.p = fresh_db(); c = db.connect(self.p); make_tenant(c, "acme"); c.close()
        self.app = make_app(self.p)
    def login(self):
        s, b, h = call(self.app, "POST", "/api/auth/login", {"tenant": "acme", "email": "owner@x.com", "password": "correct-horse-battery"})
        self.assertEqual(s, 200); return h["Set-Cookie"].split(";")[0], b["csrf"], h["Set-Cookie"]
    def test_unauthenticated_rejected(self):
        self.assertEqual(call(self.app, "GET", "/api/clients")[0], 401); self.assertEqual(call(self.app, "GET", "/health")[0], 200)
    def test_cookie_flags_and_headers(self):
        _, _, raw = self.login(); self.assertTrue(all(f in raw for f in ("HttpOnly", "SameSite=Strict", "Secure")))
        self.assertEqual(call(self.app, "GET", "/health")[2]["X-Frame-Options"], "DENY")
    def test_csrf_enforced(self):
        ck, csrf, _ = self.login()
        self.assertEqual(call(self.app, "POST", "/api/clients", {"name": "A", "email": "a@a.com"}, ck, "")[0], 403)
        self.assertEqual(call(self.app, "POST", "/api/clients", {"name": "A", "email": "a@a.com"}, ck, "wrong")[0], 403)
        self.assertEqual(call(self.app, "POST", "/api/clients", {"name": "A", "email": "a@a.com"}, ck, csrf)[0], 201)
        self.assertEqual(call(self.app, "GET", "/api/clients", cookie=ck)[1][0]["email"], "a@a.com")
    def test_validation_and_errors_do_not_leak(self):
        ck, csrf, _ = self.login()
        s, b, _ = call(self.app, "POST", "/api/clients", {"name": "A"}, ck, csrf); self.assertEqual((s, b), (400, {"error": "Invalid request"}))
    def test_sql_injection_is_inert(self):
        ck, csrf, _ = self.login()
        evil = "x'); DROP TABLE clients;--"
        self.assertEqual(call(self.app, "POST", "/api/clients", {"name": evil, "email": "e@e.com"}, ck, csrf)[0], 201)
        self.assertEqual(call(self.app, "GET", "/api/clients", cookie=ck)[1][0]["name"], evil)
    def test_cross_tenant_over_http(self):
        c = db.connect(self.p); tb = make_tenant(c, "other", "o@o.com"); ob = user(c, tb, "o@o.com")
        cb, _ = repo.create_client(c, ob, "B", "b@b.com"); pb = repo.create_project(c, ob, cb, "Secret"); c.close()
        ck, csrf, _ = self.login()
        self.assertEqual(call(self.app, "GET", f"/api/projects/{pb}", cookie=ck)[0], 404)

if __name__ == "__main__":
    unittest.main()
