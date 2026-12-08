import csv
from pathlib import Path

from app.database import get_edit_connection, init_db
from app.exceptions import InvalidInputError
from app.limits import MAX_INT
from app.money import parse_money
from app.services.admin_service import AdminService

ROOT = Path(__file__).resolve().parents[1]
BOOKS_FILE = ROOT / "books.txt"
EXPECTED_COLUMNS = ["ID", "Title", "Author", "Price ($)", "Stock"]
BATCH_SIZE = 1000


def read_books():
    with BOOKS_FILE.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != EXPECTED_COLUMNS:
            raise ValueError(f"{BOOKS_FILE.name} has an unexpected header")

        seen_ids = set()
        for row in reader:
            line_number = reader.line_num
            try:
                if None in row or any(row.get(column) is None for column in EXPECTED_COLUMNS):
                    raise ValueError("row has a different number of columns")

                book_id = int(row["ID"])
                title = row["Title"].strip()
                author = row["Author"].strip()
                price = parse_money(row["Price ($)"])
                stock = int(row["Stock"])

                if book_id <= 0 or book_id > MAX_INT:
                    raise ValueError("ID is outside the supported range")
                if book_id in seen_ids:
                    raise ValueError("duplicate ID")
                AdminService._validate(title, author, price, stock)
            except (AttributeError, InvalidInputError, TypeError, ValueError) as error:
                raise ValueError(f"Invalid books.txt row {line_number}: {error}") from error

            seen_ids.add(book_id)
            yield book_id, title, author, price, stock


def seed_database():
    init_db()
    connection = get_edit_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM books")
            existing_count = cursor.fetchone()[0]
        if existing_count:
            raise RuntimeError(
                f"Refusing to seed: the books table already contains {existing_count} rows."
            )

        imported = 0
        batch = []
        with connection.cursor() as cursor:
            for book in read_books():
                batch.append(book)
                if len(batch) == BATCH_SIZE:
                    cursor.executemany(
                        """
                        INSERT INTO books (id, title, author, price, stock)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        batch,
                    )
                    imported += len(batch)
                    batch.clear()

            if batch:
                cursor.executemany(
                    """
                    INSERT INTO books (id, title, author, price, stock)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    batch,
                )
                imported += len(batch)

        connection.commit()
        return imported
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    print(f"Imported {seed_database()} books from {BOOKS_FILE.name}.")
