# PROTOTYPE 8 — Free Hosting & Separation Edition

## Architecture

- `apps/public`: public marketing website.
- `apps/admin`: separate admin front end.
- `apps/client`: separate client portal.
- `apps/staff`: separate staff front end retained as a migration shell.
- `cloud-api`: shared FastAPI API backed by PostgreSQL.
- `legacy_v4_1`: original complete local agency app, retained unchanged for local fallback and feature reference.

All Pages sites use a same-origin Pages Function at `/api/*` to proxy to the shared API. This keeps browser requests on each front-end origin and allows each app to use its own first-party session cookies. Set `API_ORIGIN` as a Pages environment variable on each site.

## Free provider layout

| Component | Provider | Example free URL |
|---|---|---|
| Public website | Cloudflare Pages | `https://nexora.pages.dev` |
| Admin | Cloudflare Pages | `https://nexora-admin.pages.dev` |
| Client portal | Cloudflare Pages | `https://nexora-client.pages.dev` |
| Staff portal | Cloudflare Pages | `https://nexora-staff.pages.dev` |
| API | Render | `https://nexora-api.onrender.com` |
| PostgreSQL | Supabase | managed project database |

Names are suggestions; choose available project slugs when creating Pages projects.

## Deploy front ends

1. Create a private GitHub repository and upload this folder.
2. In Cloudflare Pages, create four projects connected to the same repository.
3. Set each project's root directory to its matching `apps/<name>` folder. Build command can be blank; output directory is `.`.
4. Add the environment variable `API_ORIGIN=https://YOUR-RENDER-API.onrender.com` to all four Pages projects.
5. Deploy each project. Confirm each `pages.dev` address loads independently.

## Deploy shared API

1. Create a Supabase project and copy its PostgreSQL connection string. Use the provider's recommended connection mode for server-side apps; the API normalizes `postgres://` and `postgresql://` to the installed psycopg v3 driver.
2. Create a Render Web Service from this repository, using `cloud-api/Dockerfile` (or the included `cloud-api/render.yaml` blueprint).
3. Set `DATABASE_URL`, `JWT_SECRET` (at least 48 random characters), `PUBLIC_APP_URL`, `FRONTEND_ORIGINS`, `DEFAULT_WORKSPACE_SLUG`, `OWNER_EMAIL`, and `OWNER_PASSWORD`.
4. Use `APP_ENV=staging` for this free-tier scaffold. Do not set payment/email/storage secrets unless those services are separately configured and tested.
5. Deploy and check `/health`.
6. Run the owner bootstrap once from the API environment: `python bootstrap_owner.py` in `cloud-api`. Ensure it is not run as a public HTTP endpoint.
7. Sign in at the admin Pages URL using workspace slug `nexora` and the owner credentials. Add each client in the Admin panel, then create a client portal login with a unique password. The client portal only returns projects associated with that client account.

## Current feature status — read before using

This is a separated hosting scaffold, not a claim that every PROTOTYPE 7 legacy module has been migrated. The cloud PostgreSQL API currently includes owner/team authentication foundation, public enquiries, basic leads, clients, projects, milestones, project updates, tasks, and a client project view. The new cloud admin UI currently surfaces dashboard counts, recent enquiries, clients, projects and team. The client UI currently surfaces projects, milestones and updates.

The original local application remains fully included under `legacy_v4_1/` and still contains the broader CRM, quotes, invoices, expenses, calendar, approvals, messages, notifications, CMS, staff workspace and local file vault. Those modules are **not all connected to the new PostgreSQL cloud API yet**. The legacy app uses local SQLite and local disk; do not deploy it publicly on a free ephemeral filesystem.

Cloud client login must be linked to a client record by an administrator. Current project access is scoped to the authenticated user's tenant and `client_id`; verify this with separate test accounts before real client use.

## Free-tier caveats

- Render free services may sleep when idle and wake slowly; free local disk is not persistent.
- Supabase free database projects have storage/usage limits and may pause after inactivity; review current terms before launch.
- Cloudflare Pages free plan has build/file/function quotas.
- Free subdomains are provider-controlled and can change if a project is renamed or deleted.
- This free stack is appropriate for staging and low-risk demos, not business-critical production without backup, monitoring, email delivery, malware scanning, incident response and a security review.

## Do not do this

- Do not publish admin or client credentials in code.
- Do not expose the old `legacy_v4_1/server.py` directly to the public internet.
- Do not store client files in Render's local filesystem.
- Do not use fake reviews as genuine testimonials. Demo work/reviews must remain labelled as concepts/samples.
