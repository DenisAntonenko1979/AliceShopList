from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any


class HistoryRepoMixin:
    """История покупок, архивные походы (чеки) и аналитика расходов."""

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
                "UPDATE purchase_history SET price = ?, quantity = ?, unit = ?, note = ? WHERE id = ?",
                (new_price, new_qty, new_unit, new_note, entry_id),
            )
            if row["item_id"] is not None:
                self._conn.execute("UPDATE shopping_items SET price = ? WHERE id = ?", (new_price, row["item_id"]))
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

        return {
            "days": days,
            "total_purchases": total_purchases,
            "unique_products": unique_products,
            "priced_count": len(priced_entries),
            "total_spent": total_spent,
            "by_category": by_category,
            "top_items": top_items,
            "trips": self.list_completed_trips(days=days, limit=30),
            "entries": entries[:200],
        }
