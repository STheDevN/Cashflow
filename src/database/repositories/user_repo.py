"""User repository."""

from __future__ import annotations

from src.database.models import User
from src.database.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    def get_by_id(self, user_id: str) -> User | None:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_by_email(self, email: str) -> User | None:
        return self.db.query(User).filter(User.email == email.strip().lower()).first()

    def create(self, *, name: str, email: str, password_hash: str) -> User:
        user = User(name=name.strip(), email=email.strip().lower(), password_hash=password_hash)
        self.db.add(user)
        self.db.flush()
        return user
