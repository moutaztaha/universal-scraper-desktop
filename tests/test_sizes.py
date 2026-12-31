"""Unit tests for torrent size parsing and numerical normalization."""

import pytest
from app.extractors.sizes import parse_torrent_size, format_bytes


def test_standard_sizes():
    text, size_bytes = parse_torrent_size("500 MB")
    assert text == "500 MB"
    assert size_bytes == 500 * 1024 * 1024

    text, size_bytes = parse_torrent_size("1.2 GB")
    assert text == "1.2 GB"
    assert size_bytes == int(1.2 * 1024 * 1024 * 1024)

    text, size_bytes = parse_torrent_size("12 TB")
    assert text == "12 TB"
    assert size_bytes == 12 * 1024**4

    text, size_bytes = parse_torrent_size("840 KB")
    assert text == "840 KB"
    assert size_bytes == 840 * 1024


def test_localized_and_comma_separators():
    # Comma decimal
    text, size_bytes = parse_torrent_size("7,82 GB")
    assert text == "7.82 GB"
    assert size_bytes == int(7.82 * 1024**3)

    # Russian Cyrillic unit ГБ
    text, size_bytes = parse_torrent_size("1,54 ГБ")
    assert text == "1.54 GB"
    assert size_bytes == int(1.54 * 1024**3)

    # Russian Cyrillic unit МБ with non-breaking space
    text, size_bytes = parse_torrent_size("890\xa0МБ")
    assert text == "890 MB"
    assert size_bytes == 890 * 1024**2


def test_numeric_sorting_vs_lexicographical():
    samples = ["18.4 GB", "12 TB", "500 MB", "2.1 GB", "840 KB"]
    parsed = [parse_torrent_size(s) for s in samples]

    # Sort numerically by size_bytes
    sorted_parsed = sorted(parsed, key=lambda x: x[1])
    sorted_texts = [x[0] for x in sorted_parsed]

    # Correct numerical order: 840 KB < 500 MB < 2.1 GB < 18.4 GB < 12 TB
    assert sorted_texts == ["840 KB", "500 MB", "2.1 GB", "18.4 GB", "12 TB"]


def test_malformed_and_empty():
    assert parse_torrent_size(None) == (None, None)
    assert parse_torrent_size("") == (None, None)
    assert parse_torrent_size("No size listed here") == (None, None)
    assert parse_torrent_size("Invalid 9999 ???") == (None, None)


def test_format_bytes():
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(1024**2 * 5) == "5.00 MB"
    assert format_bytes(None) == "Unknown"
