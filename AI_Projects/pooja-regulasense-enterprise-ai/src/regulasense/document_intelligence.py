"""Page-aware PDF extraction with OCR, optional Docling tables, and structural chunking.

PyMuPDF remains the page/provenance authority. OCR is invoked only for pages with
insufficient native text. Docling is an optional enhancement for structured tables;
the pipeline remains operational when Docling is not installed or conversion fails.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import fitz

MIN_NATIVE_CHARS = 40
DEFAULT_CHUNK_SIZE = 1800
DEFAULT_OVERLAP = 180


@dataclass
class ExtractedBlock:
    text: str
    page: int
    kind: str = "text"
    heading: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    blocks: list[ExtractedBlock]
    page_count: int
    extractor: str
    ocr_pages: list[int]
    table_count: int
    warnings: list[str]

    @property
    def text_chars(self) -> int:
        return sum(len(block.text) for block in self.blocks)


def _clean_text(value: str) -> str:
    value = value.replace("\x00", " ").replace("\u00ad", "")
    value = re.sub(r"[\t\r]+", " ", value)
    value = re.sub(r"[ ]{2,}", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _looks_like_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 140:
        return False
    if re.match(r"^(\d+(?:\.\d+)*[.)]?|[A-Z][.)])\s+\S", line):
        return True
    letters = [c for c in line if c.isalpha()]
    return (
        len(line) <= 90
        and len(letters) >= 4
        and line.upper() == line
        and len(letters) / max(len(line), 1) > 0.55
    )


def _page_text(page: fitz.Page, page_number: int, warnings: list[str]) -> tuple[str, str]:
    native = _clean_text(page.get_text("text", sort=True))
    if len(re.sub(r"\s", "", native)) >= MIN_NATIVE_CHARS:
        return native, "pymupdf"
    try:
        # PyMuPDF OCR uses the locally installed Tesseract binary when available.
        text_page = page.get_textpage_ocr(language="eng", dpi=220, full=True)
        ocr_text = _clean_text(page.get_text("text", textpage=text_page, sort=True))
        if len(ocr_text) > len(native):
            return ocr_text, "pymupdf_ocr"
    except Exception as exc:  # Try RapidOCR before accepting an empty page.
        warnings.append(f"Tesseract OCR unavailable on page {page_number}: {type(exc).__name__}")
    try:
        import numpy as np
        from rapidocr_onnxruntime import RapidOCR

        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        result, _ = RapidOCR()(image)
        lines = [str(item[1]) for item in (result or []) if len(item) > 1 and item[1]]
        rapid_text = _clean_text("\n".join(lines))
        if len(rapid_text) > len(native):
            return rapid_text, "rapidocr"
    except Exception as exc:
        warnings.append(f"RapidOCR unavailable on page {page_number}: {type(exc).__name__}")
    return native, "pymupdf_empty_or_low_text"


def _pymupdf_tables(page: fitz.Page, page_number: int) -> list[ExtractedBlock]:
    blocks: list[ExtractedBlock] = []
    try:
        finder = page.find_tables()
        for index, table in enumerate(finder.tables or []):
            rows = table.extract() or []
            if not rows:
                continue
            width = max((len(row) for row in rows), default=0)
            if width == 0:
                continue
            normalized = [[_clean_text(str(cell or "")) for cell in row] for row in rows]
            normalized = [row + [""] * (width - len(row)) for row in normalized]
            header = normalized[0]
            body = normalized[1:]
            # Markdown tables retain row/column relationships for retrieval.
            lines = [
                "| " + " | ".join(cell or " " for cell in header) + " |",
                "| " + " | ".join("---" for _ in range(width)) + " |",
            ]
            lines.extend("| " + " | ".join(cell or " " for cell in row) + " |" for row in body)
            markdown = "\n".join(lines)
            if len(markdown.strip()) > 10:
                blocks.append(
                    ExtractedBlock(
                        markdown,
                        page_number,
                        "table",
                        metadata={"table_index": index, "table_extractor": "pymupdf"},
                    )
                )
    except Exception:
        # Some PDFs have malformed vector paths; text extraction must still succeed.
        return []
    return blocks


def _docling_tables(data: bytes, page_count: int, warnings: list[str]) -> list[ExtractedBlock]:
    """Extract structured tables through Docling when the optional package is present."""
    try:
        from io import BytesIO
        from docling.datamodel.base_models import DocumentStream
        from docling.document_converter import DocumentConverter

        source = DocumentStream(name="uploaded.pdf", stream=BytesIO(data))
        result = DocumentConverter().convert(source)
        document = result.document
        blocks: list[ExtractedBlock] = []
        tables = getattr(document, "tables", None) or []
        for index, table in enumerate(tables):
            provenance = getattr(table, "prov", None) or []
            page_number = int(getattr(provenance[0], "page_no", 1)) if provenance else 1
            page_number = max(1, min(page_number, page_count))
            try:
                markdown = table.export_to_markdown(doc=document)
            except TypeError:
                markdown = table.export_to_markdown()
            markdown = _clean_text(str(markdown or ""))
            if markdown:
                blocks.append(
                    ExtractedBlock(
                        markdown,
                        page_number,
                        "table",
                        metadata={"table_index": index, "table_extractor": "docling"},
                    )
                )
        return blocks
    except ImportError:
        warnings.append("Docling is not installed; using PyMuPDF table extraction where available.")
    except Exception as exc:
        warnings.append(
            f"Docling table extraction failed; PyMuPDF fallback used ({type(exc).__name__})."
        )
    return []


def extract_pdf(data: bytes, *, use_docling: bool = True) -> ExtractionResult:
    if not data.startswith(b"%PDF-"):
        raise ValueError("The uploaded file is not a valid PDF")
    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError("The uploaded file is not a readable PDF") from exc
    warnings: list[str] = []
    blocks: list[ExtractedBlock] = []
    ocr_pages: list[int] = []
    table_count = 0
    page_count = len(pdf)
    if page_count == 0:
        pdf.close()
        raise ValueError("The uploaded PDF contains no pages")
    for page_index, page in enumerate(pdf):
        page_number = page_index + 1
        text, method = _page_text(page, page_number, warnings)
        if method in ("pymupdf_ocr", "rapidocr"):
            ocr_pages.append(page_number)
        if text:
            # Preserve paragraph/heading boundaries instead of flattening the page.
            for line in re.split(r"\n\s*\n", text):
                line = _clean_text(line)
                if line:
                    blocks.append(
                        ExtractedBlock(
                            line,
                            page_number,
                            "heading" if _looks_like_heading(line) else "text",
                            heading=line if _looks_like_heading(line) else None,
                            metadata={"extractor": method},
                        )
                    )
        page_tables = _pymupdf_tables(page, page_number)
        blocks.extend(page_tables)
        table_count += len(page_tables)
    pdf.close()
    if use_docling:
        docling_tables = _docling_tables(data, page_count, warnings)
        if docling_tables:
            # Prefer Docling's structured tables, replacing PyMuPDF detections on those pages.
            docling_pages = {block.page for block in docling_tables}
            blocks = [
                b for b in blocks if not (b.kind == "table" and b.page in docling_pages)
            ] + docling_tables
            table_count = sum(1 for b in blocks if b.kind == "table")
    ocr_methods = {
        b.metadata.get("extractor")
        for b in blocks
        if b.metadata.get("extractor") in ("pymupdf_ocr", "rapidocr")
    }
    extractor = "pymupdf+" + "+".join(sorted(ocr_methods)) if ocr_pages else "pymupdf"
    if any(b.kind == "table" and b.metadata.get("table_extractor") == "docling" for b in blocks):
        extractor += "+docling_tables"
    return ExtractionResult(blocks, page_count, extractor, ocr_pages, table_count, warnings)


def _split_oversized(text: str, max_chars: int, overlap: int) -> list[str]:
    parts: list[str] = []
    remaining = text.strip()
    while len(remaining) > max_chars:
        end = max_chars
        for separator in ("\n", ". ", "; ", " "):
            pos = remaining.rfind(separator, max_chars // 2, max_chars)
            if pos > 0:
                end = pos + (len(separator) if separator == "\n" else 0)
                break
        parts.append(remaining[:end].strip())
        remaining = remaining[max(1, end - overlap) :].strip()
    if remaining:
        parts.append(remaining)
    return parts


def intelligent_chunks(
    blocks: list[ExtractedBlock],
    *,
    max_chars: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[dict[str, Any]]:
    """Create page-aware, structure-preserving chunks; keep tables intact when possible."""
    if max_chars < 300 or overlap < 0 or overlap >= max_chars:
        raise ValueError("Invalid chunk size or overlap")
    chunks: list[dict[str, Any]] = []
    current: list[ExtractedBlock] = []
    current_chars = 0
    current_heading: str | None = None

    def flush() -> None:
        nonlocal current, current_chars
        if not current:
            return
        text = "\n\n".join(item.text for item in current).strip()
        if text:
            chunks.append(
                {
                    "content": text,
                    "page_start": min(x.page for x in current),
                    "page_end": max(x.page for x in current),
                    "heading": current_heading,
                    "block_types": list(dict.fromkeys(x.kind for x in current)),
                    "metadata": {
                        "chunk_strategy": "structure_aware_v1",
                        "blocks": len(current),
                        "contains_table": any(x.kind == "table" for x in current),
                    },
                }
            )
        current = []
        current_chars = 0

    for block in blocks:
        if block.kind == "heading":
            if current and current_chars >= max_chars * 0.35:
                flush()
            current_heading = block.heading or block.text[:140]
        pieces = (
            [block.text]
            if len(block.text) <= max_chars
            else _split_oversized(block.text, max_chars, overlap)
        )
        for piece in pieces:
            if current and current_chars + len(piece) + 2 > max_chars:
                previous = current[-1]
                flush()
                # Overlap is restricted to ordinary text, never duplicate a table.
                if overlap and previous.kind != "table" and len(previous.text) <= overlap:
                    current = [previous]
                    current_chars = len(previous.text)
            current.append(
                ExtractedBlock(piece, block.page, block.kind, block.heading, block.metadata)
            )
            current_chars += len(piece) + 2
            if block.kind == "table":
                # Table rows should not be merged into the middle of another section.
                flush()
    flush()
    return chunks
