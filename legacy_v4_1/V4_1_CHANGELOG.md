# Nexora Studio 4.1 — Employee Accounts & AI

## Implemented

- Dedicated employee sign-in at `/staff`.
- Employee accounts stored separately from the legacy team directory.
- Passwords hashed with PBKDF2-HMAC-SHA256 (240,000 iterations, unique random salt).
- Employee roles: Project Manager, Developer, Designer, Sales, Accountant and Support.
- Server-enforced module permissions: dashboard, CRM, clients, projects, tasks,
  finance, quotes, files, calendar, approvals, messages, notifications, AI and audit.
- Admin can create employee accounts, grant permissions, suspend/reactivate accounts.
- Suspended accounts are rejected at login and on subsequent protected API requests.
- Employee sessions use the existing signed, HttpOnly, SameSite cookie mechanism
  and expire after eight hours.
- Employee workspace shows only the modules granted to the signed-in account.
- Owner-only restrictions remain on employee management, exports and site-wide CMS.
- AI provider integration is server-side and OpenAI-compatible via environment
  variables. API keys are not returned to the browser or stored in the database.
- AI context is restricted to aggregate operational metrics; no client PII,
  message contents, or uploaded files are sent by this integration.
- Rule-based insights continue to work without an AI provider key.
- Existing SQLite data and existing client/admin accounts are retained through
  additive schema migration.

## AI configuration required

See `AI_SETUP.md`. A valid provider API key, model access and network connectivity
are required for live AI responses. Without those, the AI chat intentionally reports
that it is not configured; the rest of the local app continues to work.

## Not included / still incomplete

- Employee invitations, email verification, MFA, employee self-service password
  reset/change, attendance, leave, payroll and time tracking.
- Fine-grained record-level or project-assignment scoping. Permissions are module
  level; an employee with Projects permission can see the project list returned to
  that module. Do not use this as production multi-tenant isolation.
- AI tool calling, automatic CRM updates, message sending, file analysis, proposal
  PDF generation and chat history persistence.
- Provider-specific adapters beyond the OpenAI-compatible Chat Completions shape.
- SaaS multi-tenant frontend, tenant isolation validation, subscriptions and live
  payment collection. The separate `saas/` foundation remains disconnected.
- Production hosting, TLS termination, CSRF token workflow, MFA, WAF, malware
  scanning, secure cloud file storage and external security audit.

## Local security note

This is a local development edition. Bind to localhost and do not expose the
standard-library HTTP server directly to the public internet. Use a production
application server, HTTPS, managed secrets, CSRF protection, MFA, rate limiting,
backups and an independent security review before real client or employee use.
