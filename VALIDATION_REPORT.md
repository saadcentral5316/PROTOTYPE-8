# Validation report — Phase 1
Date: 2026-12-12. Environment: sandbox without network; Python 3.12 stdlib only.
## Tested (26 automated unit/integration tests, all passing; real SQLite, no mocks of our own code)
Auth: login, session expiry, logout, brute-force lockout, suspension, password change, TOTP (RFC 6238 vector), 2FA login.
Isolation/permissions: cross-tenant read/write blocked, wrong-workspace login, module restrictions, project-level membership (view vs edit), per-user overrides, client sees only own projects.
Workflow: lead→client conversion without duplicates. Migrations: idempotent, backup taken before applying. Importer: a REAL v4.1 database (built with the shipped v4.1 schema code) imported; legacy passwords still work; source untouched; double import refused. HTTP: auth required, CSRF, cookie flags, SQL-injection payload inert, validation errors don't leak.
## NOT done in this package (do not assume otherwise)
Public website CMS, new admin/staff/client/super-admin UIs, quotes & contracts, finance beyond imported invoices, Razorpay, subscriptions, file storage/R2, AI copilot, automations, notifications/email/WhatsApp, HR (attendance/leave/payroll), PostgreSQL adapter, deployment hardening. No live-provider test of any kind was run. The v4.1 UIs are not yet connected to the new API.
## Deviation from the plan I proposed
FastAPI/SQLAlchemy/pytest could not be installed in the sandbox, so the core is stdlib WSGI + unittest so it could actually be tested. Layers are separated so a FastAPI front end can be added later.
