"""Permission matrix. Module-level (role defaults + per-user overrides) and project-level (membership)."""
import json

ACTIONS = ("view", "create", "edit", "delete", "approve", "export", "assign", "settings")
MODULES = ("dashboard", "crm", "clients", "projects", "tasks", "finance", "files", "team", "audit", "settings")
ALL = {m: set(ACTIONS) for m in MODULES}
def _p(**kw): return {m: set(a) for m, a in kw.items()}
ROLE_DEFAULTS = {
 "owner": ALL,
 "admin": ALL,
 "project_manager": _p(dashboard={"view"}, clients={"view"}, projects={"view","create","edit","assign","approve"},
                       tasks={"view","create","edit","delete","assign"}, files={"view","create"}),
 "developer": _p(dashboard={"view"}, projects={"view"}, tasks={"view","create","edit"}, files={"view","create"}),
 "designer": _p(dashboard={"view"}, projects={"view"}, tasks={"view","create","edit"}, files={"view","create"}),
 "sales": _p(dashboard={"view"}, crm={"view","create","edit","assign","export"}, clients={"view","create","edit"}),
 "accountant": _p(dashboard={"view"}, finance={"view","create","edit","export"}, clients={"view"}, projects={"view"}),
 "support": _p(dashboard={"view"}, clients={"view"}, projects={"view"}, tasks={"view","create"}),
 "client": {},
}
STAFF_ROLES = tuple(r for r in ROLE_DEFAULTS if r != "client")
PROJECT_SCOPED_ROLES = {"project_manager", "developer", "designer", "support"}  # need membership to see a project

def effective(user):
    base = {m: set(a) for m, a in ROLE_DEFAULTS.get(user["role"], {}).items()}
    if user["permissions_json"]:
        for m, acts in json.loads(user["permissions_json"]).items():   # explicit override replaces the role default
            if m in MODULES: base[m] = {a for a in acts if a in ACTIONS}
    return base

def can(user, module, action):
    return action in effective(user).get(module, set())

def can_project(conn, user, project_id, action="view", module="projects"):
    """Project-level check. Caller must already have verified the project belongs to user's tenant."""
    if user["role"] == "client":
        row = conn.execute("SELECT 1 FROM projects WHERE id=? AND tenant_id=? AND client_id=?",
                           (project_id, user["tenant_id"], user["client_id"])).fetchone()
        return bool(row) and action == "view"
    if not can(user, module, action):
        return False
    if user["role"] in PROJECT_SCOPED_ROLES:
        m = conn.execute("SELECT access FROM project_members WHERE project_id=? AND user_id=? AND tenant_id=?",
                         (project_id, user["id"], user["tenant_id"])).fetchone()
        if not m: return False
        return action == "view" or m["access"] == "edit"
    return True
