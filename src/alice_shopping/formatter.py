from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .categories import CATEGORIES, category_meta


def format_qty(quantity: int | float, unit: str) -> str:
    q = float(quantity)
    q_str = str(int(q)) if q.is_integer() else f"{q:g}"
    return f"{q_str} {unit}".strip()


def format_item_short(item: dict[str, Any]) -> str:
    qty_part = format_qty(item["quantity"], item["unit"])
    note = (item.get("note") or "").strip()
    if note:
        return f"{item['name']} — {qty_part} ({note})"
    return f"{item['name']} — {qty_part}"


def format_item_voice(item: dict[str, Any]) -> str:
    """Естественное произношение позиции для Алисы."""
    unit_spoken = {
        "шт": "шт.",
        "кг": "кг",
        "г": "г",
        "л": "л",
        "мл": "мл",
        "уп": "уп.",
        "пач": "пач.",
        "бут": "бут.",
        "бан": "бан.",
        "бух": "бух.",
        "пуч": "пуч.",
        "дес": "дес.",
    }.get(item["unit"], item["unit"])

    qty = float(item["quantity"])
    # Если просто 1 шт и нет заметки — звучит естественнее без "1 шт."
    if qty == 1.0 and item["unit"] == "шт" and not item.get("note"):
        return item["name"]
    q_str = str(int(qty)) if qty.is_integer() else f"{qty:g}"
    base = f"{item['name']} {q_str} {unit_spoken}"
    if item.get("note"):
        base += f", {item['note']}"
    return base


def format_money(val: int | float | None, currency: str = "₸") -> str:
    if val is None:
        return ""
    f = float(val)
    if f.is_integer():
        return f"{int(f):,}".replace(",", " ") + f" {currency}"
    return f"{f:,.2f}".replace(",", " ") + f" {currency}"


def format_telegram_message(
    items: list[dict[str, Any]],
    tz_name: str = "Asia/Almaty",
    currency: str = "₸",
    list_title: str = "Список покупок",
) -> str:
    """Форматирует единый «живой» пост для Telegram (plain text, без риска сломать Markdown)."""
    try:
        now_local = datetime.now(ZoneInfo(tz_name)).strftime("%d.%m %H:%M")
    except Exception:
        now_local = datetime.now().strftime("%d.%m %H:%M")

    unchecked = [it for it in items if not it["checked"]]
    checked = [it for it in items if it["checked"]]

    if not unchecked and checked:
        checked_sum = sum(float(it["price"]) for it in checked if it.get("price") is not None)
        sum_note = f" · {format_money(checked_sum, currency)}" if checked_sum > 0 else ""
        lines: list[str] = [f"🎉 {list_title} — всё куплено!{sum_note}"]
    else:
        lines = [f"🛒 {list_title} ({len(unchecked)} к покупке)"]

    if not unchecked and not checked:
        lines.append("")
        lines.append("Список пуст — всё куплено ✨")
        lines.append(f"\nОбновлено: {now_local}")
        return "\n".join(lines)

    if unchecked:
        by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in unchecked:
            by_cat[it["category"]].append(it)

        for cat in CATEGORIES:
            cat_items = by_cat.get(cat.id)
            if not cat_items:
                continue
            lines.append("")
            lines.append(f"{cat.emoji} {cat.name}:")
            for it in cat_items:
                qty_part = format_qty(it["quantity"], it["unit"])
                note = f" ({it['note']})" if it.get("note") else ""
                lines.append(f"⬜ {it['name']} — {qty_part}{note}")

    if checked:
        checked_sum = sum(float(it["price"]) for it in checked if it.get("price") is not None)
        sum_suffix = f" · {format_money(checked_sum, currency)}" if checked_sum > 0 else ""
        lines.append("")
        lines.append(f"✅ Куплено ({len(checked)}{sum_suffix}):")
        for it in checked:
            qty_part = format_qty(it["quantity"], it["unit"])
            price_part = f" · {format_money(it['price'], currency)}" if it.get("price") is not None else ""
            lines.append(f"• {it['name']} — {qty_part}{price_part}")

    lines.append("")
    lines.append(f"🕒 Обновлено: {now_local}")
    return "\n".join(lines)


def _clean_btn_label(text: str, max_len: int = 24) -> str:
    """Очищает подпись кнопки от запятых и двоеточий (разделителей HA telegram_bot)."""
    cleaned = text.replace(",", " ").replace(":", " ").replace("\n", " ").strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def format_telegram_keyboard(items: list[dict[str, Any]], max_buttons: int = 40) -> list[str]:
    """Строит inline-клавиатуру для HA telegram_bot (по 2 кнопки в ряд).

    Формат HA: ["⬜ Пельмени · 1 пач:/shop_toggle 1, ⬜ Вино · 200 г:/shop_toggle 2", ...]
    """
    unchecked = [it for it in items if not it["checked"]]
    checked = [it for it in items if it["checked"]]

    buttons: list[str] = []
    for it in unchecked[:max_buttons]:
        qty = format_qty(it["quantity"], it["unit"])
        label = _clean_btn_label(f"⬜ {it['name']} · {qty}", max_len=26)
        buttons.append(f"{label}:/shop_toggle {it['id']}")

    remaining = max(0, max_buttons - len(buttons))
    for it in checked[:remaining]:
        label = _clean_btn_label(f"✅ {it['name']}", max_len=24)
        buttons.append(f"{label}:/shop_toggle {it['id']}")

    rows: list[str] = []
    for i in range(0, len(buttons), 2):
        rows.append(", ".join(buttons[i : i + 2]))

    if checked and not unchecked:
        rows.append("➕ Завершить и новый список:/shop_new_list")
    elif checked:
        rows.append(f"🧹 Очистить купленное ({len(checked)}):/shop_clear_checked")

    return rows


def format_price_prompt(item: dict[str, Any], currency: str = "₸") -> dict[str, Any]:
    """Сообщение-запрос цены в Telegram перед переносом товара в «Куплено»."""
    qty_part = format_qty(item["quantity"], item["unit"])
    text = (
        f"💰 {item['name']} ({qty_part}) — сколько стоило?\n"
        f"Напишите сумму цифрой (например: 2450) или выберите кнопку:"
    )
    rows: list[str] = []
    lp = item.get("last_price")
    if lp is not None:
        lp_str = format_money(lp, currency)
        rows.append(f"✅ {lp_str} (как раньше):/shop_price {item['id']} {lp}")
    rows.append(f"⏭️ Без цены:/shop_price {item['id']} none, ❌ Отмена:/shop_price_cancel")
    return {"text": text, "inline_keyboard": rows}


def content_hash(items: list[dict[str, Any]]) -> str:
    """Хеш содержимого списка (без времени) для защиты от пустых перезаписей в Telegram."""
    payload = "|".join(
        f"{it['id']}:{it['name']}:{it['quantity']}:{it['unit']}:{it['category']}:{it['note']}:{it.get('price')}:{int(it['checked'])}"
        for it in items
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def format_alice_list_speech(items: list[dict[str, Any]], category_filter: str | None = None) -> str:
    unchecked = [it for it in items if not it["checked"]]
    if category_filter:
        unchecked = [it for it in unchecked if it["category"] == category_filter]
        cat = category_meta(category_filter)
        if not unchecked:
            return f"В отделе «{cat.name}» сейчас ничего нет."
        parts = [format_item_voice(it) for it in unchecked[:15]]
        extra = f" И ещё {len(unchecked) - 15}." if len(unchecked) > 15 else ""
        return f"В отделе «{cat.name}»: {', '.join(parts)}.{extra}"

    if not unchecked:
        return "Список покупок сейчас пуст."

    parts = [format_item_voice(it) for it in unchecked[:15]]
    extra = f" И ещё {len(unchecked) - 15} позиций в Home Assistant." if len(unchecked) > 15 else ""
    return f"В списке {len(unchecked)}: {', '.join(parts)}.{extra}"
