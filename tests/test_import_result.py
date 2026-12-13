"""The import summary presented to users."""
import pytest

from app.models import ImportResult, SkippedRow


def skipped(*lines):
    return [SkippedRow(line, "invalid row") for line in lines]


@pytest.mark.parametrize(
    "result, expected",
    [
        (ImportResult(added=8, rows=2), "2 rows imported; 8 copies added."),
        (ImportResult(added=1, rows=1), "1 row imported; 1 copy added."),
        (ImportResult(added=0, rows=0), "0 rows imported; 0 copies added."),
        (
            ImportResult(added=5, rows=1, skipped=skipped(3)),
            "1 row imported; 5 copies added. 1 row skipped (line 3).",
        ),
        (
            ImportResult(added=2, rows=2, skipped=skipped(2, 4, 9)),
            "2 rows imported; 2 copies added. 3 rows skipped (lines 2, 4, 9).",
        ),
    ],
)
def test_summary(result, expected):
    assert result.summary() == expected


def test_summary_shortens_a_long_list_of_skipped_lines():
    result = ImportResult(added=0, rows=0, skipped=skipped(*range(1, 16)))

    assert result.summary(max_lines=3) == (
        "0 rows imported; 0 copies added. 15 rows skipped (lines 1, 2, 3 and 12 more)."
    )
    assert "and 5 more" in result.summary()
