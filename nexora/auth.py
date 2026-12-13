"""Login (rate limited), sessions, CSRF tokens, 2FA, audit helper."""
from datetime import datetime, timedelta, timezone
from . import security
from .db import now

MAX_FAILS, WINDOW_MIN, SESSION_HOURS = 5, 15, 8

class AuthError(Exception):
    def __init__(self, msg, status=401): super().__init__(msg); self.status = status

def audit(conn, tenant_id, actor, action, entity=None, entity_id=None, details=""):
    conn.execute("INSERT INTO audit_log(tenant_id,actor_user_id,action,entity,entity_id,details,at) VALUES(?,?,?,?,?,?,?)",
                 (tenant_id, actor, action, entity, None if entity_id is None else str(entity_id), details, now()))

def _recent_fails(conn, tenant_id, email):
    since = (datetime.now(timezone.utc) - timedelta(minutes=WINDOW_MIN)).isoformat(timespec="seconds")
    return conn.execute("SELECT COUNT(*) FROM login_attempts WHERE tenant_id=? AND email=? AND success=0 AND at>=?",
                        (tenant_id, email, since)).fetchone()[0]

def login(conn, tenant_slug, email, password, totp=None, ip="", ua=""):
    email = (email or "").strip().lower()
    t = conn.execute("SELECT * FROM tenants WHERE slug=?", (tenant_slug,)).fetchone()
    if not t or t["status"] != "active": raise AuthError("Invalid credentials")
    if _recent_fails(conn, t["id"], email) >= MAX_FAILS:
        raise AuthError("Too many failed attempts. Try again later.", 429)
    u = conn.execute("SELECT * FROM users WHERE tenant_id=? AND email=?", (t["id"], email)).fetchone()
    ok = False; rehash = False
    if u:
        ok, rehash = security.verify_password(password or "", u["password_hash"])
    else:
        security.verify_password(password or "", "scrypt$" + "00"*16 + "$" + "00"*32)  # constant-ish timing
    if ok and u["status"] != "active": ok = False
    if ok and u["totp_enabled"]:
        if not totp: 
            raise AuthError("Two-factor code required", 401)   # not counted as a failure
        if not security.verify_totp(u["totp_secret"], totp): ok = False
    conn.execute("INSERT INTO login_attempts(tenant_id,email,ip,success,at) VALUES(?,?,?,?,?)", (t["id"], email, ip, int(ok), now()))
    if not ok:
        audit(conn, t["id"], u["id"] if u else None, "login.failed", "user", u["id"] if u else None)
        conn.commit(); raise AuthError("Invalid credentials")
    if rehash:
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (security.hash_password(password), u["id"]))
    token, csrf = security.new_token(), security.new_token()
    exp = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO sessions(id,user_id,tenant_id,csrf,created_at,expires_at,ip,ua) VALUES(?,?,?,?,?,?,?,?)",
                 (security.token_hash(token), u["id"], t["id"], csrf, now(), exp, ip, ua[:200]))
    conn.execute("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
    audit(conn, t["id"], u["id"], "login.success", "user", u["id"])
    conn.commit()
    return token, csrf, u

def session_user(conn, token):
    if not token: return None, None
    s = conn.execute("SELECT * FROM sessions WHERE id=? AND revoked=0 AND expires_at>?", (security.token_hash(token), now())).fetchone()
    if not s: return None, None
    u = conn.execute("SELECT * FROM users WHERE id=? AND tenant_id=? AND status='active'", (s["user_id"], s["tenant_id"])).fetchone()
    return (u, s) if u else (None, None)

def logout(conn, token):
    conn.execute("UPDATE sessions SET revoked=1 WHERE id=?", (security.token_hash(token),)); conn.commit()

def revoke_all(conn, user_id):
    conn.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,)); conn.commit()

def change_password(conn, user, old, new):
    if len(new or "") < 12: raise AuthError("Password must be at least 12 characters", 400)
    if not security.verify_password(old or "", user["password_hash"])[0]: raise AuthError("Current password incorrect", 403)
    conn.execute("UPDATE users SET password_hash=? WHERE id=?", (security.hash_password(new), user["id"]))
    revoke_all(conn, user["id"]); audit(conn, user["tenant_id"], user["id"], "password.changed", "user", user["id"]); conn.commit()

def totp_begin(conn, user):
    secret = security.new_totp_secret()
    conn.execute("UPDATE users SET totp_secret=?, totp_enabled=0 WHERE id=?", (secret, user["id"])); conn.commit()
    return secret, security.totp_uri(secret, user["email"])

def totp_confirm(conn, user, code):
    u = conn.execute("SELECT totp_secret FROM users WHERE id=?", (user["id"],)).fetchone()
    if not u["totp_secret"] or not security.verify_totp(u["totp_secret"], code): raise AuthError("Invalid code", 400)
    conn.execute("UPDATE users SET totp_enabled=1 WHERE id=?", (user["id"],))
    audit(conn, user["tenant_id"], user["id"], "2fa.enabled", "user", user["id"]); conn.commit()
