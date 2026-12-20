from __future__ import annotations

import asyncio
import base64
import logging
import re
from typing import Any

import httpx

from .ai_features import CulinaryAIService
from .config import Settings
from .db import ShoppingDB
from .formatter import format_money, format_qty, format_telegram_message
from .parser import HybridParser

logger = logging.getLogger(__name__)
# Не светим URL с токеном бота в INFO-логах httpx
logging.getLogger("httpx").setLevel(logging.WARNING)

_PRICE_NUM_RE = re.compile(r"^\s*(\d+(?:[.,]\d{1,2})?)\s*(?:₸|тг|т|р|₽)?\s*$", re.IGNORECASE)


def _clean_btn(text: str, max_len: int = 26) -> str:
    s = text.replace("\n", " ").strip()
    if len(s) > max_len:
        return s[: max_len - 1].rstrip() + "…"
    return s


class FamilyTelegramBot:
    """Автономный Telegram-бот (long polling) для мульти-семейного доступа и Telegram Mini App."""

    def __init__(
        self,
        settings: Settings,
        db: ShoppingDB,
        parser: HybridParser,
        ai_service: CulinaryAIService,
    ) -> None:
        self.settings = settings
        self.db = db
        self.parser = parser
        self.ai_service = ai_service
        self._token = (settings.telegram_bot_token or "").strip()
        raw_admins = settings.telegram_admin_ids or ""
        if isinstance(raw_admins, str):
            self._admin_ids = {
                int(x.strip())
                for x in re.split(r"[,\s;]+", raw_admins)
                if x.strip().lstrip("-").isdigit()
            }
        else:
            self._admin_ids = {int(x) for x in raw_admins}
        self._base_api = f"https://api.telegram.org/bot{self._token}" if self._token else ""
        self._client: httpx.AsyncClient | None = None
        self._poll_task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._offset: int = 0
        self._running: bool = False
        self.bot_username: str = ""
        self._debounce_tasks: dict[str, asyncio.Task[None]] = {}
        self._pending_receipts: dict[int, dict[str, Any]] = {}

    @property
    def is_running(self) -> bool:
        return self._running

    def _is_admin(self, user_id: int | None) -> bool:
        return bool(user_id is not None and int(user_id) in self._admin_ids)

    def webapp_url(self, webapp_token: str) -> str:
        base = (self.settings.public_base_url or "").strip().rstrip("/")
        if not base or not webapp_token:
            return ""
        return f"{base}/api/alice_shopping/webapp/{webapp_token}"

    def _deep_link(self, code: str) -> str:
        if self.bot_username:
            return f"https://t.me/{self.bot_username}?start={code}"
        return f"/start {code}"

    async def start(self) -> None:
        if not self._token:
            logger.info("FamilyTelegramBot disabled (TELEGRAM_BOT_TOKEN is empty)")
            return
        self._loop = asyncio.get_running_loop()
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(40.0, connect=10.0))
        try:
            me = await self._tg("getMe")
            self.bot_username = str((me or {}).get("username") or "")
            logger.info("FamilyTelegramBot connected as @%s (admins=%s)", self.bot_username, sorted(self._admin_ids))
            user_commands = [
                {"command": "start", "description": "Открыть меню и список покупок"},
                {"command": "list", "description": "Показать текущий список"},
                {"command": "new", "description": "Начать новый список покупок"},
                {"command": "stats", "description": "Расходы за 30 дней"},
                {"command": "family", "description": "Добавить родного или группу в семью"},
                {"command": "alice", "description": "Подключить Яндекс Алису (код)"},
                {"command": "join", "description": "Войти по коду семьи (FAM/JOIN)"},
            ]
            await self._tg("setMyCommands", {"commands": user_commands})
            admin_commands = [
                {"command": "invite", "description": "Пригласить новую семью (/invite Мама)"},
                {"command": "families", "description": "Список всех подключённых семей"},
                {"command": "revoke", "description": "Отключить доступ семье (/revoke id)"},
                {"command": "restore", "description": "Вернуть доступ семье (/restore id)"},
                {"command": "bind_home", "description": "Привязать чат к основной семье"},
                {"command": "alice_home", "description": "Код Алисы для основной семьи"},
                *user_commands,
            ]
            for admin_id in self._admin_ids:
                try:
                    await self._tg(
                        "setMyCommands",
                        {
                            "commands": admin_commands,
                            "scope": {"type": "chat", "chat_id": admin_id},
                        },
                    )
                except Exception as exc:
                    logger.info("setMyCommands for admin %s skipped: %s", admin_id, exc)
        except Exception as exc:
            logger.warning("FamilyTelegramBot init check failed: %s", exc)

        self._running = True
        self._poll_task = asyncio.create_task(self._poll_loop(), name="family-tg-bot-poll")

    async def stop(self) -> None:
        self._running = False
        for task in list(self._debounce_tasks.values()):
            task.cancel()
        self._debounce_tasks.clear()
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _tg(self, method: str, payload: dict[str, Any] | None = None) -> Any:
        if not self._client or not self._base_api:
            return None
        resp = await self._client.post(f"{self._base_api}/{method}", json=payload or {})
        data = resp.json()
        if not data.get("ok"):
            desc = str(data.get("description") or f"HTTP {resp.status_code}")
            if "message is not modified" in desc.lower():
                return None
            raise RuntimeError(f"Telegram {method} error: {desc}")
        return data.get("result")

    async def _poll_loop(self) -> None:
        backoff = 1.0
        while self._running:
            try:
                updates = await self._tg(
                    "getUpdates",
                    {
                        "offset": self._offset,
                        "timeout": 25,
                        "allowed_updates": ["message", "callback_query"],
                    },
                )
                backoff = 1.0
                for upd in updates or []:
                    upd_id = int(upd.get("update_id", 0))
                    if upd_id >= self._offset:
                        self._offset = upd_id + 1
                    try:
                        await self.handle_update(upd)
                    except Exception:
                        logger.exception("Error handling Telegram update %s", upd_id)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Telegram poll error (%s); retrying in %.1fs", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 20.0)

    # --- Синхронизация живых постов для всех чатов семьи ---

    def schedule_notify_household(self, household_id: str, *, force_new: bool = False) -> None:
        """Потокобезопасный запуск обновления живого списка во всех чатах семьи."""
        if not self._running or not self._loop or self._loop.is_closed():
            return

        def _kick() -> None:
            prev = self._debounce_tasks.get(household_id)
            if prev and not prev.done():
                prev.cancel()

            async def _runner() -> None:
                try:
                    if not force_new:
                        await asyncio.sleep(1.0)
                    await self.notify_household(household_id, force_new=force_new)
                except asyncio.CancelledError:
                    pass
                except Exception as exc:
                    logger.warning("notify_household(%s) failed: %s", household_id, exc)

            self._debounce_tasks[household_id] = asyncio.create_task(_runner())

        try:
            self._loop.call_soon_threadsafe(_kick)
        except RuntimeError:
            pass

    async def notify_household(self, household_id: str, *, force_new: bool = False) -> None:
        bindings = self.db.list_telegram_bindings_for_household(household_id)
        if not bindings:
            return
        for b in bindings:
            try:
                await self._sync_chat_live_list(b, force_new=force_new)
            except Exception as exc:
                logger.warning("Failed to sync chat_id=%s for hh=%s: %s", b["chat_id"], household_id, exc)

    def _build_reply_keyboard(self, chat_id: int, webapp_token: str) -> dict[str, Any] | None:
        # ReplyKeyboard с web_app работает только в личных чатах (chat_id > 0)
        if chat_id <= 0:
            return None
        url = self.webapp_url(webapp_token)
        first_btn: dict[str, Any] = (
            {"text": "📱 Открыть приложение", "web_app": {"url": url}}
            if url
            else {"text": "📱 Открыть приложение"}
        )
        return {
            "keyboard": [
                [first_btn, {"text": "📋 Список"}],
                [{"text": "➕ Новый список"}, {"text": "📊 Расходы"}],
                [{"text": "👨‍👩‍👧 Добавить в семью"}, {"text": "🎙️ Подключить Алису"}],
            ],
            "resize_keyboard": True,
            "is_persistent": True,
        }

    def _build_list_inline_keyboard(
        self,
        items: list[dict[str, Any]],
        *,
        chat_id: int,
        webapp_token: str,
        max_buttons: int = 36,
    ) -> dict[str, Any]:
        unchecked = [it for it in items if not it["checked"]]
        checked = [it for it in items if it["checked"]]

        buttons: list[dict[str, Any]] = []
        for it in unchecked[:max_buttons]:
            qty = format_qty(it["quantity"], it["unit"])
            buttons.append({"text": _clean_btn(f"⬜ {it['name']} · {qty}"), "callback_data": f"t:{it['id']}"})
        rem = max(0, max_buttons - len(buttons))
        for it in checked[:rem]:
            buttons.append({"text": _clean_btn(f"✅ {it['name']}", 24), "callback_data": f"t:{it['id']}"})

        rows: list[list[dict[str, Any]]] = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]

        if checked and not unchecked:
            rows.append([{"text": "➕ Завершить и новый список", "callback_data": "new_list"}])
        elif checked:
            rows.append([{"text": f"🧹 Очистить купленное ({len(checked)})", "callback_data": "clear_checked"}])

        url = self.webapp_url(webapp_token)
        if url:
            if chat_id > 0:
                rows.append([{"text": "📱 Открыть приложение (Меню, Выгода, Чеки)", "web_app": {"url": url}}])
            else:
                rows.append([{"text": "🌐 Открыть витрину семьи", "url": url}])

        return {"inline_keyboard": rows}

    async def _sync_chat_live_list(self, binding: dict[str, Any], *, force_new: bool = False) -> None:
        chat_id = int(binding["chat_id"])
        hh_id = str(binding["household_id"])
        token = str(binding["webapp_token"])
        active_list = self.db.get_active_list(household_id=hh_id)
        items = self.db.list_items(include_checked=True, list_id=active_list["id"], household_id=hh_id)
        text = format_telegram_message(
            items,
            tz_name=self.settings.tz,
            currency=self.settings.currency,
            list_title=active_list["title"],
        )
        markup = self._build_list_inline_keyboard(items, chat_id=chat_id, webapp_token=token)
        live_msg_id = binding.get("live_message_id")

        if live_msg_id and not force_new:
            try:
                await self._tg(
                    "editMessageText",
                    {
                        "chat_id": chat_id,
                        "message_id": live_msg_id,
                        "text": text,
                        "reply_markup": markup,
                    },
                )
                return
            except Exception as exc:
                logger.info("editMessageText failed for chat=%s (%s), sending new message", chat_id, exc)

        sent = await self._tg(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": markup,
            },
        )
        if sent and sent.get("message_id"):
            self.db.update_telegram_binding_state(chat_id, live_message_id=int(sent["message_id"]))

    async def _delete_message_quiet(self, chat_id: int, message_id: int | None) -> None:
        if not message_id:
            return
        try:
            await self._tg("deleteMessage", {"chat_id": chat_id, "message_id": int(message_id)})
        except Exception:
            pass

    # --- Главный роутер апдейтов ---

    async def handle_update(self, update: dict[str, Any]) -> None:
        if "callback_query" in update:
            await self._handle_callback(update["callback_query"])
            return
        if "message" in update:
            await self._handle_message(update["message"])

    async def _handle_message(self, msg: dict[str, Any]) -> None:
        chat = msg.get("chat") or {}
        chat_id = int(chat.get("id", 0))
        chat_type = str(chat.get("type") or "private")
        sender = msg.get("from") or {}
        user_id = int(sender.get("id", 0)) if sender.get("id") is not None else None
        sender_name = (
            " ".join(x for x in [sender.get("first_name"), sender.get("last_name")] if x).strip()
            or str(sender.get("username") or "Семья")
        )
        text = str(msg.get("text") or "").strip()

        # 1. Фото чека
        if msg.get("photo"):
            binding = self.db.get_telegram_binding(chat_id)
            if not binding:
                if chat_type == "private":
                    await self._send_not_invited(chat_id, user_id)
                return
            await self._handle_receipt_photo(binding, msg, sender_name)
            return

        if not text:
            return

        # Убираем @BotUsername из команд в группах: /start@MyFamilyBot -> /start
        cmd_word = text.split()[0]
        if cmd_word.startswith("/") and "@" in cmd_word:
            base_cmd, target_bot = cmd_word.split("@", 1)
            if self.bot_username and target_bot.lower() != self.bot_username.lower():
                return
            text = base_cmd + text[len(cmd_word) :]

        lower = text.lower()

        # 2. Админские команды (работают всегда для TELEGRAM_ADMIN_IDS)
        if self._is_admin(user_id):
            if lower in ("/admin", "/help_admin"):
                await self._cmd_admin_help(chat_id)
                return
            if lower.startswith("/invite"):
                await self._cmd_admin_invite(chat_id, text)
                return
            if lower == "/families":
                await self._cmd_admin_families(chat_id)
                return
            if lower.startswith("/revoke"):
                await self._cmd_admin_toggle_family(chat_id, text, active=False)
                return
            if lower.startswith("/restore"):
                await self._cmd_admin_toggle_family(chat_id, text, active=True)
                return
            if lower == "/bind_home":
                hh = self.db.bind_telegram_chat(chat_id, "home", user_name=sender_name)
                if hh:
                    await self._send_welcome_bound(chat_id, hh, is_new=False)
                return
            if lower == "/alice_home":
                code_info = self.db.create_alice_link_code("home")
                await self._tg(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": (
                            f"🎙️ Код привязки Яндекс Станции к основной семье «{code_info['household_name']}»:\n\n"
                            f"👉 {code_info['code']}\n\n"
                            f"Скажите Алисе: «Алиса, запусти {self.settings.alice_skill_name}», а затем: «код {code_info['code']}»."
                        ),
                    },
                )
                return

        # 3. Команда /start [CODE] или /join [CODE]
        if lower.startswith("/start") or lower.startswith("/join"):
            parts = text.split(maxsplit=1)
            code = parts[1].strip() if len(parts) > 1 else ""
            if code:
                hh, status = self.db.redeem_telegram_invite(code, chat_id=chat_id, user_name=sender_name)
                if hh:
                    await self._send_welcome_bound(chat_id, hh, is_new=(status == "created"))
                else:
                    await self._tg("sendMessage", {"chat_id": chat_id, "text": f"❌ {status}"})
                return

            if lower.startswith("/join"):
                await self._tg(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": (
                            "🔑 Укажите код приглашения после команды, например:\n"
                            "/join JOIN-A1B2\n"
                            "или просто отправьте код сообщением."
                        ),
                    },
                )
                return

            binding = self.db.get_telegram_binding(chat_id)
            if binding:
                hh = self.db.get_household(binding["household_id"])
                if hh:
                    await self._send_welcome_bound(chat_id, hh, is_new=False)
                    return

            await self._send_not_invited(chat_id, user_id)
            return

        # 4. Проверяем привязку чата к семье
        binding = self.db.get_telegram_binding(chat_id)
        if not binding:
            if chat_type == "private":
                # Может быть пользователь прислал сам код FAM-XXXXXX или JOIN-XXXX без /start
                if re.match(r"^(FAM|JOIN)-[A-Z0-9]{4,8}$", text.upper()):
                    hh, status = self.db.redeem_telegram_invite(text, chat_id=chat_id, user_name=sender_name)
                    if hh:
                        await self._send_welcome_bound(chat_id, hh, is_new=(status == "created"))
                        return
                    await self._tg("sendMessage", {"chat_id": chat_id, "text": f"❌ {status}"})
                    return
                await self._send_not_invited(chat_id, user_id)
            return

        hh_id = str(binding["household_id"])

        # 5. Если ждём ввод цены для выбранной позиции
        if binding.get("pending_item_id") is not None:
            m_price = _PRICE_NUM_RE.match(text)
            if m_price:
                price_val = float(m_price.group(1).replace(",", "."))
                item_id = int(binding["pending_item_id"])
                item = self.db.get_item(item_id, household_id=hh_id)
                if item:
                    self.db.update_item(
                        item_id,
                        checked=True,
                        price=price_val,
                        learn_catalog=False,
                        event_source="telegram",
                    )
                await self._delete_message_quiet(chat_id, binding.get("prompt_message_id"))
                await self._delete_message_quiet(chat_id, msg.get("message_id"))
                self.db.update_telegram_binding_state(chat_id, prompt_message_id=None, pending_item_id=None)
                await self.notify_household(hh_id)
                return

        # 6. Кнопки и команды привязанного пользователя
        if lower in ("/list", "📋 список", "список"):
            await self._sync_chat_live_list(binding, force_new=True)
            return

        if lower in ("/new", "➕ новый список", "новый список"):
            new_lst, _ = self.db.create_list(close_previous=True, carry_over_unchecked=False, household_id=hh_id)
            await self._tg("sendMessage", {"chat_id": chat_id, "text": f"✨ Открыт новый список «{new_lst['title']}»."})
            await self.notify_household(hh_id, force_new=True)
            return

        if lower in ("/stats", "📊 расходы", "расходы"):
            await self._send_stats(chat_id, hh_id)
            return

        if lower in ("/family", "👨‍👩‍👧 добавить в семью", "добавить в семью"):
            join_info = self.db.create_join_household_code(hh_id, created_by=sender_name)
            link = self._deep_link(join_info["code"])
            await self._tg(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": (
                        f"👨‍👩‍👧 Приглашение в семью «{join_info['household_name']}» (действует 30 минут):\n\n"
                        f"1) Чтобы подключить мужа/жену лично — перешлите эту ссылку:\n{link}\n\n"
                        f"2) Чтобы подключить общий семейный чат — добавьте @{self.bot_username} в группу и напишите там:\n"
                        f"/join {join_info['code']}"
                    ),
                },
            )
            return

        if lower in ("/alice", "🎙️ подключить алису", "подключить алису"):
            code_info = self.db.create_alice_link_code(hh_id)
            await self._tg(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": (
                        f"🎙️ Привязка Яндекс Станции к семье «{code_info['household_name']}»:\n\n"
                        f"Ваш код (действует 15 минут): {code_info['code']}\n\n"
                        f"1) Скажите на вашей Станции:\n"
                        f"«Алиса, запусти {self.settings.alice_skill_name}»\n"
                        f"2) Продиктуйте:\n"
                        f"«код {code_info['code']}»\n\n"
                        "После этого все голосовые покупки попадут строго в ваш семейный список!"
                    ),
                },
            )
            return

        if lower in ("📱 открыть приложение", "/app"):
            url = self.webapp_url(binding["webapp_token"])
            if url:
                await self._tg(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": "Нажмите кнопку ниже, чтобы открыть витрину вашей семьи:",
                        "reply_markup": {
                            "inline_keyboard": [
                                [
                                    {"text": "📱 Открыть приложение", "web_app": {"url": url}}
                                    if chat_id > 0
                                    else {"text": "🌐 Открыть витрину семьи", "url": url}
                                ]
                            ]
                        },
                    },
                )
            else:
                await self._tg("sendMessage", {"chat_id": chat_id, "text": "Внешний адрес приложения пока не настроен."})
            return

        # 7. В группах добавляем по /add <товары>, в личке — любой обычный текст
        item_text = ""
        if lower.startswith("/add"):
            item_text = text[4:].strip()
        elif chat_type == "private" and not text.startswith("/"):
            item_text = text

        if not item_text:
            return

        parsed, used_ai = await self.parser.parse(item_text)
        if parsed.intent == "remove" and parsed.items:
            removed: list[str] = []
            for p_it in parsed.items:
                for m in self.db.find_matching_items(p_it.name, only_unchecked=False, household_id=hh_id):
                    self.db.delete_item(m["id"])
                    removed.append(m["name"])
            if removed:
                await self._tg("sendMessage", {"chat_id": chat_id, "text": f"🗑️ Убрал: {', '.join(removed)}"})
                await self.notify_household(hh_id)
            else:
                await self._tg("sendMessage", {"chat_id": chat_id, "text": "Не нашёл такие позиции в списке."})
            return

        if parsed.intent == "clear_checked":
            cnt = self.db.clear_checked(household_id=hh_id)
            await self._tg("sendMessage", {"chat_id": chat_id, "text": f"🧹 Очищено купленных: {cnt}"})
            if cnt > 0:
                await self.notify_household(hh_id)
            return

        items_to_add = parsed.items
        started_new = False
        added_names: list[str] = []
        if not items_to_add:
            item, action = self.db.add_item(
                name=item_text,
                added_by=sender_name,
                source="telegram",
                household_id=hh_id,
            )
            if action == "created_new_list":
                started_new = True
            added_names.append(item["name"])
        else:
            for p_it in items_to_add:
                item, action = self.db.add_item(
                    name=p_it.name,
                    quantity=p_it.quantity,
                    unit=p_it.unit,
                    category=p_it.category,
                    note=p_it.note,
                    added_by=sender_name,
                    source="telegram",
                    explicit_qty=p_it.explicit_qty,
                    explicit_unit=p_it.explicit_unit,
                    explicit_category=used_ai,
                    household_id=hh_id,
                )
                if action == "created_new_list":
                    started_new = True
                added_names.append(item["name"])

        await self._tg("sendMessage", {"chat_id": chat_id, "text": f"➕ Добавлено: {', '.join(added_names)}"})
        await self.notify_household(hh_id, force_new=started_new)

    # --- Callback-кнопки ---

    async def _handle_callback(self, cb: dict[str, Any]) -> None:
        cb_id = str(cb.get("id") or "")
        data = str(cb.get("data") or "").strip()
        msg = cb.get("message") or {}
        chat = msg.get("chat") or {}
        chat_id = int(chat.get("id", 0))
        binding = self.db.get_telegram_binding(chat_id)

        async def _answer(text: str = "") -> None:
            try:
                await self._tg("answerCallbackQuery", {"callback_query_id": cb_id, "text": text})
            except Exception:
                pass

        if not binding:
            await _answer("Чат не привязан к семье")
            return

        hh_id = str(binding["household_id"])

        if data.startswith("t:"):
            try:
                item_id = int(data.split(":", 1)[1])
            except ValueError:
                await _answer()
                return
            item = self.db.get_item(item_id, household_id=hh_id)
            if not item:
                await _answer("Позиция уже удалена")
                await self.notify_household(hh_id)
                return

            if item["checked"]:
                self.db.update_item(item_id, checked=False, learn_catalog=False, event_source="telegram")
                await _answer(f"Вернул в список: {item['name']}")
                await self.notify_household(hh_id)
                return

            # Запрашиваем цену перед переносом в купленное
            await self._delete_message_quiet(chat_id, binding.get("prompt_message_id"))
            qty_part = format_qty(item["quantity"], item["unit"])
            prompt_text = (
                f"💰 {item['name']} ({qty_part}) — сколько стоило?\n"
                "Напишите сумму цифрой (например: 1450) или нажмите кнопку:"
            )
            kb: list[list[dict[str, Any]]] = []
            lp = item.get("last_price")
            if lp is not None:
                lp_str = format_money(lp, self.settings.currency)
                kb.append([{"text": f"✅ {lp_str} (как раньше)", "callback_data": f"p:{item_id}:{lp}"}])
            kb.append(
                [
                    {"text": "⏭️ Без цены", "callback_data": f"p:{item_id}:none"},
                    {"text": "❌ Отмена", "callback_data": "pc"},
                ]
            )
            sent = await self._tg(
                "sendMessage",
                {"chat_id": chat_id, "text": prompt_text, "reply_markup": {"inline_keyboard": kb}},
            )
            self.db.update_telegram_binding_state(
                chat_id,
                prompt_message_id=int(sent["message_id"]) if sent and sent.get("message_id") else None,
                pending_item_id=item_id,
            )
            await _answer()
            return

        if data.startswith("p:"):
            parts = data.split(":")
            if len(parts) == 3:
                try:
                    item_id = int(parts[1])
                except ValueError:
                    await _answer()
                    return
                raw_val = parts[2]
                price_val = None if raw_val == "none" else float(raw_val)
                item = self.db.get_item(item_id, household_id=hh_id)
                if item:
                    self.db.update_item(
                        item_id,
                        checked=True,
                        price=price_val,
                        learn_catalog=False,
                        event_source="telegram",
                    )
                    await _answer(f"✅ Куплено: {item['name']}")
                else:
                    await _answer()
            await self._delete_message_quiet(chat_id, binding.get("prompt_message_id"))
            self.db.update_telegram_binding_state(chat_id, prompt_message_id=None, pending_item_id=None)
            await self.notify_household(hh_id)
            return

        if data == "pc":
            await self._delete_message_quiet(chat_id, binding.get("prompt_message_id"))
            self.db.update_telegram_binding_state(chat_id, prompt_message_id=None, pending_item_id=None)
            await _answer("Отменено")
            return

        if data == "clear_checked":
            removed = self.db.clear_checked(household_id=hh_id)
            await _answer(f"Убрано купленных: {removed}")
            await self.notify_household(hh_id)
            return

        if data == "new_list":
            new_lst, _ = self.db.create_list(close_previous=True, carry_over_unchecked=False, household_id=hh_id)
            await _answer(f"Новый список: {new_lst['title']}")
            await self.notify_household(hh_id, force_new=True)
            return

        if data == "rc_ok":
            pending = self._pending_receipts.pop(chat_id, None)
            if not pending:
                await _answer("Чек уже применён или устарел")
                return
            matched_cnt = 0
            added_cnt = 0
            target_list_id = int(pending["list_id"])
            store = str(pending.get("store") or "Магазин")
            actor = str(pending.get("actor") or "Чек")
            for line in pending.get("items") or []:
                mid = line.get("matched_item_id")
                if mid:
                    ex = self.db.get_item(int(mid), household_id=hh_id)
                    if ex and not ex["checked"]:
                        self.db.update_item(
                            int(mid),
                            quantity=line["quantity"],
                            unit=line["unit"],
                            price=line["price"],
                            checked=True,
                            learn_catalog=False,
                            event_source="receipt",
                            store=store,
                            is_packaged=bool(line.get("is_packaged", True)),
                        )
                        matched_cnt += 1
                        continue
                self.db.add_receipt_extra_item(
                    list_id=target_list_id,
                    name=line["clean_name"],
                    quantity=line["quantity"],
                    unit=line["unit"],
                    category=line["category"],
                    price=line["price"],
                    store=store,
                    added_by=actor,
                    is_packaged=bool(line.get("is_packaged", True)),
                )
                added_cnt += 1
            await _answer("Чек сохранён!")
            await self._tg(
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": msg.get("message_id"),
                    "text": f"✅ Чек ({store}) применён! Отмечено из списка: {matched_cnt}, добавлено в историю: {added_cnt}.",
                },
            )
            await self.notify_household(hh_id)
            return

        if data == "rc_no":
            self._pending_receipts.pop(chat_id, None)
            await _answer("Отменено")
            await self._tg(
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": msg.get("message_id"),
                    "text": "❌ Применение чека отменено.",
                },
            )
            return

        await _answer()

    # --- Фото чеков ---

    async def _handle_receipt_photo(self, binding: dict[str, Any], msg: dict[str, Any], actor: str) -> None:
        chat_id = int(binding["chat_id"])
        hh_id = str(binding["household_id"])
        status_msg = await self._tg("sendMessage", {"chat_id": chat_id, "text": "🧾 Распознаю чек, секунду..."})
        try:
            photos = msg.get("photo") or []
            best = photos[-1]
            file_info = await self._tg("getFile", {"file_id": best["file_id"]})
            file_path = str((file_info or {}).get("file_path") or "")
            if not file_path or not self._client:
                raise RuntimeError("Не удалось получить файл от Telegram")
            dl = await self._client.get(f"https://api.telegram.org/file/bot{self._token}/{file_path}")
            dl.raise_for_status()
            b64 = base64.b64encode(dl.content).decode("ascii")
            result = await self.ai_service.scan_receipt(
                image_base64=b64,
                mime_type="image/jpeg",
                household_id=hh_id,
            )
            items = result.get("items") or []
            if not items:
                await self._tg("sendMessage", {"chat_id": chat_id, "text": "Не удалось найти товары на фото. Попробуйте сфотографировать чек ближе и ровнее."})
                return

            result["actor"] = actor
            self._pending_receipts[chat_id] = result
            lines = [
                f"🧾 Чек: {result['store']} · Итого: {format_money(result['receipt_total'], self.settings.currency)}",
                f"Найдено позиций: {len(items)}",
                "",
            ]
            for it in items[:15]:
                mark = "🔗" if it.get("matched_item_id") else "➕"
                lines.append(
                    f"{mark} {it['clean_name']} ({format_qty(it['quantity'], it['unit'])}) — {format_money(it['price'], self.settings.currency)}"
                )
            if len(items) > 15:
                lines.append(f"… и ещё {len(items) - 15} поз.")

            kb = {
                "inline_keyboard": [
                    [
                        {"text": "✅ Применить чек", "callback_data": "rc_ok"},
                        {"text": "❌ Отмена", "callback_data": "rc_no"},
                    ]
                ]
            }
            if status_msg and status_msg.get("message_id"):
                await self._tg(
                    "editMessageText",
                    {
                        "chat_id": chat_id,
                        "message_id": int(status_msg["message_id"]),
                        "text": "\n".join(lines),
                        "reply_markup": kb,
                    },
                )
            else:
                await self._tg("sendMessage", {"chat_id": chat_id, "text": "\n".join(lines), "reply_markup": kb})
        except Exception as exc:
            logger.warning("Receipt OCR via Telegram failed: %s", exc)
            await self._tg("sendMessage", {"chat_id": chat_id, "text": f"❌ Не удалось разобрать чек: {exc}"})

    # --- Приветствия, статистика, админка ---

    async def _send_welcome_bound(self, chat_id: int, hh: dict[str, Any], *, is_new: bool) -> None:
        title = f"🎉 Добро пожаловать в семейный список «{hh['name']}»!" if is_new else f"👋 Семья «{hh['name']}» на связи!"
        body = (
            f"{title}\n\n"
            "Что вы умеете прямо здесь:\n"
            "• Пишите покупки прямо в чат (например: «молоко 2л, хлеб, сыр 300 г»)\n"
            "• Отмечайте купленное кнопками под списком и указывайте цену\n"
            "• Присылайте фото чека — бот сам занесёт все цены\n"
            "• Нажмите «📱 Открыть приложение» — там рецепты, праздничное меню, выгодные цены Алматы и история расходов\n"
            "• Нажмите «👨‍👩‍👧 Добавить в семью», чтобы подключить мужа/жену или общий чат\n"
            "• Нажмите «🎙️ Подключить Алису», чтобы привязать вашу Яндекс Станцию"
        )
        kb = self._build_reply_keyboard(chat_id, hh["webapp_token"])
        payload: dict[str, Any] = {"chat_id": chat_id, "text": body}
        if kb:
            payload["reply_markup"] = kb
        await self._tg("sendMessage", payload)
        binding = self.db.get_telegram_binding(chat_id)
        if binding:
            await self._sync_chat_live_list(binding, force_new=True)

    async def _send_not_invited(self, chat_id: int, user_id: int | None) -> None:
        if self._is_admin(user_id):
            await self._cmd_admin_help(chat_id)
            return
        await self._tg(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": (
                    "👋 Это закрытый семейный помощник покупок «Купить пожрать».\n\n"
                    "Доступ открывается только по приглашению. Попросите ссылку-приглашение у администратора и перейдите по ней."
                ),
            },
        )

    async def _send_stats(self, chat_id: int, hh_id: str) -> None:
        stats = self.db.get_history_stats(days=30, household_id=hh_id)
        total_spent = format_money(stats.get("total_spent") or 0, self.settings.currency)
        lines = [
            "📊 Расходы семьи за 30 дней:",
            f"• Потрачено: {total_spent}",
            f"• Куплено позиций: {stats.get('total_purchases', 0)} (с ценой: {stats.get('priced_purchases', 0)})",
        ]
        by_cat = stats.get("by_category") or []
        if by_cat:
            lines.append("")
            lines.append("Топ отделов:")
            for c in by_cat[:5]:
                if float(c.get("total_spent") or 0) > 0:
                    lines.append(f"• {c['category']}: {format_money(c['total_spent'], self.settings.currency)} ({c['count']} шт)")
        await self._tg("sendMessage", {"chat_id": chat_id, "text": "\n".join(lines)})

    async def _cmd_admin_help(self, chat_id: int) -> None:
        await self._tg(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": (
                    "🛠️ Панель администратора «Купить пожрать»:\n\n"
                    "• /invite <Название семьи> — создать одноразовую ссылку-приглашение (например: /invite Мама)\n"
                    "• /families — список всех подключённых семей, устройств и ссылок\n"
                    "• /revoke <id> — отключить доступ семье\n"
                    "• /restore <id> — вернуть доступ семье\n"
                    "• /bind_home — привязать этот чат к вашему основному списку «Мой дом»\n"
                    "• /alice_home — получить 4-значный код для привязки доп. Станции к «Мой дом»"
                ),
            },
        )

    async def _cmd_admin_invite(self, chat_id: int, text: str) -> None:
        parts = text.split(maxsplit=1)
        hh_name = parts[1].strip() if len(parts) > 1 else ""
        if not hh_name:
            await self._tg(
                "sendMessage",
                {"chat_id": chat_id, "text": "Укажите название семьи, например:\n/invite Мама\n/invite Семья брата"},
            )
            return
        inv = self.db.create_new_household_invite(hh_name, created_by="admin")
        link = self._deep_link(inv["code"])
        await self._tg(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": (
                    f"✅ Приглашение для семьи «{inv['household_name']}» готово (действует 72 часа)!\n\n"
                    f"Перешлите родственникам это сообщение:\n"
                    f"——————————\n"
                    f"Привет! Дарю доступ к нашему умному списку покупок 🛒\n"
                    f"Нажмите на ссылку и кнопку «Запустить»:\n"
                    f"{link}\n"
                    f"(или введите код: {inv['code']})\n"
                    f"——————————\n\n"
                    "🎙️ Если они захотят диктовать покупки через свою Яндекс Станцию — "
                    "добавьте их Яндекс-почту в настройках навыка в Яндекс Диалогах (раздел «Тестирование» / доступ), "
                    "а в боте они сами нажмут «Подключить Алису» и продиктуют 4-значный код."
                ),
            },
        )

    async def _cmd_admin_families(self, chat_id: int) -> None:
        families = self.db.list_households()
        lines = ["🏠 Подключённые семьи:", ""]
        for f in families:
            status = "🟢" if f["active"] else "🔴"
            lines.append(
                f"{status} {f['name']} (`{f['id']}`)\n"
                f"   TG чатов: {f['telegram_chats']} · Алис: {f['alice_devices']} · В списке: {f['unchecked_count']}"
            )
            url = self.webapp_url(f["webapp_token"])
            if url:
                lines.append(f"   WebApp: {url}")
        await self._tg("sendMessage", {"chat_id": chat_id, "text": "\n".join(lines)})

    async def _cmd_admin_toggle_family(self, chat_id: int, text: str, *, active: bool) -> None:
        parts = text.split(maxsplit=1)
        target_id = parts[1].strip() if len(parts) > 1 else ""
        if not target_id:
            await self._tg("sendMessage", {"chat_id": chat_id, "text": "Укажите ID семьи из /families, например: /revoke hh_ab12cd34"})
            return
        ok = self.db.restore_household(target_id) if active else self.db.revoke_household(target_id)
        if not ok:
            await self._tg("sendMessage", {"chat_id": chat_id, "text": f"Не удалось изменить статус для `{target_id}` (основную семью home отключить нельзя)."})
            return
        verb = "восстановлен" if active else "отключён"
        await self._tg("sendMessage", {"chat_id": chat_id, "text": f"✅ Доступ для семьи `{target_id}` {verb}."})
