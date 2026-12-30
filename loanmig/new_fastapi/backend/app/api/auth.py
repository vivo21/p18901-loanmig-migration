from __future__ import annotations

import hmac

from fastapi import APIRouter

from ..auth import create_session, hash_pin
from ..database import SessionLocal
from ..errors import ApiError
from ..repositories.readers import ReaderRepository
from ..schemas import SessionRequest

router = APIRouter()


@router.post("/api/session")
def login(payload: SessionRequest):
    with SessionLocal() as db:
        reader = ReaderRepository(db).by_card_no(payload.card_no)
        if reader is None or not hmac.compare_digest(reader.pin_hash, hash_pin(payload.pin)):
            raise ApiError(401, "invalid_credentials", "借书证号或 PIN 不正确")
        _record, token, expires_at = create_session(db, reader)
        return {
            "token": token,
            "token_type": "Bearer",
            "reader": {
                "id": reader.id,
                "card_no": reader.card_no,
                "name": reader.name,
                "reader_type": reader.reader_type,
                "role": reader.role,
            },
            "expires_at": expires_at,
        }
