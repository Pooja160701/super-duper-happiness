from regulasense.main import _flatten_lines_with_pages


def test_flatten_lines_preserves_page_mapping():
    chunks = [
        (1, "First line\nSecond line\n"),
        (2, "Third line\n\nFourth line"),
        (3, "   \nFifth line   "),
    ]

    lines, pages = _flatten_lines_with_pages(chunks)

    assert lines == [
        "First line",
        "Second line",
        "Third line",
        "Fourth line",
        "Fifth line",
    ]

    assert pages == [1, 1, 2, 2, 3]


def test_flatten_lines_handles_empty_chunks():
    lines, pages = _flatten_lines_with_pages([
        (1, ""),
        (2, "  \n"),
    ])

    assert lines == []
    assert pages == []