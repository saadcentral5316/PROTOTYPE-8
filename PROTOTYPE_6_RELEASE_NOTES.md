# PROTOTYPE 6 — Release Notes

## Product direction
Nexora Studio is positioned as a global luxury digital agency. The website is a lead-generation and trust-building channel. The business sells bespoke websites, software, mobile applications, ecommerce, AI and automation, integrations and ongoing engineering. Pricing is quotation-based. Contact is available through an enquiry form and WhatsApp click-to-chat.

## Changes in this build
- Reworked the public website to a dark, restrained champagne-gold luxury identity.
- Removed the conflicting blue visual override that had displaced the earlier gold treatment.
- Clarified the engagement model: all projects are scoped and quoted after discovery; no public fixed price list.
- Expanded the global enquiry form with country/region, phone/WhatsApp and preferred contact channel.
- Replaced India-only rupee budget options with globally understandable USD-equivalent budget bands.
- Added a honeypot field and retained server-side request validation and rate limiting for public enquiries.
- Added the new enquiry fields through additive SQLite migrations; existing records are retained.
- Expanded lead CSV export to include the new contact context.
- Updated WhatsApp click-to-chat with a prefilled introductory message.
- Updated local release identity and documentation to PROTOTYPE 6.

## Existing capabilities retained
The legacy agency workspace retains CRM, clients, projects, tasks, milestones, quotations, invoices, expenses, calendar, approvals, messages, notifications, team permissions, client portal, employee workspace, local file vault, CMS and business insights.

## Engineering foundations retained separately
The root `nexora/` package and SQL migrations provide the Phase 1 tenant-aware security foundation and importer. The `legacy_v4_1/saas/` package contains the separate SaaS/payment/storage API foundation. Neither is connected end-to-end to the legacy UI in this release.

## Validation
- Phase 1 unit/integration suite: 26 tests passed after the changes.
- Python syntax compilation: passed.
- Public enquiry endpoint and local HTTP smoke checks are included in the release validation record.

## Important
This is a private development prototype. It is not a production-ready public deployment. Provider credentials, live payment flows, cloud storage, email automation, complete MFA/reset flows, UI-to-tenant-API integration, security review and production operations remain launch gates.
