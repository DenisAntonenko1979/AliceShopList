from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..categories import guess_category, normalize_category
from .matching import display_capitalize, is_typo_match, normalize_name, stem_ru, utc_now_iso


class CatalogRepoMixin:
    """Справочник «Карточки продуктов»: синонимы, матчинг опечаток, КБЖУ и слияние дубликатов."""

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
            "price_mode": str(row["price_mode"] or "") if "price_mode" in keys else "",
            "preferred_sku": str(row["preferred_sku"] or "") if "preferred_sku" in keys else "",
            "use_count": int(row["use_count"]),
            "last_used_at": str(row["last_used_at"]),
        }

    def find_catalog_entry(self, name: str, *, household_id: str = "home") -> dict[str, Any] | None:
        norm = normalize_name(name)
        if not norm:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM item_catalog WHERE household_id = ? AND normalized_name = ?",
                (household_id, norm),
            ).fetchone()
            if row:
                return self._row_to_catalog(row)

            rows = self._conn.execute(
                "SELECT * FROM item_catalog WHERE household_id = ? ORDER BY use_count DESC, id ASC LIMIT 500",
                (household_id,),
            ).fetchall()

            for r in rows:
                aliases = json.loads(r["aliases_json"] or "[]") if "aliases_json" in r.keys() else []
                if any(normalize_name(a) == norm for a in aliases):
                    return self._row_to_catalog(r)

            for r in rows:
                if stem_ru(norm) == stem_ru(r["normalized_name"]) and len(norm.split()) == len(r["normalized_name"].split()):
                    return self._row_to_catalog(r)

            for r in rows:
                if is_typo_match(norm, r["normalized_name"]):
                    return self._row_to_catalog(r)
                aliases = json.loads(r["aliases_json"] or "[]") if "aliases_json" in r.keys() else []
                if any(is_typo_match(norm, a) for a in aliases):
                    return self._row_to_catalog(r)
            return None

    def list_all_catalog(self, query: str = "", limit: int = 200, *, household_id: str = "home") -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM item_catalog WHERE household_id = ? ORDER BY use_count DESC, display_name ASC LIMIT ?",
                (household_id, limit * 2 if query else limit),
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

    def get_catalog_entry(self, entry_id: int, *, household_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            if household_id is not None:
                row = self._conn.execute(
                    "SELECT * FROM item_catalog WHERE id = ? AND household_id = ?",
                    (entry_id, household_id),
                ).fetchone()
            else:
                row = self._conn.execute("SELECT * FROM item_catalog WHERE id = ?", (entry_id,)).fetchone()
            return self._row_to_catalog(row) if row else None

    def _upsert_catalog(
        self,
        *,
        name: str,
        quantity: float,
        unit: str,
        category: str,
        note: str,
        increment_use: bool = True,
        household_id: str = "home",
    ) -> None:
        norm = normalize_name(name)
        if not norm:
            return
        now = utc_now_iso()
        existing = self._conn.execute(
            "SELECT * FROM item_catalog WHERE household_id = ? AND normalized_name = ?",
            (household_id, norm),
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
                (display_capitalize(name), quantity, unit, category, note, new_count, now, existing["id"]),
            )
        else:
            self._conn.execute(
                """
                INSERT INTO item_catalog
                    (household_id, normalized_name, display_name, default_qty, default_unit, category, default_note, use_count, last_used_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (household_id, norm, display_capitalize(name), quantity, unit, category, note, now),
            )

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
        price_mode: str | None = None,
        preferred_sku: str | None = None,
        last_price: float | None = None,
        clear_price: bool = False,
        household_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            row_raw = self._conn.execute("SELECT * FROM item_catalog WHERE id = ?", (entry_id,)).fetchone()
            if not row_raw:
                return None
            hh = str(row_raw["household_id"] or "home")
            if household_id is not None and hh != household_id:
                return None
            existing = self._row_to_catalog(row_raw)

            old_norm = existing["normalized_name"]
            new_display = display_capitalize(display_name) if (display_name and display_name.strip()) else existing["display_name"]
            new_norm = normalize_name(new_display)

            conflict = self._conn.execute(
                "SELECT id FROM item_catalog WHERE household_id = ? AND normalized_name = ? AND id != ?",
                (hh, new_norm, entry_id),
            ).fetchone()
            if conflict:
                return self.merge_catalog_entries(entry_id, int(conflict["id"]), household_id=hh)

            new_qty = float(default_qty) if (default_qty is not None and default_qty > 0) else float(existing["default_qty"])
            new_unit = default_unit.strip() if (default_unit and default_unit.strip()) else existing["default_unit"]
            new_cat = normalize_category(category) if category is not None else existing["category"]
            new_note = default_note.strip() if default_note is not None else existing["default_note"]
            new_sku = preferred_sku.strip() if preferred_sku is not None else existing["preferred_sku"]

            valid_modes = {"", "sku", "generic", "market"}
            if price_mode is not None:
                pm = price_mode.strip().lower()
                new_mode = pm if pm in valid_modes else existing["price_mode"]
            else:
                new_mode = existing["price_mode"]

            if is_packaged is not None:
                new_pack = 1 if is_packaged else 0
                if price_mode is None:
                    if is_packaged and new_mode in ("", "market"):
                        new_mode = "sku" if new_sku else "generic"
                    elif not is_packaged and new_mode in ("sku", "generic"):
                        new_mode = "market"
            else:
                if new_mode in ("sku", "generic"):
                    new_pack = 1
                elif new_mode == "market":
                    new_pack = 0
                else:
                    new_pack = 1 if existing["is_packaged"] else 0

            new_price = None if clear_price else (float(last_price) if last_price is not None else existing["last_price"])

            clean_aliases: list[str] = []
            raw_aliases = aliases if aliases is not None else existing["aliases"]
            seen_a = {new_norm}
            for a in raw_aliases:
                na = normalize_name(a)
                if na and na not in seen_a:
                    seen_a.add(na)
                    clean_aliases.append(a.strip())
            if old_norm != new_norm and old_norm not in seen_a:
                clean_aliases.append(existing["display_name"].lower())

            self._conn.execute(
                """
                UPDATE item_catalog
                SET normalized_name = ?, display_name = ?, default_qty = ?, default_unit = ?,
                    category = ?, default_note = ?, aliases_json = ?, is_packaged = ?,
                    price_mode = ?, preferred_sku = ?, last_price = ?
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
                    new_mode,
                    new_sku,
                    new_price,
                    entry_id,
                ),
            )

            if old_norm != new_norm or new_display != existing["display_name"]:
                self._conn.execute(
                    """
                    UPDATE shopping_items SET name = ?, normalized_name = ?, category = ?
                    WHERE normalized_name = ? AND list_id IN (SELECT id FROM shopping_lists WHERE household_id = ?)
                    """,
                    (new_display, new_norm, new_cat, old_norm, hh),
                )
                self._conn.execute(
                    "UPDATE purchase_history SET name = ?, normalized_name = ?, category = ? WHERE household_id = ? AND normalized_name = ?",
                    (new_display, new_norm, new_cat, hh, old_norm),
                )
            elif new_cat != existing["category"]:
                self._conn.execute(
                    """
                    UPDATE shopping_items SET category = ?
                    WHERE normalized_name = ? AND list_id IN (SELECT id FROM shopping_lists WHERE household_id = ?)
                    """,
                    (new_cat, new_norm, hh),
                )
                self._conn.execute(
                    "UPDATE purchase_history SET category = ? WHERE household_id = ? AND normalized_name = ?",
                    (new_cat, hh, new_norm),
                )

            self._bump_version()
            self._conn.commit()
            return self.get_catalog_entry(entry_id)

    def merge_catalog_entries(
        self,
        source_id: int,
        target_id: int,
        *,
        household_id: str | None = None,
    ) -> dict[str, Any] | None:
        if source_id == target_id:
            return self.get_catalog_entry(target_id, household_id=household_id)
        with self._lock:
            src_row = self._conn.execute("SELECT * FROM item_catalog WHERE id = ?", (source_id,)).fetchone()
            dst_row = self._conn.execute("SELECT * FROM item_catalog WHERE id = ?", (target_id,)).fetchone()
            if not src_row or not dst_row:
                return None
            hh = str(dst_row["household_id"] or "home")
            if str(src_row["household_id"] or "home") != hh:
                return None
            if household_id is not None and hh != household_id:
                return None
            src = self._row_to_catalog(src_row)
            dst = self._row_to_catalog(dst_row)

            dst_norm = dst["normalized_name"]
            src_norm = src["normalized_name"]

            merged_aliases: list[str] = []
            seen = {dst_norm}
            for a in [*dst["aliases"], src["display_name"].lower(), *src["aliases"]]:
                na = normalize_name(a)
                if na and na not in seen:
                    seen.add(na)
                    merged_aliases.append(a.strip())

            self._conn.execute(
                """
                UPDATE item_catalog
                SET aliases_json = ?, use_count = ?, last_price = ?,
                    kcal_100g = ?, protein_100g = ?, fat_100g = ?, carbs_100g = ?
                WHERE id = ?
                """,
                (
                    json.dumps(merged_aliases, ensure_ascii=False),
                    int(dst["use_count"]) + int(src["use_count"]),
                    dst["last_price"] if dst["last_price"] is not None else src["last_price"],
                    dst["kcal_100g"] if dst["kcal_100g"] is not None else src["kcal_100g"],
                    dst["protein_100g"] if dst["protein_100g"] is not None else src["protein_100g"],
                    dst["fat_100g"] if dst["fat_100g"] is not None else src["fat_100g"],
                    dst["carbs_100g"] if dst["carbs_100g"] is not None else src["carbs_100g"],
                    target_id,
                ),
            )

            src_items = self._conn.execute(
                """
                SELECT * FROM shopping_items
                WHERE normalized_name = ? AND list_id IN (SELECT id FROM shopping_lists WHERE household_id = ?)
                """,
                (src_norm, hh),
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

            self._conn.execute(
                "UPDATE purchase_history SET name = ?, normalized_name = ?, category = ? WHERE household_id = ? AND normalized_name = ?",
                (dst["display_name"], dst_norm, dst["category"], hh, src_norm),
            )
            self._conn.execute("DELETE FROM item_catalog WHERE id = ?", (source_id,))
            self._bump_version()
            self._conn.commit()
            return self.get_catalog_entry(target_id)

    def list_frequent_catalog(
        self,
        limit: int = 16,
        exclude_active: bool = True,
        *,
        list_id: int | None = None,
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM item_catalog WHERE household_id = ? ORDER BY use_count DESC, last_used_at DESC LIMIT ?",
                (household_id, limit * 2),
            ).fetchall()
            active_norms: set[str] = set()
            if exclude_active:
                target_id = list_id if list_id is not None else self.get_active_list(household_id=household_id)["id"]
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

    def delete_catalog_entry(self, entry_id: int, *, household_id: str | None = None) -> bool:
        with self._lock:
            if household_id is not None:
                cur = self._conn.execute(
                    "DELETE FROM item_catalog WHERE id = ? AND household_id = ?",
                    (entry_id, household_id),
                )
            else:
                cur = self._conn.execute("DELETE FROM item_catalog WHERE id = ?", (entry_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def save_catalog_nutrition(
        self,
        *,
        name: str,
        kcal_100g: int,
        protein_100g: float,
        fat_100g: float,
        carbs_100g: float,
        household_id: str = "home",
    ) -> None:
        norm = normalize_name(name)
        if not norm:
            return
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM item_catalog WHERE household_id = ? AND normalized_name = ?",
                (household_id, norm),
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
                        (household_id, normalized_name, display_name, default_qty, default_unit, category, default_note,
                         kcal_100g, protein_100g, fat_100g, carbs_100g, use_count, last_used_at)
                    VALUES (?, ?, ?, 1, 'шт', ?, '', ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        household_id,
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

    # --- Избранные марки / товары семьи (для приоритетного поиска цен) ---

    @staticmethod
    def _row_to_favorite_brand(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "catalog_id": int(row["catalog_id"]) if row["catalog_id"] is not None else None,
            "product_name": str(row["product_name"] or ""),
            "brand_title": str(row["brand_title"]),
            "normalized_brand": str(row["normalized_brand"]),
            "note": str(row["note"] or ""),
            "created_at": str(row["created_at"]),
        }

    def list_favorite_brands(self, *, household_id: str = "home") -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM favorite_brands WHERE household_id = ? ORDER BY id DESC",
                (household_id,),
            ).fetchall()
            return [self._row_to_favorite_brand(r) for r in rows]

    def add_favorite_brand(
        self,
        *,
        brand_title: str,
        product_name: str = "",
        catalog_id: int | None = None,
        note: str = "",
        household_id: str = "home",
    ) -> dict[str, Any]:
        clean_brand = (brand_title or "").strip()
        norm_brand = normalize_name(clean_brand)
        if not norm_brand:
            raise ValueError("Пустое название избранного товара")
        clean_prod = (product_name or "").strip()
        norm_prod = normalize_name(clean_prod)
        now = utc_now_iso()
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM favorite_brands WHERE household_id = ? AND normalized_brand = ?",
                (household_id, norm_brand),
            ).fetchone()
            if existing:
                new_cat = catalog_id if catalog_id is not None else existing["catalog_id"]
                new_prod = clean_prod or existing["product_name"]
                new_norm_prod = norm_prod or existing["normalized_product"]
                new_note = note.strip() if note else existing["note"]
                self._conn.execute(
                    """
                    UPDATE favorite_brands
                    SET catalog_id = ?, product_name = ?, normalized_product = ?, note = ?
                    WHERE id = ?
                    """,
                    (new_cat, new_prod, new_norm_prod, new_note, existing["id"]),
                )
                self._conn.commit()
                row = self._conn.execute("SELECT * FROM favorite_brands WHERE id = ?", (existing["id"],)).fetchone()
                assert row is not None
                return self._row_to_favorite_brand(row)

            cur = self._conn.execute(
                """
                INSERT INTO favorite_brands
                    (household_id, catalog_id, product_name, normalized_product, brand_title, normalized_brand, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (household_id, catalog_id, clean_prod, norm_prod, clean_brand, norm_brand, (note or "").strip(), now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM favorite_brands WHERE id = ?", (cur.lastrowid,)).fetchone()
            assert row is not None
            return self._row_to_favorite_brand(row)

    def delete_favorite_brand(self, fav_id: int, *, household_id: str = "home") -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM favorite_brands WHERE id = ? AND household_id = ?",
                (fav_id, household_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def find_matching_favorites(
        self,
        product_name: str,
        *,
        catalog_id: int | None = None,
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        """Находит все избранные марки семьи, относящиеся к данному товару."""
        all_favs = self.list_favorite_brands(household_id=household_id)
        if not all_favs:
            return []
        norm_p = normalize_name(product_name)
        p_tokens = [stem_ru(t) for t in norm_p.split() if len(t) >= 3]
        matched: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for fav in all_favs:
            is_match = False
            if catalog_id is not None and fav["catalog_id"] == catalog_id:
                is_match = True
            elif norm_p and fav["product_name"] and (
                normalize_name(fav["product_name"]) == norm_p
                or stem_ru(normalize_name(fav["product_name"])) == stem_ru(norm_p)
            ):
                is_match = True
            elif p_tokens:
                brand_stems = [stem_ru(t) for t in fav["normalized_brand"].split() if len(t) >= 3]
                if brand_stems and all(
                    any(bs.startswith(pt[:4]) or pt.startswith(bs[:4]) for bs in brand_stems)
                    for pt in p_tokens
                ):
                    is_match = True
            if is_match and fav["id"] not in seen_ids:
                seen_ids.add(fav["id"])
                matched.append(fav)
        return matched
