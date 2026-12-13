from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Book:
    id: int | None
    title: str
    author: str
    price: Decimal
    stock: int
    deleted_at: object = None


@dataclass
class User:
    id: int
    username: str
    balance: Decimal
    is_admin: bool = False


@dataclass
class Purchase:
    purchase_date: object
    title: str
    author: str
    quantity: int
    price: Decimal
    total: Decimal


@dataclass
class SkippedRow:
    line: int
    reason: str


@dataclass
class ImportResult:
    added: int
    rows: int
    skipped: list[SkippedRow] = field(default_factory=list)

    def summary(self, max_lines=10):
        copies_word = "copy" if self.added == 1 else "copies"
        rows_word = "row" if self.rows == 1 else "rows"
        text = f"{self.rows} {rows_word} imported; {self.added} {copies_word} added."
        if not self.skipped:
            return text

        shown = [str(row.line) for row in self.skipped[:max_lines]]
        more = len(self.skipped) - len(shown)
        where = ", ".join(shown) + (f" and {more} more" if more else "")
        count = len(self.skipped)
        skipped_word = "row" if count == 1 else "rows"
        line_word = "line" if count == 1 else "lines"
        return f"{text} {count} {skipped_word} skipped ({line_word} {where})."
