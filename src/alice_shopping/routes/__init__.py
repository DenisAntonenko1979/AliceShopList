from __future__ import annotations

from .catalog_history import router as catalog_history_router
from .culinary import router as culinary_router
from .prices import router as prices_router
from .shopping import router as shopping_router
from .webapp import router as webapp_router

__all__ = [
    "shopping_router",
    "catalog_history_router",
    "culinary_router",
    "prices_router",
    "webapp_router",
]
