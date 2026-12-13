# Nexora Studio Ultimate — implementation and release plan

## Implemented in this local release
- Additive SQLite schema migration; preserves existing core records.
- Itemised quotations with line items, tax-rate arithmetic, unique quote numbers, status and client accept/decline.
- Private local project file vault with file allowlist, 5 MB limit, random stored filenames and owning-client download checks.
- In-app notifications for new enquiries, quotations and uploaded files.
- Basic homepage CMS for hero headline/subtitle, CTA label and announcement.
- Rule-based business insight summary.
- Client portal views for quotes and shared project files.
- Existing CRM, projects, tasks, invoices, expenses, messages, approvals, audit and backup retained.

## Not complete / integration requirements
- Employee logins and granular RBAC.
- Generative AI and proposal drafting (requires provider key and secure server integration).
- Live payment collection, signed webhooks, refunds and reconciliation.
- Email, SMS, WhatsApp and push notification delivery.
- Malware scanning, cloud file storage, file versions and signed expiring links.
- Full CMS/blog/page builder.
- Gantt/timesheets/resource planning.
- SaaS multi-tenancy frontend and connected subscriptions; existing `saas/` remains separate.
- Production hosting and independent security review.

## Recommended next production sequence
1. Move authentication and data layer to maintained FastAPI/PostgreSQL deployment.
2. Implement tenant-aware identity, staff RBAC, MFA, CSRF, session revocation and audit controls.
3. Integrate payment provider in test mode; verify signed webhooks and idempotency.
4. Move files to private object storage with malware scanning and expiring links.
5. Add email provider and notification delivery logs.
6. Connect AI provider with server-side key management and permission-aware context.
7. Connect SaaS plans, subscription lifecycle and tenant isolation tests.
8. Add monitoring, backups/restore drills, CI checks, dependency scanning and security assessment.
