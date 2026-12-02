"""Repository for canonical career paths and cosine-similarity matches."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.career import CareerMatch, CareerPath


class CareerRepository:
    """Async repository managing CareerPath catalog and student CareerMatch rows."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_paths(self, *, active_only: bool = True) -> list[CareerPath]:
        """Return target career catalog sorted alphabetically by title."""
        stmt = select(CareerPath)
        if active_only:
            stmt = stmt.where(CareerPath.is_active.is_(True))
        stmt = stmt.order_by(CareerPath.title.asc())
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_by_slug(self, slug: str) -> CareerPath | None:
        """Fetch a single CareerPath by canonical slug."""
        stmt = select(CareerPath).where(CareerPath.slug == slug)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def seed_paths_from_catalog(self, catalog: list[dict[str, Any]]) -> list[CareerPath]:
        """Idempotently populate CareerPath catalog from ml_engine career_vectors.json."""
        existing = {row.slug: row for row in await self.list_paths(active_only=False)}
        pending = [
            CareerPath(
                slug=str(item["slug"]),
                title=str(item["title"]),
                description=item.get("description"),
                ideal_vector_json=item["ideal_vector"],
                is_active=True,
            )
            for item in catalog
            if str(item["slug"]) not in existing
        ]
        if pending:
            try:
                async with self.db.begin_nested():
                    self.db.add_all(pending)
                    await self.db.flush()
            except IntegrityError:
                # Another concurrent request seeded the catalog first
                pass
        return await self.list_paths(active_only=True)

    async def save_matches(
        self,
        *,
        student_id: uuid.UUID,
        items: list[dict[str, Any]],
        prediction_id: uuid.UUID | None = None,
    ) -> list[CareerMatch]:
        """Persist ranked career matches for ``student_id``."""
        paths = {row.title.lower(): row for row in await self.list_paths(active_only=False)}
        created: list[CareerMatch] = []
        for idx, item in enumerate(items, start=1):
            title = str(item["career"])
            path = paths.get(title.lower())
            match = CareerMatch(
                prediction_id=prediction_id,
                student_id=student_id,
                career_path_id=path.id if path else None,
                career_title=title,
                match_pct=float(item["match_pct"]),
                rank=idx,
                gap_summary_json=item.get("gap_summary"),
            )
            self.db.add(match)
            created.append(match)
        await self.db.flush()
        return created

    async def list_recent_matches(
        self, student_id: uuid.UUID, *, limit: int = 20
    ) -> list[CareerMatch]:
        """List recent persisted CareerMatch rows for ``student_id``."""
        stmt = (
            select(CareerMatch)
            .where(CareerMatch.student_id == student_id)
            .order_by(CareerMatch.created_at.desc(), CareerMatch.rank.asc())
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())
