"""Apply the Phase 2 pgvector/full-text indexes using the configured local DB URL."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sqlalchemy import text
from regulasense.db import engine


async def main() -> None:
    migration = (
        Path(__file__).resolve().parents[1] / "database/migrations/002_phase2_hybrid_search.sql"
    )
    statements = [
        part.strip() for part in migration.read_text(encoding="utf-8").split(";") if part.strip()
    ]
    async with engine.begin() as connection:
        for statement in statements:
            await connection.execute(text(statement))
    await engine.dispose()
    print(f"Applied {len(statements)} Phase 2 migration statements.")


if __name__ == "__main__":
    asyncio.run(main())
