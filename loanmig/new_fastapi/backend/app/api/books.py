from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..auth import actor_from_request
from ..database import SessionLocal
from ..errors import ApiError
from ..pagination import page_payload
from ..repositories.books import BookRepository
from ..repositories.loans import LoanRepository
from ..repositories.readers import ReaderRepository
from ..serializers import book_detail_dict, book_dict, reader_dict

router = APIRouter()


@router.get("/api/books")
def list_books(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = "",
    category: str = "",
):
    with SessionLocal() as db:
        actor_from_request(request, db)
        rows, total = BookRepository(db).list(
            q=q.strip(), category=category.strip(), page=page, page_size=page_size
        )
        return page_payload([book_dict(book) for book in rows], total, page, page_size)


@router.get("/api/books/{book_id}")
def get_book(book_id: int, request: Request):
    with SessionLocal() as db:
        actor_from_request(request, db)
        book = BookRepository(db).get(book_id)
        if book is None:
            raise ApiError(404, "not_found", "图书不存在")
        return book_detail_dict(book)


@router.get("/api/readers/{reader_id}")
def get_reader(reader_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        if actor["role"] != "admin" and actor["reader_id"] != reader_id:
            raise ApiError(403, "forbidden", "当前身份无权查看该读者")
        reader = ReaderRepository(db).get(reader_id)
        if reader is None:
            raise ApiError(404, "not_found", "读者不存在")
        active = LoanRepository(db).count_reader_by_status(reader_id, "active")
        reserved = LoanRepository(db).count_reader_by_status(reader_id, "reserved")
        return reader_dict(reader, active, reserved)
