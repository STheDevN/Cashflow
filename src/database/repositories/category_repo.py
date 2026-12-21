"""Category repository scoped by business_id."""

from __future__ import annotations

from src.database.models import Category
from src.database.repositories.base import BaseRepository


class CategoryRepository(BaseRepository):
    def get(self, business_id: str, category_id: str) -> Category | None:
        return (
            self.db.query(Category)
            .filter(Category.business_id == business_id, Category.id == category_id)
            .first()
        )

    def get_by_name(self, business_id: str, name: str, category_type: str = "expense") -> Category | None:
        return (
            self.db.query(Category)
            .filter(
                Category.business_id == business_id,
                Category.category_type == category_type,
                Category.name.ilike(name.strip()),
            )
            .first()
        )

    def list(self, business_id: str, category_type: str | None = None) -> list[Category]:
        query = self.db.query(Category).filter(Category.business_id == business_id)
        if category_type:
            query = query.filter(Category.category_type == category_type)
        return query.order_by(Category.name.asc()).all()

    def create(
        self,
        business_id: str,
        *,
        name: str,
        category_type: str = "expense",
        is_default: bool = False,
    ) -> Category:
        cat = Category(
            business_id=business_id,
            name=name.strip(),
            category_type=category_type,
            is_default=is_default,
        )
        self.db.add(cat)
        self.db.flush()
        return cat
