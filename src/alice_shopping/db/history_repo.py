from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from ..analytics import compute_unit_price, guess_is_packaged
from ..platforms import build_store_links
from .matching import normalize_name, utc_now_iso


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

    def list_history(
        self,
        *,
        days: int | None = 30,
        limit: int = 300,
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        with self._lock:
            if days is not None and days > 0:
                since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
                rows = self._conn.execute(
                    "SELECT * FROM purchase_history WHERE household_id = ? AND bought_at >= ? ORDER BY bought_at DESC, id DESC LIMIT ?",
                    (household_id, since, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM purchase_history WHERE household_id = ? ORDER BY bought_at DESC, id DESC LIMIT ?",
                    (household_id, limit),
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
        store: str | None = None,
        household_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM purchase_history WHERE id = ?", (entry_id,)).fetchone()
            if not row:
                return None
            hh = str(row["household_id"] or "home")
            if household_id is not None and hh != household_id:
                return None

            new_price = None if clear_price else (float(price) if price is not None else row["price"])
            new_qty = float(quantity) if quantity is not None and quantity > 0 else float(row["quantity"])
            new_unit = unit.strip() if unit is not None and unit.strip() else str(row["unit"])
            new_note = note.strip() if note is not None else str(row["note"])
            new_store = store.strip() if store is not None else str(row["store"] or "")

            self._conn.execute(
                "UPDATE purchase_history SET price = ?, quantity = ?, unit = ?, note = ?, store = ? WHERE id = ?",
                (new_price, new_qty, new_unit, new_note, new_store, entry_id),
            )
            if row["item_id"] is not None:
                self._conn.execute("UPDATE shopping_items SET price = ? WHERE id = ?", (new_price, row["item_id"]))
            if new_price is not None:
                self._conn.execute(
                    "UPDATE item_catalog SET last_price = ? WHERE household_id = ? AND normalized_name = ?",
                    (new_price, hh, row["normalized_name"]),
                )
            self._conn.commit()
            updated = self._conn.execute("SELECT * FROM purchase_history WHERE id = ?", (entry_id,)).fetchone()
            return self._row_to_history(updated) if updated else None

    def delete_history_entry(self, entry_id: int, *, household_id: str | None = None) -> bool:
        with self._lock:
            if household_id is not None:
                cur = self._conn.execute(
                    "DELETE FROM purchase_history WHERE id = ? AND household_id = ?",
                    (entry_id, household_id),
                )
            else:
                cur = self._conn.execute("DELETE FROM purchase_history WHERE id = ?", (entry_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list_completed_trips(
        self,
        *,
        days: int | None = 30,
        limit: int = 40,
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        with self._lock:
            if days is not None and days > 0:
                since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
                rows = self._conn.execute(
                    """
                    SELECT * FROM shopping_lists
                    WHERE household_id = ? AND status = 'completed' AND COALESCE(completed_at, created_at) >= ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (household_id, since, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM shopping_lists
                    WHERE household_id = ? AND status = 'completed'
                    ORDER BY id DESC LIMIT ?
                    """,
                    (household_id, limit),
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

    def get_history_stats(self, *, days: int | None = 30, household_id: str = "home") -> dict[str, Any]:
        entries = self.list_history(days=days, limit=5000, household_id=household_id)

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
            "trips": self.list_completed_trips(days=days, limit=30, household_id=household_id),
            "entries": entries[:200],
        }

    # --- Кеш онлайн-цен (Magnum / Kaspi / Arbuz / Small) ---

    def get_online_cache(self, cache_key: str, *, ttl_hours: int = 12) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json, fetched_at FROM online_price_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            try:
                fetched = datetime.fromisoformat(str(row["fetched_at"]))
                if fetched.tzinfo is None:
                    fetched = fetched.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - fetched > timedelta(hours=ttl_hours):
                    return None
                payload = json.loads(row["payload_json"])
                if isinstance(payload, dict):
                    payload["cached"] = True
                    payload["fetched_at"] = str(row["fetched_at"])
                return payload
            except Exception:
                return None

    def set_online_cache(self, cache_key: str, payload: dict[str, Any]) -> None:
        with self._lock:
            now = utc_now_iso()
            self._conn.execute(
                "INSERT OR REPLACE INTO online_price_cache (cache_key, payload_json, fetched_at) VALUES (?, ?, ?)",
                (cache_key, json.dumps(payload, ensure_ascii=False), now),
            )
            self._conn.commit()

    # --- Этап 2: Аналитика выгодности СТРОГО фасованных товаров (is_packaged = true) ---

    def get_packaged_value_analytics(
        self,
        *,
        days: int | None = 90,
        currency: str = "₸",
        household_id: str = "home",
    ) -> dict[str, Any]:
        """Сравнение честной цены за единицу (₸/кг, ₸/л, ₸/шт) ТОЛЬКО для товаров в заводской упаковке."""
        with self._lock:
            cat_rows = self._conn.execute(
                "SELECT * FROM item_catalog WHERE household_id = ? ORDER BY use_count DESC, display_name ASC",
                (household_id,),
            ).fetchall()
            catalog_by_norm: dict[str, dict[str, Any]] = {}
            for r in cat_rows:
                entry = self._row_to_catalog(r)
                catalog_by_norm[entry["normalized_name"]] = entry

        entries = self.list_history(days=days, limit=5000, household_id=household_id)

        # Группируем покупки с ценой по normalized_name
        hist_by_norm: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            if e["price"] is None or float(e["price"]) <= 0:
                continue
            hist_by_norm.setdefault(e["normalized_name"], []).append(e)

        products: list[dict[str, Any]] = []
        shrinkflation_alerts = 0
        total_potential_saving = 0.0

        for norm, card in catalog_by_norm.items():
            if not card["is_packaged"]:
                continue

            card_entries = hist_by_norm.get(norm, [])
            # Хронологически от старых к новым для графика динамики цен
            points: list[dict[str, Any]] = []
            by_store: dict[str, list[float]] = {}
            base_kind_counts: dict[str, int] = {}

            for e in reversed(card_entries):
                up = compute_unit_price(
                    price=e["price"],
                    quantity=e["quantity"],
                    unit=e["unit"],
                    name=e["name"],
                    note=f"{e['note']} {card['default_note']}".strip(),
                    currency=currency,
                )
                if not up:
                    continue
                base_kind_counts[up.base_kind] = base_kind_counts.get(up.base_kind, 0) + 1
                store_name = e["store"] or "Без магазина"
                points.append(
                    {
                        "id": e["id"],
                        "bought_at": e["bought_at"],
                        "store": store_name,
                        "price": e["price"],
                        "quantity": e["quantity"],
                        "unit": e["unit"],
                        "pack_desc": up.pack_desc,
                        "unit_price": up.unit_price,
                        "base_kind": up.base_kind,
                        "base_label": up.base_label,
                        "shrinkflation_note": up.shrinkflation_note,
                    }
                )
                if e["store"]:
                    by_store.setdefault(e["store"], []).append(float(up.unit_price))

            # Если в истории ещё нет покупок с ценой, но есть last_price на карточке — строим опорную точку
            dominant_kind = max(base_kind_counts, key=base_kind_counts.get) if base_kind_counts else None
            if dominant_kind:
                comparable = [p for p in points if p["base_kind"] == dominant_kind]
            else:
                comparable = []

            if comparable:
                unit_prices = [float(p["unit_price"]) for p in comparable]
                min_up = min(unit_prices)
                max_up = max(unit_prices)
                avg_up = sum(unit_prices) / len(unit_prices)
                last_pt = comparable[-1]
                last_up = float(last_pt["unit_price"])
                base_label = last_pt["base_label"]
                shrink_note = last_pt["shrinkflation_note"]
                trend_pct = (
                    round(((last_up - avg_up) / avg_up) * 100.0, 1)
                    if len(comparable) >= 2 and avg_up > 0
                    else 0.0
                )
                saving_unit = round(max(0.0, last_up - min_up), 1)
                if saving_unit > 0:
                    total_potential_saving += saving_unit
            elif card["last_price"] is not None and float(card["last_price"]) > 0:
                up = compute_unit_price(
                    price=card["last_price"],
                    quantity=card["default_qty"],
                    unit=card["default_unit"],
                    name=card["display_name"],
                    note=card["default_note"],
                    currency=currency,
                )
                if up:
                    min_up = max_up = avg_up = last_up = float(up.unit_price)
                    base_label = up.base_label
                    dominant_kind = up.base_kind
                    shrink_note = up.shrinkflation_note
                    trend_pct = 0.0
                    saving_unit = 0.0
                else:
                    min_up = max_up = avg_up = last_up = None
                    base_label = f"{currency}/шт"
                    shrink_note = None
                    trend_pct = 0.0
                    saving_unit = 0.0
            else:
                min_up = max_up = avg_up = last_up = None
                base_label = f"{currency}/шт"
                shrink_note = None
                trend_pct = 0.0
                saving_unit = 0.0

            if shrink_note:
                shrinkflation_alerts += 1

            stores_summary = []
            for st_name, vals in by_store.items():
                st_min = min(vals)
                st_avg = sum(vals) / len(vals)
                stores_summary.append(
                    {
                        "store": st_name,
                        "count": len(vals),
                        "min_unit_price": int(st_min) if float(st_min).is_integer() else round(st_min, 1),
                        "avg_unit_price": int(st_avg) if float(st_avg).is_integer() else round(st_avg, 1),
                    }
                )
            stores_summary.sort(key=lambda x: (x["avg_unit_price"], -x["count"]))
            best_store = stores_summary[0]["store"] if stores_summary else None

            def _fmt_num(v: float | None) -> int | float | None:
                if v is None:
                    return None
                return int(v) if float(v).is_integer() else round(v, 1)

            search_query = f"{card['display_name']} {card['default_note']}".strip()
            products.append(
                {
                    "catalog_id": card["id"],
                    "display_name": card["display_name"],
                    "normalized_name": norm,
                    "category": card["category"],
                    "default_qty": card["default_qty"],
                    "default_unit": card["default_unit"],
                    "default_note": card["default_note"],
                    "last_price": card["last_price"],
                    "purchases_count": len(comparable),
                    "base_kind": dominant_kind or "pcs",
                    "base_label": base_label,
                    "last_unit_price": _fmt_num(last_up),
                    "min_unit_price": _fmt_num(min_up),
                    "max_unit_price": _fmt_num(max_up),
                    "avg_unit_price": _fmt_num(avg_up),
                    "trend_pct": trend_pct,
                    "saving_per_base": _fmt_num(saving_unit) if saving_unit > 0 else 0,
                    "best_store": best_store,
                    "stores": stores_summary,
                    "shrinkflation_note": shrink_note,
                    "points": comparable[-12:],
                    "links": build_store_links(search_query),
                }
            )

        # Сначала товары с историей и/или переплатой, затем по числу покупок
        products.sort(
            key=lambda p: (
                0 if p["last_unit_price"] is not None else 1,
                -p["purchases_count"],
                -float(p["saving_per_base"] or 0),
                p["display_name"],
            )
        )

        # Кандидаты в фасовку: товары из каталога без флага is_packaged, которые похожи на заводскую упаковку
        candidates = []
        for norm, card in catalog_by_norm.items():
            if card["is_packaged"]:
                continue
            has_price = bool(hist_by_norm.get(norm)) or (card["last_price"] is not None)
            if has_price or guess_is_packaged(card["display_name"], card["default_unit"], card["default_note"]):
                if guess_is_packaged(card["display_name"], card["default_unit"], card["default_note"]) or has_price:
                    candidates.append(
                        {
                            "catalog_id": card["id"],
                            "display_name": card["display_name"],
                            "category": card["category"],
                            "default_qty": card["default_qty"],
                            "default_unit": card["default_unit"],
                            "last_price": card["last_price"],
                            "looks_packaged": guess_is_packaged(card["display_name"], card["default_unit"], card["default_note"]),
                        }
                    )
        candidates.sort(key=lambda c: (0 if c["looks_packaged"] else 1, 0 if c["last_price"] is not None else 1, c["display_name"]))

        return {
            "days": days,
            "currency": currency,
            "packaged_count": len(products),
            "priced_packaged_count": sum(1 for p in products if p["last_unit_price"] is not None),
            "shrinkflation_alerts": shrinkflation_alerts,
            "products": products,
            "candidates": candidates[:20],
        }

    # --- v2.2.0: Конвейер «Выгода СЕЙЧАС» от текущего активного списка ---

    def get_active_list_deals(
        self,
        *,
        list_id: int | None = None,
        currency: str = "₸",
        household_id: str = "home",
    ) -> dict[str, Any]:
        """Анализирует ТОЛЬКО некупленные позиции текущего активного списка (конвейер до похода)."""
        active_list = self.get_list(list_id) if list_id is not None else None
        if not active_list or active_list["household_id"] != household_id:
            active_list = self.get_active_list(household_id=household_id)

        unchecked_items = self.list_items(include_checked=False, list_id=active_list["id"], household_id=household_id)
        history_entries = self.list_history(days=180, limit=5000, household_id=household_id)

        hist_by_norm: dict[str, list[dict[str, Any]]] = {}
        for e in history_entries:
            if e["price"] is None or float(e["price"]) <= 0:
                continue
            hist_by_norm.setdefault(e["normalized_name"], []).append(e)

        now_dt = datetime.now(timezone.utc)

        def _days_ago(iso_str: str) -> int | None:
            try:
                dt = datetime.fromisoformat(iso_str)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(0, (now_dt - dt).days)
            except Exception:
                return None

        def _fmt_num(v: float | None) -> int | float | None:
            if v is None:
                return None
            return int(v) if float(v).is_integer() else round(v, 1)

        supermarket_items: list[dict[str, Any]] = []
        market_items: list[dict[str, Any]] = []
        unclassified_items: list[dict[str, Any]] = []

        # Для сводки корзины по магазинам: store -> {total, matched_items, sources}
        store_basket: dict[str, dict[str, Any]] = {}

        for it in unchecked_items:
            norm = it["normalized_name"]
            card = self.find_catalog_entry(it["name"], household_id=household_id)
            price_mode = (card["price_mode"] if card else "") or ""
            preferred_sku = (card["preferred_sku"] if card else "") or ""
            catalog_id = card["id"] if card else None
            default_note = (card["default_note"] if card else "") or ""
            note_combined = (it["note"] or default_note).strip()

            # История покупок именно этого товара (чеки и отметки «Куплено»)
            card_hist = hist_by_norm.get(norm, [])
            points: list[dict[str, Any]] = []
            by_store: dict[str, list[tuple[float, float, int | None]]] = {}
            kind_counts: dict[str, int] = {}

            for e in reversed(card_hist):
                up = compute_unit_price(
                    price=e["price"],
                    quantity=e["quantity"],
                    unit=e["unit"],
                    name=preferred_sku or e["name"],
                    note=f"{e['note']} {default_note}".strip(),
                    currency=currency,
                )
                if not up:
                    continue
                kind_counts[up.base_kind] = kind_counts.get(up.base_kind, 0) + 1
                d_ago = _days_ago(e["bought_at"])
                points.append(
                    {
                        "bought_at": e["bought_at"],
                        "days_ago": d_ago,
                        "store": e["store"] or "Без магазина",
                        "price": e["price"],
                        "pack_desc": up.pack_desc,
                        "unit_price": up.unit_price,
                        "base_kind": up.base_kind,
                        "base_label": up.base_label,
                        "shrinkflation_note": up.shrinkflation_note,
                    }
                )
                if e["store"]:
                    by_store.setdefault(e["store"], []).append((float(up.unit_price), float(e["price"]), d_ago))

            dom_kind = max(kind_counts, key=kind_counts.get) if kind_counts else None
            comparable = [p for p in points if p["base_kind"] == dom_kind] if dom_kind else []

            if comparable:
                ups = [float(p["unit_price"]) for p in comparable]
                min_up = min(ups)
                max_up = max(ups)
                avg_up = sum(ups) / len(ups)
                last_pt = comparable[-1]
                last_up = float(last_pt["unit_price"])
                last_days = last_pt["days_ago"]
                base_label = last_pt["base_label"]
                shrink_note = last_pt["shrinkflation_note"]
            elif card and card["last_price"] is not None and float(card["last_price"]) > 0:
                up = compute_unit_price(
                    price=card["last_price"],
                    quantity=it["quantity"],
                    unit=it["unit"],
                    name=preferred_sku or it["name"],
                    note=note_combined,
                    currency=currency,
                )
                if up:
                    min_up = max_up = avg_up = last_up = float(up.unit_price)
                    base_label = up.base_label
                    shrink_note = up.shrinkflation_note
                else:
                    min_up = max_up = avg_up = last_up = None
                    base_label = f"{currency}/шт"
                    shrink_note = None
                last_days = None
            else:
                min_up = max_up = avg_up = last_up = None
                base_label = f"{currency}/кг" if it["unit"] in ("кг", "г") else (f"{currency}/л" if it["unit"] in ("л", "мл") else f"{currency}/шт")
                shrink_note = None
                last_days = None

            stores_summary = []
            for st_name, vals in by_store.items():
                st_last_up, st_last_price, st_days = vals[-1]
                st_avg_up = sum(v[0] for v in vals) / len(vals)
                stores_summary.append(
                    {
                        "store": st_name,
                        "count": len(vals),
                        "last_unit_price": _fmt_num(st_last_up),
                        "avg_unit_price": _fmt_num(st_avg_up),
                        "last_price": _fmt_num(st_last_price),
                        "days_ago": st_days,
                    }
                )
            stores_summary.sort(key=lambda x: (x["avg_unit_price"], -x["count"]))

            # Поисковый запрос: для SKU — строго эталон семьи, для generic — название + уточнение
            if price_mode == "sku" and preferred_sku:
                search_query = preferred_sku
            else:
                search_query = f"{it['name']} {note_combined}".strip()

            # Проверяем кеш онлайн-сравнения (12 ч)
            cache_key = f"compare:{normalize_name(search_query)}"
            cached_online = self.get_online_cache(cache_key, ttl_hours=12)
            online_best = None
            online_offers: list[dict[str, Any]] = []
            online_grounded = False
            if cached_online and cached_online.get("offers"):
                online_offers = cached_online["offers"][:5]
                online_grounded = bool(cached_online.get("grounded", False))
                best = online_offers[0]
                online_best = {
                    "store": best.get("store", ""),
                    "product_title": best.get("product_title", ""),
                    "pack_size_text": best.get("pack_size_text", ""),
                    "price": best.get("price"),
                    "old_price": best.get("old_price"),
                    "discount_pct": best.get("discount_pct"),
                    "is_promo": bool(best.get("is_promo", False)),
                    "unit_price": best.get("unit_price"),
                    "base_label": best.get("base_label", base_label),
                    "shrinkflation_note": best.get("shrinkflation_note"),
                    "grounded": online_grounded,
                    "offers_count": len(cached_online["offers"]),
                }

            suggested_mode = "generic" if guess_is_packaged(it["name"], it["unit"], note_combined) else "market"

            row_data = {
                "item_id": it["id"],
                "catalog_id": catalog_id,
                "name": it["name"],
                "quantity": it["quantity"],
                "unit": it["unit"],
                "category": it["category"],
                "note": note_combined,
                "price_mode": price_mode,
                "suggested_mode": suggested_mode,
                "preferred_sku": preferred_sku,
                "search_query": search_query,
                "last_price": card["last_price"] if card else None,
                "base_label": base_label,
                "last_unit_price": _fmt_num(last_up),
                "min_unit_price": _fmt_num(min_up),
                "max_unit_price": _fmt_num(max_up),
                "avg_unit_price": _fmt_num(avg_up),
                "last_days_ago": last_days,
                "shrinkflation_note": shrink_note,
                "stores": stores_summary,
                "points": comparable[-10:],
                "online_best": online_best,
                "online_offers": online_offers,
                "links": build_store_links(search_query),
            }

            if price_mode in ("sku", "generic"):
                supermarket_items.append(row_data)
                # Пополняем сводку корзины по магазинам (сначала из онлайн-предложений, затем из чеков)
                seen_stores_for_item: set[str] = set()
                for off in online_offers:
                    st = str(off.get("store") or "").strip()
                    p_val = off.get("price")
                    if not st or p_val is None or float(p_val) <= 0:
                        continue
                    # Нормализуем название сети для группировки корзины
                    st_key = "Magnum" if "magnum" in st.lower() else (
                        "Kaspi" if "kaspi" in st.lower() else (
                            "Arbuz.kz" if "arbuz" in st.lower() else (
                                "Small" if "small" in st.lower() else (
                                    "Galmart" if "galmart" in st.lower() else st
                                )
                            )
                        )
                    )
                    if st_key in seen_stores_for_item:
                        continue
                    seen_stores_for_item.add(st_key)
                    b = store_basket.setdefault(st_key, {"store": st_key, "total": 0.0, "matched": 0, "has_live": False})
                    b["total"] += float(p_val)
                    b["matched"] += 1
                    if online_grounded:
                        b["has_live"] = True

                for st_rec in stores_summary:
                    st_key = st_rec["store"]
                    if st_key in seen_stores_for_item or st_rec["last_price"] is None:
                        continue
                    seen_stores_for_item.add(st_key)
                    b = store_basket.setdefault(st_key, {"store": st_key, "total": 0.0, "matched": 0, "has_live": False})
                    b["total"] += float(st_rec["last_price"])
                    b["matched"] += 1
            elif price_mode == "market":
                market_items.append(row_data)
            else:
                unclassified_items.append(row_data)

        basket_stores = []
        total_super = len(supermarket_items)
        for b in store_basket.values():
            t = float(b["total"])
            basket_stores.append(
                {
                    "store": b["store"],
                    "total": int(t) if t.is_integer() else round(t, 1),
                    "matched": b["matched"],
                    "of_total": total_super,
                    "has_live": b["has_live"],
                }
            )
        # Сначала магазины, покрывающие больше позиций, при равенстве — дешевле
        basket_stores.sort(key=lambda x: (-x["matched"], x["total"]))

        favorites_count = len(self.list_favorite_brands(household_id=household_id))
        return {
            "list": active_list,
            "currency": currency,
            "unchecked_total": len(unchecked_items),
            "supermarket_items": supermarket_items,
            "market_items": market_items,
            "unclassified_items": unclassified_items,
            "basket_stores": basket_stores,
            "favorites_count": favorites_count,
        }

    def get_recent_product_purchases(
        self,
        product_name: str,
        *,
        limit: int = 5,
        currency: str = "₸",
        household_id: str = "home",
    ) -> list[dict[str, Any]]:
        """Последние реальные покупки этого товара (для блока «Вы раньше брали»)."""
        norm = normalize_name(product_name)
        if not norm:
            return []
        entries = self.list_history(days=365, limit=2000, household_id=household_id)
        now_dt = datetime.now(timezone.utc)
        p_stems = [t for t in norm.split() if len(t) >= 3]
        out: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, float]] = set()
        for e in entries:
            if e["price"] is None or float(e["price"]) <= 0:
                continue
            en = e["normalized_name"]
            if en != norm and not (p_stems and all(st[:4] in en for st in p_stems)):
                continue
            dedup_key = (en, (e["store"] or "").lower(), float(e["price"]))
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            up = compute_unit_price(
                price=e["price"],
                quantity=e["quantity"],
                unit=e["unit"],
                name=e["name"],
                note=e["note"],
                currency=currency,
            )
            days_ago = None
            try:
                dt = datetime.fromisoformat(e["bought_at"])
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days_ago = max(0, (now_dt - dt).days)
            except Exception:
                pass
            out.append(
                {
                    "name": e["name"],
                    "note": e["note"],
                    "store": e["store"] or "Магазин",
                    "price": e["price"],
                    "quantity": e["quantity"],
                    "unit": e["unit"],
                    "unit_price": up.unit_price if up else None,
                    "base_label": up.base_label if up else f"{currency}/шт",
                    "days_ago": days_ago,
                }
            )
            if len(out) >= limit:
                break
        return out

    # --- Учёт расхода токенов Gemini (только для статистики в /health и БД) ---

    def record_ai_usage(
        self,
        *,
        feature: str = "unknown",
        model: str = "",
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
    ) -> None:
        day_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        inp = max(0, int(input_tokens or 0))
        outp = max(0, int(output_tokens or 0))
        tot = max(inp + outp, int(total_tokens or 0))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO ai_token_usage (day_utc, feature, model, calls, input_tokens, output_tokens, total_tokens)
                VALUES (?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(day_utc, feature, model) DO UPDATE SET
                    calls = calls + 1,
                    input_tokens = input_tokens + excluded.input_tokens,
                    output_tokens = output_tokens + excluded.output_tokens,
                    total_tokens = total_tokens + excluded.total_tokens
                """,
                (day_utc, feature or "unknown", model or "", inp, outp, tot),
            )
            self._conn.commit()

    def get_ai_usage_summary(self) -> dict[str, Any]:
        today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._lock:
            t_row = self._conn.execute(
                """
                SELECT COALESCE(SUM(calls), 0), COALESCE(SUM(input_tokens), 0),
                       COALESCE(SUM(output_tokens), 0), COALESCE(SUM(total_tokens), 0)
                FROM ai_token_usage WHERE day_utc = ?
                """,
                (today_utc,),
            ).fetchone()
            a_row = self._conn.execute(
                """
                SELECT COALESCE(SUM(calls), 0), COALESCE(SUM(input_tokens), 0),
                       COALESCE(SUM(output_tokens), 0), COALESCE(SUM(total_tokens), 0)
                FROM ai_token_usage
                """
            ).fetchone()
            feat_rows = self._conn.execute(
                """
                SELECT feature, COALESCE(SUM(calls), 0), COALESCE(SUM(input_tokens), 0),
                       COALESCE(SUM(output_tokens), 0), COALESCE(SUM(total_tokens), 0)
                FROM ai_token_usage
                GROUP BY feature
                ORDER BY SUM(total_tokens) DESC
                """
            ).fetchall()

        return {
            "today_utc": today_utc,
            "today": {
                "calls": int(t_row[0]),
                "input_tokens": int(t_row[1]),
                "output_tokens": int(t_row[2]),
                "total_tokens": int(t_row[3]),
            },
            "all_time": {
                "calls": int(a_row[0]),
                "input_tokens": int(a_row[1]),
                "output_tokens": int(a_row[2]),
                "total_tokens": int(a_row[3]),
            },
            "by_feature": {
                str(r[0]): {
                    "calls": int(r[1]),
                    "input_tokens": int(r[2]),
                    "output_tokens": int(r[3]),
                    "total_tokens": int(r[4]),
                }
                for r in feat_rows
            },
        }
