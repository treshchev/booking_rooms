"""Пароли и токены."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from src.errors import UnauthorizedError

ALGORITHM = "HS256"


@dataclass
class CurrentUser:
    id: int
    role: str


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return PasswordHasher().verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_token(user_id: int, role: str, secret: str, lifetime_minutes: int) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=lifetime_minutes)
    payload = {"sub": str(user_id), "role": role, "exp": expires_at}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def read_token(token: str, secret: str) -> CurrentUser:
    try:
        payload = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]}
        )
    except jwt.InvalidTokenError as error:
        raise UnauthorizedError("Токен недействителен") from error
    return CurrentUser(id=int(payload["sub"]), role=payload["role"])
