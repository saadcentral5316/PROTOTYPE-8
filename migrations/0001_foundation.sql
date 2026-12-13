CREATE TABLE tenants(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL);
CREATE TABLE users(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 email TEXT NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL,
 role TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
 client_id INTEGER, totp_secret TEXT, totp_enabled INTEGER NOT NULL DEFAULT 0,
 permissions_json TEXT, created_at TEXT NOT NULL, last_login TEXT,
 UNIQUE(tenant_id,email));
CREATE INDEX idx_users_tenant ON users(tenant_id);
CREATE TABLE sessions(
 id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 tenant_id TEXT NOT NULL, csrf TEXT NOT NULL, created_at TEXT NOT NULL,
 expires_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, ip TEXT, ua TEXT);
CREATE INDEX idx_sessions_user ON sessions(user_id);
CREATE TABLE login_attempts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT, email TEXT NOT NULL,
 ip TEXT, success INTEGER NOT NULL, at TEXT NOT NULL);
CREATE INDEX idx_attempts ON login_attempts(email,at);
CREATE TABLE audit_log(
 id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT, actor_user_id INTEGER,
 action TEXT NOT NULL, entity TEXT, entity_id TEXT, details TEXT, at TEXT NOT NULL);
CREATE INDEX idx_audit_tenant ON audit_log(tenant_id,at);
CREATE TABLE clients(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 name TEXT NOT NULL, email TEXT NOT NULL, company TEXT DEFAULT '',
 created_at TEXT NOT NULL, legacy_id INTEGER, UNIQUE(tenant_id,email));
CREATE TABLE projects(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 client_id INTEGER NOT NULL REFERENCES clients(id),
 title TEXT NOT NULL, service TEXT DEFAULT '', summary TEXT DEFAULT '',
 status TEXT NOT NULL DEFAULT 'Planning', progress INTEGER NOT NULL DEFAULT 0,
 due_date TEXT DEFAULT '', budget TEXT DEFAULT '', created_at TEXT NOT NULL, legacy_id INTEGER);
CREATE INDEX idx_projects_tenant ON projects(tenant_id,client_id);
CREATE TABLE project_members(
 project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 tenant_id TEXT NOT NULL, access TEXT NOT NULL DEFAULT 'view',
 PRIMARY KEY(project_id,user_id));
CREATE TABLE leads(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 name TEXT NOT NULL, email TEXT NOT NULL, company TEXT DEFAULT '', service TEXT DEFAULT '',
 budget TEXT DEFAULT '', message TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'New',
 assigned_to INTEGER, converted_client_id INTEGER, created_at TEXT NOT NULL, legacy_id INTEGER);
CREATE INDEX idx_leads_tenant ON leads(tenant_id,status);
CREATE TABLE tasks(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 title TEXT NOT NULL, description TEXT DEFAULT '', assignee_user_id INTEGER,
 priority TEXT NOT NULL DEFAULT 'Normal', status TEXT NOT NULL DEFAULT 'To do',
 due_date TEXT DEFAULT '', created_at TEXT NOT NULL, legacy_id INTEGER);
CREATE INDEX idx_tasks_project ON tasks(tenant_id,project_id);
CREATE TABLE invoices(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
 client_id INTEGER NOT NULL REFERENCES clients(id), project_id INTEGER,
 number TEXT NOT NULL, description TEXT NOT NULL, amount_minor INTEGER NOT NULL,
 currency TEXT NOT NULL DEFAULT 'INR', due_date TEXT DEFAULT '',
 status TEXT NOT NULL DEFAULT 'Draft', created_at TEXT NOT NULL, legacy_id INTEGER,
 UNIQUE(tenant_id,number));
