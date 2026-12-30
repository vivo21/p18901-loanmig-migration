from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import today
from ..domain.policies import evaluation_for, policy_for
from ..errors import ApiError
from ..models import Loan
from ..pagination import page_payload
from ..repositories.books import BookRepository
from ..repositories.loans import LoanRepository
from ..repositories.readers import ReaderRepository
from ..serializers import loan_dict

LOAN_STATUSES = {"active", "returned", "reserved"}


def _check_owner(actor: dict, loan: Loan) -> None:
    if actor["role"] != "admin" and actor["reader_id"] != loan.reader_id:
        raise ApiError(403, "forbidden", "当前身份无权处理该借阅")


def _serialize(db: Session, loans: list[Loan]) -> list[dict]:
    if not loans:
        return []
    books = BookRepository(db).by_ids(sorted({loan.book_id for loan in loans}))
    readers = ReaderRepository(db).by_ids(sorted({loan.reader_id for loan in loans}))
    reserved_books = sorted({loan.book_id for loan in loans if loan.status == "reserved"})
    positions = LoanRepository(db).reserved_positions(reserved_books)
    output = []
    for loan in loans:
        book, reader = books.get(loan.book_id), readers.get(loan.reader_id)
        if book is None or reader is None:
            raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
        output.append(loan_dict(loan, book, reader, positions.get(loan.id)))
    return output


def get_loan(db: Session, actor: dict, loan_id: int) -> dict:
    loan = LoanRepository(db).get(loan_id)
    if loan is None:
        raise ApiError(404, "not_found", "借阅记录不存在")
    _check_owner(actor, loan)
    return _serialize(db, [loan])[0]


def list_loans(
    db: Session,
    actor: dict,
    *,
    status: str,
    requested_reader: int | None,
    page: int,
    page_size: int,
) -> dict:
    if status and status not in LOAN_STATUSES:
        raise ApiError(422, "validation_error", "未知的借阅状态")
    if actor["role"] != "admin":
        if requested_reader is not None and requested_reader != actor["reader_id"]:
            raise ApiError(403, "forbidden", "当前身份无权查看该读者")
        requested_reader = actor["reader_id"]
    rows, total = LoanRepository(db).list(
        reader_id=requested_reader, status=status, page=page, page_size=page_size
    )
    return page_payload(_serialize(db, rows), total, page, page_size)


def borrow(db: Session, actor: dict, book_id: int, reader_id: int | None) -> dict:
    if reader_id is None:
        reader_id = actor["reader_id"]
    if actor["role"] != "admin" and reader_id != actor["reader_id"]:
        raise ApiError(403, "forbidden", "当前身份无权为该读者借阅")
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": reader_id})
    book_repo = BookRepository(db)
    loan_repo = LoanRepository(db)
    reader_repo = ReaderRepository(db)
    book = book_repo.get(book_id, for_update=True)
    if book is None:
        raise ApiError(404, "not_found", "图书不存在")
    reader = reader_repo.get(reader_id)
    if reader is None:
        raise ApiError(404, "not_found", "读者不存在")
    policy = policy_for(reader.reader_type, book.category)
    if loan_repo.count_reader_open(reader_id) >= policy["max_loans"]:
        raise ApiError(409, "loan_limit_reached", "读者借阅或预约数量已达上限")
    if loan_repo.duplicate(reader_id, book_id) is not None:
        raise ApiError(409, "duplicate_loan", "同一读者不能重复持有或预约同一本书")
    if book.available_copies > 0:
        loan = Loan(
            book_id=book_id,
            reader_id=reader_id,
            status="active",
            borrowed_at=today(),
            due_at=today() + timedelta(days=policy["loan_days"]),
            returned_at=None,
            reserved_at=None,
            renewed_count=0,
            fine_cents=0,
        )
        book.available_copies -= 1
    else:
        loan = Loan(
            book_id=book_id,
            reader_id=reader_id,
            status="reserved",
            borrowed_at=None,
            due_at=None,
            returned_at=None,
            reserved_at=today(),
            renewed_count=0,
            fine_cents=0,
        )
    db.add(loan)
    db.flush()
    return _serialize(db, [loan])[0]


def renew(db: Session, actor: dict, loan_id: int) -> dict:
    loans, books, readers = LoanRepository(db), BookRepository(db), ReaderRepository(db)
    loan = loans.get_for_update(loan_id)
    if loan is None:
        raise ApiError(404, "not_found", "借阅记录不存在")
    _check_owner(actor, loan)
    if loan.status != "active":
        raise ApiError(409, "invalid_transition", "只有借阅中的记录可以续借")
    book, reader = books.get(loan.book_id), readers.get(loan.reader_id)
    if book is None or reader is None:
        raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
    result = evaluation_for(
        reader_type=reader.reader_type,
        category=book.category,
        borrowed_at=loan.borrowed_at,
        due_at=loan.due_at,
        returned_at=None,
        renewed_count=loan.renewed_count,
        status=loan.status,
        today=today(),
    )
    if result["overdue_days"] > 0:
        raise ApiError(409, "overdue_renew_forbidden", "逾期借阅不能续借")
    if loan.renewed_count >= result["renew_limit"]:
        raise ApiError(409, "renew_limit_exceeded", "续借次数已达上限")
    loan.renewed_count += 1
    loan.due_at = loan.due_at + timedelta(days=result["loan_days"])
    db.flush()
    return _serialize(db, [loan])[0]


def return_loan(db: Session, actor: dict, loan_id: int) -> dict:
    loans, books, readers = LoanRepository(db), BookRepository(db), ReaderRepository(db)
    pending = loans.get(loan_id)
    if pending is None:
        raise ApiError(404, "not_found", "借阅记录不存在")
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 1000000 + pending.book_id})
    loan = loans.get_for_update(loan_id)
    if loan is None:
        raise ApiError(404, "not_found", "借阅记录不存在")
    _check_owner(actor, loan)
    if loan.status != "active":
        raise ApiError(409, "invalid_transition", "只有借阅中的记录可以归还")
    book, reader = books.get(loan.book_id, for_update=True), readers.get(loan.reader_id)
    if book is None or reader is None:
        raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
    result = evaluation_for(
        reader_type=reader.reader_type,
        category=book.category,
        borrowed_at=loan.borrowed_at,
        due_at=loan.due_at,
        returned_at=today(),
        renewed_count=loan.renewed_count,
        status="returned",
        today=today(),
    )
    loan.status = "returned"
    loan.returned_at = today()
    loan.fine_cents = result["fine_cents"]
    promoted = None
    reservation = loans.earliest_reservation(book.id, for_update=True)
    if reservation is not None:
        res_reader = readers.get(reservation.reader_id)
        if res_reader is None:
            raise ApiError(409, "invalid_transition", "预约读者数据不完整")
        reservation.status = "active"
        reservation.borrowed_at = today()
        reservation.due_at = today() + timedelta(
            days=policy_for(res_reader.reader_type, book.category)["loan_days"]
        )
        reservation.returned_at = None
        reservation.renewed_count = 0
        reservation.fine_cents = 0
        promoted = reservation.id
    else:
        book.available_copies = min(book.total_copies, book.available_copies + 1)
    db.flush()
    return {"loan": _serialize(db, [loan])[0], "promoted_loan_id": promoted}
