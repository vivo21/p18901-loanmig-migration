from __future__ import annotations

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import hash_pin
from ..errors import ApiError
from ..models import ImportBatch, Reader
from ..schemas import ReaderImportRow


class ReaderImportService:
    """All-or-nothing reader import with batch-id idempotency."""

    def __init__(self, db: Session):
        self.db = db

    def import_batch(
        self, batch_id: str, rows: list[ReaderImportRow]
    ) -> tuple[dict, int]:
        existing_batch = self.db.get(ImportBatch, batch_id)
        if existing_batch is not None:
            return (
                {
                    "batch_id": batch_id,
                    "inserted": 0,
                    "already_applied": True,
                },
                200,
            )
        try:
            data: list[dict] = []
            card_numbers: set[str] = set()
            explicit_ids: set[int] = set()
            for row in rows:
                if not row.card_no.strip() or not row.name.strip():
                    raise ApiError(422, "validation_error", "card_no 与 name 不能为空")
                if row.card_no in card_numbers:
                    raise ApiError(422, "validation_error", "批次内借书证号重复")
                card_numbers.add(row.card_no)
                if row.id is not None:
                    if row.id in explicit_ids:
                        raise ApiError(422, "validation_error", "批次内读者编号重复")
                    explicit_ids.add(row.id)

            existing_cards: set[str] = set()
            card_list = list(card_numbers)
            for start in range(0, len(card_list), 1000):
                chunk = card_list[start : start + 1000]
                existing_cards.update(
                    self.db.execute(
                        select(Reader.card_no).where(Reader.card_no.in_(chunk))
                    ).scalars()
                )
            if existing_cards:
                raise ApiError(422, "validation_error", "借书证号已存在")

            next_id = (
                self.db.execute(select(Reader.id).order_by(Reader.id.desc()).limit(1)).scalar_one_or_none()
                or 0
            ) + 1
            if explicit_ids:
                existing_ids = set(
                    self.db.execute(
                        select(Reader.id).where(Reader.id.in_(sorted(explicit_ids)))
                    ).scalars()
                )
                if existing_ids:
                    raise ApiError(422, "validation_error", "读者编号已存在")

            for row in rows:
                if row.id is None:
                    reader_id = next_id
                    while reader_id in explicit_ids:
                        reader_id += 1
                    next_id = reader_id + 1
                else:
                    reader_id = row.id
                data.append(
                    {
                        "id": reader_id,
                        "card_no": row.card_no,
                        "name": row.name,
                        "reader_type": row.reader_type,
                        "role": "reader",
                        "pin_hash": hash_pin(row.pin),
                    }
                )

            self.db.add(ImportBatch(batch_id=batch_id, inserted=len(data)))
            self.db.flush()
            self.db.execute(insert(Reader), data)
            self.db.commit()
            return (
                {
                    "batch_id": batch_id,
                    "inserted": len(data),
                    "already_applied": False,
                },
                201,
            )
        except ApiError:
            self.db.rollback()
            raise
        except IntegrityError:
            self.db.rollback()
            existing_batch = self.db.get(ImportBatch, batch_id)
            if existing_batch is not None:
                return (
                    {
                        "batch_id": batch_id,
                        "inserted": 0,
                        "already_applied": True,
                    },
                    200,
                )
            raise ApiError(422, "validation_error", "导入数据违反唯一约束")
        except Exception:
            self.db.rollback()
            raise
