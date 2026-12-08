import os
from pathlib import Path

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    settings = dotenv_values(ROOT / ".env")
    test_settings = {
        key: value
        for key, value in settings.items()
        if key.startswith("BBS_TEST_DB_") and value is not None
    }
    required = {
        "BBS_TEST_DB_HOST",
        "BBS_TEST_DB_PORT",
        "BBS_TEST_DB_USER",
        "BBS_TEST_DB_PASSWORD",
        "BBS_TEST_DB_NAME",
    }
    missing = {key for key in required if not test_settings.get(key)}
    if missing:
        raise RuntimeError(
            "Set all BBS_TEST_DB_* values in the repository .env file; "
            f"missing: {', '.join(sorted(missing))}."
        )
    if (
        test_settings["BBS_TEST_DB_HOST"] != "127.0.0.1"
        or test_settings["BBS_TEST_DB_PORT"] != "3307"
        or test_settings["BBS_TEST_DB_NAME"] != "bookstore_test"
    ):
        raise RuntimeError(
            "Integration tests are restricted to 127.0.0.1:3307/bookstore_test. "
            "Update the BBS_TEST_DB_* settings in .env."
        )

    os.chdir(ROOT)
    os.environ.update(test_settings)
    return pytest.main(["tests/integration", "-v"])


if __name__ == "__main__":
    raise SystemExit(main())
