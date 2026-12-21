import pytest

from database import connect


@pytest.fixture
def connection():
    connection = connect(":memory:")
    yield connection
    connection.close()
