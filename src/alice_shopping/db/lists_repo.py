from __future__ import annotations

import sqlite3
from typing import Any

from .matching import default_list_title, utc_now_iso


class ListsRepoMixin:
    """Управление списками покупок / походами и авто-ротацией."""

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
        with self._lock:
            now = utc_now_iso()
            prev = self._conn.execute(
                "SELECT * FROM shopping_lists WHERE household_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                (household_id,),
            ).fetchone()
            clean_title = (title or "").strip() or self._next_auto_title(household_id)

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
        with self._lock:
            target = self.get_list(list_id)
            if not target:
                return None, None, 0
            now = utc_now_iso()
            carried = 0

            self._conn.execute(
                "UPDATE shopping_lists SET status = 'completed', completed_at = ? WHERE id = ?",
                (now, list_id),
            )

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
        if list_id is not None:
            lst = self.get_list(list_id)
            if lst and lst["status"] == "active" and lst["household_id"] == household_id:
                return list_id, False

        active = self.get_active_list(household_id)
        if active["total_count"] > 0 and active["unchecked_count"] == 0:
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
