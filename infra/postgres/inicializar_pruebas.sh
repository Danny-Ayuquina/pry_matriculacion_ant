#!/bin/sh

# Rol exclusivo del servicio de pruebas: puede crear la base de test, no es superusuario.
psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password PRUEBAS_DB_PASSWORD
BEGIN;
CREATE ROLE app_pruebas LOGIN CREATEDB NOSUPERUSER NOCREATEROLE PASSWORD :'app_password';
REVOKE ALL ON DATABASE pruebas FROM PUBLIC;
GRANT CONNECT ON DATABASE pruebas TO app_pruebas;
COMMIT;
SQL
