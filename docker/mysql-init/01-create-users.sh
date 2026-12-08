#!/bin/bash
set -euo pipefail

if [[ ! "${MYSQL_DATABASE:-}" =~ ^[A-Za-z0-9_]+$ ]]; then
    echo "MYSQL_DATABASE must contain only letters, digits, and underscores." >&2
    exit 1
fi

: "${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}"
: "${BOOKSTORE_READ_USER:?MYSQL_READ_USER is required}"
: "${BOOKSTORE_READ_PASSWORD:?MYSQL_READ_PASSWORD is required}"
: "${BOOKSTORE_EDIT_USER:?MYSQL_EDIT_USER is required}"
: "${BOOKSTORE_EDIT_PASSWORD:?MYSQL_EDIT_PASSWORD is required}"

escape_sql_string() {
    printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e "s/'/''/g"
}

read_user=$(escape_sql_string "$BOOKSTORE_READ_USER")
read_password=$(escape_sql_string "$BOOKSTORE_READ_PASSWORD")
edit_user=$(escape_sql_string "$BOOKSTORE_EDIT_USER")
edit_password=$(escape_sql_string "$BOOKSTORE_EDIT_PASSWORD")
database=$(escape_sql_string "$MYSQL_DATABASE")

MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --protocol=socket -uroot <<SQL
CREATE USER IF NOT EXISTS '${read_user}'@'%' IDENTIFIED BY '${read_password}';
GRANT SELECT ON \`${database}\`.* TO '${read_user}'@'%';

CREATE USER IF NOT EXISTS '${edit_user}'@'%' IDENTIFIED BY '${edit_password}';
GRANT SELECT, INSERT, UPDATE, CREATE, ALTER, INDEX, REFERENCES
    ON \`${database}\`.* TO '${edit_user}'@'%';
SQL
