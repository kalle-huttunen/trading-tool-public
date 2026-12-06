#!/bin/sh
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE tradingtool_test;
    GRANT ALL PRIVILEGES ON DATABASE tradingtool_test TO $POSTGRES_USER;
    CREATE DATABASE tradingtool_e2e;
    GRANT ALL PRIVILEGES ON DATABASE tradingtool_e2e TO $POSTGRES_USER;
EOSQL
