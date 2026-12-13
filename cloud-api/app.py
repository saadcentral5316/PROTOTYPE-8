"""Nexora SaaS API foundation: tenant-scoped accounts, Razorpay, email and private R2 files."""
from __future__ import annotations
import os, uuid, hmac, hashlib, secrets, json
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

import httpx, jwt, boto3
from botocore.config import Config as BotoConfig
from fastapi import FastAPI, Depends, HTTPException, Request, Response, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Boolean, DateTime, ForeignKey, Numeric, Text, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

APP_ENV=os.getenv('APP_ENV','development')
DATABASE_URL=os.getenv('DATABASE_URL','')
JWT_SECRET=os.getenv('JWT_SECRET','')
PUBLIC_APP_URL=os.getenv('PUBLIC_APP_URL','')
RAZORPAY_KEY_ID=os.getenv('RAZORPAY_KEY_ID','')
RAZORPAY_KEY_SECRET=os.getenv('RAZORPAY_KEY_SECRET','')
RAZORPAY_WEBHOOK_SECRET=os.getenv('RAZORPAY_WEBHOOK_SECRET','')
RESEND_API_KEY=os.getenv('RESEND_API_KEY','')
EMAIL_FROM=os.getenv('EMAIL_FROM','')
R2_ENDPOINT=os.getenv('R2_ENDPOINT','')
R2_BUCKET=os.getenv('R2_BUCKET','')
R2_ACCESS_KEY_ID=os.getenv('R2_ACCESS_KEY_ID','')
R2_SECRET_ACCESS_KEY=os.getenv('R2_SECRET_ACCESS_KEY','')

REQUIRED_PROD=['DATABASE_URL','JWT_SECRET','PUBLIC_APP_URL']
if APP_ENV=='production':
    missing=[k for k in REQUIRED_PROD if not os.getenv(k)]
    if missing: raise RuntimeError('Production startup blocked. Missing configuration: '+', '.join(missing))
    if len(JWT_SECRET)<48: raise RuntimeError('JWT_SECRET must be at least 48 characters in production.')
    if not PUBLIC_APP_URL.startswith('https://'): raise RuntimeError('PUBLIC_APP_URL must use HTTPS in production.')
if not DATABASE_URL:
    raise RuntimeError('DATABASE_URL is required. This cloud API uses PostgreSQL; it will not fall back to the legacy SQLite database.')
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql+psycopg://', 1)
elif DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace('postgresql://', 'postgresql+psycopg://', 1)

engine=create_engine(DATABASE_URL,pool_pre_ping=True,pool_size=10,max_overflow=20)
SessionLocal=sessionmaker(bind=engine,expire_on_commit=False)
ph=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
app=FastAPI(title='Nexora Studio SaaS API',version='1.0.0',docs_url=None if APP_ENV=='production' else '/docs',redoc_url=None)
allowed_origins=[x.strip() for x in os.getenv('FRONTEND_ORIGINS', PUBLIC_APP_URL).split(',') if x.strip()] or ['http://localhost:8000']
app.add_middleware(CORSMiddleware,allow_origins=allowed_origins,allow_credentials=True,allow_methods=['GET','POST','PATCH','DELETE'],allow_headers=['Content-Type','X-CSRF-Token','X-Razorpay-Signature'])

class Base(DeclarativeBase): pass
class Tenant(Base):
    __tablename__='tenants'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    name: Mapped[str]=mapped_column(String(160)); slug: Mapped[str]=mapped_column(String(80),unique=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class User(Base):
    __tablename__='users'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    name: Mapped[str]=mapped_column(String(120)); email: Mapped[str]=mapped_column(String(254),index=True)
    password_hash: Mapped[str]=mapped_column(String(300)); role: Mapped[str]=mapped_column(String(20),default='member')
    active: Mapped[bool]=mapped_column(Boolean,default=True); client_id: Mapped[Optional[str]]=mapped_column(String(36),nullable=True,index=True); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint('tenant_id','email',name='uq_user_tenant_email'),)
class Invite(Base):
    __tablename__='invites'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    email: Mapped[str]=mapped_column(String(254)); role: Mapped[str]=mapped_column(String(20)); token_hash: Mapped[str]=mapped_column(String(64),unique=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True)); accepted_at: Mapped[Optional[datetime]]=mapped_column(DateTime(timezone=True),nullable=True)
class Invoice(Base):
    __tablename__='saas_invoices'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    client_name: Mapped[str]=mapped_column(String(160)); client_email: Mapped[str]=mapped_column(String(254))
    number: Mapped[str]=mapped_column(String(60)); description: Mapped[str]=mapped_column(String(500))
    amount_paise: Mapped[int]=mapped_column(Numeric(14,0)); currency: Mapped[str]=mapped_column(String(3),default='INR')
    status: Mapped[str]=mapped_column(String(20),default='draft'); razorpay_order_id: Mapped[Optional[str]]=mapped_column(String(80),nullable=True,index=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    __table_args__=(UniqueConstraint('tenant_id','number',name='uq_invoice_tenant_number'),)
class Payment(Base):
    __tablename__='payments'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    invoice_id: Mapped[str]=mapped_column(ForeignKey('saas_invoices.id',ondelete='CASCADE'),index=True)
    provider_payment_id: Mapped[str]=mapped_column(String(80),unique=True); provider_order_id: Mapped[str]=mapped_column(String(80),index=True)
    amount_paise: Mapped[int]=mapped_column(Numeric(14,0)); status: Mapped[str]=mapped_column(String(20)); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class WebhookEvent(Base):
    __tablename__='webhook_events'
    id: Mapped[str]=mapped_column(String(80),primary_key=True); provider: Mapped[str]=mapped_column(String(20)); processed_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class FileAsset(Base):
    __tablename__='file_assets'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    uploaded_by: Mapped[str]=mapped_column(ForeignKey('users.id')); object_key: Mapped[str]=mapped_column(String(500),unique=True)
    filename: Mapped[str]=mapped_column(String(255)); content_type: Mapped[str]=mapped_column(String(120)); size_bytes: Mapped[int]; uploaded: Mapped[bool]=mapped_column(Boolean,default=False); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class FileShare(Base):
    __tablename__='file_shares'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    file_id: Mapped[str]=mapped_column(ForeignKey('file_assets.id',ondelete='CASCADE'),index=True)
    token_hash: Mapped[str]=mapped_column(String(64),unique=True); expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    created_by: Mapped[str]=mapped_column(ForeignKey('users.id')); revoked_at: Mapped[Optional[datetime]]=mapped_column(DateTime(timezone=True),nullable=True)
class Audit(Base):
    __tablename__='saas_audit'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    actor_id: Mapped[str]=mapped_column(String(36)); action: Mapped[str]=mapped_column(String(80)); entity_id: Mapped[str]=mapped_column(String(80),default='')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

# Explicit bootstrap command: `python -c "from app import Base,engine; Base.metadata.create_all(engine)"`.
def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()
def hash_token(value:str)->str: return hashlib.sha256(value.encode()).hexdigest()
def make_token(user:User)->str:
    return jwt.encode({'sub':user.id,'tid':user.tenant_id,'role':user.role,'exp':datetime.now(timezone.utc)+timedelta(hours=8),'iat':datetime.now(timezone.utc)},JWT_SECRET,algorithm='HS256')
def current_user(request:Request,db:Session=Depends(get_db))->User:
    token=request.cookies.get('nx_access')
    if not token: raise HTTPException(401,'Authentication required')
    try: claims=jwt.decode(token,JWT_SECRET,algorithms=['HS256'])
    except jwt.PyJWTError: raise HTTPException(401,'Session expired')
    user=db.get(User,claims['sub'])
    if not user or not user.active or user.tenant_id!=claims['tid'] or user.role!=claims['role']: raise HTTPException(401,'Session no longer valid')
    return user
def csrf_check(request:Request):
    cookie=request.cookies.get('nx_csrf'); header=request.headers.get('X-CSRF-Token')
    if not cookie or not header or not hmac.compare_digest(cookie,header): raise HTTPException(403,'CSRF validation failed')
def require_roles(*roles):
    def dep(user:User=Depends(current_user)):
        if user.role not in roles: raise HTTPException(403,'Insufficient permission')
        return user
    return dep

def email_send(to:str,subject:str,html_body:str):
    if not RESEND_API_KEY or not EMAIL_FROM: return False
    r=httpx.post('https://api.resend.com/emails',headers={'Authorization':f'Bearer {RESEND_API_KEY}','Content-Type':'application/json'},json={'from':EMAIL_FROM,'to':[to],'subject':subject,'html':html_body},timeout=15)
    r.raise_for_status(); return True

def r2_client():
    return boto3.client('s3',endpoint_url=R2_ENDPOINT,aws_access_key_id=R2_ACCESS_KEY_ID,aws_secret_access_key=R2_SECRET_ACCESS_KEY,config=BotoConfig(signature_version='s3v4'),region_name='auto')
class RegisterIn(BaseModel): tenant_name:str=Field(min_length=2,max_length=160); slug:str=Field(pattern=r'^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$'); name:str=Field(min_length=2,max_length=120); email:EmailStr; password:str=Field(min_length=12,max_length=128)
class LoginIn(BaseModel): email:EmailStr; password:str; workspace_slug:str=Field(min_length=2,max_length=80)
class InviteIn(BaseModel): email:EmailStr; role:str=Field(pattern='^(admin|manager|member|billing)$')
class AcceptInviteIn(BaseModel): token:str; name:str=Field(min_length=2,max_length=120); password:str=Field(min_length=12,max_length=128)
class InvoiceIn(BaseModel): client_name:str=Field(min_length=1,max_length=160); client_email:EmailStr; number:str=Field(min_length=1,max_length=60); description:str=Field(min_length=1,max_length=500); amount_paise:int=Field(gt=0,le=100000000000)

@app.get('/health')
def health(): return {'status':'ok','environment':APP_ENV}
@app.post('/auth/register',status_code=201)
def register(data:RegisterIn,response:Response,db:Session=Depends(get_db)):
    if db.scalar(select(Tenant).where(Tenant.slug==data.slug)): raise HTTPException(409,'Workspace URL is already taken')
    tenant=Tenant(name=data.tenant_name,slug=data.slug); db.add(tenant); db.flush()
    user=User(tenant_id=tenant.id,name=data.name,email=data.email.lower(),password_hash=ph.hash(data.password),role='owner'); db.add(user); db.commit()
    csrf=secrets.token_urlsafe(32); response.set_cookie('nx_access',make_token(user),httponly=True,secure=APP_ENV=='production',samesite='lax',max_age=28800,path='/'); response.set_cookie('nx_csrf',csrf,httponly=False,secure=APP_ENV=='production',samesite='lax',max_age=28800,path='/')
    return {'workspace':{'id':tenant.id,'name':tenant.name,'slug':tenant.slug},'user':{'id':user.id,'name':user.name,'email':user.email,'role':user.role},'csrf_token':csrf}
@app.post('/auth/login')
def login(data:LoginIn,response:Response,db:Session=Depends(get_db)):
    tenant=db.scalar(select(Tenant).where(Tenant.slug==data.workspace_slug))
    users=db.scalars(select(User).where(User.email==data.email.lower(),User.active==True,User.tenant_id==tenant.id)).all() if tenant else []
    user=None
    for candidate in users:
        try:
            if ph.verify(candidate.password_hash,data.password): user=candidate; break
        except VerifyMismatchError: pass
    if not user: raise HTTPException(401,'Invalid email or password')
    csrf=secrets.token_urlsafe(32); response.set_cookie('nx_access',make_token(user),httponly=True,secure=APP_ENV=='production',samesite='lax',max_age=28800,path='/'); response.set_cookie('nx_csrf',csrf,httponly=False,secure=APP_ENV=='production',samesite='lax',max_age=28800,path='/')
    return {'user':{'id':user.id,'name':user.name,'email':user.email,'role':user.role,'tenant_id':user.tenant_id},'csrf_token':csrf}
@app.post('/auth/logout')
def logout(request:Request,response:Response): csrf_check(request); response.delete_cookie('nx_access',path='/'); response.delete_cookie('nx_csrf',path='/'); return {'ok':True}
@app.get('/auth/me')
def me(user:User=Depends(current_user)): return {'id':user.id,'name':user.name,'email':user.email,'role':user.role,'tenant_id':user.tenant_id}
@app.post('/team/invites',status_code=201)
def invite(data:InviteIn,request:Request,user:User=Depends(require_roles('owner','admin')),db:Session=Depends(get_db)):
    csrf_check(request)
    token=secrets.token_urlsafe(40); invite=Invite(tenant_id=user.tenant_id,email=data.email.lower(),role=data.role,token_hash=hash_token(token),expires_at=datetime.now(timezone.utc)+timedelta(hours=48)); db.add(invite); db.commit()
    link=f"{PUBLIC_APP_URL}/accept-invite?token={token}"
    email_send(data.email,'You are invited to Nexora Studio',f'<p>You have been invited to join a Nexora workspace.</p><p><a href="{link}">Accept invitation</a></p><p>This link expires in 48 hours.</p>')
    return {'ok':True,'email_sent':bool(RESEND_API_KEY),'expires_in_hours':48}
@app.post('/team/accept-invite',status_code=201)
def accept_invite(data:AcceptInviteIn,db:Session=Depends(get_db)):
    inv=db.scalar(select(Invite).where(Invite.token_hash==hash_token(data.token),Invite.accepted_at==None))
    if not inv or inv.expires_at<datetime.now(timezone.utc): raise HTTPException(400,'Invitation is invalid or expired')
    if db.scalar(select(User).where(User.tenant_id==inv.tenant_id,User.email==inv.email)): raise HTTPException(409,'Account already exists')
    user=User(tenant_id=inv.tenant_id,name=data.name,email=inv.email,password_hash=ph.hash(data.password),role=inv.role); inv.accepted_at=datetime.now(timezone.utc); db.add(user); db.commit(); return {'ok':True}
@app.get('/team')
def team(user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    rows=db.scalars(select(User).where(User.tenant_id==user.tenant_id).order_by(User.created_at)).all()
    return {'members':[{'id':x.id,'name':x.name,'email':x.email,'role':x.role,'active':x.active} for x in rows]}
@app.patch('/team/{user_id}/role')
def change_role(user_id:str,role:str,request:Request,user:User=Depends(require_roles('owner','admin')),db:Session=Depends(get_db)):
    csrf_check(request)
    if role not in ('admin','manager','member','billing','client'): raise HTTPException(400,'Invalid role')
    target=db.scalar(select(User).where(User.id==user_id,User.tenant_id==user.tenant_id))
    if not target: raise HTTPException(404,'User not found in this workspace')
    if target.role=='owner' or target.id==user.id: raise HTTPException(403,'Owner role cannot be changed here')
    target.role=role; db.commit(); return {'ok':True}
@app.post('/billing/invoices',status_code=201)
def create_invoice(data:InvoiceIn,request:Request,user:User=Depends(require_roles('owner','admin','billing')),db:Session=Depends(get_db)):
    csrf_check(request); inv=Invoice(tenant_id=user.tenant_id,client_name=data.client_name,client_email=data.client_email.lower(),number=data.number,description=data.description,amount_paise=data.amount_paise); db.add(inv); db.commit(); return {'id':inv.id,'number':inv.number,'status':inv.status}
@app.post('/billing/invoices/{invoice_id}/checkout')
def checkout(invoice_id:str,request:Request,user:User=Depends(require_roles('owner','admin','billing')),db:Session=Depends(get_db)):
    csrf_check(request)
    inv=db.scalar(select(Invoice).where(Invoice.id==invoice_id,Invoice.tenant_id==user.tenant_id))
    if not inv: raise HTTPException(404,'Invoice not found')
    if inv.status=='paid': raise HTTPException(409,'Invoice is already paid')
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET: raise HTTPException(503,'Razorpay is not configured')
    payload={'amount':int(inv.amount_paise),'currency':inv.currency,'receipt':inv.number,'notes':{'tenant_id':user.tenant_id,'invoice_id':inv.id}}
    r=httpx.post('https://api.razorpay.com/v1/orders',auth=(RAZORPAY_KEY_ID,RAZORPAY_KEY_SECRET),json=payload,timeout=20)
    if r.status_code>=400: raise HTTPException(502,'Payment provider could not create an order')
    order=r.json(); inv.razorpay_order_id=order['id']; inv.status='pending'; db.commit()
    return {'key_id':RAZORPAY_KEY_ID,'order_id':order['id'],'amount':order['amount'],'currency':order['currency'],'invoice_id':inv.id,'business_name':'Nexora Studio'}
@app.post('/billing/verify')
def verify_payment(request:Request,payload:dict,user:User=Depends(require_roles('owner','admin','billing')),db:Session=Depends(get_db)):
    csrf_check(request)
    oid=str(payload.get('razorpay_order_id','')); pid=str(payload.get('razorpay_payment_id','')); sig=str(payload.get('razorpay_signature',''))
    inv=db.scalar(select(Invoice).where(Invoice.razorpay_order_id==oid,Invoice.tenant_id==user.tenant_id))
    expected=hmac.new(RAZORPAY_KEY_SECRET.encode(),f'{oid}|{pid}'.encode(),hashlib.sha256).hexdigest()
    if not inv or not hmac.compare_digest(expected,sig): raise HTTPException(400,'Payment signature verification failed')
    # A verified checkout signature is recorded as a provider-verified payment; webhook remains the authoritative async confirmation.
    return {'verified':True,'message':'Signature verified. Awaiting provider webhook confirmation.'}
@app.post('/webhooks/razorpay')
async def razorpay_webhook(request:Request,db:Session=Depends(get_db)):
    raw=await request.body(); signature=request.headers.get('X-Razorpay-Signature',''); event_id=request.headers.get('X-Razorpay-Event-Id','')
    if not RAZORPAY_WEBHOOK_SECRET: raise HTTPException(503,'Webhook secret is not configured')
    expected=hmac.new(RAZORPAY_WEBHOOK_SECRET.encode(),raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,signature): raise HTTPException(400,'Invalid webhook signature')
    try: event=json.loads(raw)
    except Exception: raise HTTPException(400,'Invalid webhook payload')
    if not event_id: event_id=hashlib.sha256(raw).hexdigest()
    if db.get(WebhookEvent,event_id): return {'ok':True,'duplicate':True}
    if event.get('event')=='payment.captured':
        entity=event.get('payload',{}).get('payment',{}).get('entity',{}); order_id=entity.get('order_id'); payment_id=entity.get('id')
        inv=db.scalar(select(Invoice).where(Invoice.razorpay_order_id==order_id))
        if inv and payment_id and int(entity.get('amount',0))==int(inv.amount_paise) and str(entity.get('currency','')).upper()==inv.currency.upper() and not db.scalar(select(Payment).where(Payment.provider_payment_id==payment_id)):
            db.add(Payment(tenant_id=inv.tenant_id,invoice_id=inv.id,provider_payment_id=payment_id,provider_order_id=order_id,amount_paise=int(entity.get('amount',0)),status='captured')); inv.status='paid'
            try: email_send(inv.client_email,'Payment received',f'<p>We received your payment for invoice {inv.number}.</p>')
            except httpx.HTTPError: pass
    db.add(WebhookEvent(id=event_id,provider='razorpay')); db.commit(); return {'ok':True}
@app.post('/files/presign-upload')
def presign_upload(filename:str,content_type:str,size_bytes:int,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    csrf_check(request)
    if size_bytes<1 or size_bytes>25*1024*1024: raise HTTPException(400,'File must be 1 byte to 25 MB')
    allowed={'application/pdf','image/jpeg','image/png','image/webp','text/plain','application/zip'}
    if content_type not in allowed: raise HTTPException(400,'File type is not allowed')
    safe_name=''.join(ch for ch in filename if ch.isalnum() or ch in '._-')[:180] or 'upload'
    asset=FileAsset(tenant_id=user.tenant_id,uploaded_by=user.id,object_key=f"{user.tenant_id}/{uuid.uuid4()}/{safe_name}",filename=safe_name,content_type=content_type,size_bytes=size_bytes); db.add(asset); db.commit()
    url=r2_client().generate_presigned_url('put_object',Params={'Bucket':R2_BUCKET,'Key':asset.object_key,'ContentType':content_type},ExpiresIn=300)
    return {'file_id':asset.id,'upload_url':url,'expires_in_seconds':300}
@app.post('/files/{file_id}/complete')
def complete_upload(file_id:str,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    csrf_check(request)
    asset=db.scalar(select(FileAsset).where(FileAsset.id==file_id,FileAsset.tenant_id==user.tenant_id))
    if not asset: raise HTTPException(404,'File not found')
    try:
        head=r2_client().head_object(Bucket=R2_BUCKET,Key=asset.object_key)
        if int(head.get('ContentLength',0))!=asset.size_bytes or head.get('ContentType')!=asset.content_type: raise HTTPException(400,'Uploaded file metadata does not match the request')
    except HTTPException: raise
    except Exception: raise HTTPException(400,'Upload is missing or could not be verified')
    asset.uploaded=True; db.commit()
    return {'ok':True,'file_id':asset.id}
@app.get('/files/{file_id}/download')
def file_download(file_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    asset=db.scalar(select(FileAsset).where(FileAsset.id==file_id,FileAsset.tenant_id==user.tenant_id))
    if not asset or not asset.uploaded: raise HTTPException(404,'File not found')
    url=r2_client().generate_presigned_url('get_object',Params={'Bucket':R2_BUCKET,'Key':asset.object_key,'ResponseContentDisposition':f'attachment; filename="{asset.filename}"'},ExpiresIn=120)
    return {'download_url':url,'expires_in_seconds':120}

@app.post('/files/{file_id}/share')
def create_file_share(file_id:str,request:Request,expires_hours:int=24,user:User=Depends(current_user),db:Session=Depends(get_db)):
    csrf_check(request)
    if expires_hours not in (1,6,24,72,168): raise HTTPException(400,'Choose a share expiry of 1, 6, 24, 72 or 168 hours')
    asset=db.scalar(select(FileAsset).where(FileAsset.id==file_id,FileAsset.tenant_id==user.tenant_id))
    if not asset or not asset.uploaded: raise HTTPException(404,'File not found')
    token=secrets.token_urlsafe(40); share=FileShare(tenant_id=user.tenant_id,file_id=asset.id,token_hash=hash_token(token),expires_at=datetime.now(timezone.utc)+timedelta(hours=expires_hours),created_by=user.id); db.add(share); db.commit()
    return {'share_id':share.id,'share_url':f"{PUBLIC_APP_URL}/shared/{token}",'expires_in_hours':expires_hours}
@app.get('/shared/{token}')
def resolve_file_share(token:str,db:Session=Depends(get_db)):
    share=db.scalar(select(FileShare).where(FileShare.token_hash==hash_token(token),FileShare.revoked_at==None))
    if not share or share.expires_at<datetime.now(timezone.utc): raise HTTPException(404,'Share link is invalid or expired')
    asset=db.scalar(select(FileAsset).where(FileAsset.id==share.file_id,FileAsset.tenant_id==share.tenant_id))
    if not asset or not asset.uploaded: raise HTTPException(404,'File not found')
    url=r2_client().generate_presigned_url('get_object',Params={'Bucket':R2_BUCKET,'Key':asset.object_key,'ResponseContentDisposition':f'attachment; filename="{asset.filename}"'},ExpiresIn=120)
    return {'filename':asset.filename,'download_url':url,'expires_in_seconds':120}
@app.delete('/files/shares/{share_id}')
def revoke_file_share(share_id:str,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    csrf_check(request)
    share=db.scalar(select(FileShare).where(FileShare.id==share_id,FileShare.tenant_id==user.tenant_id,FileShare.created_by==user.id))
    if not share: raise HTTPException(404,'Share link not found')
    share.revoked_at=datetime.now(timezone.utc); db.commit(); return {'ok':True}

# ---- Nexora agency modules (PostgreSQL-backed shared workspace) ----
from sqlalchemy import Integer
class Lead(Base):
    __tablename__='agency_leads'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    name: Mapped[str]=mapped_column(String(100)); email: Mapped[str]=mapped_column(String(254)); company: Mapped[str]=mapped_column(String(120),default='')
    service: Mapped[str]=mapped_column(String(100),default=''); budget: Mapped[str]=mapped_column(String(100),default=''); message: Mapped[str]=mapped_column(Text)
    country: Mapped[str]=mapped_column(String(100),default=''); phone: Mapped[str]=mapped_column(String(40),default=''); preferred_contact: Mapped[str]=mapped_column(String(20),default='Email')
    status: Mapped[str]=mapped_column(String(30),default='New'); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class AgencyClient(Base):
    __tablename__='agency_clients'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    name: Mapped[str]=mapped_column(String(160)); email: Mapped[str]=mapped_column(String(254)); company: Mapped[str]=mapped_column(String(160),default='')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class AgencyProject(Base):
    __tablename__='agency_projects'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    client_id: Mapped[str]=mapped_column(ForeignKey('agency_clients.id',ondelete='CASCADE'),index=True)
    title: Mapped[str]=mapped_column(String(180)); service: Mapped[str]=mapped_column(String(100),default=''); summary: Mapped[str]=mapped_column(Text,default='')
    status: Mapped[str]=mapped_column(String(40),default='Planning'); progress: Mapped[int]=mapped_column(Integer,default=0); due_date: Mapped[str]=mapped_column(String(40),default='')
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class AgencyMilestone(Base):
    __tablename__='agency_milestones'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('agency_projects.id',ondelete='CASCADE'),index=True)
    title: Mapped[str]=mapped_column(String(180)); status: Mapped[str]=mapped_column(String(40),default='Upcoming'); due_date: Mapped[str]=mapped_column(String(40),default='')
class AgencyUpdate(Base):
    __tablename__='agency_updates'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('agency_projects.id',ondelete='CASCADE'),index=True)
    body: Mapped[str]=mapped_column(Text); created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class AgencyTask(Base):
    __tablename__='agency_tasks'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=lambda:str(uuid.uuid4()))
    tenant_id: Mapped[str]=mapped_column(ForeignKey('tenants.id',ondelete='CASCADE'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('agency_projects.id',ondelete='CASCADE'),index=True)
    title: Mapped[str]=mapped_column(String(180)); status: Mapped[str]=mapped_column(String(40),default='To do'); priority: Mapped[str]=mapped_column(String(20),default='Normal'); due_date: Mapped[str]=mapped_column(String(40),default='')
class EnquiryIn(BaseModel):
    name:str=Field(min_length=2,max_length=100); email:EmailStr; message:str=Field(min_length=5,max_length=4000)
    company:str=Field(default='',max_length=120); service:str=Field(default='',max_length=100); budget:str=Field(default='',max_length=100)
    country:str=Field(default='',max_length=100); phone:str=Field(default='',max_length=40); preferred_contact:str=Field(default='Email',max_length=20); website_url:str=Field(default='',max_length=200)
class ClientIn(BaseModel): name:str=Field(min_length=2,max_length=160); email:EmailStr; company:str=Field(default='',max_length=160)
class ProjectIn(BaseModel): client_id:str; title:str=Field(min_length=2,max_length=180); service:str=''; summary:str=''; due_date:str=''
class ClientAccountIn(BaseModel): client_id:str; name:str=Field(min_length=2,max_length=120); email:EmailStr; password:str=Field(min_length=12,max_length=128)
class UpdateIn(BaseModel): body:str=Field(min_length=1,max_length=3000)
class TaskIn(BaseModel): title:str=Field(min_length=2,max_length=180); priority:str='Normal'; due_date:str=''

@app.on_event('startup')
def create_tables():
    Base.metadata.create_all(engine)

@app.get('/public/config')
def public_config(): return {'whatsapp':os.getenv('WHATSAPP_NUMBER','')}

@app.post('/public/enquiries',status_code=201)
def public_enquiry(data:EnquiryIn,request:Request,db:Session=Depends(get_db)):
    if data.website_url: return {'ok':True}
    tenant=db.scalar(select(Tenant).where(Tenant.slug==os.getenv('DEFAULT_WORKSPACE_SLUG','nexora')))
    if not tenant: raise HTTPException(503,'Agency workspace is not initialized')
    if data.preferred_contact not in ('Email','WhatsApp','Phone','Either'): raise HTTPException(400,'Invalid preferred contact')
    if data.preferred_contact in ('Phone','WhatsApp') and not data.phone: raise HTTPException(400,'Phone is required for the selected contact method')
    lead=Lead(tenant_id=tenant.id,name=data.name,email=data.email.lower(),company=data.company,service=data.service,budget=data.budget,message=data.message,country=data.country,phone=data.phone,preferred_contact=data.preferred_contact)
    db.add(lead); db.commit(); return {'ok':True}

@app.get('/agency/dashboard')
def agency_dashboard(user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    tid=user.tenant_id
    leads=db.scalars(select(Lead).where(Lead.tenant_id==tid).order_by(Lead.created_at.desc())).all()
    clients=db.scalars(select(AgencyClient).where(AgencyClient.tenant_id==tid).order_by(AgencyClient.created_at.desc())).all()
    projects=db.scalars(select(AgencyProject).where(AgencyProject.tenant_id==tid).order_by(AgencyProject.created_at.desc())).all()
    tasks=db.scalars(select(AgencyTask).where(AgencyTask.tenant_id==tid,AgencyTask.status!='Done')).all()
    return {'leads':len(leads),'clients':len(clients),'projects':len(projects),'open_tasks':len(tasks),
      'recent_leads':[{'id':x.id,'name':x.name,'email':x.email,'service':x.service,'message':x.message,'status':x.status} for x in leads[:8]],
      'recent_clients':[{'id':x.id,'name':x.name,'email':x.email,'company':x.company} for x in clients[:12]],
      'recent_projects':[{'id':x.id,'title':x.title,'status':x.status,'client_name':(db.get(AgencyClient,x.client_id).name if db.get(AgencyClient,x.client_id) else '')} for x in projects[:12]]}

@app.get('/agency/leads')
def agency_leads(user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    return [{'id':x.id,'name':x.name,'email':x.email,'company':x.company,'service':x.service,'budget':x.budget,'message':x.message,'status':x.status,'created_at':x.created_at.isoformat()} for x in db.scalars(select(Lead).where(Lead.tenant_id==user.tenant_id).order_by(Lead.created_at.desc())).all()]

@app.post('/agency/clients',status_code=201)
def agency_create_client(data:ClientIn,request:Request,user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    csrf_check(request); c=AgencyClient(tenant_id=user.tenant_id,name=data.name,email=data.email.lower(),company=data.company); db.add(c); db.commit(); return {'id':c.id}

@app.get('/agency/clients')
def agency_clients(user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    return [{'id':x.id,'name':x.name,'email':x.email,'company':x.company} for x in db.scalars(select(AgencyClient).where(AgencyClient.tenant_id==user.tenant_id).order_by(AgencyClient.created_at.desc())).all()]

@app.post('/agency/projects',status_code=201)
def agency_create_project(data:ProjectIn,request:Request,user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    csrf_check(request); client=db.scalar(select(AgencyClient).where(AgencyClient.id==data.client_id,AgencyClient.tenant_id==user.tenant_id))
    if not client: raise HTTPException(404,'Client not found')
    p=AgencyProject(tenant_id=user.tenant_id,client_id=client.id,title=data.title,service=data.service,summary=data.summary,due_date=data.due_date); db.add(p); db.commit(); return {'id':p.id}

@app.get('/agency/projects')
def agency_projects(user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    rows=db.scalars(select(AgencyProject).where(AgencyProject.tenant_id==user.tenant_id).order_by(AgencyProject.created_at.desc())).all()
    return [{'id':p.id,'client_id':p.client_id,'client_name':(db.get(AgencyClient,p.client_id).name if db.get(AgencyClient,p.client_id) else ''),'title':p.title,'service':p.service,'summary':p.summary,'status':p.status,'progress':p.progress,'due_date':p.due_date} for p in rows]

@app.get('/client/portal')
def client_portal(user:User=Depends(require_roles('client')),db:Session=Depends(get_db)):
    if not user.client_id: raise HTTPException(403,'This login is not linked to a client record')
    rows=db.scalars(select(AgencyProject).where(AgencyProject.tenant_id==user.tenant_id,AgencyProject.client_id==user.client_id).order_by(AgencyProject.created_at.desc())).all()
    return {'projects':[{'id':p.id,'title':p.title,'service':p.service,'summary':p.summary,'status':p.status,'progress':p.progress,'due_date':p.due_date,
      'milestones':[{'title':m.title,'status':m.status,'due_date':m.due_date} for m in db.scalars(select(AgencyMilestone).where(AgencyMilestone.tenant_id==user.tenant_id,AgencyMilestone.project_id==p.id)).all()],
      'updates':[{'body':u.body,'created_at':u.created_at.isoformat()} for u in db.scalars(select(AgencyUpdate).where(AgencyUpdate.tenant_id==user.tenant_id,AgencyUpdate.project_id==p.id).order_by(AgencyUpdate.created_at.desc())).all()]} for p in rows]}

@app.post('/agency/projects/{project_id}/updates',status_code=201)
def agency_add_update(project_id:str,data:UpdateIn,request:Request,user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    csrf_check(request); p=db.scalar(select(AgencyProject).where(AgencyProject.id==project_id,AgencyProject.tenant_id==user.tenant_id))
    if not p: raise HTTPException(404,'Project not found')
    u=AgencyUpdate(tenant_id=user.tenant_id,project_id=p.id,body=data.body); db.add(u); db.commit(); return {'id':u.id}

@app.post('/agency/projects/{project_id}/tasks',status_code=201)
def agency_add_task(project_id:str,data:TaskIn,request:Request,user:User=Depends(require_roles('owner','admin','manager')),db:Session=Depends(get_db)):
    csrf_check(request); p=db.scalar(select(AgencyProject).where(AgencyProject.id==project_id,AgencyProject.tenant_id==user.tenant_id))
    if not p: raise HTTPException(404,'Project not found')
    t=AgencyTask(tenant_id=user.tenant_id,project_id=p.id,title=data.title,priority=data.priority,due_date=data.due_date); db.add(t); db.commit(); return {'id':t.id}

@app.post('/agency/clients/account',status_code=201)
def agency_create_client_account(data:ClientAccountIn,request:Request,user:User=Depends(require_roles('owner','admin')),db:Session=Depends(get_db)):
    csrf_check(request)
    client=db.scalar(select(AgencyClient).where(AgencyClient.id==data.client_id,AgencyClient.tenant_id==user.tenant_id))
    if not client: raise HTTPException(404,'Client not found')
    if db.scalar(select(User).where(User.tenant_id==user.tenant_id,User.email==data.email.lower())): raise HTTPException(409,'An account with this email already exists')
    account=User(tenant_id=user.tenant_id,name=data.name,email=data.email.lower(),password_hash=ph.hash(data.password),role='client',client_id=client.id)
    db.add(account); db.commit(); return {'ok':True,'user_id':account.id}
