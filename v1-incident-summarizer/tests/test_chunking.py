import pytest

from app.chunking import chunk_words


def test_windows_and_overlap():
    text = " ".join(str(i) for i in range(10))
    assert chunk_words(text, size=4, overlap=1) == ["0 1 2 3", "3 4 5 6", "6 7 8 9"]


def test_short_text_is_one_chunk():
    assert chunk_words("a b c", size=10, overlap=2) == ["a b c"]


def test_empty_text():
    assert chunk_words("   \n ", size=4, overlap=1) == []


def test_keeps_newlines():
    assert chunk_words("a\nb c", size=10, overlap=0) == ["a\nb c"]


def test_bad_settings():
    with pytest.raises(ValueError):
        chunk_words("a b", size=3, overlap=3)
