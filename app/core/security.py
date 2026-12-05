"""Parola hash'leme (PBKDF2-SHA256, standart kütüphane)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_ALGO = 'pbkdf2_sha256'
_ITERATIONS = 390_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, _ITERATIONS)
    return '$'.join([_ALGO, str(_ITERATIONS),
                     base64.b64encode(salt).decode(), base64.b64encode(digest).decode()])


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_b64, digest_b64 = stored.split('$')
        if algo != _ALGO:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, int(iterations))
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


def password_problem(password: str) -> str | None:
    """Parola kuralına uymuyorsa sebebini döndürür."""
    if len(password) < 6:
        return 'Parola en az 6 karakter olmalı.'
    return None
