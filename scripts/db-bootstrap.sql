-- Creates the runtime login role for the API. Run ONCE per database, AFTER `alembic upgrade head`,
-- as the database owner/superuser, e.g. (local Supabase):
--   psql "postgresql://postgres:postgres@127.0.0.1:54322/postgres" -v app_password="'<choose-one>'" -f scripts/db-bootstrap.sql
-- The role is NOT an owner and has NOBYPASSRLS, so Row Level Security always applies (DECISION_LOG D-06).
CREATE ROLE c2c_api LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE IN ROLE c2c_app PASSWORD :app_password;
