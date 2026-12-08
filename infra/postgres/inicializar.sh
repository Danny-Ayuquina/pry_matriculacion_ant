#!/bin/sh

psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password APP_DB_PASSWORD
BEGIN;
CREATE ROLE app_portal LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE matriculacion FROM PUBLIC;
GRANT CONNECT ON DATABASE matriculacion TO app_portal;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA portal AUTHORIZATION app_portal;
ALTER ROLE app_portal IN DATABASE matriculacion SET search_path TO portal;
COMMIT;
SQL
