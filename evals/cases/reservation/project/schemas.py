from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


Sport = Literal["tennis", "padel", "badminton"]

class BookingBase(BaseModel):
    court_id: int = Field(gt=0)
    day: date
    start_hour: int = Field(ge=8, le=21)
    duration: int = Field(ge=1, le=4)


class BookingCreate(BookingBase):
    @field_validator("day")
    @classmethod
    def day_not_in_past(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("La date ne peut pas être dans le passé")
        return value
    
class Booking(BookingBase):
    id: int
    user_id: int
    total_price: float

class Court(BaseModel):
    id: int
    name: str
    sport: Sport
    surface: str
    price_per_hour: float
    indoor: bool

class Quote(BaseModel):
    court: str
    hours: int
    total: float
    

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=32)


class User(BaseModel):
    id: int
    email: EmailStr


class Token(BaseModel):
    access_token: str
    token_type: str