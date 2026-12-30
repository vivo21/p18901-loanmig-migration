from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Reader


class ReaderRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, reader_id: int, *, for_update: bool = False) -> Reader | None:
        query = select(Reader).where(Reader.id == reader_id)
        if for_update:
            query = query.with_for_update()
        return self.db.execute(query).scalar_one_or_none()

    def by_card_no(self, card_no: str) -> Reader | None:
        return self.db.execute(select(Reader).where(Reader.card_no == card_no)).scalar_one_or_none()

    def by_ids(self, ids: list[int]) -> dict[int, Reader]:
        if not ids:
            return {}
        rows = self.db.execute(select(Reader).where(Reader.id.in_(ids))).scalars().all()
        return {row.id: row for row in rows}

    def max_id(self) -> int:
        rows = self.db.execute(select(Reader.id).order_by(Reader.id.desc()).limit(1)).scalar_one_or_none()
        return int(rows or 0)
