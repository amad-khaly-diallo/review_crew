import os
from collections.abc import Iterator
from decimal import Decimal
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database import get_session
from main import app
from models import Base, BookingDB, CourtDB, UserDB

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

if TEST_DATABASE_URL:
    test_engine = create_engine(TEST_DATABASE_URL)
else:
    # In-memory database shared by all threads, so the tests need no server
    test_engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(test_engine)


def get_test_session() -> Iterator[Session]:
    with Session(test_engine) as session:
        yield session

app.dependency_overrides[get_session] = get_test_session


@pytest.fixture(autouse=True)
def clean_database() -> None:
    with Session(test_engine) as session:
        session.execute(delete(BookingDB))
        session.execute(delete(UserDB))
        session.execute(delete(CourtDB))
        session.commit()


@pytest.fixture
def courts() -> list[CourtDB]:
    with Session(test_engine, expire_on_commit=False) as session:
        courts = [
            CourtDB(name="Badminton A", sport="badminton", surface="parquet", price_per_hour=Decimal("12.50"), indoor=True, padlock_code="1111"),
            CourtDB(name="Badminton B", sport="badminton", surface="parquet", price_per_hour=Decimal("12.50"), indoor=True, padlock_code="2222"),
            CourtDB(name="Court central", sport="tennis", surface="terre battue", price_per_hour=Decimal("20.00"), indoor=False, padlock_code="3333"),
        ]
        session.add_all(courts)
        session.commit()
        return courts


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)