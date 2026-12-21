from __future__ import annotations

import secrets
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .matching import default_list_title, utc_now_iso


class BaseDB:
    """Базовое SQLite-подключение (WAL), схема, безопасные автомиграции и счётчик версий."""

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
                    household_id TEXT NOT NULL DEFAULT 'home',
                    normalized_name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    default_qty REAL NOT NULL DEFAULT 1,
                    default_unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    default_note TEXT NOT NULL DEFAULT '',
                    last_price REAL,
                    kcal_100g INTEGER,
                    protein_100g REAL,
                    fat_100g REAL,
                    carbs_100g REAL,
                    aliases_json TEXT NOT NULL DEFAULT '[]',
                    is_packaged INTEGER NOT NULL DEFAULT 0,
                    price_mode TEXT NOT NULL DEFAULT '',
                    preferred_sku TEXT NOT NULL DEFAULT '',
                    use_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL,
                    UNIQUE(household_id, normalized_name)
                );

                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchase_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id TEXT NOT NULL DEFAULT 'home',
                    list_id INTEGER,
                    item_id INTEGER,
                    name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 1,
                    unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    note TEXT NOT NULL DEFAULT '',
                    price REAL,
                    store TEXT NOT NULL DEFAULT '',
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

                CREATE TABLE IF NOT EXISTS online_price_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS households (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    webapp_token TEXT NOT NULL UNIQUE,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS telegram_bindings (
                    chat_id INTEGER PRIMARY KEY,
                    household_id TEXT NOT NULL,
                    user_name TEXT NOT NULL DEFAULT '',
                    live_message_id INTEGER,
                    prompt_message_id INTEGER,
                    pending_item_id INTEGER,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tg_bindings_hh ON telegram_bindings(household_id);

                CREATE TABLE IF NOT EXISTS alice_bindings (
                    yandex_user_id TEXT PRIMARY KEY,
                    household_id TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_alice_bindings_hh ON alice_bindings(household_id);

                CREATE TABLE IF NOT EXISTS invites (
                    code TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    household_id TEXT NOT NULL DEFAULT '',
                    household_name TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    expires_at TEXT,
                    used_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS favorite_brands (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id TEXT NOT NULL DEFAULT 'home',
                    catalog_id INTEGER,
                    product_name TEXT NOT NULL DEFAULT '',
                    normalized_product TEXT NOT NULL DEFAULT '',
                    brand_title TEXT NOT NULL,
                    normalized_brand TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_favorite_brands_hh_norm
                    ON favorite_brands(household_id, normalized_brand);
                CREATE INDEX IF NOT EXISTS idx_favorite_brands_hh_cat
                    ON favorite_brands(household_id, catalog_id);

                CREATE TABLE IF NOT EXISTS ai_token_usage (
                    day_utc TEXT NOT NULL,
                    feature TEXT NOT NULL DEFAULT 'unknown',
                    model TEXT NOT NULL DEFAULT '',
                    calls INTEGER NOT NULL DEFAULT 0,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day_utc, feature, model)
                );

                CREATE INDEX IF NOT EXISTS idx_history_bought_at ON purchase_history(bought_at DESC);
                CREATE INDEX IF NOT EXISTS idx_history_norm ON purchase_history(normalized_name);
                CREATE INDEX IF NOT EXISTS idx_history_item_id ON purchase_history(item_id);
                """
            )
            self._conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('version', '1')")
            self._run_migrations()
            self._conn.commit()

    def _run_migrations(self) -> None:
        item_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(shopping_items)").fetchall()}
        if "price" not in item_cols:
            self._conn.execute("ALTER TABLE shopping_items ADD COLUMN price REAL")
        if "list_id" not in item_cols:
            self._conn.execute("ALTER TABLE shopping_items ADD COLUMN list_id INTEGER")

        cat_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(item_catalog)").fetchall()}
        if "household_id" not in cat_cols:
            # Пересобираем item_catalog с UNIQUE(household_id, normalized_name) без потери данных
            self._conn.execute("ALTER TABLE item_catalog RENAME TO item_catalog_old")
            self._conn.execute(
                """
                CREATE TABLE item_catalog (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    household_id TEXT NOT NULL DEFAULT 'home',
                    normalized_name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    default_qty REAL NOT NULL DEFAULT 1,
                    default_unit TEXT NOT NULL DEFAULT 'шт',
                    category TEXT NOT NULL DEFAULT 'other',
                    default_note TEXT NOT NULL DEFAULT '',
                    last_price REAL,
                    kcal_100g INTEGER,
                    protein_100g REAL,
                    fat_100g REAL,
                    carbs_100g REAL,
                    aliases_json TEXT NOT NULL DEFAULT '[]',
                    is_packaged INTEGER NOT NULL DEFAULT 0,
                    price_mode TEXT NOT NULL DEFAULT '',
                    preferred_sku TEXT NOT NULL DEFAULT '',
                    use_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL,
                    UNIQUE(household_id, normalized_name)
                )
                """
            )
            old_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(item_catalog_old)").fetchall()}
            common = [
                c for c in (
                    "id", "normalized_name", "display_name", "default_qty", "default_unit",
                    "category", "default_note", "last_price", "kcal_100g", "protein_100g",
                    "fat_100g", "carbs_100g", "aliases_json", "is_packaged", "price_mode",
                    "preferred_sku", "use_count", "last_used_at",
                ) if c in old_cols
            ]
            cols_sql = ", ".join(common)
            self._conn.execute(
                f"INSERT INTO item_catalog ({cols_sql}, household_id) SELECT {cols_sql}, 'home' FROM item_catalog_old"
            )
            self._conn.execute("DROP TABLE item_catalog_old")
            cat_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(item_catalog)").fetchall()}

        for col, ddl in (
            ("last_price", "REAL"),
            ("kcal_100g", "INTEGER"),
            ("protein_100g", "REAL"),
            ("fat_100g", "REAL"),
            ("carbs_100g", "REAL"),
            ("aliases_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("is_packaged", "INTEGER NOT NULL DEFAULT 0"),
            ("price_mode", "TEXT NOT NULL DEFAULT ''"),
            ("preferred_sku", "TEXT NOT NULL DEFAULT ''"),
        ):
            if col not in cat_cols:
                self._conn.execute(f"ALTER TABLE item_catalog ADD COLUMN {col} {ddl}")

        # Бэкфилл: если раньше уже был включён флаг is_packaged=1, ставим режим generic
        self._conn.execute(
            "UPDATE item_catalog SET price_mode = 'generic' WHERE is_packaged = 1 AND (price_mode IS NULL OR price_mode = '')"
        )

        hist_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(purchase_history)").fetchall()}
        if "household_id" not in hist_cols:
            self._conn.execute("ALTER TABLE purchase_history ADD COLUMN household_id TEXT NOT NULL DEFAULT 'home'")
        if "list_id" not in hist_cols:
            self._conn.execute("ALTER TABLE purchase_history ADD COLUMN list_id INTEGER")
        if "store" not in hist_cols:
            self._conn.execute("ALTER TABLE purchase_history ADD COLUMN store TEXT NOT NULL DEFAULT ''")

        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_items_list_id ON shopping_items(list_id)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_history_list_id ON purchase_history(list_id)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_history_hh ON purchase_history(household_id)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_catalog_hh ON item_catalog(household_id)")

        # Гарантируем наличие дефолтной семьи владельца ('home')
        home_row = self._conn.execute("SELECT id FROM households WHERE id = 'home'").fetchone()
        if not home_row:
            self._conn.execute(
                "INSERT INTO households (id, name, webapp_token, active, created_at) VALUES ('home', 'Мой дом', ?, 1, ?)",
                (secrets.token_urlsafe(24), utc_now_iso()),
            )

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
