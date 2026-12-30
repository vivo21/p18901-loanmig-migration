from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Book
from ..domain.policies import CATEGORIES


class BookRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, book_id: int, *, for_update: bool = False) -> Book | None:
        query = select(Book).where(Book.id == book_id)
        if for_update:
            query = query.with_for_update()
        return self.db.execute(query).scalar_one_or_none()

    def by_ids(self, ids: list[int]) -> dict[int, Book]:
        if not ids:
            return {}
        rows = self.db.execute(select(Book).where(Book.id.in_(ids))).scalars().all()
        return {row.id: row for row in rows}

    def list(
        self,
        *,
        q: str,
        category: str,
        page: int,
        page_size: int,
    ) -> tuple[list[Book], int]:
        if category and category not in CATEGORIES:
            raise ApiError(422, "validation_error", "未知的馆藏分类")
        query = select(Book)
        if q:
            term = f"%{q.replace(chr(92), chr(92) * 2).replace('%', chr(92) + '%').replace('_', chr(92) + '_')}%"
            query = query.where(
                or_(
                    Book.title.ilike(term, escape="\\"),
                    Book.author.ilike(term, escape="\\"),
                    Book.isbn.ilike(term, escape="\\"),
                )
            )
        if category:
            query = query.where(Book.category == category)
        total = self.db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = (
            self.db.execute(
                query.order_by(Book.id.asc()).offset((page - 1) * page_size).limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), int(total)
