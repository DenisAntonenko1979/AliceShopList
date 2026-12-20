from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Паттерны веса/объёма в названии или заметке (например: "930 мл", "0.9л", "180 г", "1,5 кг", "10 шт")
_PACK_RE = re.compile(
    r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(кг|г|гр|мл|л|шт|дес)(?![а-яa-zё%])",
    re.IGNORECASE,
)

# Известные «хитрые» урезанные фасовки (шринкфляция) относительно стандартных 1 кг/л, 500 г/мл, 200 г, 100 г
_SHRINK_RULES: list[tuple[str, float, float, str]] = [
    ("l", 0.78, 0.97, "меньше 1 л"),
    ("l", 0.40, 0.48, "меньше 0.5 л"),
    ("kg", 0.78, 0.96, "меньше 1 кг"),
    ("kg", 0.40, 0.48, "меньше 500 г"),
    ("kg", 0.16, 0.195, "меньше 200 г"),
    ("kg", 0.075, 0.095, "меньше 100 г"),
]

# Базовые подсказки для быстрого автоопределения товаров заводской фасовки (без рыночного развеса)
_PACKAGED_HINTS = (
    "молоко", "кефир", "йогурт", "сметан", "творог", "сливк", "масло", "майонез",
    "кетчуп", "соус", "кофе", "чай", "сок", "кола", "вода", "напиток", "пиво",
    "макарон", "спагетти", "гречк", "рис ", "овсян", "мука", "сахар", "соль",
    "хлопья", "шоколад", "печенье", "конфет", "чипсы", "сухарик", "сырок",
    "колбас", "сосиск", "ветчин", "прошутто", "бекон", "пельмен", "вареник",
    "консерв", "горошек", "кукуруз", "тушенк", "шпрот", "паштет", "икра",
    "порошок", "шампунь", "мыло", "бумага", "салфетк", "подгузник", "паста",
    "fairy", "domestos", "ariel", "tide", "persil", "простоквашино", "домик в деревне",
    "масло сливочное", "масло подсолнечное", "оливковое масло",
)

_MARKET_LOOSE_HINTS = (
    "картофел", "картошк", "лук", "морков", "помидор", "томат", "огурц", "огурец",
    "яблок", "банан", "мандарин", "апельсин", "груш", "виноград", "арбуз", "дыня",
    "капуст", "свекл", "перец болгар", "зелень", "укроп", "петрушк", "кинз",
    "чеснок", "лимон", "лайм", "авокадо", "говядин", "свинин", "баранин", "фарш",
    "курица", "филе курин", "рыба свеж", "базар", "рынок",
)


@dataclass(slots=True)
class NormalizedUnitPrice:
    base_kind: str        # "kg" | "l" | "pcs"
    base_label: str       # "₸/кг" | "₸/л" | "₸/шт"
    total_base_qty: float
    unit_price: float     # цена за 1 кг / 1 л / 1 шт
    pack_desc: str        # например "930 мл" или "0.9 кг"
    shrinkflation_note: str | None = None


def guess_is_packaged(name: str, unit: str = "шт", note: str = "") -> bool:
    """Консервативная эвристика: True для очевидной заводской упаковки, False для базара/развеса."""
    text = f"{name} {note}".lower().replace("ё", "е")
    if any(m in text for m in _MARKET_LOOSE_HINTS):
        return False
    if unit in ("уп", "пач", "бут", "бан", "бух"):
        return True
    if _PACK_RE.search(text) and any(u in text for u in ("мл", " г", "гр", "0.9", "0.8", "0.45")):
        return True
    return any(p in text for p in _PACKAGED_HINTS)


def _to_base(val: float, unit_raw: str) -> tuple[str, float, str] | None:
    u = unit_raw.strip().lower().replace(".", "")
    if val <= 0:
        return None
    if u in ("кг", "kg"):
        return "kg", val, f"{val:g} кг"
    if u in ("г", "гр", "g"):
        return "kg", val / 1000.0, f"{int(val) if val.is_integer() else val:g} г"
    if u in ("л", "l"):
        return "l", val, f"{val:g} л"
    if u in ("мл", "ml"):
        return "l", val / 1000.0, f"{int(val) if val.is_integer() else val:g} мл"
    if u in ("дес",):
        return "pcs", val * 10.0, f"{int(val * 10)} шт"
    if u in ("шт", "pcs"):
        return "pcs", val, f"{val:g} шт"
    return None


def detect_shrinkflation(base_kind: str, single_pack_base_qty: float, pack_desc: str) -> str | None:
    if single_pack_base_qty <= 0:
        return None
    for kind, lo, hi, hint in _SHRINK_RULES:
        if base_kind == kind and lo <= single_pack_base_qty <= hi:
            return f"⚠️ Урезанная фасовка: {pack_desc} ({hint})"
    return None


def compute_unit_price(
    *,
    price: float | None,
    quantity: float,
    unit: str,
    name: str = "",
    note: str = "",
    currency: str = "₸",
) -> NormalizedUnitPrice | None:
    """Рассчитывает честную цену за 1 кг / 1 л / 1 шт с учётом веса/объёма из названия/заметки."""
    if price is None or float(price) <= 0:
        return None
    qty = float(quantity or 1.0)
    if qty <= 0:
        qty = 1.0

    u = (unit or "шт").strip().lower()
    text = f"{name} {note}".strip()

    # 1. Если количество уже задано в весе или объёме (кг/г/л/мл)
    if u in ("кг", "г", "гр", "л", "мл"):
        conv = _to_base(qty, u)
        assert conv is not None
        base_kind, total_base, pack_desc = conv
        shrink = detect_shrinkflation(base_kind, total_base, pack_desc)
        unit_price = round(float(price) / total_base, 1)
        label = f"{currency}/кг" if base_kind == "kg" else f"{currency}/л"
        return NormalizedUnitPrice(
            base_kind=base_kind,
            base_label=label,
            total_base_qty=round(total_base, 4),
            unit_price=int(unit_price) if unit_price.is_integer() else unit_price,
            pack_desc=pack_desc,
            shrinkflation_note=shrink,
        )

    # 2. Если количество в штуках/упаковках/пачках/бутылках/банках — ищем фасовку в названии/заметке
    matches = _PACK_RE.findall(text)
    chosen_pack: tuple[str, float, str] | None = None
    for num_str, u_str in matches:
        num = float(num_str.replace(",", "."))
        conv = _to_base(num, u_str)
        if not conv:
            continue
        # Приоритет массе/объёму над штуками
        if conv[0] in ("kg", "l"):
            chosen_pack = conv
            break
        if chosen_pack is None:
            chosen_pack = conv

    if chosen_pack is not None:
        base_kind, single_base, pack_desc = chosen_pack
        total_base = single_base * qty
        shrink = detect_shrinkflation(base_kind, single_base, pack_desc)
        unit_price = round(float(price) / total_base, 1)
        label = (
            f"{currency}/кг"
            if base_kind == "kg"
            else (f"{currency}/л" if base_kind == "l" else f"{currency}/шт")
        )
        return NormalizedUnitPrice(
            base_kind=base_kind,
            base_label=label,
            total_base_qty=round(total_base, 4),
            unit_price=int(unit_price) if unit_price.is_integer() else unit_price,
            pack_desc=pack_desc if qty == 1 else f"{int(qty) if qty.is_integer() else qty:g} × {pack_desc}",
            shrinkflation_note=shrink,
        )

    # 3. Иначе считаем цену за 1 условную упаковку/штуку
    unit_price = round(float(price) / qty, 1)
    return NormalizedUnitPrice(
        base_kind="pcs",
        base_label=f"{currency}/шт",
        total_base_qty=round(qty, 3),
        unit_price=int(unit_price) if unit_price.is_integer() else unit_price,
        pack_desc=f"{int(qty) if qty.is_integer() else qty:g} {u or 'шт'}",
        shrinkflation_note=None,
    )


def compute_offer_unit_price(
    *,
    price: float | None,
    pack_size_text: str,
    product_title: str = "",
    currency: str = "₸",
) -> dict[str, Any]:
    """Считает цену за 1 кг/л/шт для онлайн-предложения (Magnum / Kaspi / Arbuz / Small)."""
    res = compute_unit_price(
        price=price,
        quantity=1.0,
        unit="шт",
        name=f"{pack_size_text} {product_title}".strip(),
        currency=currency,
    )
    if not res:
        return {
            "unit_price": None,
            "base_kind": "pcs",
            "base_label": f"{currency}/шт",
            "shrinkflation_note": None,
        }
    return {
        "unit_price": res.unit_price,
        "base_kind": res.base_kind,
        "base_label": res.base_label,
        "shrinkflation_note": res.shrinkflation_note,
    }
