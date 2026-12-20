from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

KNOWN_STORES = ("Magnum", "Small", "Galmart", "Arbuz", "Kaspi", "Metro", "Базар")


def build_store_links(query: str, city: str = "almaty") -> list[dict[str, Any]]:
    """Формирует прямые 1-тап ссылки на витрины онлайн-платформ Казахстана (Алматы)."""
    clean = (query or "").strip()
    q = quote_plus(clean)
    return [
        {
            "id": "magnum",
            "name": "Magnum",
            "emoji": "🔴",
            "url": f"https://kaspi.kz/shop/search/?text={quote_plus('Magnum ' + clean)}" if clean else f"https://magnum.kz/catalog?city={city}",
            "catalog_url": f"https://magnum.kz/catalog?city={city}",
        },
        {
            "id": "kaspi",
            "name": "Kaspi",
            "emoji": "🛒",
            "url": f"https://kaspi.kz/shop/search/?text={q}" if clean else "https://kaspi.kz/shop/",
        },
        {
            "id": "arbuz",
            "name": "Arbuz.kz",
            "emoji": "🍉",
            "url": f"https://arbuz.kz/ru/{city}/search/show?q={q}" if clean else f"https://arbuz.kz/ru/{city}",
        },
        {
            "id": "galmart",
            "name": "Galmart",
            "emoji": "🟣",
            "url": f"https://galmart.kz/search/?q={q}" if clean else "https://galmart.kz/",
        },
    ]
