# Auth and RBAC milestone

The original backend now persists session rows in the existing Postgres schema. Login validates Argon2 passwords. The access and refresh tokens carry signed session and unique token identifiers. A refresh transaction locks the session row and changes the stored SHA-256 token digest. Replaying an already-rotated refresh token is rejected. Logout revokes the session, making both access and refresh tokens unusable, including previously issued access tokens.

Protected routes read the current active user and role from the DB, rather than trusting the JWT role. Tenant management reads require an active authenticated account; admin role is required for writes, and resource lookups are scoped to that organization. Organization listing returns only the caller's organization. The local operator CLI creates the first admin after migrations, rather than exposing anonymous admin creation through HTTP. Duplicate email across tenants requires explicit organization UUID.

## Local verification

All 77 backend tests passed using an actual isolated PostgreSQL database with the vector extension. This includes existing JWT, auth, organization, and repository tests and two new strict API tests that exercise the real authorization dependency. The older CRUD contract fixture bypasses the new guard explicitly in tests only; the strict tests do not bypass it.

## Remaining

Not production-ready: rate limiting, MFA/password resets, session cleanup, audit/event integration, and deployment security are not included. No roles beyond the existing admin/engineer model. The standalone demo remains unauthenticated and loopback-only. The authenticated incident API now persists reports and evidence; the observability integration remains a subsequent milestone.
