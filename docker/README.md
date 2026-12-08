# Local Docker databases

The application runs on the host and connects to MySQL on `127.0.0.1`. Docker Compose reads
credentials from the repository-root `.env` file, which is also read by the application.
If `.env` does not exist, copy `.env.example` to create it; otherwise update the existing file
without overwriting its settings. Set the MySQL hosts to `127.0.0.1`, application ports to `3308`,
and choose local passwords for MySQL root/read/edit and the test MySQL root. Keep the Atlas URI in
`MONGO_URI`. Never commit `.env` or share its contents.

## Working database

Before the first start, create the host folders and make sure Docker Desktop can access the `D:` drive:

```powershell
New-Item -ItemType Directory -Force -Path `
  D:\DB\BookByteStore\mysql, `
  D:\DB\BookByteStore\mysql-test, `
  D:\DB\BookByteStore\mongo
```

Start the application MySQL service and wait until it is healthy:

```powershell
docker compose up -d mysql
docker compose ps mysql
```

The service listens on `127.0.0.1:3308` (host port 3306 is left untouched) and stores its data under
`D:\DB\BookByteStore\mysql`. On first startup, `docker/mysql-init/01-create-users.sh`
creates the application read/edit users from the corresponding `.env` values.
These users are created only when the MySQL data directory is initialized; choose the passwords
before the first start. Changing passwords in `.env` later does not change MySQL accounts.
The read user has `SELECT` only. The edit user has `SELECT`, `INSERT`, and `UPDATE`, plus schema
management privileges scoped to the application database; it has no `DELETE` or global privileges.

The database files are bind-mounted from the host, not stored in a Docker-managed volume. Removing
or recreating the container, including `docker compose down`, leaves the data in that directory.

Initialize the schema and import the 70,000 rows from `books.txt`:

```powershell
python -m scripts.seed_local_db
```

The importer preserves the source IDs and only seeds an empty `books` table. It fails instead
of importing again when books already exist. Re-running `docker compose up` does not erase the
database or re-import the file.

## Integration-test database

The test database runs separately on `127.0.0.1:3307` and stores MySQL files in the separate directory
`D:\DB\BookByteStore\mysql-test`. Integration fixtures drop and recreate only the `bookstore_test`
schema inside this test-only server; they cannot connect to the working database on port 3308.

```powershell
docker compose --profile integration-test up -d mysql-test
python -m scripts.run_integration_tests
```

The runner loads only the `BBS_TEST_DB_*` settings from `.env` and refuses to run unless the
target is exactly `127.0.0.1:3307/bookstore_test`. Password values are not stored in the runner.
The test fixtures independently enforce that the database name contains `test`.

## MongoDB Atlas

The app reads `MONGO_URI`, `MONGO_DB_NAME`, and `MONGO_COLLECTION_NAME` from `.env`.
The local MongoDB container is optional and starts only with the `local-mongo` profile:

```powershell
docker compose --profile local-mongo up -d mongo
```

When using Atlas, leave the local container stopped and keep the Atlas URI (including its
credentials) only in `.env`. If enabled, local Mongo data is stored in
`D:\DB\BookByteStore\mongo`, so removing its container does not delete the database.

## Stopping

Stop individual services while keeping their containers:

```powershell
docker compose stop mysql
docker compose --profile integration-test stop mysql-test
docker compose --profile local-mongo stop mongo
```

Remove all project containers and the Compose network, including services from the optional profiles:

```powershell
docker compose --profile integration-test --profile local-mongo down
```

This removes containers and the network but leaves the bind-mounted database files in
`D:\DB\BookByteStore`. Do not use container cleanup as a database reset: the data remains on disk.
Only delete `D:\DB\BookByteStore\mysql`, `D:\DB\BookByteStore\mysql-test`, or
`D:\DB\BookByteStore\mongo` when you intentionally want to permanently erase the corresponding database.
