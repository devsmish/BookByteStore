"""The CLI import reports its summary and individual skipped rows."""
import pytest

from app.services.admin_service import AdminService
from app.user_interface.admin_menu import MAX_PRINTED_SKIPS, AdminMenu


@pytest.fixture
def menu(book_repo):
    return AdminMenu(AdminService(book_repo))


def run_import(menu, monkeypatch, path):
    monkeypatch.setattr("builtins.input", lambda prompt="": str(path))
    menu._import_from_file()


def test_prints_summary_and_reasons_for_skipped_rows(menu, monkeypatch, capsys, tmp_path):
    path = tmp_path / "books.txt"
    path.write_text(
        '"Dune, Part One",Herbert,10.00,5\nbroken line\nBad,Price,x,1\n',
        encoding="utf-8",
    )

    run_import(menu, monkeypatch, path)

    output = capsys.readouterr().out
    assert "1 row imported; 5 copies added. 2 rows skipped (lines 2, 3)." in output
    assert "line 2: expected 4 fields, found 1" in output
    assert "line 3: invalid price" in output


def test_prints_summary_when_nothing_was_skipped(menu, monkeypatch, capsys, tmp_path):
    path = tmp_path / "books.txt"
    path.write_text("New,Author,1.00,2\n", encoding="utf-8")

    run_import(menu, monkeypatch, path)

    assert capsys.readouterr().out.strip() == "1 row imported; 2 copies added."


def test_truncates_long_lists_of_skipped_rows(menu, monkeypatch, capsys, tmp_path):
    path = tmp_path / "books.txt"
    path.write_text("garbage\n" * (MAX_PRINTED_SKIPS + 5), encoding="utf-8")

    run_import(menu, monkeypatch, path)

    output = capsys.readouterr().out
    assert output.count("expected 4 fields, found 1") == MAX_PRINTED_SKIPS
    assert "... and 5 more (see the log)" in output


def test_missing_file(menu, monkeypatch, capsys, tmp_path):
    run_import(menu, monkeypatch, tmp_path / "missing.txt")

    assert "File not found" in capsys.readouterr().out
