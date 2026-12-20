from __future__ import annotations

from .base import BaseDB
from .catalog_repo import CatalogRepoMixin
from .history_repo import HistoryRepoMixin
from .households_repo import HouseholdsRepoMixin
from .items_repo import ItemsRepoMixin
from .lists_repo import ListsRepoMixin
from .matching import (
    damerau_levenshtein,
    default_list_title,
    display_capitalize,
    fuzzy_name_match,
    is_typo_match,
    normalize_name,
    stem_ru,
    utc_now_iso,
)
from .recipes_repo import RecipesRepoMixin


class ShoppingDB(
    HouseholdsRepoMixin,
    ListsRepoMixin,
    CatalogRepoMixin,
    ItemsRepoMixin,
    HistoryRepoMixin,
    RecipesRepoMixin,
    BaseDB,
):
    """Единый фасад SQLite-хранилища, собранный из специализированных репозиториев."""


__all__ = [
    "ShoppingDB",
    "damerau_levenshtein",
    "default_list_title",
    "display_capitalize",
    "fuzzy_name_match",
    "is_typo_match",
    "normalize_name",
    "stem_ru",
    "utc_now_iso",
]
