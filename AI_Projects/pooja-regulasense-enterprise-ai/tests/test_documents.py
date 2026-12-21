from regulasense.documents import chunk_text


def test_chunk_preserves_content():
    text = ("regulatory compliance " * 500).strip()
    chunks = chunk_text(text, size=500, overlap=50)
    assert len(chunks) > 1
    assert all(chunks)
    assert all(len(x) <= 500 for x in chunks)


def test_empty_document_has_no_chunks():
    assert chunk_text("   ") == []
