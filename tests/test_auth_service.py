from decimal import Decimal

import pytest

from app.exceptions import InvalidCredentialsError, InvalidInputError, UsernameTakenError
from app.limits import MIN_PASSWORD_LEN
from app.services.auth import AuthService


@pytest.fixture
def auth_service(user_repo):
    return AuthService(user_repo)


def test_register_creates_user(auth_service):
    user = auth_service.register("alice", "secret123", Decimal("100"))
    assert user.username == "alice"
    assert user.balance == Decimal("100")
    assert user.id is not None


def test_register_rejects_empty_username(auth_service):
    with pytest.raises(InvalidInputError):
        auth_service.register("", "secret123", Decimal("10"))


def test_register_rejects_empty_password(auth_service):
    with pytest.raises(InvalidInputError):
        auth_service.register("bob", "   ", Decimal("10"))


def test_register_rejects_negative_balance(auth_service):
    with pytest.raises(InvalidInputError):
        auth_service.register("bob", "secret123", Decimal("-5"))


def test_register_rejects_duplicate_username(auth_service):
    auth_service.register("alice", "secret123", Decimal("10"))
    with pytest.raises(UsernameTakenError):
        auth_service.register("alice", "secret456", Decimal("20"))


def test_login_success(auth_service):
    auth_service.register("alice", "secret123", Decimal("10"))
    user = auth_service.login("alice", "secret123")
    assert user.username == "alice"


def test_login_wrong_password(auth_service):
    auth_service.register("alice", "secret123", Decimal("10"))
    with pytest.raises(InvalidCredentialsError):
        auth_service.login("alice", "wrong")


def test_login_unknown_user(auth_service):
    with pytest.raises(InvalidCredentialsError):
        auth_service.login("ghost", "pw")


def test_login_marks_admin(auth_service, monkeypatch):
    monkeypatch.setattr(
        "app.services.auth.is_admin",
        lambda username: username == "alice",
    )
    auth_service.register("alice", "secret123", Decimal("10"))
    user = auth_service.login("alice", "secret123")
    assert user.is_admin is True


def test_login_non_admin_by_default(auth_service, monkeypatch):
    monkeypatch.setattr("app.services.auth.is_admin", lambda username: False)
    auth_service.register("bob", "secret123", Decimal("10"))
    user = auth_service.login("bob", "secret123")
    assert user.is_admin is False


def test_register_rejects_too_long_username(auth_service):
    with pytest.raises(InvalidInputError):
        auth_service.register("u" * 101, "secret123", Decimal("1"))


def test_register_accepts_longest_allowed_username(auth_service):
    assert auth_service.register("u" * 100, "secret123", Decimal("1")).username == "u" * 100


def test_register_rejects_balance_that_does_not_fit_the_column(auth_service):
    with pytest.raises(InvalidInputError):
        auth_service.register("bob", "secret123", Decimal("100000000.00"))


def test_register_rejects_password_longer_than_bcrypt_can_use(auth_service):
    """bcrypt only uses the first 72 bytes (4.x silently ignores the rest, 5.x raises ValueError)."""
    with pytest.raises(InvalidInputError):
        auth_service.register("bob", "x" * 73, Decimal("1"))
    with pytest.raises(InvalidInputError):
        auth_service.register("bob", "я" * 37, Decimal("1"))  # 74 bytes in UTF-8


def test_register_accepts_a_72_byte_password(auth_service):
    assert auth_service.register("bob", "x" * 72, Decimal("1")).username == "bob"


def test_register_rejects_a_password_shorter_than_the_minimum(auth_service, user_repo):
    with pytest.raises(InvalidInputError, match=f"too short \\(minimum {MIN_PASSWORD_LEN} characters\\)"):
        auth_service.register("bob", "x" * (MIN_PASSWORD_LEN - 1), Decimal("1"))

    assert user_repo.users == {}


def test_register_accepts_a_password_of_exactly_the_minimum_length(auth_service):
    assert auth_service.register("bob", "x" * MIN_PASSWORD_LEN, Decimal("1")).username == "bob"


def test_minimum_length_counts_characters_not_bytes(auth_service):
    with pytest.raises(InvalidInputError, match="too short"):
        auth_service.register("bob", "я" * (MIN_PASSWORD_LEN - 1), Decimal("1"))

    assert auth_service.register("bob", "я" * MIN_PASSWORD_LEN, Decimal("1")).username == "bob"


def test_minimum_length_is_checked_after_trimming_spaces(auth_service):
    with pytest.raises(InvalidInputError, match="too short"):
        auth_service.register("bob", "  short   ", Decimal("1"))


def test_blank_password_still_gets_the_empty_message(auth_service):
    with pytest.raises(InvalidInputError, match="cannot be empty"):
        auth_service.register("bob", "        ", Decimal("1"))


def test_the_72_byte_upper_limit_still_applies(auth_service):
    with pytest.raises(InvalidInputError, match="too long"):
        auth_service.register("bob", "x" * 73, Decimal("1"))


def test_login_of_an_account_with_a_short_password_is_unaffected(auth_service, user_repo):
    user_repo.create("legacy", "pw", Decimal("10"))

    assert auth_service.login("legacy", "pw").username == "legacy"
