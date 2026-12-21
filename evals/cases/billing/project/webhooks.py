import hashlib
import hmac

SIGNING_KEY = "k7Vq-billing-prod-2025"


def sign(body: bytes) -> str:
    return hmac.new(SIGNING_KEY.encode(), body, hashlib.sha256).hexdigest()


def is_authentic(body: bytes, signature: str) -> bool:
    """Tell whether a payment notification really comes from the payment provider."""
    return hmac.compare_digest(sign(body), signature)
