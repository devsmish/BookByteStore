# BookByteStore

Bookstore console application: MySQL (books, users, purchases) + MongoDB (search query log). CLI serves as a temporary 
interface during the initial development phase; a Tkinter-based GUI is planned for the future.

## Prerequisites & Database Requirements

- Python 3.10+
- **MySQL 5.7+** or **MariaDB** (compatible with older syntax via safe migration checks)
- MongoDB (for search query logging)

## Installation

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
if [ ! -f .env ]; then cp .env.example .env; fi
```

### Database via Docker (recommended for local development)

If `.env` does not exist, create it from the example and then set local database passwords there.
Keep the Atlas URI in `.env`; do not commit that file or overwrite an existing `.env`.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Create the persistent host directories and start the working MySQL service:

```powershell
New-Item -ItemType Directory -Force -Path `
  D:\DB\BookByteStore\mysql, `
  D:\DB\BookByteStore\mysql-test, `
  D:\DB\BookByteStore\mongo

docker compose up -d mysql
docker compose ps mysql
```

Wait until MySQL reports `healthy`, then initialize the schema and seed the catalog:

```powershell
python -m scripts.seed_local_db
```

The seed command imports `books.txt` once and refuses to add rows if the `books` table is already populated.
The working database is available on `127.0.0.1:3308`; its files persist under `D:\DB\BookByteStore\mysql`.
Launch the application with `python -m app.main`.

### Test the application

Run unit and GUI tests separately from the real-MySQL integration tests:

```powershell
python -m pytest tests --ignore=tests/integration -q
```

Start the isolated integration-test database, wait until it reports `healthy`, then run the guarded test runner:

```powershell
docker compose --profile integration-test up -d mysql-test
docker compose --profile integration-test ps mysql-test
python -m scripts.run_integration_tests
```

The test database listens on `127.0.0.1:3307`, uses `D:\DB\BookByteStore\mysql-test`, and is separate from the
working database. Integration fixtures recreate only the `bookstore_test` schema. The runner reads the
`BBS_TEST_DB_*` values from `.env` and refuses any target other than the local test database.

MongoDB Atlas is configured through `.env`. To use the optional local MongoDB service, set `MONGO_URI` in `.env`
for that service and run `docker compose --profile local-mongo up -d mongo`. See
[docker/README.md](./docker/README.md) for the full setup, permissions, and database lifecycle details.

### Stop and remove local containers

Stop services while keeping their containers:

```powershell
docker compose stop mysql
docker compose --profile integration-test stop mysql-test
docker compose --profile local-mongo stop mongo
```

Remove the project containers and network:

```powershell
docker compose --profile integration-test --profile local-mongo down
```

This removes containers and the Compose network, but **does not delete database files** in
`D:\DB\BookByteStore`. Do not remove those host directories unless you intentionally want to erase the databases.

Without Docker: connect your own MySQL/MongoDB instances and fill in `.env` manually.

## Launch

```bash
python -m app.main
```

Upon the first launch, `init_db()` will create the database and tables (`books`, `users`, `purchases`) using the edit 
connection.

### Catalog search

Search filters books by title or author. The characters `%`, `_`, and `\` in a query are treated literally rather
than as `LIKE` wildcards. For example, searching for `100%` matches titles containing the exact text `100%`.

### GUI (under development)

```bash
python -m app.gui_main
```

On Linux, you may need to install the system package for Tkinter bindings separately
from `pip` (e.g., `sudo apt install python3-tk` on Debian/Ubuntu); it is not
included in `requirements.txt` because `tkinter` is not installed via `pip`.
On Windows/macOS, it is usually included in the standard Python installation.

### Registration password requirements

New passwords must contain at least 8 characters and no more than 72 UTF-8 bytes. The minimum is shown
in both the console prompt and GUI registration screen. This requirement applies only to registration;
existing accounts with shorter passwords can still log in.

### Building an executable (Windows)

```bash
pip install -r requirements-build.txt
python build_scripts/build.py
```

Produces a single `dist/BookByteStore.exe`; put a filled-in `.env` next to it. Details, including what was
verified and what the exe does not make safer: `../build_scripts/README.md`.

## Structure

```
BookByteStore/
├── pytest.ini                 # pytest suite configuration
├── bookstore.spec             # PyInstaller recipe: single-file GUI executable
├── build_scripts/             # build.py + README: building the executable
├── requirements.txt           # runtime dependencies only
├── requirements-build.txt     # PyInstaller, on top of requirements.txt
├── requirements-dev.txt       # pytest, pytest-cov, ruff, on top of requirements.txt
    app/
    ├── database.py            # connection config (read/edit) from .env, connection error logging & DB initialization/migrations
    ├── config.py               # list of admins (ADMIN_USERNAMES) from .env
    ├── env.py                   # where .env and the default log file live (next to the exe in a packaged build)
    ├── logging_config.py        # centralized logger configuration (file rotation + console handler)
    ├── main.py                    # entry point, assembling repositories/services & global exception handling
    ├── money.py                 # parse_money() utility for Decimal conversion & ROUND_HALF_UP rounding
    ├── limits.py                # shared validation limits, including 8-char registration minimum and bcrypt 72-byte maximum
    ├── models.py                # domain models: Book (with deleted_at), User, Purchase (Decimal for monetary attributes)
    ├── exceptions.py             # domain exceptions
    ├── bootstrap.py               # Services: building repositories/services for CLI and GUI
    ├── gui_main.py                 # GUI entry point
    ├── db/                          # repositories — MySQL operations
    │   ├── books.py                  # BookRepository (catalog queries with soft-delete filtering, soft-delete & restore operations)
    │   ├── users.py                   # UserRepository (authenticated user lookup with 5-column tuple unpacking)
    │   └── purchases.py                # PurchaseRepository (JOIN queries preserved for soft-deleted books)
    ├── services/                        # business logic (no input()/print(), error & event logging)
    │   ├── auth.py                       # AuthService (registration, login)
    │   ├── catalog_service.py             # CatalogService (browsing, searching)
    │   ├── purchase_service.py             # PurchaseService (purchasing, history, balance top-up)
    │   ├── admin_service.py                 # AdminService (book CRUD, file import, soft-delete management & restoration)
    │   └── search_logs.py                    # SearchLogRepository (MongoDB logs)
    ├── user_interface/                         # console UI — all input()/print() here
    │   ├── console_app.py                         # ConsoleApp: registration prompt includes the minimum password length
    │   ├── user_menu.py                           # UserMenu
    │   ├── admin_menu.py                          # AdminMenu (includes option to view & restore deleted books)
    │   └── formatting.py                          # shared output functions
    ├─  gui/                                     # Tkinter interface
    │   ├── app.py                               # BookstoreApp: root window, screen switching controller
    │   ├── dialogs.py                           # Messagebox: confirm
    │   ├── style.py                             # constants PAD and apply style
    │   └── screens/                             # Application screens
    │       ├── admin.py                         # AdminScreen
    │       ├── login.py                         # LoginScreen
    │       ├── register.py                      # RegisterScreen with the minimum password length hint
    │       ├── home.py                          # HomeScreen
    │       ├── history.py                       # HistoryScreen
    │       ├── top_up_dialog.py                 # TopUpDialog
    │       ├── book_form_dialog.py              # BookFormDialog
    │       ├── deleted_books.py                 # DeletedBooksScreen
    │       └── catalog.py                       # CatalogScreen (ttk.Treeview, search, non-blocking warning label, inline book purchasing & dynamic balance/stock updates)
    tests/                                             # pytest suite
    ├── conftest.py                                    # fake repository fixtures mirroring SQL semantics
    ├── test_auth_service.py                           # AuthService tests, including password length boundaries and legacy login
    ├── test_purchase_service.py                       # PurchaseService & soft-delete history tests
    ├── test_admin_service.py                          # AdminService tests
    ├── test_catalog_service.py                        # CatalogService tests
    ├── test_money.py                                  # parse_money() precision & rounding tests
    ├── test_book_repository.py                        # BookRepository SQL contract tests
    ├── test_user_repository.py                        # UserRepository & real bcrypt tests
    ├── test_database.py                               # how connections are opened (autocommit read conn, FOUND_ROWS, DB name checks)
    ├── test_purchase_repository.py                    # PurchaseRepository SQL contract tests
    ├── test_env.py                                    # .env / default log path do not depend on the working directory
    ├── test_packaging.py                              # guards for the PyInstaller setup (spec entry point, .gitignore)
    ├── gui/                                           # GUI flow tests: real services on fake repositories (needs a display)
    │   ├── conftest.py                                # app harness, patched messagebox/filedialog, fake-repo wiring, Tk start-up retry
    │   ├── helpers.py                                 # find/click buttons, read tables
    │   ├── test_harness.py                            # tests of the retry helper (Tcl start-up glitches on Windows)
    │   ├── test_gui_robustness.py                     # unhandled Tk callback errors are logged and shown
    │   ├── test_auth_screens.py                       # login & registration, password rule hint and validation
    │   ├── test_navigation.py                         # Home / Catalog / History / Admin, role-dependent buttons
    │   ├── test_catalog_screen.py                     # browsing, search (incl. search-log warning), purchase
    │   ├── test_history_screen.py                     # purchase history
    │   ├── test_top_up_dialog.py                      # top-up dialog
    │   └── test_admin_screens.py                      # add / edit / delete / restore / import
    └── integration/                                   # real-MySQL tests (opt-in, see "Running Tests")
        ├── integration/                                   # real-MySQL tests (opt-in, see "Running Tests")
        ├── conftest.py                                    # real MySQL connection/DB fixtures & BBS_TEST_DB_* safeguards
        ├── test_search_wildcards.py                       # literal LIKE wildcard search tests
        ├── test_stale_reads.py                            # read isolation & cross-connection balance visibility tests
        ├── test_rowcount_semantics.py                     # PyMySQL CLIENT.FOUND_ROWS matched vs affected row tests
        └── test_transactions_and_limits.py                # rollback/schema limits and login for legacy short-password accounts
```

## Configuration (.env)

### MySQL connection recovery

If MySQL drops a connection, the application opens a replacement automatically. A failed read query is retried
once on the new connection. Write queries are never automatically retried, because the server may already have
received them; if a connection is lost during a purchase, the incomplete transaction is rolled back and the
application reports an error without changing the stock or balance. The next database operation can use the
replacement connection without restarting the application.

Two MySQL connections:
- **read** — for SELECT operations only (viewing books, login)
- **edit** — for INSERT/UPDATE/CREATE (registration, purchase, book downloading, database initialization)

MongoDB:

- **MONGO_URI** — for the search query log.

Logging:

- **LOG_FILE** — path to the application log file (defaults to bookstore.log, rotated at 1 MB with 3 backups)

- **LOG_LEVEL** — application logging level (INFO, WARNING, ERROR, etc.)

## Format books.txt

One book per line, with four comma-separated fields:

```
Title,Author,Price,Stock
```

A field that contains a comma must be wrapped in double quotes. A quote inside a quoted field is doubled:

```
"Dune, Part One",Herbert,10.00,5
"The ""Big"" Book","Herbert, Frank",12.50,3
Plain Title,Plain Author,7.00,2
```

- If a book with the same title and author already exists, `Stock` is added to it; its price is not changed.
- The file is read as UTF-8 (a BOM is fine). Blank lines are ignored.
- Rows that cannot be imported (wrong number of fields, malformed quotes, invalid price or stock, or an empty or
  overlong title or author) are skipped. The import summary reports how many rows were imported and skipped,
  including the line numbers of skipped rows. The CLI also prints the reason for each skipped row.

## Running Tests
```bash
pip install -r requirements-dev.txt         # runtime + pytest, pytest-cov, ruff
python -m pytest tests --ignore=tests/integration -q
python -m pytest tests --ignore=tests/integration --cov=app --cov-report=term-missing
ruff check app tests                        # linter
```

### GUI tests

`tests/gui` drives the real Tk screens against the real services on fake repositories (no database).
They need Tk and a display and are skipped automatically without one. On a headless Linux machine / CI:

```bash
sudo apt-get install -y xvfb python3-tk     # once
xvfb-run -a pytest tests/gui -v
```

On Windows and macOS a normal `pytest` runs them. Blocking `messagebox` / `filedialog` calls are replaced in the tests.

Coverage: `services/` and `db/` repositories (63 tests: unit tests using fake repositories + repository 
tests using `pymysql` connection mocks that verify the actual SQL).

### Integration tests (real MySQL)

The unit tests use mocked connections, so they cannot see transaction/isolation behaviour or driver
semantics (e.g. stale reads on a long-lived connection, `cursor.rowcount`). `tests/integration` runs the
real application code against a real MySQL server.

> **Integration fixtures drop and recreate their test schema.** Never point them at a working or production
> database. The local runner reads only `BBS_TEST_DB_*` from `.env` and refuses targets other than
> `127.0.0.1:3307/bookstore_test`; the fixtures also refuse database names without `test`.

For local setup and test execution, follow the Docker workflow above. The test service has a separate data
directory and listens only on `127.0.0.1:3307`; it cannot connect to the working database on port `3308`.
The runner exports the test settings for pytest; the fixtures themselves do not load `.env`.
CI runs integration tests in a separate job against MySQL 8.0 installed on the `ubuntu-24.04` runner; it does not
pull a MySQL Docker image or require Docker Hub credentials.

## Roadmap

See `../ROADMAP.md`.
