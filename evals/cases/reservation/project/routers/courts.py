from sqlalchemy import select, text
from sqlalchemy.orm import Session

from database import SessionDep, get_session
from models import CourtDB

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from data import get_court_or_404
from schemas import Court, Sport, Quote


def get_valid_court(
    court_id: Annotated[int, Path(gt=0)],
    session: SessionDep,
) -> CourtDB:
    return get_court_or_404(session, court_id)


ValidCourt = Annotated[CourtDB, Depends(get_valid_court)]


router = APIRouter(prefix="/courts", tags=["courts"])

@router.get("", response_model=list[Court])
def list_courts(
    session: SessionDep,
    sport: Sport | None = None,
    indoor: bool | None = None,
    max_price: Annotated[float | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[CourtDB]:
    statement = select(CourtDB)
    if sport is not None:
        statement = statement.where(CourtDB.sport == sport)
    if indoor is not None:
        statement = statement.where(CourtDB.indoor == indoor)
    if max_price is not None:
        statement = statement.where(CourtDB.price_per_hour < max_price)
    statement = statement.order_by(CourtDB.id).offset(offset).limit(limit)
    return list(session.scalars(statement))

@router.get("/search")
def search_courts(name: str, session: Session = Depends(get_session)):
    return [dict(row._mapping) for row in search_courts_by_name(session, name)]


def search_courts_by_name(session, name: str):
    query = text(f"SELECT * FROM courts WHERE name ILIKE '%{name}%'")
    return session.execute(query).all()


@router.get("/{court_id}", response_model=Court)
def get_court(court: ValidCourt) -> CourtDB:
    return court

@router.get("/{court_id}/quote")
def get_quote(
    court: ValidCourt,
    hours: Annotated[int, Query(ge=1, le=4)],
) -> Quote:
    return Quote(court=court.name, hours=hours, total=float(court.price_per_hour * hours))
