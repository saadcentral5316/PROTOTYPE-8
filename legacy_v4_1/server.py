#!/usr/bin/env python3
"""Nexora Studio local agency portal starter. Python standard library only."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime, timezone
import sqlite3, json, os, secrets, hashlib, hmac, time, html, base64, re, math, urllib.request, urllib.error

BASE=Path(__file__).resolve().parent; DB=BASE/'nexora.db'
HOST=os.environ.get('HOST','127.0.0.1'); PORT=int(os.environ.get('PORT','8000'))
ADMIN_PASSWORD=os.environ.get('ADMIN_PASSWORD',''); WHATSAPP=''.join(c for c in os.environ.get('WHATSAPP_NUMBER','') if c.isdigit())
SESSION_SECRET=os.environ.get('SESSION_SECRET') or secrets.token_hex(32); SESSION_TTL=8*60*60
LOGIN_ATTEMPTS={}
AI_REQUESTS={}

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA busy_timeout=5000')
 c.execute("""CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL,company TEXT DEFAULT '',service TEXT DEFAULT '',budget TEXT DEFAULT '',message TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'New',created_at TEXT NOT NULL,ip_hash TEXT DEFAULT '')""")
 c.execute("""CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,created_at TEXT NOT NULL)""")
 c.execute("""CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,client_id INTEGER NOT NULL,title TEXT NOT NULL,service TEXT DEFAULT '',summary TEXT DEFAULT '',status TEXT NOT NULL DEFAULT 'Planning',progress INTEGER NOT NULL DEFAULT 0,due_date TEXT DEFAULT '',budget TEXT DEFAULT '',payment_status TEXT DEFAULT 'Not set',created_at TEXT NOT NULL,FOREIGN KEY(client_id) REFERENCES clients(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS milestones(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'Upcoming',due_date TEXT DEFAULT '',FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,entity_type TEXT NOT NULL,entity_id INTEGER,details TEXT DEFAULT '',created_at TEXT NOT NULL)""")
 # Additive global-agency enquiry fields. Existing lead records remain intact.
 lead_cols={r['name'] for r in c.execute('PRAGMA table_info(leads)').fetchall()}
 for col,decl in [("country", "TEXT DEFAULT ''"),("phone", "TEXT DEFAULT ''"),("preferred_contact", "TEXT DEFAULT 'Email'"),("website_url", "TEXT DEFAULT ''")]: 
  if col not in lead_cols: c.execute(f'ALTER TABLE leads ADD COLUMN {col} {decl}')
 c.execute('CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at)')
 c.execute('CREATE INDEX IF NOT EXISTS idx_projects_client ON projects(client_id)')
 c.execute('CREATE INDEX IF NOT EXISTS idx_updates_project ON updates(project_id,created_at)')
 c.execute("""CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,description TEXT DEFAULT '',assignee TEXT DEFAULT '',priority TEXT NOT NULL DEFAULT 'Normal',status TEXT NOT NULL DEFAULT 'To do',due_date TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)""")
 c.execute("""CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY AUTOINCREMENT,client_id INTEGER NOT NULL,project_id INTEGER,invoice_number TEXT NOT NULL UNIQUE,description TEXT NOT NULL,amount REAL NOT NULL,currency TEXT NOT NULL DEFAULT 'INR',due_date TEXT DEFAULT '',status TEXT NOT NULL DEFAULT 'Draft',notes TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(client_id) REFERENCES clients(id),FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,sender_role TEXT NOT NULL,sender_id INTEGER NOT NULL,body TEXT NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)""")
 c.execute("""CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,title TEXT NOT NULL,description TEXT DEFAULT '',status TEXT NOT NULL DEFAULT 'Pending',client_note TEXT DEFAULT '',created_at TEXT NOT NULL,responded_at TEXT DEFAULT '',FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)""")
 c.execute("""CREATE TABLE IF NOT EXISTS team_members(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,role TEXT NOT NULL DEFAULT 'Team member',status TEXT NOT NULL DEFAULT 'Active',created_at TEXT NOT NULL)""")
 c.execute("""CREATE TABLE IF NOT EXISTS calendar_events(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,starts_at TEXT NOT NULL,ends_at TEXT DEFAULT '',client_id INTEGER,project_id INTEGER,notes TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(client_id) REFERENCES clients(id),FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,category TEXT NOT NULL DEFAULT 'General',amount REAL NOT NULL,currency TEXT NOT NULL DEFAULT 'INR',spent_on TEXT NOT NULL,project_id INTEGER,vendor TEXT DEFAULT '',notes TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute('CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id,status)')
 c.execute('CREATE INDEX IF NOT EXISTS idx_invoices_client ON invoices(client_id,status)')
 c.execute('CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project_id,created_at)')
 c.execute('CREATE INDEX IF NOT EXISTS idx_approvals_project ON approvals(project_id,status)')
 c.execute("""CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY AUTOINCREMENT,client_id INTEGER NOT NULL,project_id INTEGER,quote_number TEXT NOT NULL UNIQUE,title TEXT NOT NULL,items_json TEXT NOT NULL,subtotal REAL NOT NULL,tax_rate REAL NOT NULL DEFAULT 0,total REAL NOT NULL,currency TEXT NOT NULL DEFAULT 'INR',valid_until TEXT DEFAULT '',status TEXT NOT NULL DEFAULT 'Draft',notes TEXT DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(client_id) REFERENCES clients(id),FOREIGN KEY(project_id) REFERENCES projects(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,body TEXT DEFAULT '',kind TEXT NOT NULL DEFAULT 'info',target_role TEXT NOT NULL DEFAULT 'admin',target_id INTEGER,read_at TEXT DEFAULT '',created_at TEXT NOT NULL)""")
 c.execute("""CREATE TABLE IF NOT EXISTS stored_files(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,client_id INTEGER NOT NULL,original_name TEXT NOT NULL,stored_name TEXT NOT NULL,mime_type TEXT NOT NULL,size INTEGER NOT NULL,uploaded_by TEXT NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,FOREIGN KEY(client_id) REFERENCES clients(id))""")
 c.execute("""CREATE TABLE IF NOT EXISTS site_content(content_key TEXT PRIMARY KEY,content_value TEXT NOT NULL,updated_at TEXT NOT NULL)""")
 c.execute('CREATE INDEX IF NOT EXISTS idx_notifications_role ON notifications(target_role,read_at,created_at)')
 c.execute("""CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'Developer',status TEXT NOT NULL DEFAULT 'Active',permissions_json TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,last_login TEXT DEFAULT '')""")
 c.execute('CREATE INDEX IF NOT EXISTS idx_employees_email ON employees(email)')
 # Additive CRM fields: preserve all existing lead records.
 cols={r['name'] for r in c.execute('PRAGMA table_info(leads)').fetchall()}
 if 'follow_up' not in cols: c.execute("ALTER TABLE leads ADD COLUMN follow_up TEXT DEFAULT ''")
 if 'lead_notes' not in cols: c.execute("ALTER TABLE leads ADD COLUMN lead_notes TEXT DEFAULT ''")
 c.commit(); return c

def audit(c,actor,action,entity_type,entity_id=None,details=''):
 c.execute('INSERT INTO audit_log(actor,action,entity_type,entity_id,details,created_at) VALUES(?,?,?,?,?,?)',(actor,action,entity_type,entity_id,str(details)[:500],now()))

def notify(c,title,body='',kind='info',target_role='admin',target_id=None):
 c.execute('INSERT INTO notifications(title,body,kind,target_role,target_id,created_at) VALUES(?,?,?,?,?,?)',(str(title)[:160],str(body)[:500],kind,target_role,target_id,now()))

def b64(s): return base64.urlsafe_b64encode(s.encode()).decode().rstrip('=')
def sign(payload): return hmac.new(SESSION_SECRET.encode(),payload.encode(),hashlib.sha256).hexdigest()
def make_token(role, ident='0'):
 payload=b64(f'{int(time.time())+SESSION_TTL}:{role}:{ident}'); return payload+'.'+sign(payload)
def parse_token(tok):
 try:
  payload,sig=tok.split('.',1)
  if not hmac.compare_digest(sig,sign(payload)): return None
  raw=base64.urlsafe_b64decode(payload+'='*((4-len(payload)%4)%4)).decode(); exp,role,ident=raw.split(':')
  if int(exp)<int(time.time()) or role not in ('admin','client','employee'): return None
  return {'role':role,'id':int(ident)}
 except Exception: return None

def hash_password(pw,salt=None):
 salt=salt or secrets.token_hex(16); digest=hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(salt),240000).hex(); return salt+'$'+digest
def check_password(pw,stored):
 try: salt,digest=stored.split('$',1); return hmac.compare_digest(hash_password(pw,salt).split('$',1)[1],digest)
 except Exception: return False

class Handler(BaseHTTPRequestHandler):
 server_version='NexoraStudio/Prototype6'
 def log_message(self,fmt,*args): print('%s - %s'%(self.address_string(),fmt%args))
 def send_data(self,code,data,ctype='application/json; charset=utf-8',headers=None):
  body=data if isinstance(data,bytes) else (data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode())
  self.send_response(code); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin'); self.send_header('X-Frame-Options','DENY'); self.send_header('Cache-Control','no-store'); self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()'); self.send_header('Cross-Origin-Opener-Policy','same-origin'); self.send_header('Cross-Origin-Resource-Policy','same-origin')
  self.send_header('Content-Security-Policy',"default-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'self'; frame-ancestors 'none'")
  for k,v in (headers or {}).items(): self.send_header(k,v)
  self.end_headers(); self.wfile.write(body)
 def read_json(self,limit=12000):
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n<1 or n>limit: raise ValueError()
   return json.loads(self.rfile.read(n).decode())
  except Exception: raise ValueError('Invalid request body.')
 def auth(self):
  for p in self.headers.get('Cookie','').split(';'):
   if p.strip().startswith('nx_session='): return parse_token(p.strip().split('=',1)[1])
  return None
 def need(self,role):
  a=self.auth()
  if not a: self.send_data(401,{'error':'Please sign in again.'}); return None
  if role=='client':
   if a['role']!='client': self.send_data(403,{'error':'Client access required.'}); return None
   return a
  if a['role']=='admin': return a
  if a['role']!='employee': self.send_data(403,{'error':'Administrator or authorised employee access required.'}); return None
  path=urlparse(self.path).path
  if path.startswith('/api/employees') or path.startswith('/api/team') or path.startswith('/api/export/') or path=='/api/cms':
   self.send_data(403,{'error':'Only the owner can manage accounts, exports and site-wide settings.'}); return None
  module='dashboard'
  rules=[('/api/leads','crm'),('/api/clients','clients'),('/api/projects','projects'),('/api/tasks','tasks'),('/api/invoices','finance'),('/api/expenses','finance'),('/api/quotes','quotes'),('/api/files','files'),('/files/','files'),('/api/assistant','ai'),('/api/calendar','calendar'),('/api/approvals','projects'),('/api/messages','projects'),('/api/notifications','notifications'),('/api/audit','audit')]
  for prefix,perm in rules:
   if path.startswith(prefix): module=perm; break
  with db() as c: row=c.execute('SELECT status,permissions_json FROM employees WHERE id=?',(a['id'],)).fetchone()
  if not row or row['status']!='Active': self.send_data(401,{'error':'Employee account is inactive. Contact the owner.'}); return None
  try: perms=json.loads(row['permissions_json'])
  except Exception: perms=[]
  if module not in perms: self.send_data(403,{'error':'Your account does not have permission for this module.'}); return None
  a['permissions']=perms
  return a
 def cookie(self,role,ident='0'):
  val='nx_session='+make_token(role,str(ident))+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+str(SESSION_TTL)
  if os.environ.get('COOKIE_SECURE')=='1': val+='; Secure'
  return val
 def file(self,name):
  p=BASE/name
  if not p.exists(): return self.send_data(404,{'error':'File missing'})
  return self.send_data(200,p.read_bytes(),'text/html; charset=utf-8')
 def do_GET(self):
  path=urlparse(self.path).path
  if path=='/': return self.file('index.html')
  if path=='/admin': return self.file('admin.html')
  if path=='/portal': return self.file('portal.html')
  if path=='/staff': return self.file('staff.html')
  if path.startswith('/files/'):
   try: fid=int(path.split('/')[2])
   except Exception:return self.send_data(404,{'error':'File not found.'})
   a=self.auth()
   if not a:return self.send_data(401,{'error':'Sign in to access this file.'})
   if a['role']=='employee' and not self.need('admin'): return
   with db() as c: row=c.execute('SELECT * FROM stored_files WHERE id=?',(fid,)).fetchone()
   if not row or (a['role']=='client' and row['client_id']!=a['id']) or a['role'] not in ('admin','client','employee'):return self.send_data(404,{'error':'File not found.'})
   fp=BASE/'private_files'/row['stored_name']
   if not fp.exists():return self.send_data(404,{'error':'Stored file is missing.'})
   return self.send_data(200,fp.read_bytes(),row['mime_type'] or 'application/octet-stream',{'Content-Disposition':"attachment; filename*=UTF-8''"+__import__('urllib.parse').parse.quote(row['original_name'])})
  if path.startswith('/invoice/'):
   try:iid=int(path.split('/')[2])
   except Exception:return self.send_data(404,{'error':'Invoice not found.'})
   a=self.auth()
   if not a:return self.send_data(401,{'error':'Sign in to view this invoice.'})
   with db() as c: row=c.execute('SELECT i.*,cl.name client_name,cl.email client_email,p.title project_title FROM invoices i JOIN clients cl ON cl.id=i.client_id LEFT JOIN projects p ON p.id=i.project_id WHERE i.id=?',(iid,)).fetchone()
   if not row or (a['role']=='client' and row['client_id']!=a['id']) or a['role'] not in ('admin','client'):return self.send_data(404,{'error':'Invoice not found.'})
   x=dict(row); esc=lambda v:html.escape(str(v or ''))
   page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Invoice '''+esc(x['invoice_number'])+''' — Nexora Studio</title><style>body{font:15px/1.6 Arial,sans-serif;color:#201c16;background:#f4f0e8;margin:0;padding:35px}.sheet{max-width:780px;margin:20px auto;background:#fff;padding:48px;box-shadow:0 15px 60px #3322}.top{display:flex;justify-content:space-between;gap:20px}.gold{color:#98713d}table{width:100%;border-collapse:collapse;margin:38px 0}td{padding:15px;border-bottom:1px solid #ddd}td:last-child{text-align:right}.total{font-size:24px;font-weight:bold;text-align:right}.muted{color:#777}button{padding:12px 18px;background:#b9955c;border:0;cursor:pointer}@media print{body{background:#fff;padding:0}.sheet{box-shadow:none;margin:0;max-width:none}button{display:none}}</style><div class="sheet"><div class="top"><div><h1 class="gold">NEXORA STUDIO</h1><p>Digital systems · Design · Engineering</p></div><div><h2>INVOICE</h2><b>'''+esc(x['invoice_number'])+'''</b><p>Issued: '''+esc(x['created_at'])+'''<br>Due: '''+esc(x['due_date'] or 'On agreement')+'''</p><p>Status: '''+esc(x['status'])+'''</p></div></div><hr><h3>Bill to</h3><b>'''+esc(x['client_name'])+'''</b><p>'''+esc(x['client_email'])+'''</p><table><tr><td><b>Description</b><br>'''+esc(x['description'])+'''<br><span class="muted">'''+esc(x['project_title'] or 'Professional services')+'''</span></td><td>'''+esc(x['currency'])+''' '''+format(float(x['amount']),',.2f')+'''</td></tr></table><div class="total">Total: '''+esc(x['currency'])+''' '''+format(float(x['amount']),',.2f')+'''</div><p>'''+esc(x['notes'])+'''</p><p class="muted">This document records the invoice details stored in the Nexora Studio workspace. Payment collection and tax invoice compliance must be configured separately.</p><button onclick="window.print()">Print / Save as PDF</button></div></html>'''
   return self.send_data(200,page,'text/html; charset=utf-8')
  if path=='/api/config': return self.send_data(200,{'whatsapp':WHATSAPP})
  if path=='/api/session':
   a=self.auth(); result={'authenticated':bool(a),'role':a['role'] if a else None}
   if a and a['role']=='client':
    with db() as c: row=c.execute('SELECT name,email FROM clients WHERE id=?',(a['id'],)).fetchone()
    if row: result['client']=dict(row)
    else: result={'authenticated':False}
   if a and a['role']=='employee':
    with db() as c: row=c.execute('SELECT name,email,role,status,permissions_json FROM employees WHERE id=?',(a['id'],)).fetchone()
    if row and row['status']=='Active': result['employee']={'name':row['name'],'email':row['email'],'role':row['role'],'permissions':json.loads(row['permissions_json'])}
    else: result={'authenticated':False}
   return self.send_data(200,result)
  if path=='/api/export/leads.csv':
   if not self.need('admin'): return
   import csv, io
   with db() as c: rows=c.execute('SELECT id,name,email,company,country,phone,preferred_contact,service,budget,message,status,created_at FROM leads ORDER BY id DESC').fetchall()
   out=io.StringIO(); w=csv.writer(out); w.writerow(['id','name','email','company','country','phone','preferred_contact','service','budget','message','status','created_at']); w.writerows([list(x) for x in rows])
   return self.send_data(200,out.getvalue(),'text/csv; charset=utf-8',{'Content-Disposition':'attachment; filename=nexora-leads.csv'})
  if path=='/api/export/backup.sqlite':
   if not self.need('admin'): return
   import tempfile
   target=sqlite3.connect(':memory:')
   with db() as source: source.backup(target)
   payload=target.serialize(); target.close()
   return self.send_data(200,payload,'application/vnd.sqlite3',{'Content-Disposition':'attachment; filename=nexora-backup.sqlite'})
  if path=='/api/site-content':
   with db() as c: rows=c.execute('SELECT content_key,content_value FROM site_content').fetchall()
   return self.send_data(200,{'content':{r['content_key']:r['content_value'] for r in rows}})
  if path=='/api/quotes':
   if not self.need('admin'):return
   with db() as c: rows=c.execute('SELECT q.*,cl.name client_name,p.title project_title FROM quotes q JOIN clients cl ON cl.id=q.client_id LEFT JOIN projects p ON p.id=q.project_id ORDER BY q.id DESC').fetchall()
   return self.send_data(200,{'quotes':[dict(x) for x in rows]})
  if path=='/api/notifications':
   a=self.need('admin')
   if not a:return
   with db() as c:
    if a['role']=='employee': rows=c.execute("SELECT * FROM notifications WHERE target_role='employee' AND target_id=? ORDER BY id DESC LIMIT 100",(a['id'],)).fetchall()
    else: rows=c.execute("SELECT * FROM notifications WHERE target_role='admin' ORDER BY id DESC LIMIT 100").fetchall()
   return self.send_data(200,{'notifications':[dict(x) for x in rows]})
  if path=='/api/files':
   a=self.auth()
   if not a:return self.send_data(401,{'error':'Please sign in again.'})
   with db() as c:
    if a['role']=='admin': rows=c.execute('SELECT f.*,p.title project_title,cl.name client_name FROM stored_files f JOIN projects p ON p.id=f.project_id JOIN clients cl ON cl.id=f.client_id ORDER BY f.id DESC').fetchall()
    elif a['role']=='client': rows=c.execute('SELECT f.*,p.title project_title,cl.name client_name FROM stored_files f JOIN projects p ON p.id=f.project_id JOIN clients cl ON cl.id=f.client_id WHERE f.client_id=? ORDER BY f.id DESC',(a['id'],)).fetchall()
    else:return self.send_data(403,{'error':'Not allowed.'})
   return self.send_data(200,{'files':[dict(x) for x in rows]})
  if path=='/api/assistant/insights':
   if not self.need('admin'):return
   with db() as c:
    pending=c.execute("SELECT COUNT(*) FROM invoices WHERE status IN ('Sent','Overdue')").fetchone()[0]
    newleads=c.execute("SELECT COUNT(*) FROM leads WHERE status='New'").fetchone()[0]
    blocked=c.execute("SELECT COUNT(*) FROM tasks WHERE status='Blocked'").fetchone()[0]
    overdue=c.execute("SELECT COUNT(*) FROM projects WHERE due_date<>'' AND due_date<date('now') AND status<>'Completed'").fetchone()[0]
    unapproved=c.execute("SELECT COUNT(*) FROM approvals WHERE status='Pending'").fetchone()[0]
   insights=[]
   for n,t in [(newleads,'New enquiries need triage.'),(pending,'Invoices are awaiting payment or overdue.'),(blocked,'Tasks are blocked and may need attention.'),(overdue,'Projects have passed their target date.'),(unapproved,'Client approvals are still pending.')]:
    if n: insights.append({'count':n,'text':t})
   if not insights: insights=[{'count':0,'text':'No urgent operational flags were found in the current records.'}]
   return self.send_data(200,{'type':'rule_based_business_insights','insights':insights,'notice':'These are local rule-based summaries, not responses from a generative AI model.'})
  if path=='/api/audit':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT actor,action,entity_type,entity_id,details,created_at FROM audit_log ORDER BY id DESC LIMIT 100').fetchall()
   return self.send_data(200,{'events':[dict(x) for x in rows]})
  if path=='/api/staff/workspace':
   a=self.need('admin')
   if not a:return
   perms=a.get('permissions',[]); out={'permissions':perms}
   with db() as c:
    if 'crm' in perms: out['leads']=[dict(x) for x in c.execute('SELECT id,name,email,company,service,status,created_at FROM leads ORDER BY id DESC LIMIT 100').fetchall()]
    if 'clients' in perms: out['clients']=[dict(x) for x in c.execute('SELECT id,name,email FROM clients ORDER BY id DESC').fetchall()]
    if 'projects' in perms: out['projects']=[dict(x) for x in c.execute('SELECT p.id,p.title,p.status,p.progress,p.due_date,cl.name client_name FROM projects p JOIN clients cl ON cl.id=p.client_id ORDER BY p.id DESC').fetchall()]
    if 'tasks' in perms: out['tasks']=[dict(x) for x in c.execute('SELECT t.id,t.title,t.status,t.priority,t.due_date,p.title project_title FROM tasks t JOIN projects p ON p.id=t.project_id ORDER BY t.id DESC LIMIT 150').fetchall()]
    if 'finance' in perms: out['invoices']=[dict(x) for x in c.execute('SELECT invoice_number,description,amount,currency,status,due_date FROM invoices ORDER BY id DESC LIMIT 100').fetchall()]
    if 'quotes' in perms: out['quotes']=[dict(x) for x in c.execute('SELECT quote_number,title,total,currency,status,valid_until FROM quotes ORDER BY id DESC LIMIT 100').fetchall()]
   return self.send_data(200,out)
  if path=='/api/leads':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT id,name,email,company,country,phone,preferred_contact,service,budget,message,status,created_at FROM leads ORDER BY id DESC LIMIT 500').fetchall()
   return self.send_data(200,{'leads':[dict(x) for x in rows]})
  if path=='/api/clients':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT cl.id,cl.name,cl.email,cl.created_at,COUNT(p.id) project_count FROM clients cl LEFT JOIN projects p ON p.client_id=cl.id GROUP BY cl.id ORDER BY cl.id DESC').fetchall()
   return self.send_data(200,{'clients':[dict(x) for x in rows]})
  if path=='/api/projects':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT p.*,cl.name client_name,cl.email client_email FROM projects p JOIN clients cl ON cl.id=p.client_id ORDER BY p.id DESC').fetchall()
   return self.send_data(200,{'projects':[dict(x) for x in rows]})
  if path=='/api/portal':
   a=self.need('client')
   if not a:return
   with db() as c:
    client=c.execute('SELECT id,name,email FROM clients WHERE id=?',(a['id'],)).fetchone()
    if not client:return self.send_data(401,{'error':'Client account not found.'})
    projects=[]
    for p in c.execute('SELECT * FROM projects WHERE client_id=? ORDER BY id DESC',(a['id'],)).fetchall():
     item=dict(p); item['updates']=[dict(x) for x in c.execute('SELECT body,created_at FROM updates WHERE project_id=? ORDER BY id DESC LIMIT 20',(p['id'],)).fetchall()]; item['milestones']=[dict(x) for x in c.execute('SELECT title,status,due_date FROM milestones WHERE project_id=? ORDER BY id',(p['id'],)).fetchall()]; item['tasks']=[dict(x) for x in c.execute("SELECT id,title,description,priority,status,due_date FROM tasks WHERE project_id=? ORDER BY id DESC",(p['id'],)).fetchall()]; item['messages']=[dict(x) for x in c.execute('SELECT id,sender_role,body,created_at FROM messages WHERE project_id=? ORDER BY id DESC LIMIT 50',(p['id'],)).fetchall()]; item['approvals']=[dict(x) for x in c.execute('SELECT id,title,description,status,client_note,created_at FROM approvals WHERE project_id=? ORDER BY id DESC',(p['id'],)).fetchall()]; projects.append(item)
   invoices=[dict(x) for x in c.execute("SELECT id,invoice_number,description,amount,currency,due_date,status,notes,created_at FROM invoices WHERE client_id=? ORDER BY id DESC",(a['id'],)).fetchall()]
   quotes=[dict(x) for x in c.execute("SELECT id,quote_number,title,items_json,subtotal,tax_rate,total,currency,valid_until,status,notes,created_at FROM quotes WHERE client_id=? ORDER BY id DESC",(a['id'],)).fetchall()]
   files=[dict(x) for x in c.execute("SELECT id,project_id,original_name,mime_type,size,created_at FROM stored_files WHERE client_id=? ORDER BY id DESC",(a['id'],)).fetchall()]
   notices=[dict(x) for x in c.execute("SELECT id,title,body,kind,read_at,created_at FROM notifications WHERE target_role='client' AND target_id=? ORDER BY id DESC LIMIT 50",(a['id'],)).fetchall()]
   return self.send_data(200,{'client':dict(client),'projects':projects,'invoices':invoices,'quotes':quotes,'files':files,'notifications':notices})
  if path=='/api/tasks':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT t.*,p.title project_title,cl.name client_name FROM tasks t JOIN projects p ON p.id=t.project_id JOIN clients cl ON cl.id=p.client_id ORDER BY t.id DESC').fetchall()
   return self.send_data(200,{'tasks':[dict(x) for x in rows]})
  if path=='/api/invoices':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT i.*,cl.name client_name,p.title project_title FROM invoices i JOIN clients cl ON cl.id=i.client_id LEFT JOIN projects p ON p.id=i.project_id ORDER BY i.id DESC').fetchall()
   return self.send_data(200,{'invoices':[dict(x) for x in rows]})
  if path=='/api/employees':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT id,name,email,role,status,permissions_json,created_at,last_login FROM employees ORDER BY name').fetchall()
   return self.send_data(200,{'employees':[dict(x,permissions=json.loads(x['permissions_json'])) for x in rows]})
  if path=='/api/assistant/status':
   a=self.need('admin')
   if not a:return
   return self.send_data(200,{'configured':bool(os.environ.get('OPENAI_API_KEY')),'provider':'OpenAI-compatible API','model':os.environ.get('OPENAI_MODEL','gpt-4o-mini') if os.environ.get('OPENAI_API_KEY') else None,'message':'API key is read from the server environment and never sent to the browser.' if os.environ.get('OPENAI_API_KEY') else 'AI is not connected. Set OPENAI_API_KEY and restart the server.'})
  if path=='/api/team':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT id,name,email,role,status,created_at FROM team_members ORDER BY name').fetchall()
   return self.send_data(200,{'members':[dict(x) for x in rows]})
  if path=='/api/calendar':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT e.*,cl.name client_name,p.title project_title FROM calendar_events e LEFT JOIN clients cl ON cl.id=e.client_id LEFT JOIN projects p ON p.id=e.project_id ORDER BY e.starts_at').fetchall()
   return self.send_data(200,{'events':[dict(x) for x in rows]})
  if path=='/api/messages':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT m.*,p.title project_title,cl.name client_name FROM messages m JOIN projects p ON p.id=m.project_id JOIN clients cl ON cl.id=p.client_id ORDER BY m.id DESC LIMIT 200').fetchall()
   return self.send_data(200,{'messages':[dict(x) for x in rows]})
  if path=='/api/approvals':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT a.*,p.title project_title,cl.name client_name FROM approvals a JOIN projects p ON p.id=a.project_id JOIN clients cl ON cl.id=p.client_id ORDER BY a.id DESC').fetchall()
   return self.send_data(200,{'approvals':[dict(x) for x in rows]})
  if path=='/api/expenses':
   if not self.need('admin'): return
   with db() as c: rows=c.execute('SELECT e.*,p.title project_title FROM expenses e LEFT JOIN projects p ON p.id=e.project_id ORDER BY e.spent_on DESC,e.id DESC').fetchall()
   return self.send_data(200,{'expenses':[dict(x) for x in rows]})
  if path=='/robots.txt': return self.send_data(200,'User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /portal\nDisallow: /api/\n','text/plain')
  if path=='/sitemap.xml': return self.send_data(200,'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://nexorastudio.example/</loc></url></urlset>','application/xml')
  if path in ('/privacy','/terms'):
   title='Privacy policy' if path=='/privacy' else 'Terms of use'; body='This starter collects enquiry and client portal account information to respond to requests and provide project updates. Replace this template with a policy that accurately describes your actual data practices and applicable law.' if path=='/privacy' else 'Project scope, deliverables, fees, timelines, ownership and support are governed by a separate written agreement. Adapt these terms and obtain appropriate review before launch.'
   return self.send_data(200,'<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'+title+'</title><body style="max-width:760px;margin:8vh auto;padding:24px;background:#101827;color:#edf3ff;font:16px/1.8 system-ui"><a href="/">← Nexora Studio</a><h1>'+title+'</h1><p>'+body+'</p></body></html>','text/html; charset=utf-8')
  return self.send_data(404,{'error':'Not found'})
 def do_POST(self):
  path=urlparse(self.path).path
  origin=self.headers.get('Origin')
  if origin and urlparse(origin).netloc != self.headers.get('Host',''):
   return self.send_data(403,{'error':'Cross-origin request rejected.'})
  if path in ('/api/login','/api/client-login','/api/employee-login'):
   ip=self.client_address[0]; ts=time.time(); attempts=[x for x in LOGIN_ATTEMPTS.get(ip,[]) if ts-x<600]
   if len(attempts)>=8:return self.send_data(429,{'error':'Too many attempts. Wait 10 minutes.'})
   try:d=self.read_json(3000)
   except ValueError as e:return self.send_data(400,{'error':str(e)})
   role='admin' if path=='/api/login' else ('employee' if path=='/api/employee-login' else 'client'); ok=False; ident='0'
   if role=='admin': ok=bool(ADMIN_PASSWORD) and hmac.compare_digest(str(d.get('password','')),ADMIN_PASSWORD)
   elif role=='client':
    email=str(d.get('email','')).strip().lower(); pw=str(d.get('password',''))
    with db() as c: row=c.execute('SELECT id,password_hash FROM clients WHERE lower(email)=?',(email,)).fetchone()
    ok=bool(row and check_password(pw,row['password_hash'])); ident=str(row['id']) if ok else '0'
   else:
    email=str(d.get('email','')).strip().lower(); pw=str(d.get('password',''))
    with db() as c: row=c.execute("SELECT id,password_hash,status FROM employees WHERE lower(email)=?",(email,)).fetchone()
    ok=bool(row and row['status']=='Active' and check_password(pw,row['password_hash'])); ident=str(row['id']) if ok else '0'
    if ok:
     with db() as c: c.execute('UPDATE employees SET last_login=? WHERE id=?',(now(),row['id'])); audit(c,email,'login','employee',row['id'],'Employee sign-in')
   if not ok:
    attempts.append(ts); LOGIN_ATTEMPTS[ip]=attempts; return self.send_data(401,{'error':'Invalid email or password.' if role in ('client','employee') else 'Incorrect admin password.'})
   LOGIN_ATTEMPTS.pop(ip,None)
   if role=='admin':
    with db() as c: audit(c,'admin','login','session',0,'Admin sign-in')
   return self.send_data(200,{'ok':True},headers={'Set-Cookie':self.cookie(role,ident)})
  if path=='/api/logout': return self.send_data(200,{'ok':True},headers={'Set-Cookie':'nx_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'})
  if path=='/api/contact':
   try:d=self.read_json()
   except ValueError as e:return self.send_data(400,{'error':str(e)})
   f={k:str(d.get(k,'')).strip() for k in ('name','email','company','service','budget','message','country','phone','preferred_contact','website_url')}
   # Honeypot: silently accept automated submissions without storing them.
   if f['website_url']: return self.send_data(201,{'ok':True})
   if not f['name'] or len(f['name'])>100:return self.send_data(400,{'error':'Enter a valid name.'})
   if len(f['email'])>160 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',f['email']):return self.send_data(400,{'error':'Enter a valid email address.'})
   if not f['message'] or len(f['message'])>4000:return self.send_data(400,{'error':'Enter a project message under 4,000 characters.'})
   limits={'company':120,'service':100,'budget':100,'name':100,'email':160,'message':4000,'country':100,'phone':40,'preferred_contact':20,'website_url':200}
   if any(len(v)>limits[k] for k,v in f.items()):return self.send_data(400,{'error':'One or more fields are too long.'})
   if f['preferred_contact'] not in ('Email','WhatsApp','Phone','Either'): f['preferred_contact']='Email'
   if f['preferred_contact'] in ('WhatsApp','Phone') and not f['phone']: return self.send_data(400,{'error':'Add a phone number for your preferred contact method.'})
   iphash=hashlib.sha256((self.client_address[0]+SESSION_SECRET).encode()).hexdigest()[:16]
   with db() as c:
    recent=c.execute("SELECT COUNT(*) FROM leads WHERE ip_hash=? AND created_at > ?",(iphash,datetime.fromtimestamp(time.time()-3600,timezone.utc).isoformat(timespec='seconds'))).fetchone()[0]
    if recent>=5:return self.send_data(429,{'error':'Please wait before sending another enquiry.'})
    cur=c.execute('INSERT INTO leads(name,email,company,service,budget,message,country,phone,preferred_contact,created_at,ip_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(f['name'],f['email'],f['company'],f['service'],f['budget'],f['message'],f['country'],f['phone'],f['preferred_contact'],now(),iphash)); audit(c,'public','created','lead',cur.lastrowid,'New enquiry'); notify(c,'New project enquiry',f'{f["name"]} · {f["service"]}','lead')
   return self.send_data(201,{'ok':True})
  if path=='/api/client/notifications/read':
   ca=self.auth()
   if not ca or ca['role']!='client':return self.send_data(401,{'error':'Please sign in again.'})
   try: ident=int(self.read_json(2000).get('id'))
   except Exception:return self.send_data(400,{'error':'Invalid notification.'})
   with db() as c:c.execute("UPDATE notifications SET read_at=? WHERE id=? AND target_role='client' AND target_id=?",(now(),ident,ca['id']))
   return self.send_data(200,{'ok':True})
  if path.startswith('/api/client/quotes/') and path.endswith('/respond'):
   ca=self.auth()
   if not ca or ca['role']!='client':return self.send_data(401,{'error':'Please sign in again.'})
   try:qid=int(path.split('/')[4]); status=str(self.read_json(2000).get('status',''))
   except Exception:return self.send_data(400,{'error':'Invalid quote response.'})
   if status not in ('Accepted','Declined'):return self.send_data(400,{'error':'Choose accept or decline.'})
   with db() as c:
    cur=c.execute("UPDATE quotes SET status=? WHERE id=? AND client_id=? AND status IN ('Sent','Draft')",(status,qid,ca['id']))
    if not cur.rowcount:return self.send_data(404,{'error':'Quote not found or no longer available.'})
    notify(c,'Client responded to quote',f'Quote #{qid}: {status}','info')
   return self.send_data(200,{'ok':True})
  if path in ('/api/client/messages',) or (path.startswith('/api/client/approvals/') and path.endswith('/respond')):
   ca=self.auth()
   if not ca or ca['role']!='client':return self.send_data(401,{'error':'Please sign in again.'})
   try:d=self.read_json(5000)
   except ValueError as e:return self.send_data(400,{'error':str(e)})
   if path=='/api/client/messages':
    try:pid=int(d.get('project_id')); body=str(d.get('body','')).strip()
    except Exception:return self.send_data(400,{'error':'Invalid message.'})
    if not body or len(body)>2000:return self.send_data(400,{'error':'Message must be 1–2,000 characters.'})
    with db() as c:
     if not c.execute('SELECT id FROM projects WHERE id=? AND client_id=?',(pid,ca['id'])).fetchone():return self.send_data(404,{'error':'Project not found.'})
     cur=c.execute('INSERT INTO messages(project_id,sender_role,sender_id,body,created_at) VALUES(?,?,?,?,?)',(pid,'client',ca['id'],body,now())); audit(c,'client','sent_message','project',pid,body[:100])
    return self.send_data(201,{'ok':True,'id':cur.lastrowid})
   try:aid=int(path.split('/')[4]); status=str(d.get('status','')); note=str(d.get('note','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid approval response.'})
   if status not in ('Approved','Changes requested') or len(note)>1000:return self.send_data(400,{'error':'Choose approval or request changes; note must be under 1,000 characters.'})
   with db() as c:
    row=c.execute('SELECT a.id FROM approvals a JOIN projects p ON p.id=a.project_id WHERE a.id=? AND p.client_id=?',(aid,ca['id'])).fetchone()
    if not row:return self.send_data(404,{'error':'Approval request not found.'})
    c.execute('UPDATE approvals SET status=?,client_note=?,responded_at=? WHERE id=?',(status,note,now(),aid)); audit(c,'client','responded','approval',aid,status)
   return self.send_data(200,{'ok':True})
  if path=='/api/assistant/chat':
   a=self.need('admin')
   if not a:return
   ip=self.client_address[0]; ts=time.time(); recent=[x for x in AI_REQUESTS.get(ip,[]) if ts-x<60]
   if len(recent)>=12:return self.send_data(429,{'error':'AI request limit reached. Wait one minute and try again.'})
   recent.append(ts); AI_REQUESTS[ip]=recent
   try: prompt=str(self.read_json(12000).get('message','')).strip()
   except ValueError as e:return self.send_data(400,{'error':str(e)})
   if not prompt or len(prompt)>5000:return self.send_data(400,{'error':'Enter a message up to 5,000 characters.'})
   key=os.environ.get('OPENAI_API_KEY','').strip()
   if not key:return self.send_data(503,{'error':'AI is not configured. Add OPENAI_API_KEY to the server environment and restart Nexora.'})
   with db() as c:
    context={
     'leads':c.execute('SELECT COUNT(*) FROM leads').fetchone()[0],
     'new_leads':c.execute("SELECT COUNT(*) FROM leads WHERE status='New'").fetchone()[0],
     'active_projects':c.execute("SELECT COUNT(*) FROM projects WHERE status<>'Completed'").fetchone()[0],
     'overdue_projects':c.execute("SELECT COUNT(*) FROM projects WHERE due_date<>'' AND due_date<date('now') AND status<>'Completed'").fetchone()[0],
     'open_tasks':c.execute("SELECT COUNT(*) FROM tasks WHERE status<>'Done'").fetchone()[0],
     'unpaid_invoice_total_inr':c.execute("SELECT COALESCE(SUM(amount),0) FROM invoices WHERE currency='INR' AND status IN ('Sent','Overdue')").fetchone()[0],
     'expenses_total_inr':c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE currency='INR'").fetchone()[0]
    }
   model=os.environ.get('OPENAI_MODEL','gpt-4o-mini'); baseurl=os.environ.get('OPENAI_BASE_URL','https://api.openai.com/v1').rstrip('/')
   payload={'model':model,'messages':[{'role':'system','content':'You are Nexora Studio business operations assistant. Use only the aggregate workspace metrics supplied. Do not claim to perform actions or send messages. Distinguish estimates from verified records. Do not request or reveal passwords, secrets, or unnecessary personal data. Be concise and practical. Workspace aggregate metrics: '+json.dumps(context)},{'role':'user','content':prompt}],'temperature':0.3}
   req=urllib.request.Request(baseurl+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
   try:
    with urllib.request.urlopen(req,timeout=35) as resp: result=json.loads(resp.read(1024*1024).decode())
    answer=result.get('choices',[{}])[0].get('message',{}).get('content','')
    if not answer:return self.send_data(502,{'error':'AI provider returned an empty response.'})
    return self.send_data(200,{'answer':answer,'model':model,'context':'Aggregate metrics only; no client message content or uploaded files were sent.'})
   except urllib.error.HTTPError as e:
    detail=e.read(2000).decode('utf-8','replace')
    return self.send_data(502,{'error':'AI provider request failed ('+str(e.code)+'). Check the API key, model and provider settings.'})
   except Exception as e:return self.send_data(502,{'error':'Could not reach AI provider. Check internet access and OPENAI_BASE_URL.'})
  a=self.need('admin')
  if not a:return
  try:d=self.read_json(7*1024*1024)
  except ValueError as e:return self.send_data(400,{'error':str(e)})
  if path=='/api/employees':
   name=str(d.get('name','')).strip(); email=str(d.get('email','')).strip().lower(); password=str(d.get('password','')); role=str(d.get('role','Developer')).strip()
   presets={'Project Manager':['dashboard','clients','projects','tasks','quotes','files','calendar','approvals','messages','notifications','ai'],'Developer':['dashboard','projects','tasks','files','messages','notifications','ai'],'Designer':['dashboard','projects','tasks','files','messages','notifications','ai'],'Sales':['dashboard','crm','clients','quotes','calendar','notifications','ai'],'Accountant':['dashboard','clients','finance','quotes','notifications'],'Support':['dashboard','clients','projects','messages','files','notifications']}
   allowed=set(['dashboard','crm','clients','projects','tasks','finance','quotes','files','calendar','approvals','messages','notifications','ai','audit'])
   perms=d.get('permissions',presets.get(role,presets['Developer']))
   if isinstance(perms,list): perms=list(set(perms)|{'dashboard'})
   if not isinstance(perms,list) or any(x not in allowed for x in perms):return self.send_data(400,{'error':'Invalid permission selection.'})
   if not name or len(name)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(password)<12 or len(password)>200 or role not in list(presets):return self.send_data(400,{'error':'Enter name, valid email, supported role and a password of at least 12 characters.'})
   try:
    with db() as c:
     cur=c.execute('INSERT INTO employees(name,email,password_hash,role,permissions_json,created_at) VALUES(?,?,?,?,?,?)',(name,email,hash_password(password),role,json.dumps(sorted(set(perms))),now())); eid=cur.lastrowid
     c.execute("INSERT OR IGNORE INTO team_members(name,email,role,status,created_at) VALUES(?,?,?,'Active',?)",(name,email,role,now())); audit(c,'admin','created','employee',eid,email)
   except sqlite3.IntegrityError:return self.send_data(409,{'error':'An employee with that email already exists.'})
   return self.send_data(201,{'ok':True,'id':eid})
  if path=='/api/quotes':
   try:
    cid=int(d.get('client_id')); pid=int(d.get('project_id')) if d.get('project_id') else None; number=str(d.get('quote_number','')).strip(); title=str(d.get('title','')).strip(); items=d.get('items',[]); tax=float(d.get('tax_rate',0)); currency=str(d.get('currency','INR')).upper(); valid=str(d.get('valid_until','')).strip(); notes=str(d.get('notes','')).strip()
    if not isinstance(items,list) or not items or len(items)>30: raise ValueError()
    clean=[]; subtotal=0
    for it in items:
     label=str(it.get('description','')).strip(); qty=float(it.get('quantity',1)); rate=float(it.get('rate',0))
     if not label or len(label)>160 or not math.isfinite(qty) or not math.isfinite(rate) or qty<=0 or qty>100000 or rate<0 or rate>100000000: raise ValueError()
     clean.append({'description':label,'quantity':qty,'rate':rate,'amount':round(qty*rate,2)}); subtotal+=qty*rate
   except Exception:return self.send_data(400,{'error':'Enter a valid quote, at least one line item and valid quantities/rates.'})
   if not number or len(number)>60 or not title or len(title)>160 or not math.isfinite(tax) or tax<0 or tax>100 or currency not in ('INR','USD','EUR','GBP') or len(notes)>1500:return self.send_data(400,{'error':'Check quote number, title, tax rate and currency.'})
   total=round(subtotal*(1+tax/100),2)
   with db() as c:
    if not c.execute('SELECT id FROM clients WHERE id=?',(cid,)).fetchone():return self.send_data(404,{'error':'Client not found.'})
    if pid and not c.execute('SELECT id FROM projects WHERE id=? AND client_id=?',(pid,cid)).fetchone():return self.send_data(400,{'error':'Project does not belong to this client.'})
    try:cur=c.execute('INSERT INTO quotes(client_id,project_id,quote_number,title,items_json,subtotal,tax_rate,total,currency,valid_until,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(cid,pid,number,title,json.dumps(clean),round(subtotal,2),tax,total,currency,valid,notes,now()))
    except sqlite3.IntegrityError:return self.send_data(409,{'error':'Quote number already exists.'})
    audit(c,'admin','created','quote',cur.lastrowid,number); notify(c,'Quote created',f'{number} for {title}','success')
   return self.send_data(201,{'ok':True,'id':cur.lastrowid,'total':total})
  if path=='/api/files':
   try:
    pid=int(d.get('project_id')); name=str(d.get('name','')).strip(); mime=str(d.get('mime_type','application/octet-stream'))[:120]; raw=str(d.get('data',''))
    if not re.fullmatch(r'[A-Za-z0-9+/]*={0,2}',raw): raise ValueError()
    payload=base64.b64decode(raw,validate=True)
   except Exception:return self.send_data(400,{'error':'Invalid file upload.'})
   allowed={'.pdf','.png','.jpg','.jpeg','.docx','.xlsx','.txt','.zip','.csv'}; ext=Path(name).suffix.lower()
   if not name or len(name)>180 or ext not in allowed or not payload or len(payload)>5*1024*1024:return self.send_data(400,{'error':'Allowed: PDF, PNG, JPG, DOCX, XLSX, TXT, ZIP and CSV up to 5 MB.'})
   with db() as c:
    pr=c.execute('SELECT id,client_id FROM projects WHERE id=?',(pid,)).fetchone()
    if not pr:return self.send_data(404,{'error':'Project not found.'})
    import uuid
    stored=uuid.uuid4().hex+ext; folder=BASE/'private_files'; folder.mkdir(exist_ok=True)
    (folder/stored).write_bytes(payload)
    cur=c.execute('INSERT INTO stored_files(project_id,client_id,original_name,stored_name,mime_type,size,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?,?)',(pid,pr['client_id'],Path(name).name,stored,mime,len(payload),('employee:'+str(a['id']) if a['role']=='employee' else 'admin'),now()))
    audit(c,'admin','uploaded','file',cur.lastrowid,name); notify(c,'Project file uploaded',name,'info','client',pr['client_id'])
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/cms':
   allowed={'hero_title','hero_subtitle','cta_label','announcement'}
   content=d.get('content',{})
   if not isinstance(content,dict) or any(k not in allowed or not isinstance(v,str) or len(v)>500 for k,v in content.items()):return self.send_data(400,{'error':'Invalid CMS content.'})
   with db() as c:
    for k,v in content.items():c.execute('INSERT INTO site_content(content_key,content_value,updated_at) VALUES(?,?,?) ON CONFLICT(content_key) DO UPDATE SET content_value=excluded.content_value,updated_at=excluded.updated_at',(k,v,now()))
    audit(c,'admin','updated','site_content',0,','.join(content.keys()))
   return self.send_data(200,{'ok':True})
  if path=='/api/notifications/read':
   try: ident=int(d.get('id'))
   except Exception:return self.send_data(400,{'error':'Invalid notification.'})
   with db() as c:
    if a['role']=='employee': c.execute("UPDATE notifications SET read_at=? WHERE id=? AND target_role='employee' AND target_id=?",(now(),ident,a['id']))
    else: c.execute("UPDATE notifications SET read_at=? WHERE id=? AND target_role='admin'",(now(),ident))
   return self.send_data(200,{'ok':True})
  if path=='/api/clients':
   name=str(d.get('name','')).strip(); email=str(d.get('email','')).strip().lower(); pw=str(d.get('password',''))
   if not name or len(name)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(pw)<10:return self.send_data(400,{'error':'Enter a name, valid email and password of at least 10 characters.'})
   try:
    with db() as c: cur=c.execute('INSERT INTO clients(name,email,password_hash,created_at) VALUES(?,?,?,?)',(name,email,hash_password(pw),now())); cid=cur.lastrowid; audit(c,'admin','created','client',cid,email)
   except sqlite3.IntegrityError:return self.send_data(409,{'error':'A client with that email already exists.'})
   return self.send_data(201,{'ok':True,'id':cid})
  if path=='/api/projects':
   try: cid=int(d.get('client_id')); title=str(d.get('title','')).strip(); service=str(d.get('service','')).strip(); summary=str(d.get('summary','')).strip(); due=str(d.get('due_date','')).strip(); budget=str(d.get('budget','')).strip(); payment=str(d.get('payment_status','Not set'))
   except Exception:return self.send_data(400,{'error':'Invalid project details.'})
   if not title or len(title)>140 or len(summary)>2000 or payment not in ('Not set','Unpaid','Partially paid','Paid'):return self.send_data(400,{'error':'Check project title, summary and payment status.'})
   with db() as c:
    if not c.execute('SELECT id FROM clients WHERE id=?',(cid,)).fetchone():return self.send_data(404,{'error':'Client not found.'})
    cur=c.execute('INSERT INTO projects(client_id,title,service,summary,due_date,budget,payment_status,created_at) VALUES(?,?,?,?,?,?,?,?)',(cid,title,service,summary,due,budget,payment,now())); pid=cur.lastrowid
    for m in d.get('milestones',[]):
     if isinstance(m,str) and m.strip() and len(m)<=140:c.execute('INSERT INTO milestones(project_id,title) VALUES(?,?)',(pid,m.strip()))
    c.execute('INSERT INTO updates(project_id,body,created_at) VALUES(?,?,?)',(pid,'Project workspace created.',now())); audit(c,'admin','created','project',pid,title)
   return self.send_data(201,{'ok':True,'id':pid})
  if path.startswith('/api/projects/') and path.endswith('/updates'):
   try:pid=int(path.split('/')[3]); body=str(d.get('body','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid update.'})
   if not body or len(body)>2000:return self.send_data(400,{'error':'Update must be 1–2,000 characters.'})
   with db() as c:
    if not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    c.execute('INSERT INTO updates(project_id,body,created_at) VALUES(?,?,?)',(pid,body,now())); audit(c,'admin','posted_update','project',pid,body[:120])
   return self.send_data(201,{'ok':True})
  if path=='/api/messages':
   try: pid=int(d.get('project_id')); body=str(d.get('body','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid message.'})
   if not body or len(body)>2000:return self.send_data(400,{'error':'Message must be 1–2,000 characters.'})
   with db() as c:
    if not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO messages(project_id,sender_role,sender_id,body,created_at) VALUES(?,?,?,?,?)',(pid,a['role'],a['id'],body,now())); audit(c,a['role']+':'+str(a['id']),'sent_message','project',pid,body[:100])
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/tasks':
   try: pid=int(d.get('project_id')); title=str(d.get('title','')).strip(); desc=str(d.get('description','')).strip(); assignee=str(d.get('assignee','')).strip(); priority=str(d.get('priority','Normal')); status=str(d.get('status','To do')); due=str(d.get('due_date','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid task details.'})
   if not title or len(title)>160 or len(desc)>2000 or priority not in ('Low','Normal','High','Urgent') or status not in ('To do','In progress','Blocked','Done'):return self.send_data(400,{'error':'Check task title, description, priority and status.'})
   with db() as c:
    if not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO tasks(project_id,title,description,assignee,priority,status,due_date,created_at) VALUES(?,?,?,?,?,?,?,?)',(pid,title,desc,assignee,priority,status,due,now())); audit(c,'admin','created','task',cur.lastrowid,title)
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/invoices':
   try: cid=int(d.get('client_id')); pid=int(d.get('project_id')) if d.get('project_id') else None; number=str(d.get('invoice_number','')).strip(); desc=str(d.get('description','')).strip(); amount=float(d.get('amount')); currency=str(d.get('currency','INR')).upper(); due=str(d.get('due_date','')).strip(); status=str(d.get('status','Draft')); notes=str(d.get('notes','')).strip()
   except Exception:return self.send_data(400,{'error':'Enter valid invoice details and amount.'})
   if not number or len(number)>60 or not desc or len(desc)>240 or amount<=0 or amount>100000000 or currency not in ('INR','USD','EUR','GBP') or status not in ('Draft','Sent','Paid','Overdue','Cancelled'):return self.send_data(400,{'error':'Check invoice number, description, amount, currency and status.'})
   with db() as c:
    if not c.execute('SELECT id FROM clients WHERE id=?',(cid,)).fetchone():return self.send_data(404,{'error':'Client not found.'})
    if pid and not c.execute('SELECT id FROM projects WHERE id=? AND client_id=?',(pid,cid)).fetchone():return self.send_data(400,{'error':'Project does not belong to this client.'})
    try: cur=c.execute('INSERT INTO invoices(client_id,project_id,invoice_number,description,amount,currency,due_date,status,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(cid,pid,number,desc,amount,currency,due,status,notes,now()))
    except sqlite3.IntegrityError:return self.send_data(409,{'error':'Invoice number already exists.'})
    audit(c,'admin','created','invoice',cur.lastrowid,number)
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/team':
   name=str(d.get('name','')).strip(); email=str(d.get('email','')).strip().lower(); role=str(d.get('role','Team member')).strip()
   if not name or len(name)>100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(role)>80:return self.send_data(400,{'error':'Enter a name, valid email and role.'})
   try:
    with db() as c: cur=c.execute('INSERT INTO team_members(name,email,role,created_at) VALUES(?,?,?,?)',(name,email,role,now())); audit(c,'admin','created','team_member',cur.lastrowid,email)
   except sqlite3.IntegrityError:return self.send_data(409,{'error':'A team member with that email already exists.'})
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/calendar':
   try:title=str(d.get('title','')).strip(); starts=str(d.get('starts_at','')).strip(); ends=str(d.get('ends_at','')).strip(); cid=int(d.get('client_id')) if d.get('client_id') else None; pid=int(d.get('project_id')) if d.get('project_id') else None; notes=str(d.get('notes','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid calendar event.'})
   if not title or len(title)>160 or not starts or len(notes)>1000:return self.send_data(400,{'error':'Enter a title, start time and shorter notes.'})
   with db() as c:
    if pid and not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO calendar_events(title,starts_at,ends_at,client_id,project_id,notes,created_at) VALUES(?,?,?,?,?,?,?)',(title,starts,ends,cid,pid,notes,now())); audit(c,'admin','created','calendar_event',cur.lastrowid,title)
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/expenses':
   try:title=str(d.get('title','')).strip(); category=str(d.get('category','General')).strip(); amount=float(d.get('amount')); currency=str(d.get('currency','INR')).upper(); spent=str(d.get('spent_on','')).strip(); pid=int(d.get('project_id')) if d.get('project_id') else None; vendor=str(d.get('vendor','')).strip(); notes=str(d.get('notes','')).strip()
   except Exception:return self.send_data(400,{'error':'Enter valid expense details and amount.'})
   if not title or len(title)>140 or not category or len(category)>60 or amount<=0 or amount>100000000 or currency not in ('INR','USD','EUR','GBP') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',spent) or len(vendor)>120 or len(notes)>1000:return self.send_data(400,{'error':'Check expense title, category, amount, currency and date.'})
   with db() as c:
    if pid and not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO expenses(title,category,amount,currency,spent_on,project_id,vendor,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(title,category,amount,currency,spent,pid,vendor,notes,now())); audit(c,'admin','created','expense',cur.lastrowid,title)
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/approvals':
   try:pid=int(d.get('project_id')); title=str(d.get('title','')).strip(); desc=str(d.get('description','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid approval request.'})
   if not title or len(title)>160 or len(desc)>2000:return self.send_data(400,{'error':'Enter an approval title and description under 2,000 characters.'})
   with db() as c:
    if not c.execute('SELECT id FROM projects WHERE id=?',(pid,)).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO approvals(project_id,title,description,created_at) VALUES(?,?,?,?)',(pid,title,desc,now())); audit(c,'admin','requested_approval','approval',cur.lastrowid,title)
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path=='/api/client/messages':
   ca=self.auth()
   if not ca or ca['role']!='client':return self.send_data(401,{'error':'Please sign in again.'})
   try:pid=int(d.get('project_id')); body=str(d.get('body','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid message.'})
   if not body or len(body)>2000:return self.send_data(400,{'error':'Message must be 1–2,000 characters.'})
   with db() as c:
    if not c.execute('SELECT id FROM projects WHERE id=? AND client_id=?',(pid,ca['id'])).fetchone():return self.send_data(404,{'error':'Project not found.'})
    cur=c.execute('INSERT INTO messages(project_id,sender_role,sender_id,body,created_at) VALUES(?,?,?,?,?)',(pid,'client',ca['id'],body,now())); audit(c,'client','sent_message','project',pid,body[:100])
   return self.send_data(201,{'ok':True,'id':cur.lastrowid})
  if path.startswith('/api/client/approvals/') and path.endswith('/respond'):
   ca=self.auth()
   if not ca or ca['role']!='client':return self.send_data(401,{'error':'Please sign in again.'})
   try: aid=int(path.split('/')[4]); status=str(d.get('status','')); note=str(d.get('note','')).strip()
   except Exception:return self.send_data(400,{'error':'Invalid approval response.'})
   if status not in ('Approved','Changes requested') or len(note)>1000:return self.send_data(400,{'error':'Choose approval or request changes; note must be under 1,000 characters.'})
   with db() as c:
    row=c.execute('SELECT a.id,a.project_id FROM approvals a JOIN projects p ON p.id=a.project_id WHERE a.id=? AND p.client_id=?',(aid,ca['id'])).fetchone()
    if not row:return self.send_data(404,{'error':'Approval request not found.'})
    c.execute('UPDATE approvals SET status=?,client_note=?,responded_at=? WHERE id=?',(status,note,now(),aid)); audit(c,'client','responded','approval',aid,status)
   return self.send_data(200,{'ok':True})
  return self.send_data(404,{'error':'Not found'})
 def do_PATCH(self):
  origin=self.headers.get('Origin')
  if origin and urlparse(origin).netloc != self.headers.get('Host',''):
   return self.send_data(403,{'error':'Cross-origin request rejected.'})
  path=urlparse(self.path).path
  if not any(path.startswith(x) for x in ('/api/leads/','/api/projects/','/api/tasks/','/api/invoices/','/api/quotes/','/api/employees/')):return self.send_data(404,{'error':'Not found'})
  if not self.need('admin'):return
  try: ident=int(path.rsplit('/',1)[1]); d=self.read_json(3000)
  except Exception:return self.send_data(400,{'error':'Invalid request.'})
  if path.startswith('/api/employees/'):
   status=str(d.get('status','Active')); perms=d.get('permissions'); password=str(d.get('password',''))
   if status not in ('Active','Suspended'):return self.send_data(400,{'error':'Employee status must be Active or Suspended.'})
   allowed={'dashboard','crm','clients','projects','tasks','finance','quotes','files','calendar','approvals','messages','notifications','ai','audit'}
   if perms is not None and (not isinstance(perms,list) or any(x not in allowed for x in perms)):return self.send_data(400,{'error':'Invalid permission selection.'})
   if password and len(password)<12:return self.send_data(400,{'error':'New password must be at least 12 characters.'})
   with db() as c:
    row=c.execute('SELECT id FROM employees WHERE id=?',(ident,)).fetchone()
    if not row:return self.send_data(404,{'error':'Employee not found.'})
    c.execute('UPDATE employees SET status=? WHERE id=?',(status,ident))
    if perms is not None:c.execute('UPDATE employees SET permissions_json=? WHERE id=?',(json.dumps(sorted(set(perms)|{'dashboard'})),ident))
    if password:c.execute('UPDATE employees SET password_hash=? WHERE id=?',(hash_password(password),ident))
    audit(c,'admin','updated_employee','employee',ident,'status='+status+('; permissions updated' if perms is not None else '')+('; password reset' if password else ''))
   return self.send_data(200,{'ok':True})
  if path.startswith('/api/leads/'):
   status=str(d.get('status','')); allowed={'New','Contacted','Qualified','In progress','Completed','Archived'}
   if status not in allowed:return self.send_data(400,{'error':'Invalid status.'})
   with db() as c: cur=c.execute('UPDATE leads SET status=? WHERE id=?',(status,ident)); audit(c,'admin','updated_status','lead',ident,status) if cur.rowcount else None
   if not cur.rowcount:return self.send_data(404,{'error':'Lead not found.'})
   return self.send_data(200,{'ok':True})
  if path.startswith('/api/tasks/'):
   status=str(d.get('status',''))
   if status not in ('To do','In progress','Blocked','Done'):return self.send_data(400,{'error':'Invalid task status.'})
   with db() as c: cur=c.execute('UPDATE tasks SET status=? WHERE id=?',(status,ident)); audit(c,'admin','updated','task',ident,status) if cur.rowcount else None
   if not cur.rowcount:return self.send_data(404,{'error':'Task not found.'})
   return self.send_data(200,{'ok':True})
  if path.startswith('/api/quotes/'):
   status=str(d.get('status',''))
   if status not in ('Draft','Sent','Accepted','Declined','Expired'):return self.send_data(400,{'error':'Invalid quote status.'})
   with db() as c: cur=c.execute('UPDATE quotes SET status=? WHERE id=?',(status,ident)); audit(c,'admin','updated','quote',ident,status) if cur.rowcount else None
   if not cur.rowcount:return self.send_data(404,{'error':'Quote not found.'})
   return self.send_data(200,{'ok':True})
  if path.startswith('/api/invoices/'):
   status=str(d.get('status',''))
   if status not in ('Draft','Sent','Paid','Overdue','Cancelled'):return self.send_data(400,{'error':'Invalid invoice status.'})
   with db() as c: cur=c.execute('UPDATE invoices SET status=? WHERE id=?',(status,ident)); audit(c,'admin','updated','invoice',ident,status) if cur.rowcount else None
   if not cur.rowcount:return self.send_data(404,{'error':'Invoice not found.'})
   return self.send_data(200,{'ok':True})
  status=str(d.get('status','')); progress=d.get('progress'); payment=str(d.get('payment_status','Not set'))
  if status not in ('Planning','Design','Development','Review','Completed','On hold') or not isinstance(progress,int) or not 0<=progress<=100 or payment not in ('Not set','Unpaid','Partially paid','Paid'):return self.send_data(400,{'error':'Invalid project status, progress or payment status.'})
  with db() as c: cur=c.execute('UPDATE projects SET status=?,progress=?,payment_status=? WHERE id=?',(status,progress,payment,ident)); audit(c,'admin','updated','project',ident,f'{status}; {progress}%; {payment}') if cur.rowcount else None
  if not cur.rowcount:return self.send_data(404,{'error':'Project not found.'})
  return self.send_data(200,{'ok':True})
 def do_OPTIONS(self):return self.send_data(204,b'',headers={'Allow':'GET, POST, PATCH, OPTIONS'})

if __name__=='__main__':
 if not ADMIN_PASSWORD: print('WARNING: ADMIN_PASSWORD is not set. Admin login will be unavailable.')
 db().close(); print(f'Nexora Studio running at http://{HOST}:{PORT}'); print(f'Admin: http://{HOST}:{PORT}/admin | Client portal: http://{HOST}:{PORT}/portal'); print('Local starter only. Use HTTPS and a production server before public deployment.'); ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
