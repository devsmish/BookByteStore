import csv

from app.exceptions import BookNotFoundError, InvalidInputError
from app.limits import MAX_AUTHOR_LEN, MAX_INT, MAX_MONEY, MAX_TITLE_LEN
from app.logging_config import get_logger
from app.models import Book, ImportResult, SkippedRow
from app.money import parse_money

logger = get_logger(__name__)

IMPORT_FIELD_COUNT = 4
MAX_LOGGED_SKIPS = 50


class AdminService:
    def __init__(self, book_repository):
        self._books = book_repository

    def list_books(self):
        return self._books.get_all()

    def get_book(self, book_id):
        book = self._books.get_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        return book

    def add_book(self, title, author, price, stock):
        self._validate(title, author, price, stock)
        self._books.add(Book(id=None, title=title.strip(), author=author.strip(), price=price, stock=stock))
        logger.info("Admin added book '%s' by %s (price=%s, stock=%s)", title, author, price, stock)

    def update_book(self, book_id, title, author, price, stock):
        self._validate(title, author, price, stock)
        book = Book(id=book_id, title=title.strip(), author=author.strip(), price=price, stock=stock)
        if not self._books.update(book):
            raise BookNotFoundError(book_id)
        logger.info("Admin updated book #%s: '%s' by %s (price=%s, stock=%s)", book_id, title, author, price, stock)

    def delete_book(self, book_id):
        if not self._books.delete(book_id):
            raise BookNotFoundError(book_id)
        logger.info("Admin deleted (soft) book #%s", book_id)

    def list_deleted_books(self):
        return self._books.get_deleted()

    def restore_book(self, book_id):
        if not self._books.restore(book_id):
            raise BookNotFoundError(book_id)
        logger.info("Admin restored book #%s", book_id)

    def import_from_file(self, filename):
        """Import one title, author, price, stock record per line; quoted fields may contain commas."""
        added = 0
        rows = 0
        skipped = []
        try:
            with open(filename, encoding="utf-8-sig") as file:
                for line_number, line in enumerate(file, start=1):
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        title, author, price, stock = self._parse_import_line(text)
                    except InvalidInputError as exc:
                        skipped.append(SkippedRow(line_number, str(exc)))
                        continue
                    self._books.upsert_by_title_author(title, author, price, stock)
                    added += stock
                    rows += 1
            self._books.commit()
        except Exception:
            self._books.rollback()
            raise
        for row in skipped[:MAX_LOGGED_SKIPS]:
            logger.warning("Import from '%s': line %s skipped: %s", filename, row.line, row.reason)
        logger.info(
            "Imported %s copies from %s rows in file '%s' (%s rows skipped)",
            added,
            rows,
            filename,
            len(skipped),
        )
        return ImportResult(added=added, rows=rows, skipped=skipped)

    @classmethod
    def _parse_import_line(cls, text):
        try:
            fields = next(csv.reader([text], skipinitialspace=True, strict=True))
        except csv.Error:
            raise InvalidInputError("malformed line (check the quotes)") from None
        if len(fields) != IMPORT_FIELD_COUNT:
            raise InvalidInputError(f"expected {IMPORT_FIELD_COUNT} fields, found {len(fields)}")
        title, author, price, stock = (field.strip() for field in fields)
        try:
            price = parse_money(price)
        except ValueError:
            raise InvalidInputError("invalid price") from None
        try:
            stock = int(stock)
        except ValueError:
            raise InvalidInputError("invalid stock") from None
        cls._validate(title, author, price, stock)
        return title, author, price, stock

    @staticmethod
    def _validate(title, author, price, stock):
        if not title or not title.strip() or not author or not author.strip():
            raise InvalidInputError("Title and author cannot be empty")
        if len(title.strip()) > MAX_TITLE_LEN:
            raise InvalidInputError(f"Title is too long (maximum {MAX_TITLE_LEN} characters)")
        if len(author.strip()) > MAX_AUTHOR_LEN:
            raise InvalidInputError(f"Author is too long (maximum {MAX_AUTHOR_LEN} characters)")
        if price < 0 or stock < 0:
            raise InvalidInputError("Price and stock cannot be negative")
        if price > MAX_MONEY:
            raise InvalidInputError(f"Price is too large (maximum {MAX_MONEY})")
        if stock > MAX_INT:
            raise InvalidInputError(f"Stock is too large (maximum {MAX_INT})")
