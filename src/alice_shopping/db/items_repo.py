from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from ..categories import CATEGORY_BY_ID, guess_category, normalize_category
from .matching import display_capitalize, fuzzy_name_match, normalize_name, stem_ru, utc_now_iso


class ItemsRepoMixin:
    """CRUD позиций внутри списков покупок с привязкой к карточкам продуктов и истории."""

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

    def list_items(
        self,
        include_checked: bool = True,
        *,
        list_id: int | None = None,
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        with self._lock:
            if list_id is not None:
                lst = self.get_list(list_id)
                target_id = list_id
                hh = lst["household_id"] if lst else household_id
            else:
                active = self.get_active_list(household_id=household_id)
                target_id = active["id"]
                hh = household_id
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
                    "SELECT normalized_name, last_price FROM item_catalog WHERE household_id = ? AND last_price IS NOT NULL",
                    (hh,),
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

    def get_item(self, item_id: int, *, household_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM shopping_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            hh = "home"
            if row["list_id"] is not None:
                lrow = self._conn.execute(
                    "SELECT household_id FROM shopping_lists WHERE id = ?", (row["list_id"],)
                ).fetchone()
                if lrow:
                    hh = str(lrow["household_id"] or "home")
            if household_id is not None and hh != household_id:
                return None
            cat_row = self._conn.execute(
                "SELECT last_price FROM item_catalog WHERE household_id = ? AND normalized_name = ?",
                (hh, row["normalized_name"]),
            ).fetchone()
            lp = self._clean_price(cat_row["last_price"]) if cat_row else None
            return self._row_to_item(row, last_price=lp)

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
        household_id: str = "home",
    ) -> tuple[dict[str, Any], str]:
        clean_name = display_capitalize(name)
        if not clean_name:
            raise ValueError("Item name cannot be empty")
        norm = normalize_name(clean_name)

        with self._lock:
            target_list_id, rolled_over = self._resolve_target_list_for_add(list_id, household_id=household_id)
            target_lst = self.get_list(target_list_id)
            hh = target_lst["household_id"] if target_lst else household_id
            catalog = self.find_catalog_entry(clean_name, household_id=hh)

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
                    stem_ru(r["normalized_name"]) == stem_ru(norm)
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
                        "UPDATE shopping_items SET quantity = ?, unit = ?, note = ?, updated_at = ? WHERE id = ?",
                        (new_qty, new_unit, new_note, now, matched_row["id"]),
                    )
                    self._upsert_catalog(
                        name=matched_row["name"],
                        quantity=float(matched_row["quantity"]) if not explicit_qty else final_qty,
                        unit=new_unit,
                        category=matched_row["category"],
                        note=new_note,
                        increment_use=True,
                        household_id=hh,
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
                        (final_qty, final_unit, final_cat, final_note, added_by, source, now, matched_row["id"]),
                    )
                    self._upsert_catalog(
                        name=matched_row["name"],
                        quantity=final_qty,
                        unit=final_unit,
                        category=final_cat,
                        note=final_note,
                        increment_use=True,
                        household_id=hh,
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
                (target_list_id, final_name, norm, final_qty, final_unit, final_cat, final_note, added_by, source, now, now),
            )
            item_id = int(cur.lastrowid)
            self._upsert_catalog(
                name=final_name,
                quantity=final_qty,
                unit=final_unit,
                category=final_cat,
                note=final_note,
                increment_use=True,
                household_id=hh,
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
        is_packaged: bool | None = None,
        preferred_sku: str | None = None,
        household_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            existing = self.get_item(item_id, household_id=household_id)
            if not existing:
                return None

            hh = "home"
            if existing["list_id"] is not None:
                lst = self.get_list(existing["list_id"])
                if lst:
                    hh = lst["household_id"]
                    if lst["status"] != "active":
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
                            (household_id, list_id, item_id, name, normalized_name, quantity, unit, category, note, price, added_by, source, store, bought_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            hh,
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
                            "UPDATE item_catalog SET last_price = ? WHERE household_id = ? AND normalized_name = ?",
                            (new_price, hh, new_norm),
                        )
                    if preferred_sku and preferred_sku.strip():
                        self._conn.execute(
                            "UPDATE item_catalog SET is_packaged = 1, price_mode = 'sku', preferred_sku = ? WHERE household_id = ? AND normalized_name = ?",
                            (preferred_sku.strip(), hh, new_norm),
                        )
                    elif is_packaged is True:
                        self._conn.execute(
                            "UPDATE item_catalog SET is_packaged = 1, price_mode = CASE WHEN price_mode = '' THEN 'generic' ELSE price_mode END WHERE household_id = ? AND normalized_name = ?",
                            (hh, new_norm),
                        )
                else:
                    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(timespec="seconds")
                    last_hist = self._conn.execute(
                        "SELECT id FROM purchase_history WHERE item_id = ? AND bought_at >= ? ORDER BY id DESC LIMIT 1",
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
                    household_id=hh,
                )

            self._bump_version()
            self._conn.commit()
            return self.get_item(item_id)

    def delete_item(self, item_id: int, *, household_id: str | None = None) -> bool:
        with self._lock:
            existing = self.get_item(item_id, household_id=household_id)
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
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        items = self.list_items(include_checked=not only_unchecked, list_id=list_id, household_id=household_id)
        return [it for it in items if fuzzy_name_match(query, it["name"])]

    def clear_checked(self, *, list_id: int | None = None, household_id: str = "home") -> int:
        with self._lock:
            target_id = list_id if list_id is not None else self.get_active_list(household_id=household_id)["id"]
            cur = self._conn.execute("DELETE FROM shopping_items WHERE list_id = ? AND checked = 1", (target_id,))
            if cur.rowcount > 0:
                self._bump_version()
                self._conn.commit()
            return int(cur.rowcount)

    def clear_all(self, *, list_id: int | None = None, household_id: str = "home") -> int:
        with self._lock:
            target_id = list_id if list_id is not None else self.get_active_list(household_id=household_id)["id"]
            cur = self._conn.execute("DELETE FROM shopping_items WHERE list_id = ?", (target_id,))
            if cur.rowcount > 0:
                self._bump_version()
                self._conn.commit()
            return int(cur.rowcount)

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
        is_packaged: bool = False,
        preferred_sku: str | None = None,
        household_id: str = "home",
    ) -> dict[str, Any]:
        clean_name = display_capitalize(name)
        norm = normalize_name(clean_name)
        cat = normalize_category(category) if category and category != "other" else guess_category(clean_name)
        now = utc_now_iso()
        with self._lock:
            lst = self.get_list(list_id)
            hh = lst["household_id"] if lst else household_id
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
                    (household_id, list_id, item_id, name, normalized_name, quantity, unit, category, note, price, added_by, source, store, bought_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'receipt', ?, ?)
                """,
                (hh, list_id, item_id, clean_name, norm, float(quantity or 1), unit or "шт", cat, store, price, added_by, store, now),
            )
            self._upsert_catalog(
                name=clean_name,
                quantity=float(quantity or 1),
                unit=unit or "шт",
                category=cat,
                note="",
                increment_use=True,
                household_id=hh,
            )
            if price is not None:
                self._conn.execute(
                    "UPDATE item_catalog SET last_price = ? WHERE household_id = ? AND normalized_name = ?",
                    (float(price), hh, norm),
                )
            if preferred_sku and preferred_sku.strip():
                self._conn.execute(
                    "UPDATE item_catalog SET is_packaged = 1, price_mode = 'sku', preferred_sku = ? WHERE household_id = ? AND normalized_name = ?",
                    (preferred_sku.strip(), hh, norm),
                )
            elif is_packaged:
                self._conn.execute(
                    "UPDATE item_catalog SET is_packaged = 1, price_mode = CASE WHEN price_mode = '' THEN 'generic' ELSE price_mode END WHERE household_id = ? AND normalized_name = ?",
                    (hh, norm),
                )
            self._bump_version()
            self._conn.commit()
            created = self.get_item(item_id)
            assert created is not None
            return created
