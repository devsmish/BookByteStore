# Roadmap

## v0.1 — Core (implemented in this build)
- DB/table initialization via edit connection
- Registration/login, book browsing, purchasing with transaction and rollback
- Loading books from a file
- Search query log and top 5 popular queries (MongoDB)
- **All credentials via `.env`; separation of read/edit MySQL connections**

## v0.2 — Reliability
- Password hashing (bcrypt) instead of plain text
- Connection error handling (clear messages instead of tracebacks when MySQL/Mongo are unavailable)
- Input validation (negative prices/quantities, etc.)
- Error logging using the `logging` module instead of `print`

## v0.3 — Features
- Actual book search by title/author (currently, `log_search` only logs the query but does not filter the list)
- Admin mode: manual addition/editing/deletion of books
- User purchase history (data is already being written to `purchases` but is not currently read anywhere)

## v0.3.1 — Balance
- Balance top-up

## v0.4 — Transition to OOP
- `../app/models.py`: `Book`, `User`, and `Purchase` implemented as dataclass models
- `../app/exceptions.py`: domain-specific exceptions used instead of `print` statements within business logic
- `../app/db/`: `BookRepository`, `UserRepository`, and `PurchaseRepository` — classes manage their own read/edit connections
- `../app/services/`: `AuthService`, `CatalogService`, `PurchaseService`, `AdminService`, and `SearchLogRepository` — business logic only; no `input()` or `print()` calls
- `../app/user_interface/`: `ConsoleApp`, `UserMenu`, and `AdminMenu` — all input/output handled here
- "Load books from file" moved from the main menu to the admin panel (requires administrator login)

## v0.4.1 — Using Decimal instead of float for monetary values
- [x] `money.py`: `parse_money()` — parses user input into `Decimal`, using `ROUND_HALF_UP` rounding to 2 decimal places (matching `DECIMAL(10,2)` in the schema)
- [x] `models.py`: `Book.price`, `User.balance`, `Purchase.price/total` — typed as `Decimal`
- [x] All 5 locations handling monetary input (`console_app._register`, `admin_menu._read_book_fields`×2, `user_menu._top_up`, `admin_service.import_from_file`) have been switched from `float()` to `parse_money()`
- [x] Also: invalid price/balance values in the import file are now silently skipped (similar to how lines of incorrect length were previously skipped) instead of causing the entire import to fail

## v0.4.2 — switched from `print` to `logging` for errors/events
- [x] `logging_config.py`: `bookstore` logger with file rotation (`LOG_FILE`, defaults to `bookstore.log`) + `WARNING+` output to console
- [x] `database.py`: connection errors logged before being wrapped in `DatabaseConnectionError`
- [x] `services/search_logs.py`: MongoDB errors logged as `WARNING`
- [x] `services/auth.py`: registration/login (success and failure) — `INFO`/`WARNING`, passwords excluded from logs
- [x] `services/purchase_service.py`: purchases and top-ups — `INFO`; failed purchases (including early stock checks, not just transaction failures) — `WARNING`
- [x] `services/admin_service.py`: adding/editing/deleting books, file imports — `INFO`
- [x] `app/main.py`: unhandled exceptions no longer crash the app with a raw traceback; logged via `logger.exception()`, user sees a clear message
- [x] `*.log` added to `.gitignore`

## v0.4.3 — Soft delete for books
- [x] `books.deleted_at DATETIME NULL` in schema + migration for existing databases (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, MySQL ≥ 8.0.29 / MariaDB ≥ 10.0.2)
- [x] `BookRepository.delete()` — `UPDATE ... SET deleted_at = NOW()` instead of `DELETE`
- [x] All read queries (`get_all`, `search`, `get_by_id`, `decrease_stock`) filter by `deleted_at IS NULL` — deleted books are not visible in the catalog and cannot be purchased
- [x] `get_deleted()` / `restore()` in the repository, `list_deleted_books()` / `restore_book()` in `AdminService`, "5. Restore deleted book" option in the admin panel
- [x] Verified: purchase → soft delete → book hidden from catalog and unavailable for purchase → **purchase history remains intact** → restoration returns the book to the catalog

## v0.4.4 — Comprehensive pytest suite
- [x] `pytest.ini` & `requirements-dev.txt` configured
- [x] `tests/conftest.py`: fake repositories enforcing SQL semantics (`deleted_at IS NULL`, stock checks)
- [x] Service layer unit tests (`AuthService`, `PurchaseService`, `AdminService`, `CatalogService`)
- [x] `money.py` unit tests for `Decimal` conversion and rounding precision
- [x] Repository SQL contract tests (`BookRepository`, `UserRepository`, `PurchaseRepository`) using `pymysql` connection mocks
- [x] Real `bcrypt` hashing tests in `UserRepository`
- [x] Purchase history preservation integration test post soft delete

## v0.4.5 — Docker (MySQL + MongoDB)
- [x] `../docker-compose.yml`: контейнеры `mysql` (книги/пользователи/покупки) и `mongodb` (лог поисковых запросов), данные на диске в `D:\DB` (не в Docker volume)
- [x] Один `.env` управляет и приложением, и docker-compose (переменные `${VAR}` читаются из корневого `.env`) — не нужно дублировать пароли в двух местах
- [x] `../docker`: создаёт read/edit MySQL-пользователей с теми же кредами, что в `.env`, при первом запуске
- [x] `../docker` — инструкция по запуску, работе с `D:\DB`, пересозданию БД

## v0.4.6 — CI (done)
- [x] `.github/workflows/ci.yml`: on every `push`/`pull_request` to `main` — linting (`ruff`), syntax checks, and tests with coverage
- [x] `../pyproject.toml`: explicitly pinned `ruff` rule set (`E`, `F`, `I`) — intentionally restricted to prevent CI from accidentally adopting stricter defaults from a future version of the tool
- [x] Auto-fix for import sorting across the entire project (11 files; only `import` order changed, semantics remained the same)
- [x] CI does not require a running database — the entire test suite operates using fake repositories and mocks; no actual MySQL/MongoDB is needed

## v0.5.0 — GUI: Skeleton
- Entry point `../app/gui_main.py` (separate from `main.py` to avoid affecting the working CLI) — uses the same DB connection and service/repository setup as `main.py`. Move the shared setup logic into a common function (e.g., `app/bootstrap.py: build_services()`) instead of duplicating code between `main.py` and `gui_main.py`.
- `gui/app.py`: Root `Tk` window, screen-switching controller (single root + `ttk.Frame` widgets raised via `tkraise()` rather than multiple `Toplevel` windows).
- Placeholder screen to confirm the window opens and services are connected.
- Decision: Use `ttk` widgets (more modern look) instead of standard `tk` widgets — finalize this choice now to avoid styling rework later.

## v0.5.1 — Hotfix (MySQL Compatibility & Connections)
- [x] Catch MySQL error `1060` during `ALTER TABLE` for backwards compatibility with MySQL < 8.0.19 / MariaDB.
- [x] Pass `database` name explicitly in PyMySQL connection dictionary to eliminate startup `1049` errors and remove redundant `USE` queries.

## v0.5.2 — GUI: Authentication Screens (Login, Register, Home)
- [x] Removed temporary `app/gui/screens/placeholder.py` screen
- [x] Implemented `LoginScreen` (`app/gui/screens/login.py`) with error feedback and navigation to registration
- [x] Implemented `RegisterScreen` (`app/gui/screens/register.py`) with empty input validation, `Decimal` balance parsing (`parse_money()`), and auto-redirection on success
- [x] Added `HomeScreen` (`app/gui/screens/home.py`) as a post-login landing view with user info and Logout functionality
- [x] Scoped `<Return>` form submission handlers directly to entry widgets (`entry.bind("<Return>", ...)`) to prevent memory leaks across frame view transitions
- [x] Ensured explicit frame destruction (`winfo_exists() == False`) upon screen navigation

## v0.5.3 — GUI: Catalog & Book Search
- [x] `app/gui/screens/catalog.py`: implemented `CatalogScreen` using `ttk.Treeview` displaying Title, Author, Price, and Stock
- [x] Integrated search bar with query filtering, "Show All" reset button, and non-empty query input validation
- [x] Non-blocking warning integration: if search query logging (MongoDB) fails, display a non-disruptive yellow warning label without losing or blocking search results
- [x] `HomeScreen`: added "Browse catalog" navigation button routing to `CatalogScreen`
- [x] Added "Back" button navigating to `HomeScreen` and ensuring explicit frame destruction (`winfo_exists() == False`)
- [x] Executed headless test scenario (Xvfb): catalog initial load → valid query search → empty match search → reset filters → search log failure resilience → clean frame destruction on back navigation

## v0.5.4 — Purchase
- [x] `CatalogScreen` extended: `Treeview` row selection + quantity field + "Buy selected" button
- [x] Purchase result displayed as an inline label rather than a `messagebox`: a modal `messagebox` creates its own event loop and causes the application to hang during headless tests unless "OK" is physically clicked; the inline label approach is consistent with how login/registration errors and search warnings are already displayed
- [x] User balance displayed in the screen header and updated immediately after purchase (`user.balance` is mutated in place—the same `User` object is passed between screens by reference, so `HomeScreen` will also reflect the updated balance upon reopening without an additional database query)
- [x] Book list refreshed (`_show_all()`) after purchase to ensure the displayed stock level is up to date
- [x] Headless scenario actually executed: purchase without selecting a row → error; invalid quantity (text, zero) → error; insufficient stock → error + confirmed that `rollback()` is called and the balance remains unchanged; successful purchase → confirmed that `commit()` is called exactly once, balance/stock/`Treeview`/result label all updated consistently, and the purchase was actually recorded in `PurchaseRepository`.

## v0.5.5 — Purchase history and balance
- [x] `gui/screens/history.py`: `Treeview` displaying the purchase list (`PurchaseService.history`); shows "No purchases yet." instead of an empty table if the history is empty.
- [x] `gui/screens/top_up_dialog.py`: Modal `Toplevel` (`grab_set()` blocks the parent window while the dialog is open); the result is passed via `on_success(new_balance)`—the calling screen decides how to update its balance display, rather than the dialog directly accessing another widget.
- [x] `HomeScreen`: "Purchase history" and "Top up balance" buttons; `balance_label` moved to an attribute so the dialog can update it via a callback.
- [x] Headless scenario actually executed: empty history → "No purchases yet."; history with two purchases → rows and columns correct; History↔Home navigation; invalid amount in dialog → error, dialog does not close; negative amount (business validation handled in `PurchaseService.top_up`, not during parsing) → error, balance remains unchanged; successful top-up → dialog closes, balance updated consistently across repository, `User` object, and `HomeScreen` label; actual flow via the `_open_top_up()` button verified separately, not just direct dialog invocation.

## v0.5.6 — Admin Panel
- [x] `gui/screens/admin.py`: hub with a book list; buttons for add/edit/delete/import/deleted books
- [x] `gui/screens/book_form_dialog.py`: single modal for adding and editing (`book=None` → add, `book=<Book>` → fields pre-filled) — avoid duplicating the form
- [x] `gui/screens/deleted_books.py`: list of soft-deleted books + restore functionality
- [x] `HomeScreen`: "Admin panel" button visible only if `user.is_admin` — same logic as in the console-based `UserMenu`
- [x] Import from file — `filedialog.askopenfilename()`; cancelling the selection (empty string) does not trigger the import

## v0.5.7 — Stability and Polish
- [x] `gui/dialogs.py`: `confirm()` — a unified point for yes/no confirmations. Used only for book deletion (matching the CLI, where `admin_menu` already prompts for `y/n`); intentionally *not* used for informational messages or errors, which remain inline labels (see the decision from v1.3).
- [x] **Threading — a clear decision was made, not just bypassed:** service calls remain synchronous within the main Tkinter thread. The rationale and criteria for revisiting this are documented in `README.md` rather than just kept in mind: the local database responds in tens of milliseconds, and `threading` would introduce real risk (Tkinter is not thread-safe and requires queue-based marshalling) to solve a problem that does not currently exist.
- [x] `gui/style.py`: switched from `default` to `clam` theme (consistent across Windows, macOS, and Linux); implemented a shared font with a fallback option in case `Segoe UI` is unavailable on the system
- [x] Replaced hardcoded `padx=12` values with a named constant `PAD` across the four affected screens (17 instances); adjusting the padding throughout the application now requires a single edit rather than a search across multiple files
- [x] Successfully executed a headless test scenario: verified deletion confirmation (Cancel → book not deleted; Confirm → book deleted); confirmed the `clam` theme is applied (`ttk.Style().theme_use() == "clam"`); verified that all four screens affected by the padding refactor (`Catalog`, `History`, `Admin`, `DeletedBooks`) still open without errors

## v0.6.0 — Bug fixes after a control review
- [x] Read connection runs with `autocommit`: no more stale balance / book lists / history / stock / price, and login works right after registration (reproduced on real MySQL 8.0)
- [x] `CLIENT.FOUND_ROWS`: `rowcount` means "rows matched" (saving an unchanged book, buying a free book)
- [x] Any unexpected error rolls back a purchase / a file import (no half-finished transactions left on the shared edit connection)
- [x] Explicit column list in `authenticate` (works with and without `users.is_admin`); `MYSQL_DB_NAME` validated and quoted
- [x] Input limits mirroring the schema (`../app/limits.py`); `parse_money` rejects NaN/Infinity/out-of-range; bcrypt 72-byte limit; UTF-8 BOM in imports
- [x] GUI: unhandled callback errors are logged and shown
- [x] `tests/integration` against a real MySQL (opt-in) + CI job `integration`
- [x] Automatic recovery after dropped MySQL connections (implemented in v0.8.6; see below)

## v0.7.0 — Windows executable (PyInstaller)
- [x] `bookstore.spec` + `../build_scripts/build.py` (single-file GUI build, `.env.example` staged next to the exe), `../requirements-build.txt`
- [x] `../app/env.py`: `.env` and the default log file are resolved relative to the exe, not the working directory
- [x] Verified with a real build (a Linux binary built by the same PyInstaller): all lazily imported screens are bundled; `.env` is found and `bookstore.log` is written next to the binary even when it is started from another folder; startup errors (missing `.env`, unreachable DB) are shown in a dialog
- [ ] Not verified: a real run of the `.exe` on a clean Windows machine (SmartScreen / antivirus on an unsigned binary)
- [ ] Not done: window/exe icon (needs a `.ico` file)

## v0.8.0 — GUI tests
- [x] `../tests/gui/`: pytest coverage of the GUI flows — login/registration, navigation and role-dependent buttons, catalog search, purchase, purchase history, top-up dialog, admin panel (add / edit / delete / restore / import): 87 screen tests. `test_gui_robustness.py` now lives in the same folder
- [x] Screens run against the **real services** on the existing fake repositories (no database); the tests check the exact messages a user sees. `GuiUserRepo` returns a copy of the user on login, like the real repository (the plain fake returns the stored object, which made a purchase subtract the price twice)
- [x] Blocking `messagebox.askyesno` / `filedialog.askopenfilename` are patched (the test sets the answer and reads what was asked); an exception inside a button callback or an unexpected message box fails the test instead of passing silently
- [x] The package is skipped when Tk or a display is missing, so a headless `pytest` still passes
- [x] CI: the `test` job installs `xvfb` and runs `xvfb-run -a pytest`, so the GUI tests run there instead of being skipped
- [x] Sanity check: 20 deliberate mutations of the screens (admin button always/never shown, balance or table not refreshed after a purchase, quantity `0` accepted, lost error/success messages, delete without confirmation, …) — all 20 caught by `tests/gui`
- [x] Windows / Python 3.14: `Tk()` itself failed at random in the first seconds of a run (`Can't find a usable init.tcl` / `tk.tcl`, `invalid command name "tcl_findLibrary"`; 9 of 10 runs, 1-2 tests each). `create_with_retry()` in `../tests/gui/conftest.py` retries window creation on exactly these Tcl library-loading errors (a `UserWarning` per retry; other errors, e.g. no display, are raised at once); covered by `../tests/gui/test_harness.py` (7 tests). With it `pytest tests/gui` passed 8 of 8 runs
- [ ] Not understood: the cause of the Tcl start-up failures — the retry absorbs the glitch (1-2 warnings per run on that machine), it does not remove it. `gc.collect()` between tests was tried and did not help

## v0.8.1 — Repository hygiene
- [x] Removed the stray `use_env_example.py`
- [x] Dependencies split: `../requirements.txt` (runtime only), `../requirements-dev.txt` (pytest, pytest-cov, ruff); `../requirements-build.txt` still builds on top of `requirements.txt`
- [x] CI: both jobs install `requirements-dev.txt`; pip cache keyed on both files
- [ ] Not verified: the CI run on GitHub and a rebuild of the exe from the slimmer environment

## v0.8.2 — Literal catalog search
- [x] Escape `\`, `%`, and `_` in catalog search queries and add an SQL `ESCAPE` clause so these characters match literally
- [x] Add unit coverage for the SQL and escaping helper, plus integration coverage for wildcard queries and title/author searches

## v0.8.3 — Local development and test databases
- [x] Configure separate persistent local MySQL services for the working catalog and integration tests
- [x] Add a guarded seed command for importing `books.txt` into an empty working database
- [x] Load integration-test settings from `.env` and restrict the runner to the local test database
- [x] Document setup, seeding, test execution, stopping containers, and preserving or intentionally deleting local database files

## v0.8.4 — Minimum registration password length
- [x] Require a minimum of 8 characters for newly registered passwords while preserving the 72-byte bcrypt limit
- [x] Show the password requirement in both CLI and GUI registration flows
- [x] Keep login behavior unchanged for accounts created before the requirement
- [x] Update unit, GUI, and integration tests for the rule and existing short-password accounts

## v0.8.5 — Quoted CSV fields and import feedback
- [x] Parse book imports as four-field CSV rows so quoted titles and authors can contain commas
- [x] Preserve compatibility with plain four-field files and UTF-8 BOMs
- [x] Report successfully imported and skipped rows, including skipped line numbers, in the GUI and CLI
- [x] Add unit, CLI, GUI, and integration coverage for quoted fields and malformed rows

## v0.8.6 — Recovery from dropped MySQL connections
- [x] Replace dropped read/edit connections automatically using the original connection settings
- [x] Retry failed reads once, but never automatically retry writes that may have reached the server
- [x] Roll back incomplete purchases after connection loss and allow subsequent operations to continue
- [x] Add provider unit tests and real-MySQL integration coverage for read recovery and purchase rollback
- [x] Run CI integration tests against runner-installed MySQL 8.0 without a Docker service image or Docker Hub credentials

## v1.0 — Release
- Packaging, final README/GUI screenshots
