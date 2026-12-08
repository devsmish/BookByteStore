from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from scripts import seed_local_db

HEADER = "ID,Title,Author,Price ($),Stock\n"


def test_read_books_preserves_ids_and_validates_values(tmp_path, monkeypatch):
    source = tmp_path / "books.txt"
    source.write_text(HEADER + "12,Book,Author,3.456,7\n", encoding="utf-8")
    monkeypatch.setattr(seed_local_db, "BOOKS_FILE", source)

    assert list(seed_local_db.read_books()) == [
        (12, "Book", "Author", Decimal("3.46"), 7),
    ]


@pytest.mark.parametrize(
    "rows",
    [
        "0,Book,Author,3.00,1\n",
        "1,Book,Author,not-a-price,1\n",
        "1,Book,Author,3.00,1\n1,Other,Author,4.00,1\n",
    ],
)
def test_read_books_rejects_invalid_rows(tmp_path, monkeypatch, rows):
    source = tmp_path / "books.txt"
    source.write_text(HEADER + rows, encoding="utf-8")
    monkeypatch.setattr(seed_local_db, "BOOKS_FILE", source)

    with pytest.raises(ValueError, match="Invalid books.txt row"):
        list(seed_local_db.read_books())


def test_seed_refuses_a_populated_books_table(tmp_path, monkeypatch):
    source = tmp_path / "books.txt"
    source.write_text(HEADER + "1,Book,Author,3.00,1\n", encoding="utf-8")
    monkeypatch.setattr(seed_local_db, "BOOKS_FILE", source)
    monkeypatch.setattr(seed_local_db, "init_db", MagicMock())

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (2,)
    monkeypatch.setattr(seed_local_db, "get_edit_connection", lambda: connection)

    with pytest.raises(RuntimeError, match="already contains 2 rows"):
        seed_local_db.seed_database()

    cursor.executemany.assert_not_called()
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_seed_imports_books_in_batches_and_commits_once(tmp_path, monkeypatch):
    source = tmp_path / "books.txt"
    source.write_text(HEADER + "12,Book,Author,3.00,7\n", encoding="utf-8")
    monkeypatch.setattr(seed_local_db, "BOOKS_FILE", source)
    monkeypatch.setattr(seed_local_db, "init_db", MagicMock())

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (0,)
    monkeypatch.setattr(seed_local_db, "get_edit_connection", lambda: connection)

    assert seed_local_db.seed_database() == 1

    cursor.executemany.assert_called_once()
    assert cursor.executemany.call_args.args[1] == [
        (12, "Book", "Author", Decimal("3.00"), 7),
    ]
    connection.commit.assert_called_once()
    connection.close.assert_called_once()
