"""WSGI JSON API (stdlib). Run with `python -m nexora.app` for dev, or any WSGI server (waitress/gunicorn) in production."""
import json, os, re, sys
from http.cookies import SimpleCookie
from . import auth, repo, security
from .auth import AuthError
from .db import connect, migrate

COOKIE = "nx5_session"
STATUS = {200: "200 OK", 201: "201 Created", 400: "400 Bad Request", 401: "401 Unauthorized", 403: "403 Forbidden",
          404: "404 Not Found", 429: "429 Too Many Requests", 500: "500 Internal Server Error"}
HEADERS = [("Content-Type", "application/json"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
           ("Referrer-Policy", "same-origin"), ("Cache-Control", "no-store"),
           ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")]

def make_app(db_path, secure_cookie=True):
    migrate(db_path)
    def app(environ, start):
        conn = connect(db_path)
        try:
            code, body, extra = handle(conn, environ, secure_cookie)
        except AuthError as e:
            code, body, extra = e.status, {"error": str(e)}, []
        except (KeyError, ValueError, TypeError) as e:
            code, body, extra = 400, {"error": "Invalid request"}, []
        except Exception:
            import traceback; traceback.print_exc(file=sys.stderr)
            code, body, extra = 500, {"error": "Internal error"}, []
        finally:
            conn.close()
        out = json.dumps(body).encode()
        start(STATUS[code], HEADERS + extra + [("Content-Length", str(len(out)))])
        return [out]
    return app

def handle(conn, env, secure_cookie):
    method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
    if path == "/health": return 200, {"status": "ok"}, []
    raw = env["wsgi.input"].read(int(env.get("CONTENT_LENGTH") or 0)) if method in ("POST", "PATCH") else b""
    if len(raw) > 1_000_000: raise AuthError("Payload too large", 400)
    data = json.loads(raw or b"{}")
    ck = SimpleCookie(env.get("HTTP_COOKIE", "")); token = ck[COOKIE].value if COOKIE in ck else None
    ip, ua = env.get("REMOTE_ADDR", ""), env.get("HTTP_USER_AGENT", "")

    if path == "/api/auth/login" and method == "POST":
        tok, csrf, u = auth.login(conn, data["tenant"], data["email"], data["password"], data.get("totp"), ip, ua)
        c = f"{COOKIE}={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age={auth.SESSION_HOURS*3600}" + ("; Secure" if secure_cookie else "")
        return 200, {"csrf": csrf, "user": {"id": u["id"], "name": u["name"], "role": u["role"]}}, [("Set-Cookie", c)]

    user, sess = auth.session_user(conn, token)
    if not user: raise AuthError("Not authenticated", 401)
    if method != "GET":   # CSRF: header must match the per-session token
        import hmac
        if not hmac.compare_digest(env.get("HTTP_X_CSRF_TOKEN", ""), sess["csrf"]): raise AuthError("CSRF check failed", 403)

    if path == "/api/auth/logout" and method == "POST":
        auth.logout(conn, token); return 200, {"ok": True}, [("Set-Cookie", f"{COOKIE}=; Max-Age=0; Path=/")]
    if path == "/api/me": return 200, {"id": user["id"], "name": user["name"], "role": user["role"], "tenant_id": user["tenant_id"], "totp": bool(user["totp_enabled"])}, []
    if path == "/api/auth/password" and method == "POST":
        auth.change_password(conn, user, data["old"], data["new"]); return 200, {"ok": True}, []
    if path == "/api/auth/2fa/begin" and method == "POST":
        s, uri = auth.totp_begin(conn, user); return 200, {"secret": s, "uri": uri}, []
    if path == "/api/auth/2fa/confirm" and method == "POST":
        auth.totp_confirm(conn, user, data["code"]); return 200, {"ok": True}, []

    m = re.fullmatch(r"/api/(clients|leads|projects|audit)", path)
    if m and method == "GET":
        return 200, getattr(repo, "list_" + m.group(1))(conn, user), []
    if path == "/api/clients" and method == "POST":
        i, new = repo.create_client(conn, user, data["name"], data["email"], data.get("company", "")); return 201, {"id": i, "created": new}, []
    if path == "/api/leads" and method == "POST":
        return 201, {"id": repo.create_lead(conn, user, data["name"], data["email"], **{k: data.get(k, "") for k in ("company", "service", "budget", "message")})}, []
    if path == "/api/projects" and method == "POST":
        return 201, {"id": repo.create_project(conn, user, int(data["client_id"]), data["title"], **{k: data.get(k, "") for k in ("service", "summary", "due_date", "budget")})}, []
    if (m := re.fullmatch(r"/api/leads/(\d+)/convert", path)) and method == "POST":
        cid, new = repo.convert_lead(conn, user, int(m.group(1))); return 200, {"client_id": cid, "created": new}, []
    if (m := re.fullmatch(r"/api/projects/(\d+)", path)) and method == "GET":
        return 200, repo.get_project(conn, user, int(m.group(1))), []
    if (m := re.fullmatch(r"/api/projects/(\d+)/members", path)) and method == "POST":
        repo.assign_member(conn, user, int(m.group(1)), int(data["user_id"]), data.get("access", "view")); return 200, {"ok": True}, []
    if (m := re.fullmatch(r"/api/projects/(\d+)/tasks", path)):
        pid = int(m.group(1))
        if method == "GET": return 200, repo.list_tasks(conn, user, pid), []
        return 201, {"id": repo.create_task(conn, user, pid, data["title"], priority=data.get("priority", "Normal"), due_date=data.get("due_date", ""))}, []
    if path == "/api/users" and method == "POST":
        return 201, {"id": repo.create_user(conn, user, data["email"], data["name"], data["role"], data["password"])}, []
    if (m := re.fullmatch(r"/api/users/(\d+)/status", path)) and method == "POST":
        repo.set_user_status(conn, user, int(m.group(1)), data["status"]); return 200, {"ok": True}, []
    return 404, {"error": "Not found"}, []

if __name__ == "__main__":
    from wsgiref.simple_server import make_server
    db = os.environ.get("NEXORA_DB", "nexora5.db")
    print("Nexora 5 dev server on http://127.0.0.1:8000 (DB: %s)" % db)
    make_server("127.0.0.1", 8000, make_app(db, secure_cookie=False)).serve_forever()
