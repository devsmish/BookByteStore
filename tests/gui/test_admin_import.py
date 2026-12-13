"""Admin panel tests for catalog file import."""
from decimal import Decimal

import pytest

from app.models import Book
from tests.gui.helpers import click, color, tree_rows


@pytest.fixture
def admin(h):
    h.books.add(Book(id=None, title="Emma", author="Austen", price=Decimal("7.50"), stock=3))
    return h.open_admin()


def write_books_file(tmp_path, text):
    path = tmp_path / "books.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_import_adds_new_books_and_merges_existing(h, admin, tmp_path):
    h.dialogs.file_answer = write_books_file(
        tmp_path, "Dune,Herbert,10.00,5\nHamlet,Shakespeare,12.50,3\n"
    )
    click(admin, "Import from file...")

    assert admin.result_label.cget("text") == "2 rows imported; 8 copies added."
    assert color(admin.result_label) == "green"
    rows = tree_rows(admin.tree)
    assert ("Dune", "Herbert", "$10.00", "10") in rows
    assert ("Hamlet", "Shakespeare", "$12.50", "3") in rows


def test_import_accepts_a_quoted_title_with_a_comma(h, admin, tmp_path):
    h.dialogs.file_answer = write_books_file(tmp_path, '"Dune, Part One",Herbert,10.00,5\n')
    click(admin, "Import from file...")

    assert ("Dune, Part One", "Herbert", "$10.00", "5") in tree_rows(admin.tree)
    assert admin.result_label.cget("text") == "1 row imported; 5 copies added."


def test_import_reports_the_number_and_line_numbers_of_skipped_rows(h, admin, tmp_path):
    h.dialogs.file_answer = write_books_file(
        tmp_path, "Hamlet,Shakespeare,12.50,3\nnot a valid line\n\nBad,Price,x,1\n"
    )
    click(admin, "Import from file...")

    assert admin.result_label.cget("text") == (
        "1 row imported; 3 copies added. 2 rows skipped (lines 2, 4)."
    )
    assert color(admin.result_label) == "darkorange"


def test_import_with_no_valid_rows_is_shown_in_red(h, admin, tmp_path):
    h.dialogs.file_answer = write_books_file(tmp_path, "garbage\nmore,garbage\n")
    click(admin, "Import from file...")

    assert admin.result_label.cget("text") == "0 rows imported; 0 copies added. 2 rows skipped (lines 1, 2)."
    assert color(admin.result_label) == "red"
    assert len(tree_rows(admin.tree)) == 2


def test_cancelled_import_changes_nothing(h, admin):
    before = tree_rows(admin.tree)
    h.dialogs.file_answer = ""
    click(admin, "Import from file...")

    assert admin.result_label.cget("text") == ""
    assert tree_rows(admin.tree) == before


def test_missing_import_file_shows_an_error(h, admin, tmp_path):
    missing = str(tmp_path / "missing.txt")
    h.dialogs.file_answer = missing
    click(admin, "Import from file...")

    assert admin.result_label.cget("text") == f"File not found: {missing}"
    assert color(admin.result_label) == "red"
