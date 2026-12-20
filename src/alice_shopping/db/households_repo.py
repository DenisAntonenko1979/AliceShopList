from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from .matching import utc_now_iso


class HouseholdsRepoMixin:
    """Управление семьями (мульти-семья), инвайт-кодами, привязками Telegram и Яндекс Алисы."""

    @staticmethod
    def _row_to_household(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "name": str(row["name"]),
            "webapp_token": str(row["webapp_token"]),
            "active": bool(row["active"]),
            "created_at": str(row["created_at"]),
        }

    def get_household(self, household_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM households WHERE id = ?", (household_id,)).fetchone()
            return self._row_to_household(row) if row else None

    def get_household_by_token(self, webapp_token: str) -> dict[str, Any] | None:
        tok = (webapp_token or "").strip()
        if not tok:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM households WHERE webapp_token = ? AND active = 1",
                (tok,),
            ).fetchone()
            return self._row_to_household(row) if row else None

    def list_households(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM households ORDER BY CASE id WHEN 'home' THEN 0 ELSE 1 END, created_at ASC").fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                hh = self._row_to_household(r)
                hid = hh["id"]
                tg_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM telegram_bindings WHERE household_id = ?", (hid,)
                ).fetchone()["c"]
                alice_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM alice_bindings WHERE household_id = ?", (hid,)
                ).fetchone()["c"]
                active_lst = self._conn.execute(
                    "SELECT id FROM shopping_lists WHERE household_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                    (hid,),
                ).fetchone()
                unchecked = 0
                if active_lst:
                    unchecked = int(
                        self._conn.execute(
                            "SELECT COUNT(*) AS c FROM shopping_items WHERE list_id = ? AND checked = 0",
                            (active_lst["id"],),
                        ).fetchone()["c"]
                    )
                hh["telegram_chats"] = int(tg_cnt)
                hh["alice_devices"] = int(alice_cnt)
                hh["unchecked_count"] = unchecked
                out.append(hh)
            return out

    def revoke_household(self, household_id: str) -> bool:
        if household_id == "home":
            return False
        with self._lock:
            cur = self._conn.execute("UPDATE households SET active = 0 WHERE id = ?", (household_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def restore_household(self, household_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("UPDATE households SET active = 1 WHERE id = ?", (household_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # --- Инвайт-коды и привязки ---

    def create_new_household_invite(
        self,
        household_name: str,
        *,
        created_by: str = "admin",
        ttl_hours: int = 72,
    ) -> dict[str, Any]:
        clean_name = (household_name or "").strip() or "Семья"
        code = f"FAM-{secrets.token_hex(3).upper()}"
        now = utc_now_iso()
        exp = (datetime.now(timezone.utc) + timedelta(hours=ttl_hours)).isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO invites (code, kind, household_id, household_name, created_by, expires_at, created_at)
                VALUES (?, 'new_household', '', ?, ?, ?, ?)
                """,
                (code, clean_name, created_by, exp, now),
            )
            self._conn.commit()
        return {"code": code, "kind": "new_household", "household_name": clean_name, "expires_at": exp}

    def create_join_household_code(
        self,
        household_id: str,
        *,
        created_by: str = "",
        ttl_minutes: int = 30,
    ) -> dict[str, Any]:
        hh = self.get_household(household_id)
        if not hh or not hh["active"]:
            raise ValueError("Household not found or inactive")
        code = f"JOIN-{secrets.token_hex(2).upper()}"
        now = utc_now_iso()
        exp = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO invites (code, kind, household_id, household_name, created_by, expires_at, created_at)
                VALUES (?, 'join_household', ?, ?, ?, ?, ?)
                """,
                (code, household_id, hh["name"], created_by, exp, now),
            )
            self._conn.commit()
        return {"code": code, "kind": "join_household", "household_id": household_id, "household_name": hh["name"], "expires_at": exp}

    def create_alice_link_code(
        self,
        household_id: str,
        *,
        ttl_minutes: int = 15,
    ) -> dict[str, Any]:
        hh = self.get_household(household_id)
        if not hh or not hh["active"]:
            raise ValueError("Household not found or inactive")
        now = utc_now_iso()
        exp = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds")
        with self._lock:
            for _ in range(20):
                code = f"{secrets.randbelow(9000) + 1000}"
                exists = self._conn.execute(
                    "SELECT code FROM invites WHERE code = ? AND used_at IS NULL", (code,)
                ).fetchone()
                if not exists:
                    break
            self._conn.execute(
                """
                INSERT OR REPLACE INTO invites (code, kind, household_id, household_name, created_by, expires_at, used_at, created_at)
                VALUES (?, 'alice_link', ?, ?, 'bot', ?, NULL, ?)
                """,
                (code, household_id, hh["name"], exp, now),
            )
            self._conn.commit()
        return {"code": code, "household_id": household_id, "household_name": hh["name"], "expires_at": exp}

    @staticmethod
    def _is_expired(expires_at: str | None) -> bool:
        if not expires_at:
            return False
        try:
            dt = datetime.fromisoformat(expires_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) > dt
        except Exception:
            return False

    def redeem_telegram_invite(
        self,
        code: str,
        *,
        chat_id: int,
        user_name: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """Активирует инвайт-код (новая семья или присоединение второго члена) и привязывает Telegram-чат."""
        clean_code = (code or "").strip().upper()
        if not clean_code:
            return None, "Пустой код приглашения."
        now = utc_now_iso()
        with self._lock:
            inv = self._conn.execute("SELECT * FROM invites WHERE UPPER(code) = ?", (clean_code,)).fetchone()
            if not inv:
                return None, "Код приглашения не найден."
            if inv["used_at"]:
                return None, "Этот код уже был использован."
            if self._is_expired(inv["expires_at"]):
                return None, "Срок действия кода истёк. Попросите новый код."
            kind = str(inv["kind"])
            if kind not in ("new_household", "join_household"):
                return None, "Этот код предназначен для Яндекс Алисы, а не для Telegram."

            if kind == "new_household":
                hh_id = f"hh_{secrets.token_hex(4)}"
                hh_name = str(inv["household_name"] or "Семья")
                webapp_token = secrets.token_urlsafe(24)
                self._conn.execute(
                    "INSERT INTO households (id, name, webapp_token, active, created_at) VALUES (?, ?, ?, 1, ?)",
                    (hh_id, hh_name, webapp_token, now),
                )
            else:
                hh_id = str(inv["household_id"])
                hh_row = self._conn.execute("SELECT * FROM households WHERE id = ? AND active = 1", (hh_id,)).fetchone()
                if not hh_row:
                    return None, "Семья не найдена или отключена."

            self._conn.execute("UPDATE invites SET used_at = ? WHERE code = ?", (now, inv["code"]))
            self._conn.execute(
                """
                INSERT OR REPLACE INTO telegram_bindings
                    (chat_id, household_id, user_name, live_message_id, prompt_message_id, pending_item_id, created_at)
                VALUES (?, ?, ?, NULL, NULL, NULL, ?)
                """,
                (int(chat_id), hh_id, (user_name or "").strip(), now),
            )
            self._conn.commit()
            # Сразу создаём первый активный список для новой семьи
            self.get_active_list(household_id=hh_id)
            return self.get_household(hh_id), ("created" if kind == "new_household" else "joined")

    def bind_telegram_chat(self, chat_id: int, household_id: str, user_name: str = "") -> dict[str, Any] | None:
        hh = self.get_household(household_id)
        if not hh or not hh["active"]:
            return None
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO telegram_bindings
                    (chat_id, household_id, user_name, live_message_id, prompt_message_id, pending_item_id, created_at)
                VALUES (?, ?, ?, NULL, NULL, NULL, ?)
                """,
                (int(chat_id), household_id, (user_name or "").strip(), utc_now_iso()),
            )
            self._conn.commit()
            return hh

    def get_telegram_binding(self, chat_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT tb.*, h.name AS hh_name, h.webapp_token, h.active AS hh_active
                FROM telegram_bindings tb
                JOIN households h ON h.id = tb.household_id
                WHERE tb.chat_id = ?
                """,
                (int(chat_id),),
            ).fetchone()
            if not row or not bool(row["hh_active"]):
                return None
            return {
                "chat_id": int(row["chat_id"]),
                "household_id": str(row["household_id"]),
                "household_name": str(row["hh_name"]),
                "webapp_token": str(row["webapp_token"]),
                "user_name": str(row["user_name"] or ""),
                "live_message_id": int(row["live_message_id"]) if row["live_message_id"] is not None else None,
                "prompt_message_id": int(row["prompt_message_id"]) if row["prompt_message_id"] is not None else None,
                "pending_item_id": int(row["pending_item_id"]) if row["pending_item_id"] is not None else None,
            }

    def list_telegram_bindings_for_household(self, household_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT tb.*, h.name AS hh_name, h.webapp_token, h.active AS hh_active
                FROM telegram_bindings tb
                JOIN households h ON h.id = tb.household_id
                WHERE tb.household_id = ? AND h.active = 1
                """,
                (household_id,),
            ).fetchall()
            return [
                {
                    "chat_id": int(r["chat_id"]),
                    "household_id": str(r["household_id"]),
                    "household_name": str(r["hh_name"]),
                    "webapp_token": str(r["webapp_token"]),
                    "user_name": str(r["user_name"] or ""),
                    "live_message_id": int(r["live_message_id"]) if r["live_message_id"] is not None else None,
                    "prompt_message_id": int(r["prompt_message_id"]) if r["prompt_message_id"] is not None else None,
                    "pending_item_id": int(r["pending_item_id"]) if r["pending_item_id"] is not None else None,
                }
                for r in rows
            ]

    def update_telegram_binding_state(
        self,
        chat_id: int,
        *,
        live_message_id: int | None | object = ...,
        prompt_message_id: int | None | object = ...,
        pending_item_id: int | None | object = ...,
    ) -> None:
        sets: list[str] = []
        vals: list[Any] = []
        if live_message_id is not ...:
            sets.append("live_message_id = ?")
            vals.append(live_message_id)
        if prompt_message_id is not ...:
            sets.append("prompt_message_id = ?")
            vals.append(prompt_message_id)
        if pending_item_id is not ...:
            sets.append("pending_item_id = ?")
            vals.append(pending_item_id)
        if not sets:
            return
        vals.append(int(chat_id))
        with self._lock:
            self._conn.execute(f"UPDATE telegram_bindings SET {', '.join(sets)} WHERE chat_id = ?", vals)
            self._conn.commit()

    # --- Привязка Яндекс Алисы ---

    def get_alice_household(self, yandex_user_id: str) -> dict[str, Any] | None:
        uid = (yandex_user_id or "").strip()
        if not uid:
            return self.get_household("home")
        with self._lock:
            row = self._conn.execute(
                """
                SELECT h.* FROM alice_bindings ab
                JOIN households h ON h.id = ab.household_id
                WHERE ab.yandex_user_id = ?
                """,
                (uid,),
            ).fetchone()
            if not row:
                return None
            if not bool(row["active"]):
                return {"id": str(row["id"]), "name": str(row["name"]), "active": False, "webapp_token": ""}
            return self._row_to_household(row)

    def has_any_alice_binding(self, household_id: str = "home") -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM alice_bindings WHERE household_id = ? LIMIT 1", (household_id,)
            ).fetchone()
            return row is not None

    def bind_alice_user(self, yandex_user_id: str, household_id: str, label: str = "") -> dict[str, Any] | None:
        uid = (yandex_user_id or "").strip()
        if not uid:
            return None
        hh = self.get_household(household_id)
        if not hh or not hh["active"]:
            return None
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO alice_bindings (yandex_user_id, household_id, label, created_at) VALUES (?, ?, ?, ?)",
                (uid, household_id, label.strip(), utc_now_iso()),
            )
            self._conn.commit()
            return hh

    def redeem_alice_link_code(self, code: str, yandex_user_id: str) -> tuple[dict[str, Any] | None, str]:
        clean = "".join(ch for ch in (code or "") if ch.isdigit())
        if len(clean) != 4:
            return None, "Код должен состоять из четырёх цифр."
        now = utc_now_iso()
        with self._lock:
            inv = self._conn.execute(
                "SELECT * FROM invites WHERE code = ? AND kind = 'alice_link'", (clean,)
            ).fetchone()
            if not inv:
                return None, "Такой код не найден. Получите свежий код в Telegram-боте."
            if inv["used_at"]:
                return None, "Этот код уже был использован."
            if self._is_expired(inv["expires_at"]):
                return None, "Срок действия кода истёк. Нажмите «Подключить Алису» в боте ещё раз."
            hh_id = str(inv["household_id"])
            hh = self.get_household(hh_id)
            if not hh or not hh["active"]:
                return None, "Семья отключена."
            self._conn.execute("UPDATE invites SET used_at = ? WHERE code = ?", (now, clean))
            self._conn.execute(
                "INSERT OR REPLACE INTO alice_bindings (yandex_user_id, household_id, label, created_at) VALUES (?, ?, ?, ?)",
                (yandex_user_id.strip(), hh_id, hh["name"], now),
            )
            self._conn.commit()
            return hh, "ok"
