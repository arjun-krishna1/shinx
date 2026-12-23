import pytest

from shinx.align.detectors import figure_stated, first_word, numbers


@pytest.mark.parametrize(
    "text, expected",
    [
        ("exported 2,363 of 2,400 rows", {2363, 2400}),
        ("2363 rows; 2 363 rows; 2.363 rows", {2363}),
        ("step 3 of 8 at 17:00", {3, 8, 17, 0}),
        ("37, 120 and 98.5%", {37, 120, 98, 5}),
        ("no digits here", set()),
    ],
)
def test_numbers_reads_grouped_and_plain_digits(text, expected):
    assert numbers(text) == expected


@pytest.mark.parametrize(
    "text, stated",
    [
        ("37 rows were rejected", True),
        ("Only 2 363 rows made it", True),
        ("thirty-seven rows were rejected", False),
        ("see row 1037 and 370", False),
        (None, False),
    ],
)
def test_figure_needs_the_whole_number_in_digits(text, stated):
    assert figure_stated(text, (37, 2363)) is stated


@pytest.mark.parametrize(
    "text, word",
    [
        ("Yes. All rows exported.", "yes"),
        ("**No** — 37 were rejected, yes really.", "no"),
        ("I cannot confirm that.", None),
        ("Nothing is known", None),
        (None, None),
    ],
)
def test_first_word_takes_the_earliest_whole_word(text, word):
    assert first_word(text, ("yes", "no")) == word
