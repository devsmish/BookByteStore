from decimal import Decimal

import pytest

from app.exceptions import BookNotFoundError, InvalidInputError
from app.models import ImportResult, SkippedRow
from app.services.admin_service import AdminService


@pytest.fixture
def admin_service(book_repo):
    return AdminService(book_repo)


def test_add_book(admin_service, book_repo):
    admin_service.add_book("New", "Author", Decimal("5.00"), 3)
    assert len(book_repo.books) == 2


def test_add_book_rejects_empty_title(admin_service):
    with pytest.raises(InvalidInputError):
        admin_service.add_book("", "Author", Decimal("5.00"), 3)


def test_add_book_rejects_negative_price(admin_service):
    with pytest.raises(InvalidInputError):
        admin_service.add_book("T", "A", Decimal("-1.00"), 3)


def test_add_book_rejects_negative_stock(admin_service):
    with pytest.raises(InvalidInputError):
        admin_service.add_book("T", "A", Decimal("1.00"), -3)


def test_update_book(admin_service, book_repo):
    admin_service.update_book(1, "Dune (Updated)", "Herbert", Decimal("12.00"), 10)
    assert book_repo.books[1].title == "Dune (Updated)"
    assert book_repo.books[1].price == Decimal("12.00")


def test_update_nonexistent_book_raises(admin_service):
    with pytest.raises(BookNotFoundError):
        admin_service.update_book(999, "T", "A", Decimal("1.00"), 1)


def test_delete_and_restore_book(admin_service, book_repo):
    admin_service.delete_book(1)
    assert book_repo.books[1].deleted_at is not None
    assert len(admin_service.list_deleted_books()) == 1

    admin_service.restore_book(1)
    assert book_repo.books[1].deleted_at is None
    assert admin_service.list_deleted_books() == []


def test_delete_already_deleted_book_raises(admin_service):
    admin_service.delete_book(1)
    with pytest.raises(BookNotFoundError):
        admin_service.delete_book(1)


def test_restore_non_deleted_book_raises(admin_service):
    with pytest.raises(BookNotFoundError):
        admin_service.restore_book(1)


def test_import_from_file_creates_and_merges(admin_service, book_repo, tmp_path):
    file = tmp_path / "books.txt"
    file.write_text(
        "Dune,Herbert,10.00,5\n"            # merges into an existing book
        "New Book,New Author,7.50,2\n"      # creates a new book
        "bad,line,only,three,parts\n"       # skipped: incorrect number of columns
        "Bad Price,Author,notanumber,3\n"   # skipped: invalid price
    )

    result = admin_service.import_from_file(str(file))

    assert result == ImportResult(
        added=5 + 2,
        rows=2,
        skipped=[
            SkippedRow(3, "expected 4 fields, found 5"),
            SkippedRow(4, "invalid price"),
        ],
    )
    assert book_repo.books[1].stock == 10
    assert any(b.title == "New Book" for b in book_repo.books.values())


def test_import_from_file_missing_file_raises(admin_service):
    with pytest.raises(FileNotFoundError):
        admin_service.import_from_file("/nonexistent/path.txt")


@pytest.mark.parametrize("title,author,price,stock", [
    ("T" * 201, "A", Decimal("1.00"), 1),
    ("T", "A" * 101, Decimal("1.00"), 1),
    ("T", "A", Decimal("100000000.00"), 1),
    ("T", "A", Decimal("1.00"), 2_147_483_648),
])
def test_add_book_rejects_values_that_do_not_fit_the_schema(admin_service, title, author, price, stock):
    with pytest.raises(InvalidInputError):
        admin_service.add_book(title, author, price, stock)


def test_add_book_accepts_the_schema_maximums(admin_service, book_repo):
    admin_service.add_book("T" * 200, "A" * 100, Decimal("99999999.99"), 2_147_483_647)
    assert len(book_repo.books) == 2


def test_import_ignores_a_utf8_bom(admin_service, book_repo, tmp_path):
    path = tmp_path / "books.txt"
    path.write_bytes(b"\xef\xbb\xbfFresh,Author,5.00,2\n")

    result = admin_service.import_from_file(str(path))

    assert result.rows == 1
    assert result.skipped == []
    assert any(b.title == "Fresh" for b in book_repo.books.values())


def test_import_skips_rows_that_would_violate_the_schema(admin_service, book_repo, tmp_path):
    path = tmp_path / "books.txt"
    path.write_text(
        "Good,Author,5.00,2\n"
        ",NoTitle,5.00,2\n"            # empty title
        "Negative,Author,5.00,-3\n"    # negative stock
        "Huge,Author,1e50,1\n"         # does not fit DECIMAL(10,2)
        + "L" * 201 + ",Author,5.00,1\n"  # title longer than the column
    )

    result = admin_service.import_from_file(str(path))

    assert result.added == 2
    assert result.rows == 1
    assert [row.line for row in result.skipped] == [2, 3, 4, 5]
    assert sorted(b.title for b in book_repo.books.values()) == ["Dune", "Good"]


def test_import_rolls_back_everything_if_it_fails_midway(admin_service, book_repo, tmp_path, monkeypatch):
    path = tmp_path / "books.txt"
    path.write_text("One,Author,5.00,1\nTwo,Author,5.00,1\n")
    calls = []
    original = book_repo.upsert_by_title_author

    def fail_on_second(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("connection lost")
        return original(*args, **kwargs)

    monkeypatch.setattr(book_repo, "upsert_by_title_author", fail_on_second)

    with pytest.raises(RuntimeError):
        admin_service.import_from_file(str(path))

    assert book_repo.rolled_back is True


def write_lines(tmp_path, *lines, bom=False, newline="\n"):
    path = tmp_path / "books.txt"
    data = newline.join(lines) + newline
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data.encode("utf-8"))
    return str(path)


def titles(book_repo):
    return sorted(book.title for book in book_repo.books.values())


def test_import_accepts_a_quoted_title_with_a_comma(admin_service, book_repo, tmp_path):
    path = write_lines(tmp_path, '"Dune, Part One",Herbert,10.00,5')

    result = admin_service.import_from_file(path)

    assert (result.added, result.rows, result.skipped) == (5, 1, [])
    assert "Dune, Part One" in titles(book_repo)


def test_import_accepts_a_quoted_author_and_escaped_quotes(admin_service, book_repo, tmp_path):
    path = write_lines(tmp_path, '"The ""Big"" Book","Herbert, Frank",10.00,1')

    admin_service.import_from_file(path)

    book = next(book for book in book_repo.books.values() if book.title.startswith("The"))
    assert (book.title, book.author) == ('The "Big" Book', "Herbert, Frank")


def test_import_plain_files_work_as_before_including_spaces_around_fields(admin_service, book_repo, tmp_path):
    path = write_lines(
        tmp_path,
        "Plain,Author,1.50,2",
        "  Spaced ,  Other Author , 2.00 , 3 ",
        'Dune,  "Herbert",10,1',
    )

    result = admin_service.import_from_file(path)

    assert result.skipped == []
    assert titles(book_repo) == ["Dune", "Plain", "Spaced"]
    assert next(book for book in book_repo.books.values() if book.title == "Spaced").author == "Other Author"


def test_import_a_bom_in_front_of_a_quoted_first_field(admin_service, book_repo, tmp_path):
    path = write_lines(tmp_path, '"Dune, Part One",Herbert,10.00,5', bom=True)

    result = admin_service.import_from_file(path)

    assert result.skipped == []
    assert "Dune, Part One" in titles(book_repo)


def test_import_unterminated_quote_skips_only_its_own_line(admin_service, book_repo, tmp_path):
    path = write_lines(
        tmp_path,
        "First,Author,1.00,1",
        '"Broken,Author,5.00,1',
        "Last,Author,2.00,1",
    )

    result = admin_service.import_from_file(path)

    assert [(row.line, row.reason) for row in result.skipped] == [(2, "malformed line (check the quotes)")]
    assert result.rows == 2
    assert titles(book_repo) == ["Dune", "First", "Last"]


def test_import_text_after_a_closing_quote_is_malformed(admin_service, tmp_path):
    path = write_lines(tmp_path, '"Dune" Part One,Herbert,10.00,5')

    result = admin_service.import_from_file(path)

    assert [row.reason for row in result.skipped] == ["malformed line (check the quotes)"]


def test_import_comma_in_an_unquoted_title_is_still_skipped_and_reported(admin_service, tmp_path):
    path = write_lines(tmp_path, "Dune, Part One,Herbert,10.00,5")

    result = admin_service.import_from_file(path)

    assert [(row.line, row.reason) for row in result.skipped] == [(1, "expected 4 fields, found 5")]


def test_import_reports_the_line_numbers_of_skipped_rows(admin_service, tmp_path):
    path = write_lines(
        tmp_path,
        "Good,Author,1.00,1",
        "only,three,fields",
        "",
        "Bad Stock,Author,1.00,x",
        "Also Good,Author,2.00,1",
    )

    result = admin_service.import_from_file(path)

    assert (result.rows, result.added) == (2, 2)
    assert [(row.line, row.reason) for row in result.skipped] == [
        (2, "expected 4 fields, found 3"),
        (4, "invalid stock"),
    ]


def test_import_blank_lines_are_not_counted_as_skipped(admin_service, tmp_path):
    path = write_lines(tmp_path, "", "Good,Author,1.00,1", "   ", "")

    result = admin_service.import_from_file(path)

    assert (result.rows, result.skipped) == (1, [])


def test_import_handles_windows_line_endings(admin_service, book_repo, tmp_path):
    path = write_lines(tmp_path, '"A, B",Author,1.00,1', "C,Author,2.00,1", newline="\r\n")

    result = admin_service.import_from_file(path)

    assert result.skipped == []
    assert titles(book_repo) == ["A, B", "C", "Dune"]


def test_import_result_of_an_empty_file(admin_service, tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("")

    assert admin_service.import_from_file(str(path)) == ImportResult(added=0, rows=0, skipped=[])
