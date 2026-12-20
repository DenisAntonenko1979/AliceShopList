from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .categories import CATEGORY_BY_ID, guess_category, normalize_category

_RU_MONTHS = (
    "",
    "янв",
    "фев",
    "мар",
    "апр",
    "мая",
    "июн",
    "июл",
    "авг",
    "сен",
    "окт",
    "ноя",
    "дек",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_list_title(tz_name: str = "Asia/Almaty", suffix: int = 0) -> str:
    try:
        now = datetime.now(ZoneInfo(tz_name))
    except Exception:
        now = datetime.now()
    base = f"Покупки {now.day} {_RU_MONTHS[now.month]}"
    return f"{base} #{suffix}" if suffix >= 2 else base


def normalize_name(name: str) -> str:
    """Нормализация имени товара для сопоставления дубликатов и справочника."""
    s = re.sub(r"\s+", " ", (name or "").strip().lower())
    s = s.replace("ё", "е")
    return s


def display_capitalize(name: str) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip())
    if not s:
        return ""
    return s[0].upper() + s[1:]


def _stem_ru(word: str) -> str:
    """Лёгкий стеммер для сопоставления падежей в голосовых командах ('убери молоко/молока')."""
    w = normalize_name(word)
    if len(w) <= 3:
        return w
    for suffix in (
        "ами", "ями", "ому", "ему", "ого", "его", "ими", "ыми",
        "ов", "ев", "ей", "ам", "ям", "ах", "ях", "ом", "ем", "ой", "ей", "ий", "ый",
        "а", "я", "у", "ю", "ы", "и", "е", "о",
    ):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            return w[: -len(suffix)]
    return w


def _damerau_levenshtein(a: str, b: str) -> int:
    """Расстояние Дамерау-Левенштейна (учитывает опечатки, пропуски, лишние и переставленные буквы)."""
    la, lb = len(a), len(b)
    if a == b:
        return 0
    if la == 0:
        return lb
    if lb == 0:
        return la
    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(
                d[i - 1][j] + 1,
                d[i][j - 1] + 1,
                d[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


def is_typo_match(query: str, target: str) -> bool:
    """Безопасное сопоставление опечаток ('сол'->'соль', 'прашуто'->'прошутто', 'малако'->'молоко').

    Не путает короткие разные слова вроде 'лук'/'лак' или 'сыр'/'сок'.
    """
    q = normalize_name(query)
    t = normalize_name(target)
    if not q or not t:
        return False
    if q == t:
        return True
    if len(q.split()) != len(t.split()):
        return False
    # Проверяем пословно: каждое слово должно совпадать или отличаться на допустимую опечатку
    for qw, tw in zip(q.split(), t.split()):
        if qw == tw or _stem_ru(qw) == _stem_ru(tw):
            continue
        max_len = max(len(qw), len(tw))
        if max_len < 4:
            return False
        dist = _damerau_levenshtein(qw, tw)
        if dist == 1 and qw[0] == tw[0]:
            continue
        if max_len >= 7 and dist <= 2 and qw[0] == tw[0]:
            continue
        return False
    return True


def fuzzy_name_match(query: str, target: str) -> bool:
    q = normalize_name(query)
    t = normalize_name(target)
    if not q or not t:
        return False
    if q == t or q in t or t in q or is_typo_match(q, t):
        return True
    q_words = [_stem_ru(w) for w in q.split() if len(w) >= 2]
    t_words = [_stem_ru(w) for w in t.split() if len(w) >= 2]
    if not q_words or not t_words:
        return False
    return all(any(qw == tw or tw.startswith(qw) or qw.startswith(tw) for tw in t_words) for qw in q_words)


class ShoppingDB:
    """Потокобезопасное SQLite-хранилище походов (списков), товаров, привычек и истории расходов."""

    def __init__(self, db_path: Path | str, tz_name: str = "Asia/Almaty") -> None:
        self.db_path = Path(db_path)
        self.tz_name = tz_name
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS shopping_lists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id TEXT NOT NULL DEFAULT 'home',
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_lists_status ON shopping_lists(household_id, status);

                CREATE TABLE IF NOT EXISTS shopping_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    list_id INTEGER,
                    name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 1,
                    unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    note TEXT NOT NULL DEFAULT '',
                    price REAL,
                    checked INTEGER NOT NULL DEFAULT 0,
                    added_by TEXT NOT NULL DEFAULT 'Алиса',
                    source TEXT NOT NULL DEFAULT 'manual',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_items_checked ON shopping_items(checked);
                CREATE INDEX IF NOT EXISTS idx_items_norm ON shopping_items(normalized_name);

                CREATE TABLE IF NOT EXISTS item_catalog (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    normalized_name TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    default_qty REAL NOT NULL DEFAULT 1,
                    default_unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    default_note TEXT NOT NULL DEFAULT '',
                    last_price REAL,
                    use_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchase_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    list_id INTEGER,
                    item_id INTEGER,
                    name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 1,
                    unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    note TEXT NOT NULL DEFAULT '',
                    price REAL,
                    added_by TEXT NOT NULL DEFAULT 'Семья',
                    source TEXT NOT NULL DEFAULT 'ha',
                    bought_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS recipes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id TEXT NOT NULL DEFAULT 'home',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    servings INTEGER NOT NULL DEFAULT 4,
                    prep_minutes INTEGER NOT NULL DEFAULT 30,
                    kcal_per_serving INTEGER,
                    kcal_per_100g INTEGER,
                    protein_g REAL,
                    fat_g REAL,
                    carbs_g REAL,
                    estimated_cost INTEGER,
                    is_holiday INTEGER NOT NULL DEFAULT 0,
                    ingredients_json TEXT NOT NULL DEFAULT '[]',
                    steps_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_history_bought_at ON purchase_history(bought_at DESC);
                CREATE INDEX IF NOT EXISTS idx_history_norm ON purchase_history(normalized_name);
                CREATE INDEX IF NOT EXISTS idx_history_item_id ON purchase_history(item_id);
                """
            )
            self._conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('version', '1')")

            # Безопасная миграция для существующих БД
            item_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(shopping_items)").fetchall()}
            if "price" not in item_cols:
                self._conn.execute("ALTER TABLE shopping_items ADD COLUMN price REAL")
            if "list_id" not in item_cols:
                self._conn.execute("ALTER TABLE shopping_items ADD COLUMN list_id INTEGER")

            cat_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(item_catalog)").fetchall()}
            if "last_price" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN last_price REAL")
            if "kcal_100g" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN kcal_100g INTEGER")
            if "protein_100g" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN protein_100g REAL")
            if "fat_100g" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN fat_100g REAL")
            if "carbs_100g" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN carbs_100g REAL")
            if "aliases_json" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN aliases_json TEXT NOT NULL DEFAULT '[]'")
            if "is_packaged" not in cat_cols:
                self._conn.execute("ALTER TABLE item_catalog ADD COLUMN is_packaged INTEGER NOT NULL DEFAULT 0")

            hist_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(purchase_history)").fetchall()}
            if "list_id" not in hist_cols:
                self._conn.execute("ALTER TABLE purchase_history ADD COLUMN list_id INTEGER")
            if "store" not in hist_cols:
                self._conn.execute("ALTER TABLE purchase_history ADD COLUMN store TEXT NOT NULL DEFAULT ''")

            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_items_list_id ON shopping_items(list_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_history_list_id ON purchase_history(list_id)")

            # Гарантируем наличие хотя бы одного активного списка и переносим старые записи без list_id
            active = self._conn.execute(
                "SELECT id FROM shopping_lists WHERE household_id = 'home' AND status = 'active' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not active:
                cur = self._conn.execute(
                    "INSERT INTO shopping_lists (household_id, title, status, created_at) VALUES ('home', ?, 'active', ?)",
                    (default_list_title(self.tz_name), utc_now_iso()),
                )
                default_id = int(cur.lastrowid)
            else:
                default_id = int(active["id"])

            self._conn.execute("UPDATE shopping_items SET list_id = ? WHERE list_id IS NULL", (default_id,))
            self._conn.execute("UPDATE purchase_history SET list_id = ? WHERE list_id IS NULL", (default_id,))
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _bump_version(self) -> int:
        row = self._conn.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()
        new_ver = (int(row["value"]) if row else 0) + 1
        self._conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('version', ?)", (str(new_ver),))
        return new_ver

    def get_version(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()
            return int(row["value"]) if row else 1

    @staticmethod
    def _clean_price(val: Any) -> int | float | None:
        if val is None:
            return None
        pf = float(val)
        return int(pf) if pf.is_integer() else round(pf, 2)

    # --- Управление списками / походами ---

    def _next_auto_title(self, household_id: str = "home") -> str:
        base = default_list_title(self.tz_name)
        existing = {
            str(r["title"])
            for r in self._conn.execute(
                "SELECT title FROM shopping_lists WHERE household_id = ? AND title LIKE ?",
                (household_id, f"{base}%"),
            ).fetchall()
        }
        if base not in existing:
            return base
        idx = 2
        while f"{base} #{idx}" in existing:
            idx += 1
        return f"{base} #{idx}"

    def _row_to_list(self, row: sqlite3.Row) -> dict[str, Any]:
        lid = int(row["id"])
        stats = self._conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN checked = 0 THEN 1 ELSE 0 END) AS unchecked_count,
                SUM(CASE WHEN checked = 1 THEN 1 ELSE 0 END) AS checked_count,
                SUM(CASE WHEN checked = 1 AND price IS NOT NULL THEN price ELSE 0 END) AS total_spent
            FROM shopping_items
            WHERE list_id = ?
            """,
            (lid,),
        ).fetchone()
        total = int(stats["total"] or 0)
        unchecked = int(stats["unchecked_count"] or 0)
        checked = int(stats["checked_count"] or 0)
        spent_raw = float(stats["total_spent"] or 0.0)
        spent = int(spent_raw) if spent_raw.is_integer() else round(spent_raw, 2)
        return {
            "id": lid,
            "household_id": str(row["household_id"]),
            "title": str(row["title"]),
            "status": str(row["status"]),
            "created_at": str(row["created_at"]),
            "completed_at": str(row["completed_at"]) if row["completed_at"] else None,
            "total_count": total,
            "unchecked_count": unchecked,
            "checked_count": checked,
            "total_spent": spent,
        }

    def get_list(self, list_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM shopping_lists WHERE id = ?", (list_id,)).fetchone()
            return self._row_to_list(row) if row else None

    def get_active_list(self, household_id: str = "home") -> dict[str, Any]:
        """Возвращает текущий активный список (или создаёт новый, если все закрыты)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM shopping_lists WHERE household_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (household_id,),
            ).fetchone()
            if row:
                return self._row_to_list(row)
            cur = self._conn.execute(
                "INSERT INTO shopping_lists (household_id, title, status, created_at) VALUES (?, ?, 'active', ?)",
                (household_id, self._next_auto_title(household_id), utc_now_iso()),
            )
            self._conn.commit()
            created = self.get_list(int(cur.lastrowid))
            assert created is not None
            return created

    def list_shopping_lists(
        self,
        *,
        status: str | None = None,
        household_id: str = "home",
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM shopping_lists WHERE household_id = ? AND status = ? ORDER BY id DESC LIMIT ?",
                    (household_id, status, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM shopping_lists WHERE household_id = ? ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, id DESC LIMIT ?",
                    (household_id, limit),
                ).fetchall()
            return [self._row_to_list(r) for r in rows]

    def create_list(
        self,
        *,
        title: str | None = None,
        close_previous: bool = True,
        carry_over_unchecked: bool = False,
        household_id: str = "home",
    ) -> tuple[dict[str, Any], int]:
        """Создаёт новый активный список (поход).

        Если close_previous=True — закрывает предыдущий активный список (если в нём были товары)
        и при carry_over_unchecked=True переносит некупленные позиции в новый список.
        Возвращает (new_list, carried_count).
        """
        with self._lock:
            now = utc_now_iso()
            prev = self._conn.execute(
                "SELECT * FROM shopping_lists WHERE household_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (household_id,),
            ).fetchone()

            clean_title = (title or "").strip() or self._next_auto_title(household_id)

            # Если предыдущий список абсолютно пустой и просят закрыть предыдущий — просто переименуем его
            if prev is not None and close_previous:
                prev_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM shopping_items WHERE list_id = ?", (prev["id"],)
                ).fetchone()["c"]
                if int(prev_cnt) == 0:
                    if title and title.strip():
                        self._conn.execute(
                            "UPDATE shopping_lists SET title = ? WHERE id = ?",
                            (clean_title, prev["id"]),
                        )
                        self._bump_version()
                        self._conn.commit()
                    reused = self.get_list(int(prev["id"]))
                    assert reused is not None
                    return reused, 0

            cur = self._conn.execute(
                "INSERT INTO shopping_lists (household_id, title, status, created_at) VALUES (?, ?, 'active', ?)",
                (household_id, clean_title, now),
            )
            new_list_id = int(cur.lastrowid)
            carried = 0

            if prev is not None and close_previous:
                if carry_over_unchecked:
                    moved = self._conn.execute(
                        "UPDATE shopping_items SET list_id = ?, updated_at = ? WHERE list_id = ? AND checked = 0",
                        (new_list_id, now, prev["id"]),
                    )
                    carried = int(moved.rowcount)
                self._conn.execute(
                    "UPDATE shopping_lists SET status = 'completed', completed_at = ? WHERE id = ?",
                    (now, prev["id"]),
                )

            self._bump_version()
            self._conn.commit()
            created = self.get_list(new_list_id)
            assert created is not None
            return created, carried

    def rename_list(self, list_id: int, title: str) -> dict[str, Any] | None:
        clean = (title or "").strip()
        if not clean:
            return None
        with self._lock:
            cur = self._conn.execute("UPDATE shopping_lists SET title = ? WHERE id = ?", (clean, list_id))
            if cur.rowcount == 0:
                return None
            self._bump_version()
            self._conn.commit()
            return self.get_list(list_id)

    def complete_list(
        self,
        list_id: int,
        *,
        carry_over_unchecked: bool = False,
        new_title: str | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, int]:
        """Завершает указанный активный список и сразу открывает новый чистый (если активных не осталось)."""
        with self._lock:
            target = self.get_list(list_id)
            if not target:
                return None, None, 0
            now = utc_now_iso()
            carried = 0

            # Закрываем список
            self._conn.execute(
                "UPDATE shopping_lists SET status = 'completed', completed_at = ? WHERE id = ?",
                (now, list_id),
            )

            # Проверяем, остался ли другой активный список; если нет — создаём новый чистый
            other_active = self._conn.execute(
                "SELECT id FROM shopping_lists WHERE household_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (target["household_id"],),
            ).fetchone()

            if other_active and not new_title:
                next_id = int(other_active["id"])
            else:
                title_to_use = (new_title or "").strip() or self._next_auto_title(target["household_id"])
                cur = self._conn.execute(
                    "INSERT INTO shopping_lists (household_id, title, status, created_at) VALUES (?, ?, 'active', ?)",
                    (target["household_id"], title_to_use, now),
                )
                next_id = int(cur.lastrowid)

            if carry_over_unchecked:
                moved = self._conn.execute(
                    "UPDATE shopping_items SET list_id = ?, updated_at = ? WHERE list_id = ? AND checked = 0",
                    (next_id, now, list_id),
                )
                carried = int(moved.rowcount)

            self._bump_version()
            self._conn.commit()
            return self.get_list(list_id), self.get_list(next_id), carried

    def _resolve_target_list_for_add(
        self,
        list_id: int | None,
        household_id: str = "home",
    ) -> tuple[int, bool]:
        """Возвращает (target_list_id, rolled_over).

        Авто-разделение походов: если текущий активный список уже полностью куплен
        (total > 0 и unchecked == 0), он автоматически закрывается в архив,
        и создаётся новый чистый список!
        """
        if list_id is not None:
            lst = self.get_list(list_id)
            if lst and lst["status"] == "active":
                return list_id, False

        active = self.get_active_list(household_id)
        if active["total_count"] > 0 and active["unchecked_count"] == 0:
            # Весь предыдущий список куплен — закрываем его в архив и открываем новый поход!
            now = utc_now_iso()
            self._conn.execute(
                "UPDATE shopping_lists SET status = 'completed', completed_at = ? WHERE id = ?",
                (now, active["id"]),
            )
            cur = self._conn.execute(
                "INSERT INTO shopping_lists (household_id, title, status, created_at) VALUES (?, ?, 'active', ?)",
                (household_id, self._next_auto_title(household_id), now),
            )
            return int(cur.lastrowid), True

        return int(active["id"]), False

    # --- Товары ---

    @classmethod
    def _row_to_item(cls, row: sqlite3.Row, last_price: int | float | None = None) -> dict[str, Any]:
        qty = float(row["quantity"])
        qty_clean: int | float = int(qty) if qty.is_integer() else round(qty, 3)
        keys = row.keys()
        price_val = cls._clean_price(row["price"]) if "price" in keys else None
        list_id_val = int(row["list_id"]) if ("list_id" in keys and row["list_id"] is not None) else None
        return {
            "id": int(row["id"]),
            "list_id": list_id_val,
            "name": str(row["name"]),
            "normalized_name": str(row["normalized_name"]),
            "quantity": qty_clean,
            "unit": str(row["unit"]),
            "category": str(row["category"]),
            "note": str(row["note"]),
            "price": price_val,
            "last_price": last_price,
            "checked": bool(row["checked"]),
            "added_by": str(row["added_by"]),
            "source": str(row["source"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    @classmethod
    def _row_to_catalog(cls, row: sqlite3.Row) -> dict[str, Any]:
        qty = float(row["default_qty"])
        qty_clean: int | float = int(qty) if qty.is_integer() else round(qty, 3)
        keys = row.keys()
        return {
            "id": int(row["id"]),
            "normalized_name": str(row["normalized_name"]),
            "display_name": str(row["display_name"]),
            "default_qty": qty_clean,
            "default_unit": str(row["default_unit"]),
            "category": str(row["category"]),
            "default_note": str(row["default_note"]),
            "last_price": cls._clean_price(row["last_price"]) if "last_price" in keys else None,
            "kcal_100g": int(row["kcal_100g"]) if ("kcal_100g" in keys and row["kcal_100g"] is not None) else None,
            "protein_100g": float(row["protein_100g"]) if ("protein_100g" in keys and row["protein_100g"] is not None) else None,
            "fat_100g": float(row["fat_100g"]) if ("fat_100g" in keys and row["fat_100g"] is not None) else None,
            "carbs_100g": float(row["carbs_100g"]) if ("carbs_100g" in keys and row["carbs_100g"] is not None) else None,
            "aliases": json.loads(row["aliases_json"] or "[]") if "aliases_json" in keys else [],
            "is_packaged": bool(row["is_packaged"]) if "is_packaged" in keys else False,
            "use_count": int(row["use_count"]),
            "last_used_at": str(row["last_used_at"]),
        }

    def list_items(
        self,
        include_checked: bool = True,
        *,
        list_id: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            target_id = list_id if list_id is not None else self.get_active_list()["id"]
            if include_checked:
                rows = self._conn.execute(
                    "SELECT * FROM shopping_items WHERE list_id = ? ORDER BY checked ASC, id DESC",
                    (target_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM shopping_items WHERE list_id = ? AND checked = 0 ORDER BY id DESC",
                    (target_id,),
                ).fetchall()
            cat_prices = {
                str(r["normalized_name"]): self._clean_price(r["last_price"])
                for r in self._conn.execute(
                    "SELECT normalized_name, last_price FROM item_catalog WHERE last_price IS NOT NULL"
                ).fetchall()
            }
            items = [
                self._row_to_item(r, last_price=cat_prices.get(str(r["normalized_name"])))
                for r in rows
            ]
            items.sort(
                key=lambda x: (
                    1 if x["checked"] else 0,
                    CATEGORY_BY_ID.get(x["category"], CATEGORY_BY_ID["other"]).order,
                    x["name"].lower(),
                )
            )
            return items

    def get_item(self, item_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM shopping_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            cat_row = self._conn.execute(
                "SELECT last_price FROM item_catalog WHERE normalized_name = ?",
                (row["normalized_name"],),
            ).fetchone()
            lp = self._clean_price(cat_row["last_price"]) if cat_row else None
            return self._row_to_item(row, last_price=lp)

    def find_catalog_entry(self, name: str) -> dict[str, Any] | None:
        """Ищет каноническую карточку продукта: точное имя -> синоним/опечатка -> основа -> Дамерау-Левенштейн."""
        norm = normalize_name(name)
        if not norm:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM item_catalog WHERE normalized_name = ?", (norm,)
            ).fetchone()
            if row:
                return self._row_to_catalog(row)

            rows = self._conn.execute(
                "SELECT * FROM item_catalog ORDER BY use_count DESC, id ASC LIMIT 500"
            ).fetchall()

            # 1. Точное совпадение среди сохранённых синонимов (aliases)
            for r in rows:
                aliases = json.loads(r["aliases_json"] or "[]") if "aliases_json" in r.keys() else []
                if any(normalize_name(a) == norm for a in aliases):
                    return self._row_to_catalog(r)

            # 2. Совпадение по основе слова (молока -> молоко)
            for r in rows:
                if _stem_ru(norm) == _stem_ru(r["normalized_name"]) and len(norm.split()) == len(r["normalized_name"].split()):
                    return self._row_to_catalog(r)

            # 3. Совпадение с допуском опечатки ('сол' -> 'соль', 'прашуто' -> 'прошутто')
            for r in rows:
                if is_typo_match(norm, r["normalized_name"]):
                    return self._row_to_catalog(r)
                aliases = json.loads(r["aliases_json"] or "[]") if "aliases_json" in r.keys() else []
                if any(is_typo_match(norm, a) for a in aliases):
                    return self._row_to_catalog(r)
            return None

    def list_all_catalog(self, query: str = "", limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM item_catalog ORDER BY use_count DESC, display_name ASC LIMIT ?",
                (limit * 2 if query else limit,),
            ).fetchall()
            entries = [self._row_to_catalog(r) for r in rows]
            q = normalize_name(query)
            if not q:
                return entries[:limit]
            scored: list[tuple[int, dict[str, Any]]] = []
            for e in entries:
                dn = e["normalized_name"]
                aliases_norm = [normalize_name(a) for a in e.get("aliases", [])]
                if dn.startswith(q):
                    scored.append((0, e))
                elif q in dn or any(q in a for a in aliases_norm):
                    scored.append((1, e))
                elif is_typo_match(q, dn) or any(is_typo_match(q, a) for a in aliases_norm):
                    scored.append((2, e))
            scored.sort(key=lambda x: (x[0], -x[1]["use_count"], x[1]["display_name"]))
            return [e for _, e in scored[:limit]]

    def get_catalog_entry(self, entry_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM item_catalog WHERE id = ?", (entry_id,)).fetchone()
            return self._row_to_catalog(row) if row else None

    def update_catalog_entry(
        self,
        entry_id: int,
        *,
        display_name: str | None = None,
        default_qty: float | None = None,
        default_unit: str | None = None,
        category: str | None = None,
        default_note: str | None = None,
        aliases: list[str] | None = None,
        is_packaged: bool | None = None,
        last_price: float | None = None,
        clear_price: bool = False,
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self.get_catalog_entry(entry_id)
            if not existing:
                return None

            old_norm = existing["normalized_name"]
            new_display = display_capitalize(display_name) if (display_name and display_name.strip()) else existing["display_name"]
            new_norm = normalize_name(new_display)

            # Если переименовали в имя, которое уже занято другой карточкой — объединяем!
            conflict = self._conn.execute(
                "SELECT id FROM item_catalog WHERE normalized_name = ? AND id != ?",
                (new_norm, entry_id),
            ).fetchone()
            if conflict:
                return self.merge_catalog_entries(entry_id, int(conflict["id"]))

            new_qty = float(default_qty) if (default_qty is not None and default_qty > 0) else float(existing["default_qty"])
            new_unit = default_unit.strip() if (default_unit and default_unit.strip()) else existing["default_unit"]
            new_cat = normalize_category(category) if category is not None else existing["category"]
            new_note = default_note.strip() if default_note is not None else existing["default_note"]
            new_pack = int(is_packaged) if is_packaged is not None else (1 if existing["is_packaged"] else 0)
            new_price = None if clear_price else (float(last_price) if last_price is not None else existing["last_price"])

            clean_aliases: list[str] = []
            raw_aliases = aliases if aliases is not None else existing["aliases"]
            seen_a = {new_norm}
            for a in raw_aliases:
                na = normalize_name(a)
                if na and na not in seen_a:
                    seen_a.add(na)
                    clean_aliases.append(a.strip())
            # Если сменили каноническое имя, старое имя удобно сохранить как синоним (чтобы Алиса его всё равно понимала!)
            if old_norm != new_norm and old_norm not in seen_a:
                clean_aliases.append(existing["display_name"].lower())

            self._conn.execute(
                """
                UPDATE item_catalog
                SET normalized_name = ?, display_name = ?, default_qty = ?, default_unit = ?,
                    category = ?, default_note = ?, aliases_json = ?, is_packaged = ?, last_price = ?
                WHERE id = ?
                """,
                (
                    new_norm,
                    new_display,
                    new_qty,
                    new_unit,
                    new_cat,
                    new_note,
                    json.dumps(clean_aliases, ensure_ascii=False),
                    new_pack,
                    new_price,
                    entry_id,
                ),
            )

            # Обновляем название и категорию во всех списках и истории, чтобы аналитика была единой
            if old_norm != new_norm or new_display != existing["display_name"]:
                self._conn.execute(
                    "UPDATE shopping_items SET name = ?, normalized_name = ?, category = ? WHERE normalized_name = ?",
                    (new_display, new_norm, new_cat, old_norm),
                )
                self._conn.execute(
                    "UPDATE purchase_history SET name = ?, normalized_name = ?, category = ? WHERE normalized_name = ?",
                    (new_display, new_norm, new_cat, old_norm),
                )
            elif new_cat != existing["category"]:
                self._conn.execute(
                    "UPDATE shopping_items SET category = ? WHERE normalized_name = ?",
                    (new_cat, new_norm),
                )
                self._conn.execute(
                    "UPDATE purchase_history SET category = ? WHERE normalized_name = ?",
                    (new_cat, new_norm),
                )

            self._bump_version()
            self._conn.commit()
            return self.get_catalog_entry(entry_id)

    def merge_catalog_entries(self, source_id: int, target_id: int) -> dict[str, Any] | None:
        """Объединяет карточку-дубликат/опечатку (source_id) в каноническую карточку (target_id)."""
        if source_id == target_id:
            return self.get_catalog_entry(target_id)
        with self._lock:
            src = self.get_catalog_entry(source_id)
            dst = self.get_catalog_entry(target_id)
            if not src or not dst:
                return None

            dst_norm = dst["normalized_name"]
            src_norm = src["normalized_name"]

            # Собираем синонимы: старое имя опечатки + все её синонимы -> в aliases целевой карточки
            merged_aliases: list[str] = []
            seen = {dst_norm}
            for a in [*dst["aliases"], src["display_name"].lower(), *src["aliases"]]:
                na = normalize_name(a)
                if na and na not in seen:
                    seen.add(na)
                    merged_aliases.append(a.strip())

            new_use_count = int(dst["use_count"]) + int(src["use_count"])
            new_last_price = dst["last_price"] if dst["last_price"] is not None else src["last_price"]
            new_kcal = dst["kcal_100g"] if dst["kcal_100g"] is not None else src["kcal_100g"]
            new_p = dst["protein_100g"] if dst["protein_100g"] is not None else src["protein_100g"]
            new_f = dst["fat_100g"] if dst["fat_100g"] is not None else src["fat_100g"]
            new_c = dst["carbs_100g"] if dst["carbs_100g"] is not None else src["carbs_100g"]

            self._conn.execute(
                """
                UPDATE item_catalog
                SET aliases_json = ?, use_count = ?, last_price = ?,
                    kcal_100g = ?, protein_100g = ?, fat_100g = ?, carbs_100g = ?
                WHERE id = ?
                """,
                (
                    json.dumps(merged_aliases, ensure_ascii=False),
                    new_use_count,
                    new_last_price,
                    new_kcal,
                    new_p,
                    new_f,
                    new_c,
                    target_id,
                ),
            )

            # Склеиваем дубликаты в активных списках (если в одном списке были и 'Сол', и 'Соль')
            src_items = self._conn.execute(
                "SELECT * FROM shopping_items WHERE normalized_name = ?", (src_norm,)
            ).fetchall()
            for si in src_items:
                dup = self._conn.execute(
                    "SELECT * FROM shopping_items WHERE list_id = ? AND normalized_name = ? AND checked = ? AND id != ? LIMIT 1",
                    (si["list_id"], dst_norm, si["checked"], si["id"]),
                ).fetchone()
                if dup and si["unit"] == dup["unit"] and int(si["checked"]) == 0:
                    self._conn.execute(
                        "UPDATE shopping_items SET quantity = ? WHERE id = ?",
                        (float(dup["quantity"]) + float(si["quantity"]), dup["id"]),
                    )
                    self._conn.execute("DELETE FROM shopping_items WHERE id = ?", (si["id"],))
                else:
                    self._conn.execute(
                        "UPDATE shopping_items SET name = ?, normalized_name = ?, category = ? WHERE id = ?",
                        (dst["display_name"], dst_norm, dst["category"], si["id"]),
                    )

            # Перепривязываем историю покупок для чистой аналитики
            self._conn.execute(
                "UPDATE purchase_history SET name = ?, normalized_name = ?, category = ? WHERE normalized_name = ?",
                (dst["display_name"], dst_norm, dst["category"], src_norm),
            )

            self._conn.execute("DELETE FROM item_catalog WHERE id = ?", (source_id,))
            self._bump_version()
            self._conn.commit()
            return self.get_catalog_entry(target_id)

    def _upsert_catalog(
        self,
        *,
        name: str,
        quantity: float,
        unit: str,
        category: str,
        note: str,
        increment_use: bool = True,
    ) -> None:
        norm = normalize_name(name)
        if not norm:
            return
        now = utc_now_iso()
        existing = self._conn.execute(
            "SELECT * FROM item_catalog WHERE normalized_name = ?", (norm,)
        ).fetchone()
        if existing:
            new_count = int(existing["use_count"]) + (1 if increment_use else 0)
            self._conn.execute(
                """
                UPDATE item_catalog
                SET display_name = ?,
                    default_qty = ?,
                    default_unit = ?,
                    category = ?,
                    default_note = ?,
                    use_count = ?,
                    last_used_at = ?
                WHERE id = ?
                """,
                (
                    display_capitalize(name),
                    quantity,
                    unit,
                    category,
                    note,
                    new_count,
                    now,
                    existing["id"],
                ),
            )
        else:
            self._conn.execute(
                """
                INSERT INTO item_catalog
                    (normalized_name, display_name, default_qty, default_unit, category, default_note, use_count, last_used_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (norm, display_capitalize(name), quantity, unit, category, note, now),
            )

    def add_item(
        self,
        *,
        name: str,
        quantity: float | None = None,
        unit: str | None = None,
        category: str | None = None,
        note: str | None = None,
        added_by: str = "Алиса",
        source: str = "manual",
        explicit_qty: bool = False,
        explicit_unit: bool = False,
        explicit_category: bool = False,
        list_id: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        """Добавляет товар в активный список (с авто-переходом на новый поход, если старый полностью куплен).

        Возвращает (item, action), где action: 'created' | 'merged' | 'restored' | 'created_new_list'.
        """
        clean_name = display_capitalize(name)
        if not clean_name:
            raise ValueError("Item name cannot be empty")
        norm = normalize_name(clean_name)

        with self._lock:
            target_list_id, rolled_over = self._resolve_target_list_for_add(list_id)
            catalog = self.find_catalog_entry(clean_name)

            # Всегда привязываемся к каноническому имени найденной карточки продукта ('сол' -> 'Соль', 'паршута' -> 'Прошутто')
            if catalog:
                final_name = catalog["display_name"]
                norm = catalog["normalized_name"]
            else:
                final_name = clean_name

            final_qty = (
                float(quantity)
                if (quantity is not None and (explicit_qty or not catalog))
                else (float(catalog["default_qty"]) if catalog else float(quantity or 1))
            )
            if final_qty <= 0:
                final_qty = 1.0

            final_unit = (
                (unit or "").strip()
                if (unit and (explicit_unit or not catalog))
                else (catalog["default_unit"] if catalog else ((unit or "шт").strip() or "шт"))
            )

            if explicit_category and category:
                final_cat = normalize_category(category)
            elif catalog and catalog["category"] != "other":
                final_cat = catalog["category"]
            elif category and category != "other":
                final_cat = normalize_category(category)
            else:
                final_cat = guess_category(final_name)

            final_note = (note or "").strip() if note else (catalog["default_note"] if catalog else "")
            now = utc_now_iso()

            rows = self._conn.execute(
                "SELECT * FROM shopping_items WHERE list_id = ? ORDER BY checked ASC, id DESC",
                (target_list_id,),
            ).fetchall()
            matched_row = None
            for r in rows:
                if r["normalized_name"] == norm or (
                    _stem_ru(r["normalized_name"]) == _stem_ru(norm)
                    and len(r["normalized_name"].split()) == len(norm.split())
                ):
                    matched_row = r
                    break

            if matched_row is not None:
                if int(matched_row["checked"]) == 0:
                    if matched_row["unit"] == final_unit:
                        new_qty = float(matched_row["quantity"]) + final_qty
                    else:
                        new_qty = final_qty if explicit_qty else float(matched_row["quantity"])
                    new_unit = final_unit if explicit_unit else str(matched_row["unit"])
                    new_note = final_note if note else str(matched_row["note"])
                    self._conn.execute(
                        """
                        UPDATE shopping_items
                        SET quantity = ?, unit = ?, note = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (new_qty, new_unit, new_note, now, matched_row["id"]),
                    )
                    self._upsert_catalog(
                        name=matched_row["name"],
                        quantity=float(matched_row["quantity"]) if not explicit_qty else final_qty,
                        unit=new_unit,
                        category=matched_row["category"],
                        note=new_note,
                        increment_use=True,
                    )
                    self._bump_version()
                    self._conn.commit()
                    updated = self.get_item(int(matched_row["id"]))
                    assert updated is not None
                    return updated, "merged"
                else:
                    self._conn.execute(
                        """
                        UPDATE shopping_items
                        SET checked = 0, price = NULL, quantity = ?, unit = ?, category = ?, note = ?,
                            added_by = ?, source = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            final_qty,
                            final_unit,
                            final_cat,
                            final_note,
                            added_by,
                            source,
                            now,
                            matched_row["id"],
                        ),
                    )
                    self._upsert_catalog(
                        name=matched_row["name"],
                        quantity=final_qty,
                        unit=final_unit,
                        category=final_cat,
                        note=final_note,
                        increment_use=True,
                    )
                    self._bump_version()
                    self._conn.commit()
                    restored = self.get_item(int(matched_row["id"]))
                    assert restored is not None
                    return restored, "restored"

            cur = self._conn.execute(
                """
                INSERT INTO shopping_items
                    (list_id, name, normalized_name, quantity, unit, category, note, checked, added_by, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    target_list_id,
                    final_name,
                    norm,
                    final_qty,
                    final_unit,
                    final_cat,
                    final_note,
                    added_by,
                    source,
                    now,
                    now,
                ),
            )
            item_id = int(cur.lastrowid)
            self._upsert_catalog(
                name=final_name,
                quantity=final_qty,
                unit=final_unit,
                category=final_cat,
                note=final_note,
                increment_use=True,
            )
            self._bump_version()
            self._conn.commit()
            created = self.get_item(item_id)
            assert created is not None
            return created, ("created_new_list" if rolled_over else "created")

    def update_item(
        self,
        item_id: int,
        *,
        name: str | None = None,
        quantity: float | None = None,
        unit: str | None = None,
        category: str | None = None,
        note: str | None = None,
        price: float | None = None,
        checked: bool | None = None,
        learn_catalog: bool = True,
        event_source: str | None = None,
        store: str = "",
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self.get_item(item_id)
            if not existing:
                return None

            # Защита архивного (закрытого) списка от случайных правок состава
            if existing["list_id"] is not None:
                lst = self.get_list(existing["list_id"])
                if lst and lst["status"] != "active":
                    raise ValueError("Cannot modify items in a completed shopping list")

            new_name = display_capitalize(name) if name is not None and name.strip() else existing["name"]
            new_norm = normalize_name(new_name)
            new_qty = float(quantity) if quantity is not None else float(existing["quantity"])
            if new_qty <= 0:
                new_qty = 0.1
            new_unit = unit.strip() if unit is not None and unit.strip() else existing["unit"]
            new_cat = normalize_category(category) if category is not None else existing["category"]
            new_note = note.strip() if note is not None else existing["note"]
            was_checked = bool(existing["checked"])
            new_checked = int(checked) if checked is not None else (1 if was_checked else 0)
            if checked is False:
                new_price = None
            elif price is not None:
                new_price = float(price)
            else:
                new_price = existing["price"]
            now = utc_now_iso()

            self._conn.execute(
                """
                UPDATE shopping_items
                SET name = ?, normalized_name = ?, quantity = ?, unit = ?,
                    category = ?, note = ?, price = ?, checked = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_name, new_norm, new_qty, new_unit, new_cat, new_note, new_price, new_checked, now, item_id),
            )

            if checked is not None and bool(checked) != was_checked:
                if bool(checked):
                    self._conn.execute(
                        """
                        INSERT INTO purchase_history
                            (list_id, item_id, name, normalized_name, quantity, unit, category, note, price, added_by, source, store, bought_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            existing["list_id"],
                            item_id,
                            new_name,
                            new_norm,
                            new_qty,
                            new_unit,
                            new_cat,
                            new_note,
                            new_price,
                            existing["added_by"],
                            event_source or existing["source"],
                            store.strip(),
                            now,
                        ),
                    )
                    if new_price is not None:
                        self._conn.execute(
                            "UPDATE item_catalog SET last_price = ? WHERE normalized_name = ?",
                            (new_price, new_norm),
                        )
                else:
                    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(timespec="seconds")
                    last_hist = self._conn.execute(
                        """
                        SELECT id FROM purchase_history
                        WHERE item_id = ? AND bought_at >= ?
                        ORDER BY id DESC LIMIT 1
                        """,
                        (item_id, cutoff),
                    ).fetchone()
                    if last_hist:
                        self._conn.execute("DELETE FROM purchase_history WHERE id = ?", (last_hist["id"],))

            details_changed = any(x is not None for x in (name, quantity, unit, category, note))
            if learn_catalog and details_changed:
                self._upsert_catalog(
                    name=new_name,
                    quantity=new_qty,
                    unit=new_unit,
                    category=new_cat,
                    note=new_note,
                    increment_use=False,
                )

            self._bump_version()
            self._conn.commit()
            return self.get_item(item_id)

    def delete_item(self, item_id: int) -> bool:
        with self._lock:
            existing = self.get_item(item_id)
            if not existing:
                return False
            if existing["list_id"] is not None:
                lst = self.get_list(existing["list_id"])
                if lst and lst["status"] != "active":
                    raise ValueError("Cannot delete items from a completed shopping list")
            cur = self._conn.execute("DELETE FROM shopping_items WHERE id = ?", (item_id,))
            if cur.rowcount > 0:
                self._bump_version()
                self._conn.commit()
                return True
            return False

    def find_matching_items(
        self,
        query: str,
        only_unchecked: bool = False,
        *,
        list_id: int | None = None,
    ) -> list[dict[str, Any]]:
        items = self.list_items(include_checked=not only_unchecked, list_id=list_id)
        return [it for it in items if fuzzy_name_match(query, it["name"])]

    def clear_checked(self, *, list_id: int | None = None) -> int:
        with self._lock:
            target_id = list_id if list_id is not None else self.get_active_list()["id"]
            cur = self._conn.execute(
                "DELETE FROM shopping_items WHERE list_id = ? AND checked = 1",
                (target_id,),
            )
            if cur.rowcount > 0:
                self._bump_version()
                self._conn.commit()
            return int(cur.rowcount)

    def clear_all(self, *, list_id: int | None = None) -> int:
        with self._lock:
            target_id = list_id if list_id is not None else self.get_active_list()["id"]
            cur = self._conn.execute("DELETE FROM shopping_items WHERE list_id = ?", (target_id,))
            if cur.rowcount > 0:
                self._bump_version()
                self._conn.commit()
            return int(cur.rowcount)

    def list_frequent_catalog(
        self,
        limit: int = 16,
        exclude_active: bool = True,
        *,
        list_id: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM item_catalog ORDER BY use_count DESC, last_used_at DESC LIMIT ?",
                (limit * 2,),
            ).fetchall()
            active_norms: set[str] = set()
            if exclude_active:
                target_id = list_id if list_id is not None else self.get_active_list()["id"]
                active_rows = self._conn.execute(
                    "SELECT normalized_name FROM shopping_items WHERE list_id = ? AND checked = 0",
                    (target_id,),
                ).fetchall()
                active_norms = {str(r["normalized_name"]) for r in active_rows}

            result = []
            for r in rows:
                entry = self._row_to_catalog(r)
                if exclude_active and entry["normalized_name"] in active_norms:
                    continue
                result.append(entry)
                if len(result) >= limit:
                    break
            return result

    def delete_catalog_entry(self, entry_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM item_catalog WHERE id = ?", (entry_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # --- История покупок, архивные походы (чеки) и аналитика ---

    @staticmethod
    def _row_to_history(row: sqlite3.Row) -> dict[str, Any]:
        qty = float(row["quantity"])
        qty_clean: int | float = int(qty) if qty.is_integer() else round(qty, 3)
        keys = row.keys()
        price_raw = row["price"]
        price_val: int | float | None = None
        if price_raw is not None:
            pf = float(price_raw)
            price_val = int(pf) if pf.is_integer() else round(pf, 2)
        return {
            "id": int(row["id"]),
            "list_id": int(row["list_id"]) if ("list_id" in keys and row["list_id"] is not None) else None,
            "item_id": int(row["item_id"]) if row["item_id"] is not None else None,
            "name": str(row["name"]),
            "normalized_name": str(row["normalized_name"]),
            "quantity": qty_clean,
            "unit": str(row["unit"]),
            "category": str(row["category"]),
            "note": str(row["note"]),
            "price": price_val,
            "store": str(row["store"]) if ("store" in keys and row["store"]) else "",
            "added_by": str(row["added_by"]),
            "source": str(row["source"]),
            "bought_at": str(row["bought_at"]),
        }

    def list_history(self, *, days: int | None = 30, limit: int = 300) -> list[dict[str, Any]]:
        with self._lock:
            if days is not None and days > 0:
                since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
                rows = self._conn.execute(
                    "SELECT * FROM purchase_history WHERE bought_at >= ? ORDER BY bought_at DESC, id DESC LIMIT ?",
                    (since, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM purchase_history ORDER BY bought_at DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_history(r) for r in rows]

    def update_history_entry(
        self,
        entry_id: int,
        *,
        price: float | None = None,
        clear_price: bool = False,
        quantity: float | None = None,
        unit: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM purchase_history WHERE id = ?", (entry_id,)).fetchone()
            if not row:
                return None

            new_price = None if clear_price else (float(price) if price is not None else row["price"])
            new_qty = float(quantity) if quantity is not None and quantity > 0 else float(row["quantity"])
            new_unit = unit.strip() if unit is not None and unit.strip() else str(row["unit"])
            new_note = note.strip() if note is not None else str(row["note"])

            self._conn.execute(
                """
                UPDATE purchase_history
                SET price = ?, quantity = ?, unit = ?, note = ?
                WHERE id = ?
                """,
                (new_price, new_qty, new_unit, new_note, entry_id),
            )
            # Синхронно обновляем цену и в самой позиции чека (если ещё привязана) + запоминаем в каталоге
            if row["item_id"] is not None:
                self._conn.execute(
                    "UPDATE shopping_items SET price = ? WHERE id = ?",
                    (new_price, row["item_id"]),
                )
            if new_price is not None:
                self._conn.execute(
                    "UPDATE item_catalog SET last_price = ? WHERE normalized_name = ?",
                    (new_price, row["normalized_name"]),
                )
            self._conn.commit()
            updated = self._conn.execute("SELECT * FROM purchase_history WHERE id = ?", (entry_id,)).fetchone()
            return self._row_to_history(updated) if updated else None

    def delete_history_entry(self, entry_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM purchase_history WHERE id = ?", (entry_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list_completed_trips(self, *, days: int | None = 30, limit: int = 40) -> list[dict[str, Any]]:
        """Возвращает завершённые походы (чеки) с их позициями и итоговыми суммами."""
        with self._lock:
            if days is not None and days > 0:
                since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
                rows = self._conn.execute(
                    """
                    SELECT * FROM shopping_lists
                    WHERE household_id = 'home' AND status = 'completed' AND COALESCE(completed_at, created_at) >= ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (since, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM shopping_lists
                    WHERE household_id = 'home' AND status = 'completed'
                    ORDER BY id DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

            trips: list[dict[str, Any]] = []
            for r in rows:
                lst = self._row_to_list(r)
                item_rows = self._conn.execute(
                    "SELECT * FROM shopping_items WHERE list_id = ? ORDER BY checked DESC, id ASC",
                    (lst["id"],),
                ).fetchall()
                lst["items"] = [self._row_to_item(ir) for ir in item_rows]
                trips.append(lst)
            return trips

    def get_history_stats(self, *, days: int | None = 30) -> dict[str, Any]:
        entries = self.list_history(days=days, limit=5000)

        total_purchases = len(entries)
        unique_products = len({e["normalized_name"] for e in entries})
        priced_entries = [e for e in entries if e["price"] is not None]
        total_spent_f = sum(float(e["price"]) for e in priced_entries)
        total_spent: int | float = int(total_spent_f) if total_spent_f.is_integer() else round(total_spent_f, 2)

        by_cat_map: dict[str, dict[str, Any]] = {}
        for e in entries:
            cid = e["category"]
            bucket = by_cat_map.setdefault(
                cid, {"category": cid, "count": 0, "spent": 0.0, "priced_count": 0}
            )
            bucket["count"] += 1
            if e["price"] is not None:
                bucket["spent"] += float(e["price"])
                bucket["priced_count"] += 1

        by_category = sorted(by_cat_map.values(), key=lambda x: (-x["spent"], -x["count"]))
        for c in by_category:
            s = float(c["spent"])
            c["spent"] = int(s) if s.is_integer() else round(s, 2)

        by_prod: dict[str, dict[str, Any]] = {}
        for e in entries:
            key = e["normalized_name"]
            p = by_prod.setdefault(
                key,
                {
                    "normalized_name": key,
                    "name": e["name"],
                    "category": e["category"],
                    "times": 0,
                    "units": {},
                    "spent": 0.0,
                    "last_bought_at": e["bought_at"],
                },
            )
            p["times"] += 1
            u = e["unit"]
            p["units"][u] = p["units"].get(u, 0.0) + float(e["quantity"])
            if e["price"] is not None:
                p["spent"] += float(e["price"])

        top_items = sorted(by_prod.values(), key=lambda x: (-x["times"], -x["spent"], x["name"]))[:15]
        for p in top_items:
            parts = []
            for u, val in p["units"].items():
                v_str = str(int(val)) if float(val).is_integer() else f"{val:g}"
                parts.append(f"{v_str} {u}")
            p["total_qty_text"] = " + ".join(parts)
            del p["units"]
            s = float(p["spent"])
            p["spent"] = int(s) if s.is_integer() else round(s, 2)

        trips = self.list_completed_trips(days=days, limit=30)

        return {
            "days": days,
            "total_purchases": total_purchases,
            "unique_products": unique_products,
            "priced_count": len(priced_entries),
            "total_spent": total_spent,
            "by_category": by_category,
            "top_items": top_items,
            "trips": trips,
            "entries": entries[:200],
        }

    # --- КБЖУ / Калорийность (кеш в каталоге) ---

    def save_catalog_nutrition(
        self,
        *,
        name: str,
        kcal_100g: int,
        protein_100g: float,
        fat_100g: float,
        carbs_100g: float,
    ) -> None:
        norm = normalize_name(name)
        if not norm:
            return
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM item_catalog WHERE normalized_name = ?", (norm,)
            ).fetchone()
            if existing:
                self._conn.execute(
                    """
                    UPDATE item_catalog
                    SET kcal_100g = ?, protein_100g = ?, fat_100g = ?, carbs_100g = ?
                    WHERE id = ?
                    """,
                    (kcal_100g, protein_100g, fat_100g, carbs_100g, existing["id"]),
                )
            else:
                self._conn.execute(
                    """
                    INSERT INTO item_catalog
                        (normalized_name, display_name, default_qty, default_unit, category, default_note,
                         kcal_100g, protein_100g, fat_100g, carbs_100g, use_count, last_used_at)
                    VALUES (?, ?, 1, 'шт', ?, '', ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        norm,
                        display_capitalize(name),
                        guess_category(name),
                        kcal_100g,
                        protein_100g,
                        fat_100g,
                        carbs_100g,
                        utc_now_iso(),
                    ),
                )
            self._conn.commit()

    def add_receipt_extra_item(
        self,
        *,
        list_id: int,
        name: str,
        quantity: float,
        unit: str,
        category: str,
        price: float | None,
        store: str = "",
        added_by: str = "Чек",
    ) -> dict[str, Any]:
        """Добавляет купленный по чеку товар (которого не было в списке) сразу как купленный + в историю."""
        clean_name = display_capitalize(name)
        norm = normalize_name(clean_name)
        cat = normalize_category(category) if category and category != "other" else guess_category(clean_name)
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO shopping_items
                    (list_id, name, normalized_name, quantity, unit, category, note, price, checked, added_by, source, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 'receipt', ?, ?)
                """,
                (list_id, clean_name, norm, float(quantity or 1), unit or "шт", cat, store, price, added_by, now, now),
            )
            item_id = int(cur.lastrowid)
            self._conn.execute(
                """
                INSERT INTO purchase_history
                    (list_id, item_id, name, normalized_name, quantity, unit, category, note, price, added_by, source, store, bought_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'receipt', ?, ?)
                """,
                (list_id, item_id, clean_name, norm, float(quantity or 1), unit or "шт", cat, store, price, added_by, store, now),
            )
            self._upsert_catalog(
                name=clean_name,
                quantity=float(quantity or 1),
                unit=unit or "шт",
                category=cat,
                note="",
                increment_use=True,
            )
            if price is not None:
                self._conn.execute(
                    "UPDATE item_catalog SET last_price = ? WHERE normalized_name = ?",
                    (float(price), norm),
                )
            self._bump_version()
            self._conn.commit()
            created = self.get_item(item_id)
            assert created is not None
            return created

    # --- Избранные рецепты ---

    @staticmethod
    def _row_to_recipe(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "title": str(row["title"]),
            "description": str(row["description"]),
            "servings": int(row["servings"]),
            "prep_minutes": int(row["prep_minutes"]),
            "kcal_per_serving": int(row["kcal_per_serving"]) if row["kcal_per_serving"] is not None else None,
            "kcal_per_100g": int(row["kcal_per_100g"]) if row["kcal_per_100g"] is not None else None,
            "protein_g": float(row["protein_g"]) if row["protein_g"] is not None else None,
            "fat_g": float(row["fat_g"]) if row["fat_g"] is not None else None,
            "carbs_g": float(row["carbs_g"]) if row["carbs_g"] is not None else None,
            "estimated_cost": int(row["estimated_cost"]) if row["estimated_cost"] is not None else None,
            "is_holiday": bool(row["is_holiday"]),
            "ingredients": json.loads(row["ingredients_json"] or "[]"),
            "steps": json.loads(row["steps_json"] or "[]"),
            "created_at": str(row["created_at"]),
        }

    def list_recipes(self, household_id: str = "home", limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM recipes WHERE household_id = ? ORDER BY id DESC LIMIT ?",
                (household_id, limit),
            ).fetchall()
            return [self._row_to_recipe(r) for r in rows]

    def save_recipe(self, data: dict[str, Any], household_id: str = "home") -> dict[str, Any]:
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO recipes
                    (household_id, title, description, servings, prep_minutes,
                     kcal_per_serving, kcal_per_100g, protein_g, fat_g, carbs_g,
                     estimated_cost, is_holiday, ingredients_json, steps_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    household_id,
                    str(data.get("title") or "Рецепт").strip(),
                    str(data.get("description") or "").strip(),
                    int(data.get("servings") or 4),
                    int(data.get("prep_minutes") or 30),
                    data.get("kcal_per_serving"),
                    data.get("kcal_per_100g"),
                    data.get("protein_g"),
                    data.get("fat_g"),
                    data.get("carbs_g"),
                    data.get("estimated_cost"),
                    1 if data.get("is_holiday") else 0,
                    json.dumps(data.get("ingredients") or [], ensure_ascii=False),
                    json.dumps(data.get("steps") or [], ensure_ascii=False),
                    now,
                ),
            )
            rid = int(cur.lastrowid)
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()
            assert row is not None
            return self._row_to_recipe(row)

    def delete_recipe(self, recipe_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
            self._conn.commit()
            return cur.rowcount > 0
