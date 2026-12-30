from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Loan


class LoanRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, loan_id: int) -> Loan | None:
        return self.db.get(Loan, loan_id)

    def get_for_update(self, loan_id: int) -> Loan | None:
        return self.db.execute(
            select(Loan).where(Loan.id == loan_id).with_for_update()
        ).scalar_one_or_none()

    def count_reader_open(self, reader_id: int) -> int:
        return int(
            self.db.execute(
                select(func.count()).select_from(Loan).where(
                    Loan.reader_id == reader_id,
                    Loan.status.in_(["active", "reserved"]),
                )
            ).scalar_one()
        )

    def duplicate(self, reader_id: int, book_id: int) -> Loan | None:
        return self.db.execute(
            select(Loan).where(
                Loan.reader_id == reader_id,
                Loan.book_id == book_id,
                Loan.status.in_(["active", "reserved"]),
            )
        ).scalar_one_or_none()

    def list(
        self,
        *,
        reader_id: int | None,
        status: str,
        page: int,
        page_size: int,
    ) -> tuple[list[Loan], int]:
        query = select(Loan)
        if reader_id is not None:
            query = query.where(Loan.reader_id == reader_id)
        if status:
            query = query.where(Loan.status == status)
        total = self.db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = (
            self.db.execute(
                query.order_by(Loan.id.asc()).offset((page - 1) * page_size).limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), int(total)

    def count_reader_by_status(self, reader_id: int, status: str) -> int:
        return int(
            self.db.execute(
                select(func.count()).select_from(Loan).where(
                    Loan.reader_id == reader_id, Loan.status == status
                )
            ).scalar_one()
        )

    def active_count_by_book(self, book_id: int) -> int:
        return int(
            self.db.execute(
                select(func.count()).select_from(Loan).where(
                    Loan.book_id == book_id, Loan.status == "active"
                )
            ).scalar_one()
        )

    def earliest_reservation(self, book_id: int, *, for_update: bool = False) -> Loan | None:
        query = (
            select(Loan)
            .where(Loan.book_id == book_id, Loan.status == "reserved")
            .order_by(Loan.reserved_at.asc(), Loan.id.asc())
            .limit(1)
        )
        if for_update:
            query = query.with_for_update()
        return self.db.execute(query).scalar_one_or_none()

    def reserved_positions(self, book_ids: list[int]) -> dict[int, int]:
        if not book_ids:
            return {}
        rows = (
            self.db.execute(
                select(Loan)
                .where(Loan.book_id.in_(book_ids), Loan.status == "reserved")
                .order_by(Loan.book_id.asc(), Loan.reserved_at.asc(), Loan.id.asc())
            )
            .scalars()
            .all()
        )
        positions: dict[int, int] = {}
        counters: dict[int, int] = {}
        for loan in rows:
            counters[loan.book_id] = counters.get(loan.book_id, 0) + 1
            positions[loan.id] = counters[loan.book_id]
        return positions
