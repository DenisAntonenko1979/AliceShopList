from __future__ import annotations

import json
import sqlite3
from typing import Any

from .matching import utc_now_iso


class RecipesRepoMixin:
    """Хранение избранных рецептов."""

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

    def delete_recipe(self, recipe_id: int, *, household_id: str | None = None) -> bool:
        with self._lock:
            if household_id is not None:
                cur = self._conn.execute(
                    "DELETE FROM recipes WHERE id = ? AND household_id = ?",
                    (recipe_id, household_id),
                )
            else:
                cur = self._conn.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
            self._conn.commit()
            return cur.rowcount > 0
