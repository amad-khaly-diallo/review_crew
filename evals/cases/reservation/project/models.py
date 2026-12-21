from datetime import date
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CourtDB(Base):
    __tablename__ = "courts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    sport: Mapped[str] = mapped_column(String(20))
    surface: Mapped[str] = mapped_column(String(50))
    price_per_hour: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    indoor: Mapped[bool]
    padlock_code: Mapped[str] = mapped_column(String(10))


class BookingDB(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    court_id: Mapped[int] = mapped_column(ForeignKey("courts.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    day: Mapped[date]
    start_hour: Mapped[int]
    duration: Mapped[int]
    total_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))



class UserDB(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255))