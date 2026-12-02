#!/bin/bash
# Runs once, the first time the postgres volume is created.
# Creates the pipeline database and all contract tables.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname airflow <<-EOSQL
  SELECT 'CREATE DATABASE ${FEEDBACK_DB}'
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${FEEDBACK_DB}')\gexec
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$FEEDBACK_DB" -f /sql/schema.sql
echo "feedback database '${FEEDBACK_DB}' ready"
