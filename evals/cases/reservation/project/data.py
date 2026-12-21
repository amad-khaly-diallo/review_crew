from sqlalchemy import select
from sqlalchemy.orm import Session

from models import BookingDB
from models import CourtDB
from database import engine

from fastapi import HTTPException

from schemas import BookingCreate

bookings: list[dict] = []

# def find_court(court_id: int) -> dict | None:
#     for court in courts:
#         if court["id"] == court_id:
#             return court
#     return None

def get_court_or_404(session: Session, court_id: int) -> CourtDB:
    court = session.get(CourtDB, court_id)
    if court is None:
        raise HTTPException(status_code=404, detail="Court not found")
    return court

def is_slot_taken(session: Session, data: BookingCreate) -> bool:
    new_end = data.start_hour + data.duration
    statement = (
        select(BookingDB.id)
        .where(BookingDB.court_id == data.court_id)
        .where(BookingDB.day == data.day)
        .where(BookingDB.start_hour <= new_end)
        .where(data.start_hour < BookingDB.start_hour + BookingDB.duration)
        .limit(1)
    )
    return session.scalar(statement) is not None
