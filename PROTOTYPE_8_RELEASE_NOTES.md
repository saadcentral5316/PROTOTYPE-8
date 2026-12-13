# PROTOTYPE 8 Release Notes

- Split public, admin, client and staff front ends into separate deployable Cloudflare Pages projects.
- Added same-origin Pages Function proxy to one shared API origin.
- Added PostgreSQL-backed cloud API extension using the existing FastAPI/SQLAlchemy foundation.
- Added agency records for enquiries, clients, projects, milestones, updates and tasks.
- Added public enquiry capture and initial admin/client cloud dashboards.
- Added Render Docker deployment scaffold, Supabase PostgreSQL setup guide and owner bootstrap command.
- Preserved the full PROTOTYPE 7 legacy local application and documentation.

## Known incomplete items

Full parity with the legacy CRM/operations UI is not yet implemented in the cloud API. Quotes, invoices, expenses, calendar, full approvals, messaging, CMS, employee permission modules, cloud file vault, malware scanning, email and payment integrations remain migration work. Do not describe this edition as production-ready.
