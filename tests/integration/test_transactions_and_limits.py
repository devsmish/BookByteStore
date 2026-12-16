"""Transaction hygiene, schema limits and upgrade paths, checked on a real database."""
from decimal import Decimal

import pymysql
import pytest

from app.database import DatabaseConnectionError
from app.db.purchases import PurchaseRepository
from app.db.users import UserRepository
from app.exceptions import InvalidInputError


def test_unexpected_error_rolls_back_the_whole_purchase(make_session, monkeypatch, raw):
    seed = make_session()
    seed.admin.add_book("Neuromancer", "Gibson", Decimal("8.00"), 3)
    seed.auth.register("bob", "password1", Decimal("100.00"))

    s = make_session()
    bob = s.auth.login("bob", "password1")
    book = s.catalog.list_books()[0]

    def lock_timeout(self, *args, **kwargs):
        raise pymysql.err.OperationalError(1205, "Lock wait timeout exceeded; try restarting transaction")

    with monkeypatch.context() as patch:  # a local patch: the DB settings from the fixture must stay in place
        patch.setattr(PurchaseRepository, "add", lock_timeout)
        with pytest.raises(pymysql.err.OperationalError):
            s.purchase.purchase(bob.id, book.id, 2)

    # ANY later commit on the same connection must not persist the half-finished purchase
    s.purchase.top_up(bob.id, Decimal("1.00"))

    assert raw("SELECT stock FROM books WHERE id=%s", (book.id,))[0][0] == 3
    assert raw("SELECT balance FROM users WHERE id=%s", (bob.id,))[0][0] == Decimal("101.00")
    assert raw("SELECT COUNT(*) FROM purchases")[0][0] == 0


def test_top_up_beyond_the_column_limit_is_a_domain_error(make_session, raw):
    s = make_session()
    s.auth.register("rich", "password1", Decimal("99999990.00"))
    user_id = raw("SELECT id FROM users WHERE username='rich'")[0][0]

    with pytest.raises(InvalidInputError):
        s.purchase.top_up(user_id, Decimal("100.00"))

    assert raw("SELECT balance FROM users WHERE id=%s", (user_id,))[0][0] == Decimal("99999990.00")


@pytest.mark.parametrize("call", [
    lambda s: s.admin.add_book("T" * 300, "A", Decimal("1.00"), 1),
    lambda s: s.admin.add_book("T", "A" * 150, Decimal("1.00"), 1),
    lambda s: s.admin.add_book("T", "A", Decimal("100000000.00"), 1),
    lambda s: s.admin.add_book("T", "A", Decimal("1.00"), 10**12),
    lambda s: s.auth.register("u" * 150, "password1", Decimal("1.00")),
    lambda s: s.auth.register("u", "password1", Decimal("100000000.00")),
])
def test_values_that_do_not_fit_the_schema_are_domain_errors(make_session, call):
    with pytest.raises(InvalidInputError):
        call(make_session())


def test_importing_a_file_with_a_utf8_bom_does_not_store_the_bom(make_session, raw, tmp_path):
    path = tmp_path / "books.txt"
    path.write_bytes(b"\xef\xbb\xbfDune,Herbert,10.00,5\nNeuromancer,Gibson,8.00,3\n")

    make_session().admin.import_from_file(str(path))

    titles = [row[0] for row in raw("SELECT title FROM books ORDER BY id")]
    assert titles == ["Dune", "Neuromancer"]


def test_login_works_on_a_database_created_before_the_is_admin_column(make_session, raw):
    raw("ALTER TABLE users DROP COLUMN is_admin")  # emulate a schema from an older version

    make_session().auth.register("old", "password1", Decimal("1.00"))

    assert make_session().auth.login("old", "password1").username == "old"


def test_account_with_a_short_password_created_before_the_rule_still_logs_in(make_session):
    from app.db.users import UserRepository

    s = make_session()
    UserRepository(s.read, s.edit).create("legacy", "pw", Decimal("5.00"))

    assert s.auth.login("legacy", "pw").username == "legacy"


def test_importing_a_quoted_title_with_a_comma_stores_it_whole(make_session, raw, tmp_path):
    path = tmp_path / "books.txt"
    path.write_text(
        '"Dune, Part One",Herbert,10.00,5\nnot a valid line\n',
        encoding="utf-8",
    )

    result = make_session().admin.import_from_file(str(path))

    assert [(row.line, row.reason) for row in result.skipped] == [
        (2, "expected 4 fields, found 1")
    ]
    assert [row[0] for row in raw("SELECT title FROM books")] == ["Dune, Part One"]


def test_lost_edit_connection_rolls_back_purchase_and_next_purchase_works(make_session, raw, monkeypatch):
    session = make_session()
    session.admin.add_book("Connection Recovery", "Test", Decimal("10.00"), 3)
    user = session.auth.register("recovery-user", "password1", Decimal("100.00"))
    original_decrease_balance = UserRepository.decrease_balance

    def kill_connection_before_balance_update(repository, user_id, amount):
        raw("KILL CONNECTION %s", (session.edit.connection_id,))
        return original_decrease_balance(repository, user_id, amount)

    monkeypatch.setattr(UserRepository, "decrease_balance", kill_connection_before_balance_update)

    with pytest.raises(DatabaseConnectionError, match="connection was lost"):
        session.purchase.purchase(user.id, session.catalog.list_books()[0].id, 1)

    assert raw("SELECT stock FROM books WHERE title = %s", ("Connection Recovery",))[0][0] == 3
    assert raw("SELECT balance FROM users WHERE id = %s", (user.id,))[0][0] == Decimal("100.00")
    assert raw("SELECT COUNT(*) FROM purchases WHERE user_id = %s", (user.id,))[0][0] == 0

    monkeypatch.setattr(UserRepository, "decrease_balance", original_decrease_balance)
    assert session.purchase.purchase(user.id, session.catalog.list_books()[0].id, 1) == Decimal("10.00")
    assert raw("SELECT stock FROM books WHERE title = %s", ("Connection Recovery",))[0][0] == 2
    assert raw("SELECT balance FROM users WHERE id = %s", (user.id,))[0][0] == Decimal("90.00")
    assert raw("SELECT COUNT(*) FROM purchases WHERE user_id = %s", (user.id,))[0][0] == 1
