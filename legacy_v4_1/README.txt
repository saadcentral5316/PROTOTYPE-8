NEXORA STUDIO — PROTOTYPE 6
===========================
PRIVATE LOCAL DEVELOPMENT BUILD — NOT APPROVED FOR PUBLIC PRODUCTION

BUSINESS MODEL
--------------
Nexora Studio is a global luxury digital agency. Prospective clients use the
public website to explore services and selected work, submit a project enquiry
or start a WhatsApp conversation. Pricing is custom-quoted after discovery.
This is an agency website and internal delivery workspace, not a public SaaS
marketplace and not a self-service subscription product.

START ON WINDOWS
----------------
1. Extract the PROTOTYPE 6 ZIP into a normal writable folder.
2. Double-click START_NEXORA_WEBSITE.bat.
3. Create a strong admin password when prompted.
4. Optionally enter the WhatsApp number with country code (digits only).
5. Open http://localhost:8000
   Admin workspace:       http://localhost:8000/admin
   Client portal:         http://localhost:8000/portal
   Employee workspace:    http://localhost:8000/staff
6. Keep the terminal window open while using the application.

WHAT IS INCLUDED
----------------
PUBLIC AGENCY WEBSITE
- Luxury charcoal / champagne-gold visual identity, responsive layout.
- Services, approach, selected work, process, engagement models, FAQ and contact.
- Quote-based pricing language; no public fixed price list.
- Global enquiry form with country, phone, service, budget band and preferred
  contact method. Basic honeypot and per-IP submission throttling.
- WhatsApp contact link when a number is configured.
- Search metadata, robots and sitemap routes.

PRIVATE AGENCY WORKSPACE
- Enquiry CRM and lead follow-up fields.
- Clients, projects, milestones, tasks and project updates.
- Custom quotations, invoices and expense tracking.
- Calendar, approvals, project messages and notifications.
- Team accounts with module permissions.
- Local project file vault (5 MB per file), homepage CMS and business insights.

CLIENT / TEAM EXPERIENCE
- Client login and private project portal.
- Project progress, milestones, tasks, shared files, approvals and messages.
- Quotations and invoices viewable in the client portal.
- Separate employee workspace with permission-scoped modules.

DATA AND UPGRADES
-----------------
Existing SQLite records are preserved by additive schema updates. Back up
nexora.db, .nexora-secret and private_files/ together before moving or updating
the project. Do not overwrite an existing database with an older copy.

A separate Phase 1 foundation is included at the project root in nexora/ and
migrations/. It contains tenant-scoped authentication, role and project access
controls, TOTP support, audit logging and a tested legacy importer. It is not yet
connected to the legacy v4.1 web UI. The separate saas/ API is also not wired to
this UI. These components are retained as engineering foundations, not claimed
as a completed production multi-tenant platform.

NOT LIVE / NOT PRODUCTION READY
------------------------------
- Razorpay live checkout, verified payment webhooks and refunds are not enabled.
- Email, WhatsApp API automation, calendar sync and push notifications are not
  configured. WhatsApp is a click-to-chat link only.
- Local file storage is not cloud R2 and has no malware scanning.
- No public client registration, subscription billing or SaaS tenant onboarding.
- No production MFA enforcement for the legacy UI, password reset or email
  verification flow.
- No independent penetration test, backup-restore drill or deployment review.
- Sample portfolio and testimonial content must be replaced with real, authorised
  client work before the website is publicly launched.

SECURITY RULES
--------------
Keep this development edition on 127.0.0.1. Do not expose the built-in Python
server directly to the internet. Do not put secrets into HTML or commit them.
Before production, use a hardened deployment behind HTTPS/WAF, migrate the UI
to the reviewed Phase 1 auth and tenant-scoped API, finish missing controls,
scan uploaded files, test isolation and permissions, and obtain an independent
security review. See ../PRODUCTION_LAUNCH_CHECKLIST.md and SECURITY.md.
