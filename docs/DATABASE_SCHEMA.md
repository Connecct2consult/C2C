# Database Schema

Source of truth: `apps/api/migrations/versions/`. This page explains it. Last updated 2026-12-12 (migrations `0001_foundation`, `0002_org_lifecycle_platform`).

## Roles and access model
| Role | Used by | Rights |
|---|---|---|
| Schema owner (e.g. `postgres`) | Alembic migrations, the operator CLI (`python -m c2c_api.cli`) | Owns every table; not subject to RLS |
| `c2c_app` (NOLOGIN group) | — | Least-privilege grants below; **NOBYPASSRLS** |
| `c2c_api` (LOGIN, member of `c2c_app`) | The FastAPI runtime | Inherits `c2c_app`; created by `scripts/db-bootstrap.sql` |
| Supabase `anon` / `authenticated` | Supabase's auto REST API | **No access** to schema `c2c` (revoked) |

The API sets per-transaction context with `set_config('app.current_user_id' | 'app.current_org_id', …, true)`. Policies read it through `c2c.current_user_id()` and `c2c.current_org_id()`.

## Tables (schema `c2c`)
| Table | Purpose | Key rules |
|---|---|---|
| `users` | Mirror of Supabase `auth.users` (same id) | Email lowercase, unique. A user sees themselves, plus users who share the *current* org |
| `organizations` | Tenants | Soft delete via `deleted_at`. `slug`, `id` and `created_by` are immutable (trigger). Renaming needs `org.update`; deleting needs `org.delete` (trigger `guard_org_update`) |
| `roles`, `permissions`, `role_permissions` | RBAC catalogue: 9 roles, 28 permissions (seeded) | Read-only to the API |
| `organization_members` | User ↔ org ↔ role | Unique (org, user). Org-scope roles only (trigger `check_role_scope`) |
| `platform_role_assignments` | C2C staff roles (one per user) | Platform-scope roles only. The API can only read its own row. Granting happens **only** through the operator CLI |
| `invitations` | Pending membership | Only the SHA-256 of the token is stored. Single use, expiry, revocable, bound to the invitee's email. Accepted through `c2c.accept_invitation()` |
| `mfa_recovery_codes` | Two-factor recovery codes (migration 0006) | Only SHA-256 hashes; one-time (`used_at`); each person sees and changes only their own rows. Cancelled when used, replaced, or two-factor is switched off |
| `audit_logs` | Append-only trail | The API holds INSERT/SELECT only. Reading needs `audit.read` in the current org |

## Row Level Security summary
| Table | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| users | self, or shares current org | self | self | — |
| organizations | member, or creator before the first member exists | creator, id = current org | `org.update`/`org.delete` holders in the current org; trigger splits the two | — (soft delete only) |
| organization_members | own rows; members of the current org | `members.invite` in the current org, or the creator's first owner row | `members.manage_roles` | `members.remove`, or self (leave) |
| platform_role_assignments | own row | — | — | — |
| invitations | `members.invite` in the current org | same | same | — |
| mfa_recovery_codes | own rows | own rows | own rows | own rows |
| audit_logs | `audit.read` in the current org | actor = current user; org is null or the current org | — | — |

## SECURITY DEFINER functions
These run with owner rights so policies don't recurse. Each checks the caller's context itself.
- `is_org_member(org)`, `has_org_permission(org, perm)`: membership and permission checks. Ignore deleted orgs.
- `org_has_members`, `is_new_org_of_current_user`, `shares_org_with(user)`: policy helpers.
- `accept_invitation(token_hash)`: validates and consumes an invitation atomically.
- `has_platform_permission(perm)`: staff permission check.
- `current_user_has_mfa()` (migration 0003): whether the *signed-in* person has a verified two-factor factor in Supabase's `auth.mfa_factors`. Takes no user id, so it cannot be used to probe other accounts; returns false where Supabase's auth schema is absent.
- `platform_audit_log(limit)` (migration 0004): platform-level audit events only (`org_id IS NULL`, action `platform.*`) with actor and target emails, for staff holding `platform.audit.read`. No customer activity, IPs or user agents.
- `platform_org_directory()`: organisation **metadata** only (id, name, slug, dates, member count), for staff holding `platform.orgs.read`. Customer content is never returned.

## Migration rules
- Never edit a migration once it has been applied to a shared or production database. Add a new one.
- Downgrades of `0001` drop the schema: **destructive; needs a backup and approval** (spec Part 1).
