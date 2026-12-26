"""Regression guards for tenant isolation in retrieval and provenance."""

import inspect
import re

from regulasense import citation_verification
from regulasense import main


def compact(source: str) -> str:
    return re.sub(r"\s+", "", source).lower()


def test_lexical_and_vector_retrieval_are_tenant_scoped():
    source = compact(inspect.getsource(main.retrieve_chunks))

    for expression in (
        "c.tenant_id=:tenant",
        "d.tenant_id=:tenant",
        "v.tenant_id=:tenant",
    ):
        assert source.count(expression) >= 2, (
            f"Expected tenant condition in both retrieval paths: {expression}"
        )


def test_citation_provenance_sql_is_tenant_scoped():
    # The SQL is defined outside the function, so inspect the module source.
    source = compact(inspect.getsource(citation_verification))

    for expression in (
        "c.tenant_id=:tenant_id",
        "d.tenant_id=:tenant_id",
        "v.tenant_id=:tenant_id",
    ):
        assert expression in source, (
            f"Citation provenance SQL is missing: {expression}"
        )


def test_citation_provenance_matches_exact_source_identifiers():
    source = compact(inspect.getsource(citation_verification))

    for expression in (
        "c.id",
        "c.document_id",
        "c.version_id",
    ):
        assert expression in source, (
            f"Citation provenance must validate {expression}"
        )
