# Security status (Phase 1)
Implemented & tested: scrypt hashing (legacy PBKDF2 hashes verified then upgraded), HttpOnly/SameSite=Strict/Secure cookies, per-session CSRF token, lockout after 5 failures/15 min per account, TOTP 2FA, session revocation on password change/suspension, 404 on cross-tenant access, parameterised SQL, security headers, audit log.
## Unresolved / not done
- No IP-based or edge rate limiting (only per-account lockout); no email verification, password reset, or invitations (needs an email provider).
- 2FA secret stored unencrypted in the DB; no recovery codes.
- No CSP/XSS review of any frontend (no new frontend exists yet). No file upload handling yet.
- SQLite only; PostgreSQL row-level isolation not implemented. No independent security audit or penetration test.
