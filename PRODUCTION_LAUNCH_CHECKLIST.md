# PRODUCTION LAUNCH CHECKLIST — PROTOTYPE 6

Do not publish the current development server directly. Treat each section as a release gate.

## Brand and website
- [ ] Replace all placeholder domains, social links and contact details.
- [ ] Replace sample portfolio visuals/case studies with real work and written permission.
- [ ] Remove sample testimonials until genuine approved testimonials exist.
- [ ] Publish accurate agency identity, legal entity, service scope and contact information.
- [ ] Finalise privacy, terms, cookie and data-retention notices for actual operations.
- [ ] Test responsive layouts, keyboard access, contrast and reduced-motion behaviour.
- [ ] Verify metadata, canonical URL, sitemap, robots and analytics consent.

## Application security
- [ ] Integrate the legacy UI with the reviewed Phase 1 authentication and tenant-scoped data layer.
- [ ] Complete password reset, email verification, MFA recovery and session revocation.
- [ ] Add edge and application rate limits for login, contact, invitations and payment.
- [ ] Review all authorization checks, including object-level access for client/project/file routes.
- [ ] Add CSRF protections to every state-changing legacy UI endpoint.
- [ ] Configure secure cookies, HSTS, CSP and security headers at the HTTPS reverse proxy.
- [ ] Store secrets in a managed secret store; rotate credentials and document access.
- [ ] Scan uploaded files for malware and enforce private object access policies.
- [ ] Run dependency, container and static security scans.
- [ ] Commission an independent penetration test and remediate findings.

## Payments, email and storage
- [ ] Complete business/KYC and payment provider eligibility checks.
- [ ] Finish Razorpay test-mode checkout, webhook signatures, retries, reconciliation, refunds and disputes.
- [ ] Configure verified sender domain and transactional email delivery/retry monitoring.
- [ ] Connect private cloud object storage and test expiring download/share permissions.
- [ ] Confirm invoice, tax and accounting requirements with qualified local professionals.

## Operations
- [ ] Complete PostgreSQL migration and reviewed schema migrations.
- [ ] Run tenant-isolation, client-portal and permission matrix tests against production-like data.
- [ ] Configure backups, retention, restore drills, monitoring, alerts and incident response.
- [ ] Deploy behind HTTPS, WAF and a production-grade application server.
- [ ] Establish uptime, support, data deletion and client offboarding procedures.
- [ ] Complete staging acceptance testing before any production data is used.

## Integrations not yet live in this prototype
Razorpay, Resend/email, Cloudflare R2, WhatsApp API automation and Google Calendar are not configured end-to-end with the current legacy UI. The WhatsApp link is click-to-chat only.


## Prototype 7 content checks
- [ ] Replace fictional concept projects with genuine work or retain visible concept labels.
- [ ] Replace DEMO COPY testimonial cards only with customer-approved feedback.
- [ ] Remove all sample UI figures if they could be mistaken for live business metrics.
- [ ] Verify all navigation, enquiry, WhatsApp, privacy and terms links on the real domain.
