import asyncio

from src.errors import UnauthorizedError
from src.repositories.users import UserRepository
from src.security import create_token, verify_password


class AuthService:
    def __init__(self, users: UserRepository, jwt_secret: str, jwt_lifetime_minutes: int) -> None:
        self._users = users
        self._jwt_secret = jwt_secret
        self._jwt_lifetime_minutes = jwt_lifetime_minutes

    async def issue_token(self, username: str, password: str) -> str:
        user = await self._users.get_by_username(username)
        # Проверка хэша надолго занимает процессор, поэтому уходит в отдельный поток
        if user is None or not await asyncio.to_thread(
            verify_password, password, user.password_hash
        ):
            raise UnauthorizedError("Неверный логин или пароль")
        return create_token(user.id, user.role, self._jwt_secret, self._jwt_lifetime_minutes)
