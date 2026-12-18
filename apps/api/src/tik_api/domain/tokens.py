"""Link tokens for candidates, referees and HR confirmers (spec §4 ``tik-portal``): 256 random bits,
only the SHA-256 hash is stored, bound to one request or referee, valid 7 days, revocable."""

import hashlib
import hmac
import secrets


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def keyed_hash(secret: bytes, value: str) -> str:
    """HMAC-SHA256: the form in which national codes, contacts and device ids are compared."""
    return hmac.new(secret, value.encode(), hashlib.sha256).hexdigest()


def bind_hash(*parts: str) -> str:
    """What an OTP is bound to (``POST /platform/v1/otp`` ``bind_hash``): the consent text hash,
    the share's content, … so a code sent for one action cannot confirm another."""
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()
