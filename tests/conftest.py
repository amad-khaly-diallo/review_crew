import pytest

from review_crew import verify


@pytest.fixture(autouse=True)
def no_paid_verifier(monkeypatch):
    """A test must never start the real verifier: it would make a paid API call."""

    def forbidden(*args, **kwargs):
        raise AssertionError("the real verifier was started")

    monkeypatch.setattr(verify, "ClaudeSDKClient", forbidden)
