"""Live PostgreSQL tenant-isolation test.

Creates temporary fixture records inside one transaction and rolls
back all changes. Does not modify existing tenant data.
"""

import asyncio
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
)

from regulasense.config import settings
from regulasense.citation_verification import verify_citation_provenance


async def main():
    engine = create_async_engine(settings.database_url)

    ids = {
        "tenant": uuid.uuid4(),
        "user": uuid.uuid4(),
        "membership": uuid.uuid4(),
        "document": uuid.uuid4(),
        "version": uuid.uuid4(),
        "chunk": uuid.uuid4(),
    }

    transaction = None

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()

            # Find the existing tenant and one real indexed citation.
            existing = (
                await connection.execute(
                    text("""
                        SELECT
                            t.id AS tenant_id,
                            c.id AS chunk_id,
                            c.document_id,
                            c.version_id,
                            c.content,
                            c.page_start,
                            c.page_end,
                            d.title,
                            v.version_no
                        FROM tenants t
                        JOIN documents d ON d.tenant_id = t.id
                        JOIN document_chunks c
                          ON c.document_id = d.id
                         AND c.tenant_id = t.id
                        JOIN document_versions v
                          ON v.id = c.version_id
                         AND v.tenant_id = t.id
                        WHERE c.embedding IS NOT NULL
                        ORDER BY d.created_at DESC
                        LIMIT 1
                    """)
                )
            ).mappings().first()

            if existing is None:
                raise RuntimeError(
                    "No existing tenant citation with an embedding was found."
                )

            tenant_a = existing["tenant_id"]

            evidence_a = {
                "chunk_id": str(existing["chunk_id"]),
                "document_id": str(existing["document_id"]),
                "version_id": str(existing["version_id"]),
                "page": existing["page_start"],
                "page_end": existing["page_end"],
                "version": existing["version_no"],
                "content": existing["content"],
                "title": existing["title"],
            }

            now = datetime.now(timezone.utc)

            # Create an isolated second tenant and its own user.
            await connection.execute(
                text("""
                    INSERT INTO tenants (id, name, status, created_at)
                    VALUES (:id, :name, 'active', :created_at)
                """),
                {
                    "id": ids["tenant"],
                    "name": "TEMP-ISOLATION-TEST",
                    "created_at": now,
                },
            )

            await connection.execute(
                text("""
                    INSERT INTO users (
                        id, oidc_subject, email, display_name, status
                    )
                    VALUES (
                        :id, :subject, :email, :display_name, 'active'
                    )
                """),
                {
                    "id": ids["user"],
                    "subject": f"temp-isolation-{ids['user']}",
                    "email": f"{ids['user']}@example.invalid",
                    "display_name": "Temporary Isolation Test User",
                },
            )

            await connection.execute(
                text("""
                    INSERT INTO memberships (
                        id, tenant_id, user_id, role, status
                    )
                    VALUES (
                        :id, :tenant_id, :user_id, 'admin', 'active'
                    )
                """),
                {
                    "id": ids["membership"],
                    "tenant_id": ids["tenant"],
                    "user_id": ids["user"],
                },
            )

            await connection.execute(
                text("""
                    INSERT INTO documents (
                        id, tenant_id, title, classification,
                        created_by, created_at
                    )
                    VALUES (
                        :id, :tenant_id, :title, 'internal',
                        :created_by, :created_at
                    )
                """),
                {
                    "id": ids["document"],
                    "tenant_id": ids["tenant"],
                    "title": "TEMP-ISOLATION-TEST-DOCUMENT",
                    "created_by": ids["user"],
                    "created_at": now,
                },
            )

            await connection.execute(
                text("""
                    INSERT INTO document_versions (
                        id, document_id, tenant_id, version_no,
                        object_key, sha256, original_filename,
                        mime_type, page_count, created_at
                    )
                    VALUES (
                        :id, :document_id, :tenant_id, 1,
                        :object_key, :sha256, :filename,
                        'text/plain', 1, :created_at
                    )
                """),
                {
                    "id": ids["version"],
                    "document_id": ids["document"],
                    "tenant_id": ids["tenant"],
                    "object_key": f"temp-isolation/{ids['version']}.txt",
                    "sha256": "0" * 64,
                    "filename": "isolation-test.txt",
                    "created_at": now,
                },
            )

            await connection.execute(
                text("""
                    INSERT INTO document_chunks (
                        id, tenant_id, document_id, version_id,
                        chunk_no, page_start, page_end, content, metadata
                    )
                    VALUES (
                        :id, :tenant_id, :document_id, :version_id,
                        0, 1, 1, :content, CAST(:metadata AS json)
                    )
                """),
                {
                    "id": ids["chunk"],
                    "tenant_id": ids["tenant"],
                    "document_id": ids["document"],
                    "version_id": ids["version"],
                    "content": (
                        "TEMPORARY TENANT B PRIVATE TEST EVIDENCE."
                    ),
                    "metadata": json.dumps(
                        {"test_fixture": True}
                    ),
                },
            )

            evidence_b = {
                "chunk_id": str(ids["chunk"]),
                "document_id": str(ids["document"]),
                "version_id": str(ids["version"]),
                "page": 1,
                "page_end": 1,
                "version": 1,
                "content": "TEMPORARY TENANT B PRIVATE TEST EVIDENCE.",
                "title": "TEMP-ISOLATION-TEST-DOCUMENT",
            }

            # Use the same transaction-bound connection for verification.
            async with AsyncSession(
                bind=connection,
                expire_on_commit=False,
            ) as session:

                # Tenant A must not verify Tenant B's citation.
                a_cannot_read_b, _ = await verify_citation_provenance(
                    session, tenant_a, [evidence_b]
                )

                # Tenant B must not verify Tenant A's citation.
                b_cannot_read_a, _ = await verify_citation_provenance(
                    session, ids["tenant"], [evidence_a]
                )

                # Each tenant must verify its own citation.
                a_can_read_a, verified_a = await verify_citation_provenance(
                    session, tenant_a, [evidence_a]
                )

                b_can_read_b, verified_b = await verify_citation_provenance(
                    session, ids["tenant"], [evidence_b]
                )

            results = {
                "tenant_a_cannot_verify_tenant_b": not a_cannot_read_b,
                "tenant_b_cannot_verify_tenant_a": not b_cannot_read_a,
                "tenant_a_can_verify_own_citation": (
                    a_can_read_a and len(verified_a) == 1
                ),
                "tenant_b_can_verify_own_citation": (
                    b_can_read_b and len(verified_b) == 1
                ),
            }

            print("\nLIVE TENANT ISOLATION RESULTS")
            print(json.dumps(results, indent=2))

            if not all(results.values()):
                raise AssertionError(
                    "Tenant isolation verification failed."
                )

            # Explicitly roll back all fixture records.
            await transaction.rollback()

        # Verify the temporary tenant does not exist after rollback.
        async with engine.connect() as check_connection:
            remaining = await check_connection.scalar(
                text("SELECT COUNT(*) FROM tenants WHERE id = :id"),
                {"id": ids["tenant"]},
            )

        if remaining != 0:
            raise AssertionError(
                "Temporary tenant remains after rollback."
            )

        print("\nROLLBACK VERIFIED: temporary tenant does not exist.")
        print("PASS: all four live tenant-isolation checks passed.")

    except Exception:
        if transaction is not None and transaction.is_active:
            await transaction.rollback()
        raise

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
