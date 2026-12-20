from __future__ import annotations

import asyncio
import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from .categories import CATEGORIES, VALID_UNITS, guess_category, normalize_category
from .config import Settings

logger = logging.getLogger(__name__)


class ParsedItem(BaseModel):
    name: str = Field(description="Название товара в именительном падеже (например: 'Молоко', 'Хлеб', 'Яблоки').")
    quantity: float = Field(default=1.0, description="Количество (число > 0).")
    unit: str = Field(default="шт", description=f"Единица измерения: одно из {', '.join(VALID_UNITS)}.")
    category: str = Field(
        default="other",
        description="Код отдела магазина: " + ", ".join(c.id for c in CATEGORIES),
    )
    note: str = Field(default="", description="Детали/бренд/жирность (например: '3.2%', 'бородинский', 'спелые').")
    explicit_qty: bool = Field(default=False, description="Указал ли пользователь количество явно.")
    explicit_unit: bool = Field(default=False, description="Указал ли пользователь единицу явно.")


class ParsedCommand(BaseModel):
    intent: Literal[
        "add",
        "remove",
        "check",
        "update",
        "list",
        "new_list",
        "calories",
        "clear_checked",
        "clear_all",
        "help",
        "exit",
    ] = Field(description="Тип действия пользователя.")
    items: list[ParsedItem] = Field(default_factory=list, description="Список товаров для действия.")
    category_filter: str | None = Field(
        default=None,
        description="Если пользователь спросил про конкретный отдел (например 'что в молочке'), код отдела.",
    )
    list_title: str | None = Field(
        default=None,
        description="Название нового списка, если пользователь попросил создать/начать новый список (например 'Аптека', 'Базар').",
    )
    query_text: str | None = Field(
        default=None,
        description="Название продукта/блюда, если пользователь спросил калорийность.",
    )


# Частые родительные/винительные формы -> именительный падеж для локального парсера
_GENITIVE_MAP: dict[str, str] = {
    "хлеба": "Хлеб",
    "батона": "Батон",
    "молока": "Молоко",
    "кефира": "Кефир",
    "творога": "Творог",
    "сметаны": "Сметана",
    "сметану": "Сметана",
    "сыра": "Сыр",
    "масла": "Масло",
    "сливок": "Сливки",
    "йогурта": "Йогурт",
    "яиц": "Яйца",
    "яйца": "Яйца",
    "фарша": "Фарш",
    "мяса": "Мясо",
    "курицы": "Курица",
    "курицу": "Курица",
    "говядины": "Говядина",
    "говядину": "Говядина",
    "свинины": "Свинина",
    "свинину": "Свинина",
    "индейки": "Индейка",
    "рыбы": "Рыба",
    "рыбу": "Рыба",
    "колбасы": "Колбаса",
    "колбасу": "Колбаса",
    "сосисок": "Сосиски",
    "яблок": "Яблоки",
    "бананов": "Бананы",
    "апельсинов": "Апельсины",
    "мандаринов": "Мандарины",
    "лимонов": "Лимоны",
    "груш": "Груши",
    "огурцов": "Огурцы",
    "помидоров": "Помидоры",
    "помидор": "Помидоры",
    "томатов": "Томаты",
    "картошки": "Картошка",
    "картошку": "Картошка",
    "картофеля": "Картофель",
    "лука": "Лук",
    "моркови": "Морковь",
    "морковки": "Морковка",
    "морковку": "Морковка",
    "капусты": "Капуста",
    "капусту": "Капуста",
    "чеснока": "Чеснок",
    "зелени": "Зелень",
    "укропа": "Укроп",
    "петрушки": "Петрушка",
    "кинзы": "Кинза",
    "сахара": "Сахар",
    "соли": "Соль",
    "муки": "Мука",
    "муку": "Мука",
    "риса": "Рис",
    "гречки": "Гречка",
    "гречку": "Гречка",
    "макарон": "Макароны",
    "воды": "Вода",
    "воду": "Вода",
    "сока": "Сок",
    "чая": "Чай",
    "чаю": "Чай",
    "кофе": "Кофе",
    "шоколада": "Шоколад",
    "печенья": "Печенье",
    "конфет": "Конфеты",
    "пельменей": "Пельмени",
    "туалетной бумаги": "Туалетная бумага",
    "туалетную бумагу": "Туалетная бумага",
    "бумажных полотенец": "Бумажные полотенца",
    "салфеток": "Салфетки",
    "корма": "Корм",
}

_NUMBER_WORDS: dict[str, float] = {
    "один": 1.0,
    "одна": 1.0,
    "одно": 1.0,
    "одну": 1.0,
    "два": 2.0,
    "две": 2.0,
    "пару": 2.0,
    "пара": 2.0,
    "три": 3.0,
    "четыре": 4.0,
    "пять": 5.0,
    "шесть": 6.0,
    "семь": 7.0,
    "восемь": 8.0,
    "девять": 9.0,
    "десять": 10.0,
    "полтора": 1.5,
    "полторы": 1.5,
    "полторашку": 1.5,
    "пол": 0.5,
    "половину": 0.5,
    "половина": 0.5,
}

_UNIT_ALIASES: dict[str, str] = {
    "кг": "кг",
    "кило": "кг",
    "килограмм": "кг",
    "килограмма": "кг",
    "килограммов": "кг",
    "г": "г",
    "гр": "г",
    "грамм": "г",
    "грамма": "г",
    "граммов": "г",
    "л": "л",
    "литр": "л",
    "литра": "л",
    "литров": "л",
    "мл": "мл",
    "миллилитр": "мл",
    "миллилитра": "мл",
    "миллилитров": "мл",
    "шт": "шт",
    "штука": "шт",
    "штуки": "шт",
    "штук": "шт",
    "штуку": "шт",
    "уп": "уп",
    "упаковка": "уп",
    "упаковки": "уп",
    "упаковок": "уп",
    "упаковку": "уп",
    "пач": "пач",
    "пачка": "пач",
    "пачки": "пач",
    "пачек": "пач",
    "пачку": "пач",
    "бут": "бут",
    "бутылка": "бут",
    "бутылки": "бут",
    "бутылок": "бут",
    "бутылку": "бут",
    "бан": "бан",
    "банка": "бан",
    "банки": "бан",
    "банок": "бан",
    "банку": "бан",
    "бух": "бух",
    "буханка": "бух",
    "буханки": "бух",
    "буханок": "бух",
    "буханку": "бух",
    "булка": "бух",
    "булку": "бух",
    "пуч": "пуч",
    "пучок": "пуч",
    "пучка": "пуч",
    "пучков": "пуч",
    "дес": "дес",
    "десяток": "дес",
    "десятка": "дес",
    "десятков": "дес",
}

_UNIT_PATTERN = "|".join(sorted((re.escape(k) for k in _UNIT_ALIASES), key=len, reverse=True))
_NUM_WORD_PATTERN = "|".join(sorted((re.escape(k) for k in _NUMBER_WORDS), key=len, reverse=True))


def _normalize_single_name(raw_name: str) -> str:
    s = re.sub(r"\s+", " ", raw_name).strip(" ,.;:-")
    low = s.lower().replace("ё", "е")
    if low in _GENITIVE_MAP:
        return _GENITIVE_MAP[low]
    # Если первое слово в словаре падежей (например "молока 3.2%")
    parts = s.split()
    if parts:
        first_low = parts[0].lower().replace("ё", "е")
        if first_low in _GENITIVE_MAP:
            rest = " ".join(parts[1:])
            return f"{_GENITIVE_MAP[first_low]} {rest}".strip()
    return (s[0].upper() + s[1:]) if s else ""


def _parse_single_item(chunk: str) -> ParsedItem | None:
    text = re.sub(r"\s+", " ", chunk).strip(" ,.;:-")
    if not text:
        return None

    qty = 1.0
    unit = "шт"
    explicit_qty = False
    explicit_unit = False

    # Особые составные слова: "полкило", "полкилограмма", "поллитра", "пол-литра"
    m_half_kg = re.search(r"\bпол-?кило(?:грамма?)?\b", text, flags=re.IGNORECASE)
    if m_half_kg:
        qty = 500.0
        unit = "г"
        explicit_qty = True
        explicit_unit = True
        text = (text[: m_half_kg.start()] + " " + text[m_half_kg.end() :]).strip()
    else:
        m_half_l = re.search(r"\bпол-?литра?\b", text, flags=re.IGNORECASE)
        if m_half_l:
            qty = 500.0
            unit = "мл"
            explicit_qty = True
            explicit_unit = True
            text = (text[: m_half_l.start()] + " " + text[m_half_l.end() :]).strip()

    # Число + единица (например "2 литра", "300 г", "1.5 кг", "две пачки")
    if not explicit_qty:
        m_num_unit = re.search(
            rf"(?<!\S)(\d+(?:[.,]\d+)?|{_NUM_WORD_PATTERN})\s+({_UNIT_PATTERN})(?!\w)",
            text,
            flags=re.IGNORECASE,
        )
        if m_num_unit:
            raw_num = m_num_unit.group(1).lower().replace(",", ".")
            qty = _NUMBER_WORDS.get(raw_num, float(raw_num) if raw_num.replace(".", "", 1).isdigit() else 1.0)
            unit = _UNIT_ALIASES[m_num_unit.group(2).lower()]
            explicit_qty = True
            explicit_unit = True
            text = (text[: m_num_unit.start()] + " " + text[m_num_unit.end() :]).strip()

    # Слитное число + единица ("300г", "2л", "1.5кг")
    if not explicit_qty:
        m_glued = re.search(
            rf"(?<!\S)(\d+(?:[.,]\d+)?)({_UNIT_PATTERN})(?!\w)",
            text,
            flags=re.IGNORECASE,
        )
        if m_glued:
            qty = float(m_glued.group(1).replace(",", "."))
            unit = _UNIT_ALIASES[m_glued.group(2).lower()]
            explicit_qty = True
            explicit_unit = True
            text = (text[: m_glued.start()] + " " + text[m_glued.end() :]).strip()

    # Одиночная единица без числа ("килограмм яблок", "десяток яиц", "пучок укропа", "пачку масла")
    if not explicit_unit:
        m_unit_only = re.search(rf"(?<!\S)({_UNIT_PATTERN})(?!\w)", text, flags=re.IGNORECASE)
        if m_unit_only:
            unit = _UNIT_ALIASES[m_unit_only.group(1).lower()]
            explicit_unit = True
            explicit_qty = True
            if unit == "дес":
                qty = 10.0
                unit = "шт"
            else:
                qty = 1.0
            text = (text[: m_unit_only.start()] + " " + text[m_unit_only.end() :]).strip()

    # Одиночное число в начале или конце ("3 банана", "два хлеба", "яблоки 5") — не трогаем проценты вроде "3.2%"
    if not explicit_qty:
        m_lead_num = re.match(
            rf"^(\d+(?:[.,]\d+)?|{_NUM_WORD_PATTERN})(?!\s*%)\s+(.+)$",
            text,
            flags=re.IGNORECASE,
        )
        if m_lead_num:
            raw_num = m_lead_num.group(1).lower().replace(",", ".")
            qty = _NUMBER_WORDS.get(raw_num, float(raw_num) if raw_num.replace(".", "", 1).isdigit() else 1.0)
            explicit_qty = True
            text = m_lead_num.group(2).strip()
        else:
            m_tail_num = re.match(
                rf"^(.+?)\s+(\d+(?:[.,]\d+)?|{_NUM_WORD_PATTERN})(?!\s*%)$",
                text,
                flags=re.IGNORECASE,
            )
            if m_tail_num:
                raw_num = m_tail_num.group(2).lower().replace(",", ".")
                qty = _NUMBER_WORDS.get(raw_num, float(raw_num) if raw_num.replace(".", "", 1).isdigit() else 1.0)
                explicit_qty = True
                text = m_tail_num.group(1).strip()

    # Вытащим жирность / проценты в заметку, если есть ("молоко 3.2%")
    note = ""
    m_pct = re.search(r"\b(\d+(?:[.,]\d+)?\s*%)", text)
    if m_pct:
        note = m_pct.group(1).replace(" ", "")
        text = (text[: m_pct.start()] + " " + text[m_pct.end() :]).strip()

    # Убираем висячие предлоги "на", "по"
    text = re.sub(r"^(?:еще|ещё|также|плюс|на|по)\s+", "", text, flags=re.IGNORECASE).strip()
    name = _normalize_single_name(text)
    if not name:
        return None

    return ParsedItem(
        name=name,
        quantity=qty,
        unit=unit,
        category=guess_category(name),
        note=note,
        explicit_qty=explicit_qty,
        explicit_unit=explicit_unit,
    )


def _split_items_text(raw: str) -> list[str]:
    # Разделяем по запятой, точке с запятой, переносу строки и союзам " и ", " а также ", " плюс "
    parts = re.split(
        r"(?:[,;\n]+|\s+(?:а\s+также|плюс|и\s+ещ[её]|и)\s+)",
        raw.strip(),
        flags=re.IGNORECASE,
    )
    return [p.strip() for p in parts if p.strip()]


def parse_local(raw_text: str) -> ParsedCommand:
    """Мгновенный локальный разбор русской фразы (работает за <1 мс офлайн)."""
    text = re.sub(r"\s+", " ", (raw_text or "").strip())
    low = text.lower().replace("ё", "е").strip(" .,!?")

    if not low:
        return ParsedCommand(intent="help")

    # Выход
    if re.fullmatch(
        r"(хватит|стоп|выход|выйти|все|всё|спасибо|пока|закрой|закройся|достаточно|конец|отбой|ничего|нет)",
        low,
    ):
        return ParsedCommand(intent="exit")

    # Помощь
    if re.fullmatch(r"(помощь|справка|что ты умеешь|как пользоваться|команды)", low):
        return ParsedCommand(intent="help")

    # Калорийность ("сколько калорий в прошутто", "калорийность оливье")
    m_kcal = re.match(
        r"^(?:сколько\s+калор\w+\s+(?:в|во|у)\s+|калорийност\w*\s+|кбжу\s+)(.+)$",
        low,
    )
    if m_kcal:
        q = m_kcal.group(1).strip(" ?.,!")
        if q:
            return ParsedCommand(intent="calories", query_text=q)

    # Очистка / Новый список
    m_new = re.match(
        r"^(?:начни|начать|создай|создать|открой|открыть|сделай|сделать)?\s*новый\s+список(?:\s+покупок)?(?:\s+(.+))?$",
        low,
    )
    if m_new:
        raw_title = (m_new.group(1) or "").strip()
        return ParsedCommand(
            intent="new_list",
            list_title=(raw_title[0].upper() + raw_title[1:]) if raw_title else None,
        )

    if re.search(r"(очист|удал)\w*\s+(весь\s+)?список|удали\s+все|очисти\s+все", low):
        return ParsedCommand(intent="clear_all")
    if re.search(r"(очист|удал|убер)\w*\s+куплен", low):
        return ParsedCommand(intent="clear_checked")

    # Прочитать список
    if re.search(
        r"^(что\s+(там\s+)?(в\s+списке|надо\s+купить|нужно\s+купить|купить)|прочитай(\s+список)?|покажи(\s+список)?|список(\s+покупок)?|назови\s+список|озвучь\s+список)",
        low,
    ):
        cat_filter = None
        for cat in CATEGORIES:
            if any(word in low for word in cat.name.lower().split() if len(word) >= 4):
                cat_filter = cat.id
                break
        return ParsedCommand(intent="list", category_filter=cat_filter)

    # Удалить позиции
    m_rem = re.match(
        r"^(?:удали|убери|вычеркни|убрать|удалить|вычеркнуть)(?:\s+из\s+списка(?:\s+покупок)?)?\s+(.+)$",
        low,
    )
    if m_rem:
        body = m_rem.group(1)
        items = [it for chunk in _split_items_text(body) if (it := _parse_single_item(chunk))]
        return ParsedCommand(intent="remove", items=items)

    # Отметить купленным
    m_chk = re.match(
        r"^(?:купил|купила|купили|взял|взяла|взяли|отметь|отметить)(?:\s+как\s+купленн\w+)?\s+(.+)$",
        low,
    )
    if m_chk:
        body = m_chk.group(1)
        items = [it for chunk in _split_items_text(body) if (it := _parse_single_item(chunk))]
        return ParsedCommand(intent="check", items=items)

    # Изменить количество/детали ("исправь молоко на 2 литра", "поставь яблок 3 кг")
    m_upd = re.match(
        r"^(?:исправь|поменяй|измени|поставь|сделай|замени)\s+(.+)$",
        low,
    )
    if m_upd:
        body = re.sub(r"\s+на\s+", " ", m_upd.group(1))
        items = [it for chunk in _split_items_text(body) if (it := _parse_single_item(chunk))]
        return ParsedCommand(intent="update", items=items)

    # Добавление (убираем вводные слова вроде "алиса", "добавь в список покупок", "купи", "запиши")
    body = re.sub(
        r"^(?:(?:слушай\s+)?алиса[\s,]+)?(?:пожалуйста\s+)?(?:добавь|добавить|допиши|запиши|записать|положи|внеси|нужно\s+купить|надо\s+купить|купить|купи|нам\s+нужн\w+|нужн\w+)"
        r"(?:\s+(?:в\s+список(?:\s+покупок)?|туда|еще|ещё|нам|домой))*\s*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()

    if not body:
        return ParsedCommand(intent="help")

    items = [it for chunk in _split_items_text(body) if (it := _parse_single_item(chunk))]
    return ParsedCommand(intent="add", items=items)


_GEMINI_SYSTEM_PROMPT = f"""Ты — парсер команд семейного голосового списка покупок «Купить пожрать».
Твоя задача: преобразовать короткую русскую фразу пользователя в строгий JSON по заданной схеме.

Правила:
1. Все названия товаров приводи к красивому ИМЕНИТЕЛЬНОМУ падежу с заглавной буквы (например: "два литра молока 3.2%" -> name="Молоко", quantity=2, unit="л", note="3.2%").
2. Если в одной фразе несколько товаров ("хлеб, полкило фарша и сыр триста грамм"), раздели их на отдельные элементы массива items.
3. Единицы измерения (unit) — строго из списка: {', '.join(VALID_UNITS)}.
   Примеры: "полкило" -> quantity=500, unit="г"; "пол-литра" -> quantity=500, unit="мл"; "десяток яиц" -> name="Яйца", quantity=10, unit="шт".
4. Категория (category) — строго один из кодов: {', '.join(f'{c.id} ({c.name})' for c in CATEGORIES)}.
5. Ставь explicit_qty=true и explicit_unit=true только если пользователь ЯВНО назвал количество или единицу. Если сказал просто "хлеб" — quantity=1, unit="шт", explicit_qty=false, explicit_unit=false.
6. Если пользователь просит поменять количество/детали существующего товара ("поставь молоко 2 литра", "исправь хлеб на 2") -> intent="update".
7. Если пользователь просит удалить -> intent="remove"; отметил купленным -> intent="check"; спрашивает что в списке -> intent="list"; прощается/заканчивает -> intent="exit".
"""


class HybridParser:
    """Комбинированный парсер: Gemini Flash Lite (с жёстким таймаутом) + мгновенный локальный фолбэк."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        if settings.gemini_api_key:
            try:
                from google import genai

                self._client = genai.Client(api_key=settings.gemini_api_key)
                logger.info("Gemini AI parser enabled (model=%s)", settings.gemini_model)
            except Exception as exc:
                logger.warning("Failed to init Gemini client, using local parser only: %s", exc)

    def _call_gemini_sync(self, text: str) -> ParsedCommand:
        assert self._client is not None
        interaction = self._client.interactions.create(
            model=self.settings.gemini_model,
            system_instruction=_GEMINI_SYSTEM_PROMPT,
            input=text,
            store=False,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": ParsedCommand.model_json_schema(),
            },
        )
        raw_json = interaction.output_text or ""
        parsed = ParsedCommand.model_validate_json(raw_json)
        for item in parsed.items:
            item.category = normalize_category(item.category)
            if item.unit not in VALID_UNITS:
                item.unit = "шт"
            if item.quantity <= 0:
                item.quantity = 1.0
        return parsed

    async def parse(self, text: str, use_ai: bool = True) -> tuple[ParsedCommand, bool]:
        """Возвращает (ParsedCommand, used_ai).

        Для коротких системных команд ('выход', 'помощь', 'что в списке') сразу отвечает локально.
        Для сложных фраз при наличии GEMINI_API_KEY пытается разобрать через Gemini за <= timeout.
        """
        local = parse_local(text)
        if not use_ai or self._client is None:
            return local, False

        # Простые системные команды не требуют похода в LLM
        if local.intent in ("exit", "help", "list", "new_list", "calories", "clear_checked", "clear_all"):
            return local, False

        try:
            ai_result = await asyncio.wait_for(
                asyncio.to_thread(self._call_gemini_sync, text),
                timeout=self.settings.gemini_timeout_seconds,
            )
            if ai_result.intent == "add" and not ai_result.items and local.items:
                return local, False
            return ai_result, True
        except asyncio.TimeoutError:
            logger.warning("Gemini parser timed out after %.1fs, falling back to local parser", self.settings.gemini_timeout_seconds)
            return local, False
        except Exception as exc:
            logger.warning("Gemini parser failed (%s), falling back to local parser", exc)
            return local, False
