from __future__ import annotations

import logging
import re
from typing import Any, Callable

from .config import Settings
from .db import ShoppingDB
from .formatter import format_alice_list_speech, format_item_voice
from .parser import HybridParser

logger = logging.getLogger(__name__)

_EXPLICIT_LINK_RE = re.compile(
    r"(?:код|привяж\w*|привяз\w*|подключ\w*|активир\w*|сем\w*)[\s:,-]*(?:(\d)\s*(\d)\s*(\d)\s*(\d))\b",
    re.IGNORECASE,
)
_BARE_DIGITS_RE = re.compile(r"^[\s.,!?:;-]*(\d)\s*(\d)\s*(\d)\s*(\d)[\s.,!?:;-]*$")


def _extract_alice_link_code(text: str, *, allow_bare: bool) -> tuple[str | None, bool]:
    """Возвращает (4-значный код, явная_команда_привязки)."""
    s = (text or "").strip()
    if not s:
        return None, False
    m = _EXPLICIT_LINK_RE.search(s)
    if m:
        return "".join(m.groups()), True
    if allow_bare:
        m2 = _BARE_DIGITS_RE.match(s)
        if m2:
            return "".join(m2.groups()), True
    return None, False


def _alice_response(
    text: str,
    *,
    end_session: bool = False,
    tts: str | None = None,
    buttons: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    resp: dict[str, Any] = {
        "text": text,
        "tts": tts if tts is not None else text,
        "end_session": end_session,
    }
    if buttons:
        resp["buttons"] = buttons
    return {
        "version": "1.0",
        "response": resp,
    }


class AliceDialogHandler:
    """Обработчик протокола Яндекс Диалогов для навыка «Купить пожрать» (с поддержкой мульти-семьи)."""

    def __init__(
        self,
        db: ShoppingDB,
        parser: HybridParser,
        settings: Settings,
        on_change: Callable[..., None] | None = None,
        on_session_end: Callable[..., None] | None = None,
        ai_service: Any | None = None,
    ) -> None:
        self.db = db
        self.parser = parser
        self.settings = settings
        self.on_change = on_change
        self.on_session_end = on_session_end
        self.ai_service = ai_service

    def _notify_change(
        self,
        *,
        household_id: str = "home",
        end_session: bool = False,
        force_new_telegram: bool = False,
    ) -> None:
        if self.on_change:
            try:
                if end_session:
                    self.on_change(
                        household_id=household_id,
                        immediate_telegram=True,
                        force_new_telegram=force_new_telegram,
                    )
                else:
                    # Пока пользователь диктует в диалоге — держим дебаунс 12 с,
                    # а при слове «всё/хватит» сразу сбросим через _notify_session_end().
                    self.on_change(
                        household_id=household_id,
                        debounce_seconds=12.0,
                        force_new_telegram=force_new_telegram,
                    )
            except TypeError:
                try:
                    if end_session:
                        self.on_change(immediate_telegram=True, force_new_telegram=force_new_telegram)
                    else:
                        self.on_change(debounce_seconds=12.0, force_new_telegram=force_new_telegram)
                except TypeError:
                    self.on_change()
            except Exception as exc:
                logger.warning("on_change callback failed: %s", exc)

    def _notify_session_end(self, *, household_id: str = "home") -> None:
        if self.on_session_end:
            try:
                self.on_session_end(household_id=household_id)
            except TypeError:
                self.on_session_end()
            except Exception as exc:
                logger.warning("on_session_end callback failed: %s", exc)

    def _resolve_alice_household(
        self,
        session: dict[str, Any],
        command: str,
        original: str,
    ) -> tuple[str | None, dict[str, Any] | None]:
        """Определяет household_id по Яндекс-аккаунту или обрабатывает 4-значный код привязки."""
        user_obj = session.get("user") or {}
        app_obj = session.get("application") or {}
        yandex_user_id = str(user_obj.get("user_id") or app_obj.get("application_id") or "").strip()

        # В unit-тестах или если Яндекс не прислал ID — работаем с основной семьёй 'home'
        if not yandex_user_id:
            return "home", None

        existing = self.db.get_alice_household(yandex_user_id)

        # Проверяем, не продиктовал ли пользователь 4-значный код привязки Станции
        code, explicit_link = _extract_alice_link_code(command or original, allow_bare=(existing is None))
        if code and explicit_link:
            linked_hh, err = self.db.redeem_alice_link_code(code, yandex_user_id)
            if linked_hh:
                return None, _alice_response(
                    f"Готово! Ваша Алиса привязана к семье «{linked_hh['name']}». Что добавить в список покупок?",
                    end_session=False,
                )
            return None, _alice_response(err, end_session=False)

        if existing is not None:
            if not existing.get("active", True):
                return None, _alice_response(
                    "Доступ для вашей семьи приостановлен администратором.",
                    end_session=True,
                )
            return str(existing["id"]), None

        # Если для основной семьи 'home' ещё ни одна Станция не привязана —
        # автоматически привязываем первого владельца (бесшовный апгрейд v2 -> v3).
        if not self.db.has_any_alice_binding("home"):
            self.db.bind_alice_user(yandex_user_id, "home", label="Мой дом")
            logger.info("Auto-bound first Yandex user_id=%s... to household 'home'", yandex_user_id[:12])
            return "home", None

        return None, _alice_response(
            "Привет! Чтобы привязать вашу Яндекс Станцию к семейному списку, "
            "откройте Telegram-бота, нажмите «Подключить Алису» и продиктуйте мне четырёхзначный код.",
            end_session=False,
        )

    async def handle(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = payload.get("request") or {}
        session = payload.get("session") or {}
        skill_id = str(session.get("skill_id") or "")

        # Опциональная проверка ID навыка
        if self.settings.alice_skill_id and skill_id and skill_id != self.settings.alice_skill_id:
            logger.warning("Rejected request from unexpected skill_id=%s", skill_id)
            return _alice_response("Доступ запрещён.", end_session=True)

        command = str(request.get("command") or "").strip()
        original = str(request.get("original_utterance") or "").strip()
        is_new = bool(session.get("new", False))

        # Проверка здоровья (ping) от серверов Яндекса
        if command.lower() == "ping" or original.lower() == "ping":
            return _alice_response("pong", end_session=True)

        household_id, early_response = self._resolve_alice_household(session, command, original)
        if early_response is not None:
            return early_response
        assert household_id is not None

        # Пустой вход в навык ("Алиса, запусти Купить пожрать")
        if is_new and not command:
            unchecked_count = len(self.db.list_items(include_checked=False, household_id=household_id))
            hint = (
                f"Сейчас в списке {unchecked_count}. Что добавить или прочитать?"
                if unchecked_count > 0
                else "Список пока пуст. Диктуйте, что купить!"
            )
            return _alice_response(
                f"Слушаю! {hint}",
                end_session=False,
                buttons=[
                    {"title": "Что в списке?", "hide": True},
                    {"title": "Очисти купленное", "hide": True},
                ],
            )

        one_shot = is_new and bool(command)
        end_after = one_shot and self.settings.alice_end_session_on_one_shot

        parsed, used_ai = await self.parser.parse(command or original)
        logger.info(
            "Alice [hh=%s] cmd=%r -> intent=%s items=%d (ai=%s, one_shot=%s)",
            household_id,
            command,
            parsed.intent,
            len(parsed.items),
            used_ai,
            one_shot,
        )

        if parsed.intent == "exit":
            self._notify_session_end(household_id=household_id)
            return _alice_response("Хорошо, список сохранён!", end_session=True)

        if parsed.intent == "help":
            return _alice_response(
                "Диктуйте товары, например: «хлеб, два литра молока и полкило фарша». "
                "Можно спросить «что в списке», сказать «убери хлеб», «поставь молока 2 литра» или «очисти купленное».",
                end_session=False,
            )

        if parsed.intent == "calories":
            q = (parsed.query_text or "").strip()
            if not q:
                return _alice_response("Назовите продукт, для которого подсказать калорийность.", end_session=False)
            if self.ai_service is None:
                return _alice_response("Поиск калорийности пока не подключён.", end_session=end_after)
            try:
                info = await self.ai_service.lookup_nutrition(q, timeout=1.9, household_id=household_id)
                speech = (
                    f"{info['product']}: примерно {info['kcal_100g']} ккал на 100 грамм. "
                    f"Белки {info['protein_100g']} г, жиры {info['fat_100g']} г, углеводы {info['carbs_100g']} г."
                )
                return _alice_response(speech, end_session=end_after)
            except Exception as exc:
                logger.warning("Alice calories lookup failed for %r: %s", q, exc)
                return _alice_response(f"Не успела посчитать калорийность для {q}, попробуйте ещё раз.", end_session=end_after)

        if parsed.intent == "new_list":
            new_lst, _ = self.db.create_list(
                title=parsed.list_title,
                close_previous=True,
                carry_over_unchecked=False,
                household_id=household_id,
            )
            self._notify_change(household_id=household_id, end_session=True, force_new_telegram=True)
            tail = "" if end_after else " Что добавить?"
            return _alice_response(
                f"Открыла новый список «{new_lst['title']}»! Старый убрала в архив.{tail}",
                end_session=end_after,
            )

        if parsed.intent == "list":
            items = self.db.list_items(include_checked=False, household_id=household_id)
            speech = format_alice_list_speech(items, category_filter=parsed.category_filter)
            return _alice_response(speech, end_session=end_after)

        if parsed.intent == "clear_checked":
            removed = self.db.clear_checked(household_id=household_id)
            if removed > 0:
                self._notify_change(household_id=household_id, end_session=end_after)
                return _alice_response(f"Убрала купленное ({removed}).", end_session=end_after)
            return _alice_response("Купленных позиций нет.", end_session=end_after)

        if parsed.intent == "clear_all":
            removed = self.db.clear_all(household_id=household_id)
            if removed > 0:
                self._notify_change(household_id=household_id, end_session=end_after)
                return _alice_response(f"Список очищен (удалено {removed}).", end_session=end_after)
            return _alice_response("Список и так пуст.", end_session=end_after)

        if parsed.intent == "remove":
            if not parsed.items:
                return _alice_response("Не расслышала, что именно убрать.", end_session=False)
            removed_names: list[str] = []
            not_found: list[str] = []
            for p_item in parsed.items:
                matches = self.db.find_matching_items(p_item.name, only_unchecked=False, household_id=household_id)
                if matches:
                    for m in matches:
                        self.db.delete_item(m["id"])
                        removed_names.append(m["name"])
                else:
                    not_found.append(p_item.name)
            if removed_names:
                self._notify_change(household_id=household_id, end_session=end_after)
                msg = f"Убрала: {', '.join(removed_names)}."
                if not_found:
                    msg += f" Не нашла: {', '.join(not_found)}."
                return _alice_response(msg, end_session=end_after)
            return _alice_response(f"Не нашла в списке: {', '.join(not_found)}.", end_session=end_after)

        if parsed.intent == "check":
            if not parsed.items:
                return _alice_response("Что именно отметить купленным?", end_session=False)
            checked_names: list[str] = []
            for p_item in parsed.items:
                matches = self.db.find_matching_items(p_item.name, only_unchecked=True, household_id=household_id)
                for m in matches:
                    self.db.update_item(m["id"], checked=True, learn_catalog=False, event_source="alice")
                    checked_names.append(m["name"])
            if checked_names:
                self._notify_change(household_id=household_id, end_session=end_after)
                return _alice_response(f"Отметила купленным: {', '.join(checked_names)}.", end_session=end_after)
            return _alice_response("Не нашла таких позиций среди некупленных.", end_session=end_after)

        if parsed.intent == "update":
            if not parsed.items:
                return _alice_response("Скажите, какой товар и на что поменять.", end_session=False)
            updated_spoken: list[str] = []
            for p_item in parsed.items:
                matches = self.db.find_matching_items(p_item.name, only_unchecked=True, household_id=household_id)
                if matches:
                    target = matches[0]
                    upd = self.db.update_item(
                        target["id"],
                        quantity=p_item.quantity if p_item.explicit_qty else None,
                        unit=p_item.unit if p_item.explicit_unit else None,
                        note=p_item.note if p_item.note else None,
                    )
                    if upd:
                        updated_spoken.append(format_item_voice(upd))
                else:
                    added, _ = self.db.add_item(
                        name=p_item.name,
                        quantity=p_item.quantity,
                        unit=p_item.unit,
                        category=p_item.category,
                        note=p_item.note,
                        added_by="Алиса",
                        source="alice",
                        explicit_qty=p_item.explicit_qty,
                        explicit_unit=p_item.explicit_unit,
                        explicit_category=used_ai,
                        household_id=household_id,
                    )
                    updated_spoken.append(format_item_voice(added))
            if updated_spoken:
                self._notify_change(household_id=household_id, end_session=end_after)
                tail = "" if end_after else " Ещё что-нибудь?"
                return _alice_response(f"Обновила: {', '.join(updated_spoken)}.{tail}", end_session=end_after)
            return _alice_response("Не получилось обновить позицию.", end_session=end_after)

        # Default: add
        if not parsed.items:
            return _alice_response("Не разобрала товары. Повторите, что купить?", end_session=False)

        added_phrases: list[str] = []
        merged_phrases: list[str] = []
        started_new_list = False
        for p_item in parsed.items:
            item, action = self.db.add_item(
                name=p_item.name,
                quantity=p_item.quantity,
                unit=p_item.unit,
                category=p_item.category,
                note=p_item.note,
                added_by="Алиса",
                source="alice",
                explicit_qty=p_item.explicit_qty,
                explicit_unit=p_item.explicit_unit,
                explicit_category=used_ai,
                household_id=household_id,
            )
            if action == "created_new_list":
                started_new_list = True
            spoken = format_item_voice(item)
            if action == "merged":
                merged_phrases.append(spoken)
            else:
                added_phrases.append(spoken)

        self._notify_change(household_id=household_id, end_session=end_after, force_new_telegram=started_new_list)

        reply_parts: list[str] = []
        if started_new_list:
            reply_parts.append("Открыла новый список.")
        if added_phrases:
            reply_parts.append(f"Добавила: {', '.join(added_phrases)}.")
        if merged_phrases:
            reply_parts.append(f"Увеличила: {', '.join(merged_phrases)}.")
        if not end_after:
            reply_parts.append("Что-нибудь ещё?")

        return _alice_response(" ".join(reply_parts), end_session=end_after)
