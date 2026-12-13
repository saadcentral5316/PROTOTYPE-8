import os
from app import Base, engine, SessionLocal, Tenant, User, ph
Base.metadata.create_all(engine)
slug=os.getenv("DEFAULT_WORKSPACE_SLUG","nexora")
name=os.getenv("OWNER_NAME","Nexora Owner")
email=os.environ["OWNER_EMAIL"].strip().lower()
password=os.environ["OWNER_PASSWORD"]
with SessionLocal() as db:
 t=db.query(Tenant).filter_by(slug=slug).first()
 if not t: t=Tenant(name="Nexora Studio",slug=slug); db.add(t); db.flush()
 u=db.query(User).filter_by(tenant_id=t.id,email=email).first()
 if not u: db.add(User(tenant_id=t.id,name=name,email=email,password_hash=ph.hash(password),role="owner"))
 db.commit()
print("Owner workspace ready:",slug,email)
