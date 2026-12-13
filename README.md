# PROTOTYPE 8 — Nexora Studio Hosting & Separation Edition

This package separates the public website, admin interface, client portal and staff shell into independent deployable front ends, with one shared PostgreSQL-backed API foundation.

## Start locally

The complete original local application is preserved. On Windows, run `START_PROTOTYPE_7.bat` to use the original all-in-one local app at `http://localhost:8000`.

## Cloud deployment

Read `HOSTING_GUIDE.md` first. Front ends are in `apps/`; the shared cloud API is in `cloud-api/`. Free provider URLs are not created automatically; you must create the accounts/projects and configure environment variables.

## Important

This is a staging/deployment scaffold. The new cloud API currently supports the first agency workflow modules, but does not yet provide complete parity with all legacy PROTOTYPE 7 modules. The full legacy application remains available locally under `legacy_v4_1/`. Do not expose the local SQLite app to the internet or use the cloud scaffold for sensitive real-client data before completing the listed security and feature migration.
