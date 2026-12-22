import fitz
import pytest
from regulasense.document_intelligence import ExtractedBlock, extract_pdf, intelligent_chunks


def make_pdf(pages):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_extract_pdf_preserves_page_numbers_and_text():
    result = extract_pdf(
        make_pdf(
            [
                "Confidentiality obligations and permitted use." * 4,
                "Return or destroy confidential materials." * 4,
            ]
        ),
        use_docling=False,
    )
    assert result.page_count == 2
    assert any(block.page == 1 for block in result.blocks)
    assert any(block.page == 2 for block in result.blocks)
    assert "Confidentiality" in " ".join(block.text for block in result.blocks)


def test_extract_rejects_non_pdf():
    with pytest.raises(ValueError, match="valid PDF"):
        extract_pdf(b"not a pdf", use_docling=False)


def test_intelligent_chunks_preserve_table_as_table_block():
    blocks = [
        ExtractedBlock("1. Confidentiality", 1, "heading", "1. Confidentiality"),
        ExtractedBlock("The recipient must protect the information." * 5, 1),
        ExtractedBlock(
            "| Item | Period |\n| --- | --- |\n| Trade secret | While secret |", 2, "table"
        ),
        ExtractedBlock("Further explanation follows." * 10, 2),
    ]
    chunks = intelligent_chunks(blocks, max_chars=500, overlap=50)
    assert chunks
    assert all(item["page_start"] <= item["page_end"] for item in chunks)
    assert any(item["metadata"]["contains_table"] for item in chunks)
    assert any("Trade secret" in item["content"] for item in chunks)


def test_intelligent_chunks_reject_invalid_overlap():
    with pytest.raises(ValueError):
        intelligent_chunks([ExtractedBlock("text", 1)], max_chars=300, overlap=300)


def test_intelligent_chunks_split_oversized_blocks_without_losing_text():
    value = "regulatory evidence " * 200
    chunks = intelligent_chunks([ExtractedBlock(value, 3)], max_chars=500, overlap=50)
    assert len(chunks) > 1
    assert all(len(item["content"]) <= 500 for item in chunks)
    assert "regulatory evidence" in " ".join(item["content"] for item in chunks)


def test_heading_metadata_and_page_provenance_are_preserved():
    chunks = intelligent_chunks(
        [
            ExtractedBlock(
                "PART III — FUNDAMENTAL RIGHTS", 6, "heading", "PART III — FUNDAMENTAL RIGHTS"
            ),
            ExtractedBlock("Article 14. Equality before law.", 6),
            ExtractedBlock("Article 15. Prohibition of discrimination.", 7),
        ],
        max_chars=500,
        overlap=50,
    )
    assert chunks
    assert chunks[0]["page_start"] == 6
    assert chunks[0]["page_end"] == 7
    assert "FUNDAMENTAL RIGHTS" in (chunks[0]["heading"] or "")
