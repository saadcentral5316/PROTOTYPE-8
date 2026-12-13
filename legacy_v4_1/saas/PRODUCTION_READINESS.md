# Nexora SaaS foundation — production gate

This folder is a separate SaaS API foundation. It does **not** replace the legacy local server automatically. Keep the existing development edition bound to `127.0.0.1`; do not publish it.

## Included in this foundation

- PostgreSQL data model for workspaces, users, invitations, invoices, payments, webhook idempotency, private file metadata, and audit records.
- Workspace-scoped employee accounts and roles: owner, admin, manager, member, billing, client.
- Login identifies the workspace by slug as well as email to avoid ambiguity when an email is a member of more than one workspace.
- Argon2id password hashing, short-lived signed sessions in HttpOnly cookies, CSRF double-submit checks for state-changing authenticated routes, and inactive-account rejection.
- Razorpay order creation using server-side credentials, checkout signature verification, signed webhook verification, duplicate webhook protection, and payment capture reconciliation.
- Resend transactional email integration for employee invitations and payment receipts.
- Cloudflare R2 presigned upload/download URLs; private object keys are tenant-prefixed, upload URLs expire after five minutes, download URLs after two minutes, and upload size/MIME types are restricted. Uploads are checked against object metadata before being marked available. Expiring share links are stored as token hashes and can be revoked by their creator.
- Production startup fails closed if required secrets/provider configuration are absent or the public URL is not HTTPS.

## Setup (staging first)

1. Copy `.env.example` to `.env`; set a unique `POSTGRES_PASSWORD`, a random `JWT_SECRET` of at least 48 characters, and provider credentials. Use Razorpay **test** credentials first.
2. Create a private Cloudflare R2 bucket with public access disabled and narrowly scoped API credentials.
3. Configure a verified sender domain in Resend.
4. Build and run behind a TLS-terminating reverse proxy/WAF. Do not expose the API container directly to the internet.
5. Initialize the schema in a controlled one-off container command: `python -c "from app import Base,engine; Base.metadata.create_all(engine)"`. For production, replace this bootstrap with reviewed Alembic migrations before first live launch.
6. Set the Razorpay webhook URL to `https://YOUR_DOMAIN/webhooks/razorpay` and subscribe to `payment.captured`. Store the webhook secret separately from API keys.
7. Test with Razorpay test mode and verify captured payments in both the app database and Razorpay dashboard before enabling live keys.

## Mandatory work before public launch

- Build and test the SaaS frontend for workspace onboarding, staff invitations, role administration, invoice checkout, and file upload/share. The current luxury HTML frontend is still the legacy single-admin UI and is not wired to this API.
- Add Alembic migrations, tenant-scoped automated tests, payment reconciliation/refund/dispute handling, webhook retry/dead-letter monitoring, email retry/queueing, file malware scanning, download authorization policies, retention/deletion workflows, and backup restore drills.
- Add rate limiting at the edge and on authentication/invite/checkout routes, MFA for privileged roles, password reset and email verification, session revocation/rotation, login anomaly detection, security headers at the reverse proxy, secrets management, structured logs/alerts, and dependency/image scanning.
- Add a reviewed permission matrix and audit every privileged mutation. Ensure all business tables and queries include tenant ownership constraints; the current foundation covers its included entities, not the legacy SQLite tables.
- Complete privacy policy, terms, refund/cancellation policy, data processing/vendor review, applicable Indian tax/payment compliance, accessibility, penetration testing, and a production incident-response plan.
- Do not use live Razorpay keys until business KYC, settlement bank account, webhook, refund and reconciliation flows have been verified.

## API routes currently provided

- `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`
- `POST /team/invites`, `POST /team/accept-invite`, `GET /team`, `PATCH /team/{user_id}/role`
- `POST /billing/invoices`, `POST /billing/invoices/{invoice_id}/checkout`, `POST /billing/verify`, `POST /webhooks/razorpay`
- `POST /files/presign-upload`, `POST /files/{file_id}/complete`, `GET /files/{file_id}/download`, `POST /files/{file_id}/share`, `GET /shared/{token}`, `DELETE /files/shares/{share_id}`
- `GET /health`

Role permissions are deliberately conservative. A client-facing portal, per-project membership/ACLs, and granular feature permissions still need to be added before onboarding real customers.
