#!/bin/bash
# Läuft nur beim allerersten Start des Postgres-Containers (leeres Volume).
# Die App bekommt eine eingeschränkte Rolle (kein SUPERUSER, kein BYPASSRLS),
# damit Row-Level-Security tatsächlich greift (docs/adr/0002).
set -euo pipefail

psql -v ON_ERROR_STOP=1 -U postgres -v pw="${THANATO_DB_PASSWORD:?THANATO_DB_PASSWORD fehlt}" <<'SQL'
CREATE ROLE thanato LOGIN PASSWORD :'pw' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
CREATE DATABASE thanato OWNER thanato;
SQL

if [[ "${THANATO_CREATE_TEST_DB:-false}" == "true" ]]; then
  psql -v ON_ERROR_STOP=1 -U postgres -c "CREATE DATABASE thanato_test OWNER thanato;"
fi
