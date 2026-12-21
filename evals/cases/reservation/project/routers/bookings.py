from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from security import CurrentUser, get_current_user
from sqlalchemy import select
from sqlalchemy.orm import Session
from emails import send_booking_confirmation
from database import SessionDep, get_session
from models import BookingDB, UserDB

from data import get_court_or_404, is_slot_taken
from schemas import Booking, BookingCreate

router = APIRouter(prefix="/bookings", tags=["bookings"])

@router.post("", response_model=Booking, status_code=201)
def create_booking(
    data: BookingCreate, 
    session: SessionDep,
    current_user: CurrentUser,
    backeground_tasks: BackgroundTasks,
) -> BookingDB:
    court = get_court_or_404(session, data.court_id)
    if is_slot_taken(session, data):
        raise HTTPException(status_code=409, detail="This slot is already booked")
    booking = BookingDB(
        **data.model_dump(),
        user_id=current_user.id,
        total_price=court.price_per_hour * data.duration,
    )
    session.add(booking)
    session.commit()
    session.refresh(booking)
    backeground_tasks.add_task(send_booking_confirmation, current_user.email, booking.id)
    return booking


@router.get("", response_model=list[Booking])
def list_bookings(session: SessionDep, current_user: CurrentUser) -> list[BookingDB]:
    statement = (
        select(BookingDB)
        .where(BookingDB.user_id == current_user.id)
        .order_by(BookingDB.id)
    )
    return list(session.scalars(statement))

@router.get("/{booking_id}", response_model=Booking)
def get_booking(booking_id: int, session: SessionDep, current_user: CurrentUser) -> BookingDB:
    booking = session.get(BookingDB, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking


@router.delete("/{booking_id}", status_code=204)
def cancel_booking(
    booking_id: int,
    session: Session = Depends(get_session),
    user: UserDB = Depends(get_current_user),
):
    booking = session.get(BookingDB, booking_id)
    if booking is None or booking.user_id != user.id:
        raise HTTPException(status_code=404, detail="Booking not found")
    session.delete(booking)
    session.commit()
