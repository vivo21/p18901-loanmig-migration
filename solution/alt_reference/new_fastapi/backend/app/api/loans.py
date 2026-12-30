from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..auth import actor_from_request
from ..database import SessionLocal
from ..schemas import LoanCreateRequest
from ..services import loans as loan_service

router = APIRouter()


@router.get("/api/loans/{loan_id}")
def get_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        return loan_service.get_loan(db, actor, loan_id)


@router.get("/api/loans")
def list_loans(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = "",
    reader_id: int | None = Query(None, ge=1),
):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        return loan_service.list_loans(
            db,
            actor,
            status=status.strip(),
            requested_reader=reader_id,
            page=page,
            page_size=page_size,
        )


@router.post("/api/loans", status_code=201)
def create_loan(payload: LoanCreateRequest, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = loan_service.borrow(db, actor, payload.book_id, payload.reader_id)
        db.commit()
        return result


@router.post("/api/loans/{loan_id}/renew")
def renew_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = loan_service.renew(db, actor, loan_id)
        db.commit()
        return result


@router.post("/api/loans/{loan_id}/return")
def return_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = loan_service.return_loan(db, actor, loan_id)
        db.commit()
        return result
