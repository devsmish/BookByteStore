"""Connection recovery is bounded and never replays writes."""
from unittest.mock import Mock

import pymysql
import pytest

from app.database import ConnectionProvider, DatabaseConnectionError


def lost_connection():
    return pymysql.err.OperationalError(2013, "Lost connection to MySQL server during query")


def connection_with_cursor(cursor):
    connection = Mock()
    connection.cursor.return_value = cursor
    connection.thread_id.return_value = 123
    return connection


def test_provider_uses_a_healthy_connection_without_reconnecting():
    cursor = Mock()
    cursor.fetchall.return_value = [("Dune",)]
    connection = connection_with_cursor(cursor)
    factory = Mock(return_value=connection)
    provider = ConnectionProvider(factory, read_only=True)

    with provider.cursor() as active_cursor:
        active_cursor.execute("SELECT title FROM books")
        assert active_cursor.fetchall() == [("Dune",)]

    factory.assert_called_once_with()
    cursor.execute.assert_called_once_with("SELECT title FROM books", None)


def test_provider_retries_a_read_once_after_reconnecting():
    failed_cursor = Mock()
    failed_cursor.execute.side_effect = lost_connection()
    recovered_cursor = Mock()
    recovered_cursor.fetchall.return_value = [("Dune",)]
    failed_connection = connection_with_cursor(failed_cursor)
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[failed_connection, recovered_connection])
    provider = ConnectionProvider(factory, read_only=True)

    with provider.cursor() as cursor:
        cursor.execute("SELECT title FROM books")
        assert cursor.fetchall() == [("Dune",)]

    assert factory.call_count == 2
    failed_connection.close.assert_called_once_with()
    recovered_cursor.execute.assert_called_once_with("SELECT title FROM books", None)


def test_edit_provider_retries_a_read_only_before_a_transaction_starts():
    failed_cursor = Mock()
    failed_cursor.execute.side_effect = lost_connection()
    recovered_cursor = Mock()
    failed_connection = connection_with_cursor(failed_cursor)
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[failed_connection, recovered_connection])
    provider = ConnectionProvider(factory)

    with provider.cursor() as cursor:
        cursor.execute("SELECT id FROM books")

    assert factory.call_count == 2
    recovered_cursor.execute.assert_called_once_with("SELECT id FROM books", None)


def test_provider_does_not_retry_a_write_and_recovers_for_the_next_operation():
    failed_cursor = Mock()
    failed_cursor.execute.side_effect = lost_connection()
    recovered_cursor = Mock()
    recovered_cursor.execute.return_value = 1
    failed_connection = connection_with_cursor(failed_cursor)
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[failed_connection, recovered_connection])
    provider = ConnectionProvider(factory)

    with pytest.raises(DatabaseConnectionError, match="operation was not retried"):
        with provider.cursor() as cursor:
            cursor.execute("UPDATE books SET stock = stock - 1 WHERE id = %s", (1,))

    with provider.cursor() as cursor:
        cursor.execute("UPDATE books SET stock = stock - 1 WHERE id = %s", (1,))

    failed_cursor.execute.assert_called_once()
    recovered_cursor.execute.assert_called_once()
    assert factory.call_count == 2


def test_provider_does_not_retry_a_batch_write_after_connection_loss():
    failed_cursor = Mock()
    failed_cursor.executemany.side_effect = lost_connection()
    recovered_cursor = Mock()
    failed_connection = connection_with_cursor(failed_cursor)
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[failed_connection, recovered_connection])
    provider = ConnectionProvider(factory)

    with pytest.raises(DatabaseConnectionError, match="batch operation was not retried"):
        with provider.cursor() as cursor:
            cursor.executemany("INSERT INTO books (title) VALUES (%s)", [("Dune",)])

    failed_cursor.executemany.assert_called_once()
    recovered_cursor.executemany.assert_not_called()
    assert factory.call_count == 2


def test_edit_provider_does_not_retry_a_read_inside_a_write_transaction():
    first_cursor = Mock()
    first_cursor.execute.return_value = 1
    lost_cursor = Mock()
    lost_cursor.execute.side_effect = lost_connection()
    first_connection = Mock()
    first_connection.cursor.side_effect = [first_cursor, lost_cursor]
    recovered_cursor = Mock()
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[first_connection, recovered_connection])
    provider = ConnectionProvider(factory)

    with provider.cursor() as cursor:
        cursor.execute("UPDATE books SET stock = stock - 1 WHERE id = %s", (1,))

    with pytest.raises(DatabaseConnectionError, match="operation was not retried"):
        with provider.cursor() as cursor:
            cursor.execute("SELECT stock FROM books WHERE id = %s", (1,))

    lost_cursor.execute.assert_called_once_with("SELECT stock FROM books WHERE id = %s", (1,))
    assert factory.call_count == 2
    recovered_cursor.execute.assert_not_called()


def test_edit_provider_does_not_retry_fetch_inside_a_write_transaction():
    write_cursor = Mock()
    write_cursor.execute.return_value = 1
    read_cursor = Mock()
    read_cursor.fetchall.side_effect = lost_connection()
    first_connection = Mock()
    first_connection.cursor.side_effect = [write_cursor, read_cursor]
    recovered_cursor = Mock()
    recovered_connection = connection_with_cursor(recovered_cursor)
    factory = Mock(side_effect=[first_connection, recovered_connection])
    provider = ConnectionProvider(factory)

    with provider.cursor() as cursor:
        cursor.execute("UPDATE books SET stock = stock - 1 WHERE id = %s", (1,))

    with pytest.raises(DatabaseConnectionError, match="operation was not retried"):
        with provider.cursor() as cursor:
            cursor.execute("SELECT stock FROM books WHERE id = %s", (1,))
            cursor.fetchall()

    read_cursor.fetchall.assert_called_once_with()
    recovered_cursor.execute.assert_not_called()
    assert factory.call_count == 2


def test_provider_bounds_read_retries_when_connections_keep_dropping():
    first_cursor = Mock()
    first_cursor.execute.side_effect = lost_connection()
    second_cursor = Mock()
    second_cursor.execute.side_effect = pymysql.err.InterfaceError(0, "connection is closed")
    first_connection = connection_with_cursor(first_cursor)
    second_connection = connection_with_cursor(second_cursor)
    third_connection = connection_with_cursor(Mock())
    factory = Mock(side_effect=[first_connection, second_connection, third_connection])
    provider = ConnectionProvider(factory, read_only=True)

    with pytest.raises(DatabaseConnectionError, match="operation was not retried"):
        with provider.cursor() as cursor:
            cursor.execute("SELECT title FROM books")

    assert first_cursor.execute.call_count == 1
    assert second_cursor.execute.call_count == 1
    assert factory.call_count == 3

    with provider.cursor() as cursor:
        cursor.execute("SELECT title FROM books")


def test_provider_reports_reconnect_failure_without_looping():
    cursor = Mock()
    cursor.execute.side_effect = lost_connection()
    connection = connection_with_cursor(cursor)
    factory = Mock(side_effect=[connection, pymysql.err.OperationalError(2003, "connection refused")])
    provider = ConnectionProvider(factory, read_only=True)

    with pytest.raises(DatabaseConnectionError, match="Could not connect"):
        with provider.cursor() as active_cursor:
            active_cursor.execute("SELECT title FROM books")

    assert factory.call_count == 2
