import os
import re

import pymysql
from dotenv import load_dotenv
from pymysql.constants import CLIENT

from app.env import get_env_path
from app.exceptions import BookstoreError
from app.logging_config import get_logger

load_dotenv(get_env_path())

logger = get_logger(__name__)

db_name = os.getenv("MYSQL_DB_NAME")

config_read = {
    "host": os.getenv("MYSQL_READ_HOST"),
    "port": int(os.getenv("MYSQL_READ_PORT", 3306)),
    "user": os.getenv("MYSQL_READ_USER"),
    "password": os.getenv("MYSQL_READ_PASSWORD"),
}

config_edit = {
    "host": os.getenv("MYSQL_EDIT_HOST"),
    "port": int(os.getenv("MYSQL_EDIT_PORT", 3306)),
    "user": os.getenv("MYSQL_EDIT_USER"),
    "password": os.getenv("MYSQL_EDIT_PASSWORD"),
}


class DatabaseConnectionError(BookstoreError):
    """A clear error message instead of a raw traceback from PyMySQL."""


_CONNECTION_ERROR_CODES = {2006, 2013, 2014, 2045, 2055}


def _is_connection_error(error):
    if isinstance(error, pymysql.err.OperationalError):
        return bool(error.args) and error.args[0] in _CONNECTION_ERROR_CODES
    return isinstance(error, pymysql.err.InterfaceError) and (not error.args or error.args[0] == 0)


class ConnectionProvider:
    """Keep a live connection and transparently retry a failed read once on a new connection."""

    def __init__(self, connection_factory, read_only=False):
        self._connection_factory = connection_factory
        self._read_only = read_only
        self._connection = self._open_connection()
        self._transaction_active = False

    def _open_connection(self):
        try:
            return self._connection_factory()
        except pymysql.MySQLError as error:
            logger.error("Could not open database connection: %s", error)
            raise DatabaseConnectionError(f"Could not connect to the database: {error}") from error

    def _ensure_connection(self):
        if self._connection is None:
            self._connection = self._open_connection()
        return self._connection

    def _replace_connection(self):
        previous = self._connection
        self._connection = None
        self._transaction_active = False
        if previous is not None:
            try:
                previous.close()
            except pymysql.MySQLError:
                logger.debug("Error closing a lost database connection", exc_info=True)
        self._ensure_connection()

    @staticmethod
    def _is_read_query(query):
        if isinstance(query, bytes):
            query = query.decode("ascii", errors="ignore")
        query = query.lstrip().upper()
        return query.startswith("SELECT") and not any(
            clause in query for clause in (" FOR UPDATE", " LOCK IN SHARE MODE")
        )

    def _execute(self, query, args=None, cursor_args=(), cursor_kwargs=None, retry_reads=True):
        cursor_kwargs = cursor_kwargs or {}
        is_read = self._is_read_query(query)
        retry_read = retry_reads and is_read and (self._read_only or not self._transaction_active)

        for attempt in range(2 if retry_read else 1):
            cursor = None
            try:
                cursor = self._ensure_connection().cursor(*cursor_args, **cursor_kwargs)
                cursor.execute(query, args)
                if not is_read:
                    self._transaction_active = True
                return cursor
            except Exception as error:
                if cursor is not None:
                    try:
                        cursor.close()
                    except pymysql.MySQLError:
                        logger.debug("Error closing a failed database cursor", exc_info=True)
                if not _is_connection_error(error):
                    raise

                logger.warning("Database connection was lost while executing a query")
                try:
                    self._replace_connection()
                except DatabaseConnectionError as reconnect_error:
                    raise reconnect_error from error

                if retry_read and attempt == 0:
                    continue
                raise DatabaseConnectionError(
                    "The database connection was lost. The current operation was not retried; please try again."
                ) from error

    def _executemany(self, query, args, cursor_args=(), cursor_kwargs=None):
        cursor_kwargs = cursor_kwargs or {}
        cursor = None
        try:
            cursor = self._ensure_connection().cursor(*cursor_args, **cursor_kwargs)
            cursor.executemany(query, args)
            self._transaction_active = True
            return cursor
        except Exception as error:
            if cursor is not None:
                try:
                    cursor.close()
                except pymysql.MySQLError:
                    logger.debug("Error closing a failed database cursor", exc_info=True)
            if not _is_connection_error(error):
                raise

            logger.warning("Database connection was lost while executing a batch")
            try:
                self._replace_connection()
            except DatabaseConnectionError as reconnect_error:
                raise reconnect_error from error
            raise DatabaseConnectionError(
                "The database connection was lost. The batch operation was not retried; please try again."
            ) from error

    def cursor(self, *args, **kwargs):
        return _ProviderCursor(self, args, kwargs)

    @property
    def connection_id(self):
        """Expose the current server connection id for diagnostics and integration tests."""
        connection = self._ensure_connection()
        return connection.thread_id()

    def commit(self):
        try:
            self._ensure_connection().commit()
        except Exception as error:
            if not _is_connection_error(error):
                raise
            logger.warning("Database connection was lost while committing")
            try:
                self._replace_connection()
            except DatabaseConnectionError as reconnect_error:
                raise reconnect_error from error
            raise DatabaseConnectionError(
                "The database connection was lost while committing; the operation outcome may be unknown."
            ) from error
        self._transaction_active = False

    def rollback(self):
        try:
            self._ensure_connection().rollback()
        except Exception as error:
            if not _is_connection_error(error):
                raise
            logger.warning("Database connection was lost while rolling back")
            self._replace_connection()
        self._transaction_active = False

    def close(self):
        connection = self._connection
        self._connection = None
        self._transaction_active = False
        if connection is not None:
            connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


class _ProviderCursor:
    def __init__(self, provider, cursor_args, cursor_kwargs):
        self._provider = provider
        self._cursor_args = cursor_args
        self._cursor_kwargs = cursor_kwargs
        self._cursor = None
        self._query = None
        self._query_args = None

    def execute(self, query, args=None):
        self._query = query
        self._query_args = args
        self._cursor = self._provider._execute(query, args, self._cursor_args, self._cursor_kwargs)
        return self._cursor.rowcount

    def executemany(self, query, args):
        self._query = query
        self._query_args = args
        self._cursor = self._provider._executemany(query, args, self._cursor_args, self._cursor_kwargs)
        return self._cursor.rowcount

    def _fetch(self, method, *args):
        try:
            return getattr(self._cursor, method)(*args)
        except Exception as error:
            if not _is_connection_error(error):
                raise

            logger.warning("Database connection was lost while fetching query results")
            transaction_was_active = self._provider._transaction_active
            try:
                self._provider._replace_connection()
            except DatabaseConnectionError as reconnect_error:
                raise reconnect_error from error

            is_read = self._provider._is_read_query(self._query)
            retry_read = is_read and (self._provider._read_only or not transaction_was_active)
            if not retry_read:
                raise DatabaseConnectionError(
                    "The database connection was lost. The current operation was not retried; please try again."
                ) from error

            try:
                self._cursor = self._provider._execute(
                    self._query,
                    self._query_args,
                    self._cursor_args,
                    self._cursor_kwargs,
                    retry_reads=False,
                )
                return getattr(self._cursor, method)(*args)
            except DatabaseConnectionError:
                raise
            except Exception as retry_error:
                if _is_connection_error(retry_error):
                    try:
                        self._provider._replace_connection()
                    except DatabaseConnectionError as reconnect_error:
                        raise reconnect_error from retry_error
                    raise DatabaseConnectionError(
                        "The database connection was lost. The read operation could not be retried."
                    ) from retry_error
                raise

    def fetchone(self):
        return self._fetch("fetchone")

    def fetchmany(self, size=None):
        if size is None:
            return self._fetch("fetchmany")
        return self._fetch("fetchmany", size)

    def fetchall(self):
        return self._fetch("fetchall")

    def close(self):
        if self._cursor is not None:
            self._cursor.close()
            self._cursor = None

    def __getattr__(self, name):
        if self._cursor is None:
            raise AttributeError(name)
        return getattr(self._cursor, name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


_DB_NAME_RE = re.compile(r"[A-Za-z0-9_]+")


def _require_db_name():
    """Fail early and clearly instead of e.g. running `CREATE DATABASE None`."""
    if not db_name:
        raise DatabaseConnectionError("MYSQL_DB_NAME is not set. Check the .env file!")
    if not _DB_NAME_RE.fullmatch(db_name):
        raise DatabaseConnectionError("MYSQL_DB_NAME may contain only letters, digits and underscores.")
    return db_name


def _connect(config, role, database=None):
    missing = [k for k in ("host", "user", "password") if not config.get(k)]
    if missing:
        env_vars = ", ".join(f"MYSQL_{role.upper()}_{m.upper()}" for m in missing)
        logger.error("Missing env vars for %s connection: %s", role, env_vars)
        raise DatabaseConnectionError(
            f"Environment variables for the {role} connection are not set: " f"{env_vars}. Check the .env file!!!"
        )

    conn_kwargs = config.copy()
    if database:
        conn_kwargs["database"] = database

    # rowcount must mean "rows matched by the WHERE", not "rows whose value changed": services
    # read `rowcount == 0` as "no such row" (e.g. saving a book without edits, a free purchase).
    conn_kwargs["client_flag"] = CLIENT.FOUND_ROWS
    if role == "read":
        # Read-only connection: no transaction. Without this it keeps ONE transaction open for the
        # whole session and, under the default REPEATABLE READ, keeps seeing the data as it was at
        # its first SELECT - never the commits made through the edit connection.
        conn_kwargs["autocommit"] = True

    try:
        return pymysql.connect(**conn_kwargs)
    except pymysql.err.OperationalError as e:
        logger.error("Failed to connect to MySQL (%s, host=%s): %s", role, config["host"], e)
        raise DatabaseConnectionError(f"Failed to connect to MySQL ({role}, host={config['host']}): {e}") from e


def get_read_connection(select_db: bool = True):
    database = _require_db_name() if select_db else None
    return ConnectionProvider(lambda: _connect(config_read, "read", database=database), read_only=True)


def get_edit_connection(select_db: bool = True):
    database = _require_db_name() if select_db else None
    return ConnectionProvider(lambda: _connect(config_edit, "edit", database=database))


def init_db():
    """Creates the database and tables. Requires an edit user with the CREATE privilege."""
    name = _require_db_name()
    with get_edit_connection(select_db=False) as connection:
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{name}`")
            cursor.execute(f"USE `{name}`")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS books (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    title VARCHAR(200),
                    author VARCHAR(100),
                    price DECIMAL(10,2),
                    stock INT CHECK (stock >= 0),
                    deleted_at DATETIME NULL DEFAULT NULL
                )
            """)

            try:
                cursor.execute("""
                    ALTER TABLE books
                    ADD COLUMN deleted_at DATETIME NULL DEFAULT NULL
                """)
            except pymysql.err.OperationalError as e:
                if e.args[0] != 1060:  # 1060: Duplicate column name
                    raise

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(100) UNIQUE,
                    password VARCHAR(255),
                    balance DECIMAL(10,2) CHECK (balance >= 0),
                    is_admin BOOLEAN NOT NULL DEFAULT FALSE
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT,
                    book_id INT,
                    quantity INT,
                    purchase_date DATE,
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    FOREIGN KEY (book_id) REFERENCES books(id)
                )
            """)
            connection.commit()
