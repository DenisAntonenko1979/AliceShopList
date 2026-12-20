from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

from pydantic import BaseModel, Field

from .categories import CATEGORIES, VALID_UNITS, guess_category, normalize_category
from .config import Settings
from .db import ShoppingDB, fuzzy_name_match

logger = logging.getLogger(__name__)


class RecipeIngredient(BaseModel):
    name: str = Field(description="Название ингредиента в именительном падеже (например: 'Картофель', 'Яйца', 'Майонез').")
    quantity: float = Field(default=1.0, description="Количество (> 0).")
    unit: str = Field(default="шт", description=f"Единица измерения строго из: {', '.join(VALID_UNITS)}.")
    category: str = Field(default="other", description="Код отдела: " + ", ".join(c.id for c in CATEGORIES))
    note: str = Field(default="", description="Уточнение (например: 'варёная', '3.2%', 'свежий').")
    pantry_staple: bool = Field(
        default=False,
        description="True для базовых вещей, которые обычно уже есть дома (соль, вода, чёрный перец, растительное масло).",
    )


class GeneratedRecipe(BaseModel):
    title: str = Field(description="Название блюда на русском.")
    description: str = Field(description="Короткое аппетитное описание (1-2 предложения).")
    servings: int = Field(default=4, description="Количество порций.")
    prep_minutes: int = Field(default=35, description="Общее время приготовления в минутах.")
    kcal_per_serving: int = Field(description="Примерная калорийность на 1 порцию (ккал).")
    kcal_per_100g: int = Field(description="Примерная калорийность на 100 г готового блюда (ккал).")
    protein_g: float = Field(description="Белки на 100 г (г).")
    fat_g: float = Field(description="Жиры на 100 г (г).")
    carbs_g: float = Field(description="Углеводы на 100 г (г).")
    estimated_cost: int = Field(description="Ориентировочная стоимость продуктов в тенге (Алматы, супермаркет Magnum).")
    ingredients: list[RecipeIngredient] = Field(description="Список всех ингредиентов.")
    steps: list[str] = Field(description="Пошаговый рецепт (4-7 понятных шагов).")


class HolidayDish(BaseModel):
    course: str = Field(description="Курс: 'Горячее', 'Салат', 'Закуска', 'Напитки' или 'Десерт'.")
    title: str = Field(description="Название блюда.")
    description: str = Field(description="Короткое описание.")
    prep_minutes: int = Field(default=30)
    kcal_per_serving: int = Field(default=300)
    ingredients: list[RecipeIngredient] = Field(description="Ингредиенты конкретно для этого блюда.")
    steps: list[str] = Field(description="Короткие шаги приготовления (3-5 шагов).")


class GeneratedHolidayMenu(BaseModel):
    title: str = Field(description="Название праздничного меню (например: 'Новогодний стол на 6 гостей').")
    summary: str = Field(description="Краткая концепция меню и совет по таймингу готовки.")
    guests: int = Field(default=6)
    estimated_total: int = Field(description="Ориентировочный бюджет на продукты в тенге (Алматы).")
    dishes: list[HolidayDish] = Field(description="Список блюд (обычно 5-7 блюд: горячее, салаты, закуски, напитки/десерт).")
    consolidated_ingredients: list[RecipeIngredient] = Field(
        description="Сводный список ВСЕХ продуктов на всё меню с суммированными количествами (без дублирования яиц, лука и т.д.)."
    )


class NutritionInfo(BaseModel):
    product: str = Field(description="Нормализованное название продукта.")
    kcal_100g: int = Field(description="Примерная калорийность на 100 г (ккал).")
    protein_100g: float = Field(description="Белки на 100 г (г).")
    fat_100g: float = Field(description="Жиры на 100 г (г).")
    carbs_100g: float = Field(description="Углеводы на 100 г (г).")
    note: str = Field(default="", description="Короткая полезная пометка (например: 'зависит от жирности').")


class ReceiptLine(BaseModel):
    receipt_name: str = Field(description="Исходное название строки как напечатано в чеке.")
    clean_name: str = Field(description="Понятное русское название товара в именительном падеже (например: 'Молоко Простоквашино 3.2%').")
    quantity: float = Field(default=1.0, description="Количество или вес (> 0).")
    unit: str = Field(default="шт", description=f"Единица измерения строго из: {', '.join(VALID_UNITS)}.")
    category: str = Field(default="other", description="Код отдела: " + ", ".join(c.id for c in CATEGORIES))
    price: float = Field(description="Итоговая стоимость этой строки в чеке (уже за всё количество, с учётом скидки, в тенге).")
    is_packaged: bool = Field(default=True, description="True если товар в заводской упаковке/фасовке, False если развесной.")


class ReceiptScanResult(BaseModel):
    store: str = Field(default="Магазин", description="Название сети/магазина с чека (например: 'Magnum', 'Small', 'Galmart', 'Kaspi').")
    receipt_date: str = Field(default="", description="Дата на чеке, если видна (например: '19.12.2026').")
    receipt_total: float = Field(default=0.0, description="Общая итоговая сумма по чеку.")
    items: list[ReceiptLine] = Field(default_factory=list, description="Все товарные позиции с чека (без пакетов/скидочных строк-итогов).")


def _normalize_ingredients(ingredients: list[RecipeIngredient]) -> list[dict[str, Any]]:
    out = []
    for ing in ingredients:
        cat = normalize_category(ing.category)
        if cat == "other":
            cat = guess_category(ing.name)
        unit = ing.unit if ing.unit in VALID_UNITS else "шт"
        qty = float(ing.quantity) if ing.quantity > 0 else 1.0
        qty_clean: int | float = int(qty) if qty.is_integer() else round(qty, 2)
        out.append(
            {
                "name": ing.name.strip(),
                "quantity": qty_clean,
                "unit": unit,
                "category": cat,
                "note": ing.note.strip(),
                "pantry_staple": bool(ing.pantry_staple),
            }
        )
    return out


class CulinaryAIService:
    """Gemini-сервис для рецептов, новогоднего меню, КБЖУ и сканирования чеков Magnum/Kaspi."""

    def __init__(self, settings: Settings, db: ShoppingDB) -> None:
        self.settings = settings
        self.db = db
        self._client = None
        self._stats_lock = threading.Lock()
        self._stats: dict[str, Any] = {
            "calls_total": 0,
            "calls_ok": 0,
            "calls_failed": 0,
            "cache_hits": 0,
            "total_latency_ms": 0.0,
            "last_model": None,
            "last_error": None,
        }
        if settings.gemini_api_key:
            try:
                from google import genai

                self._client = genai.Client(api_key=settings.gemini_api_key)
            except Exception as exc:
                logger.warning("CulinaryAIService: failed to init Gemini client: %s", exc)

    def get_stats(self) -> dict[str, Any]:
        with self._stats_lock:
            ok = self._stats["calls_ok"]
            avg_ms = round(self._stats["total_latency_ms"] / ok, 1) if ok > 0 else 0.0
            return {
                "enabled": self._client is not None,
                "calls_total": self._stats["calls_total"],
                "calls_ok": ok,
                "calls_failed": self._stats["calls_failed"],
                "cache_hits": self._stats["cache_hits"],
                "avg_latency_ms": avg_ms,
                "last_model": self._stats["last_model"],
                "last_error": self._stats["last_error"],
            }

    def _ensure_client(self):
        if self._client is None:
            raise RuntimeError("GEMINI_API_KEY не настроен в .env сервиса")
        return self._client

    def _call_single_model_sync(
        self,
        *,
        model: str,
        system_instruction: str,
        input_data: Any,
        schema_cls: type[BaseModel],
    ) -> Any:
        client = self._ensure_client()
        interaction = client.interactions.create(
            model=model,
            system_instruction=system_instruction,
            input=input_data,
            store=False,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema_cls.model_json_schema(),
            },
        )
        return schema_cls.model_validate_json(interaction.output_text or "{}")

    async def _call_structured(
        self,
        *,
        primary_model: str,
        system_instruction: str,
        input_data: Any,
        schema_cls: type[BaseModel],
        per_model_timeout: float = 18.0,
    ) -> Any:
        # Цепочка фолбэков: при 503/таймауте быстро переключаемся на следующую модель
        candidates: list[str] = []
        for m in (primary_model, self.settings.gemini_smart_model, self.settings.gemini_model, "gemini-3.1-flash-lite"):
            if m and m not in candidates:
                candidates.append(m)

        with self._stats_lock:
            self._stats["calls_total"] += 1

        last_err: Exception | None = None
        started = time.perf_counter()
        for m in candidates:
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._call_single_model_sync,
                        model=m,
                        system_instruction=system_instruction,
                        input_data=input_data,
                        schema_cls=schema_cls,
                    ),
                    timeout=per_model_timeout,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                with self._stats_lock:
                    self._stats["calls_ok"] += 1
                    self._stats["total_latency_ms"] += elapsed_ms
                    self._stats["last_model"] = m
                    self._stats["last_error"] = None
                return result
            except Exception as exc:
                last_err = exc
                logger.warning("Gemini model %s failed (%s), switching to next fallback", m, exc)
        assert last_err is not None
        with self._stats_lock:
            self._stats["calls_failed"] += 1
            self._stats["last_error"] = str(last_err)[:240]
        raise last_err

    async def generate_recipe(self, query: str, servings: int = 4) -> dict[str, Any]:
        sys_prompt = (
            "Ты — шеф-повар и семейный нутрициолог из Алматы (Казахстан). "
            "Составь вкусный, реалистичный, проверенный рецепт на русском языке. "
            "Все ингредиенты укажи с точными количествами под заданное число порций и правильными отделами супермаркета. "
            "Пометь pantry_staple=true только для базовых приправ/воды (соль, чёрный перец, вода, обычное растительное масло для жарки). "
            "Укажи честную примерную калорийность (ккал на порцию и на 100 г), БЖУ на 100 г и примерную стоимость продуктов в тенге (цены Magnum Алматы)."
        )
        prompt = f"Блюдо / запрос: {query.strip()}\nКоличество порций: {servings}"
        res: GeneratedRecipe = await self._call_structured(
            primary_model=self.settings.gemini_smart_model,
            system_instruction=sys_prompt,
            input_data=prompt,
            schema_cls=GeneratedRecipe,
        )
        return {
            "title": res.title,
            "description": res.description,
            "servings": res.servings,
            "prep_minutes": res.prep_minutes,
            "kcal_per_serving": res.kcal_per_serving,
            "kcal_per_100g": res.kcal_per_100g,
            "protein_g": round(res.protein_g, 1),
            "fat_g": round(res.fat_g, 1),
            "carbs_g": round(res.carbs_g, 1),
            "estimated_cost": res.estimated_cost,
            "ingredients": _normalize_ingredients(res.ingredients),
            "steps": res.steps,
        }

    async def generate_holiday_menu(
        self,
        *,
        occasion: str = "Новый год",
        guests: int = 6,
        style: str = "Классический праздничный стол",
        wishes: str = "",
    ) -> dict[str, Any]:
        sys_prompt = (
            "Ты — шеф-повар и организатор семейных праздников в Алматы (Казахстан). "
            "Подбери сбалансированное, вкусное праздничное меню (обычно 1-2 горячих, 2-3 салата, 2 закуски, напитки/десерт — всего 6-7 блюд) "
            "с учётом числа гостей и стиля стола. "
            "В поле consolidated_ingredients обязательно СВЕДИ И ПРОСУММИРУЙ все ингредиенты по всем блюдам в единый аккуратный список покупок "
            "(например, если яйца нужны в двух салатах — укажи суммарное количество в одной строке). "
            "Пометь pantry_staple=true для соли/воды/перца. Укажи ориентировочный бюджет в тенге по ценам супермаркетов Алматы (Magnum)."
        )
        prompt = (
            f"Праздник: {occasion}\n"
            f"Количество гостей: {guests}\n"
            f"Стиль стола: {style}\n"
            f"Пожелания/ограничения: {wishes or 'нет особых ограничений'}"
        )
        res: GeneratedHolidayMenu = await self._call_structured(
            primary_model=self.settings.gemini_smart_model,
            system_instruction=sys_prompt,
            input_data=prompt,
            schema_cls=GeneratedHolidayMenu,
            per_model_timeout=25.0,
        )
        dishes_out = []
        for d in res.dishes:
            dishes_out.append(
                {
                    "course": d.course,
                    "title": d.title,
                    "description": d.description,
                    "prep_minutes": d.prep_minutes,
                    "kcal_per_serving": d.kcal_per_serving,
                    "ingredients": _normalize_ingredients(d.ingredients),
                    "steps": d.steps,
                }
            )
        return {
            "title": res.title,
            "summary": res.summary,
            "guests": res.guests,
            "estimated_total": res.estimated_total,
            "dishes": dishes_out,
            "consolidated_ingredients": _normalize_ingredients(res.consolidated_ingredients),
        }

    async def lookup_nutrition(self, product_name: str, timeout: float | None = None) -> dict[str, Any]:
        clean = product_name.strip()
        # 1. Проверяем кеш в item_catalog
        cat = self.db.find_catalog_entry(clean)
        if cat and cat.get("kcal_100g") is not None:
            with self._stats_lock:
                self._stats["cache_hits"] += 1
            return {
                "product": cat["display_name"],
                "kcal_100g": cat["kcal_100g"],
                "protein_100g": cat["protein_100g"] or 0.0,
                "fat_100g": cat["fat_100g"] or 0.0,
                "carbs_100g": cat["carbs_100g"] or 0.0,
                "note": "из локального кеша",
                "cached": True,
            }

        sys_prompt = (
            "Ты — справочник пищевой ценности продуктов. "
            "Верни примерную среднюю калорийность (ккал) и БЖУ (г) на 100 г продукта/блюда в строгом JSON."
        )
        res: NutritionInfo = await self._call_structured(
            primary_model=self.settings.gemini_model,
            system_instruction=sys_prompt,
            input_data=f"Продукт: {clean}",
            schema_cls=NutritionInfo,
            per_model_timeout=timeout or 10.0,
        )

        self.db.save_catalog_nutrition(
            name=clean,
            kcal_100g=res.kcal_100g,
            protein_100g=round(res.protein_100g, 1),
            fat_100g=round(res.fat_100g, 1),
            carbs_100g=round(res.carbs_100g, 1),
        )
        return {
            "product": res.product,
            "kcal_100g": res.kcal_100g,
            "protein_100g": round(res.protein_100g, 1),
            "fat_100g": round(res.fat_100g, 1),
            "carbs_100g": round(res.carbs_100g, 1),
            "note": res.note,
            "cached": False,
        }

    async def scan_receipt(
        self,
        *,
        image_base64: str,
        mime_type: str,
        list_id: int | None = None,
    ) -> dict[str, Any]:
        sys_prompt = (
            "Ты — точный OCR-парсер чеков супермаркетов Казахстана (Magnum, Small, Galmart, Kaspi, Arbuz и др.). "
            "Распознай ВСЕ купленные товары с фотографии/скриншота чека. "
            "Для каждой позиции: "
            "1) раскрой сокращения чека в понятное русское название (например 'МОЛ.ПРОСТОКВ.3.2% 930МЛ' -> 'Молоко Простоквашино 3.2%'), "
            "2) выдели количество и единицу (для весовых товаров типа 0.456 кг укажи quantity=0.456, unit='кг' или в граммах), "
            "3) в поле price укажи ИТОГОВУЮ стоимость именно этой строки чека с учётом скидки (в тенге, числом), "
            "4) определи отдел супермаркета и is_packaged (true для заводской упаковки, false для развесных овощей/мяса). "
            "Не включай строки итогов, НДС, оплаты картой и бонусов в items. Если пакет-майка стоит копейки — можешь пропустить или отнести в household."
        )
        input_blocks = [
            {"type": "text", "text": "Разбери этот чек в структурированный JSON."},
            {"type": "image", "data": image_base64, "mime_type": mime_type or "image/jpeg"},
        ]
        res: ReceiptScanResult = await self._call_structured(
            primary_model=self.settings.gemini_smart_model,
            system_instruction=sys_prompt,
            input_data=input_blocks,
            schema_cls=ReceiptScanResult,
            per_model_timeout=25.0,
        )

        # Сопоставляем строки чека с некупленными товарами текущего активного списка
        active_list = self.db.get_list(list_id) if list_id else self.db.get_active_list()
        if not active_list:
            active_list = self.db.get_active_list()
        unchecked = self.db.list_items(include_checked=False, list_id=active_list["id"])
        used_ids: set[int] = set()

        matched_lines: list[dict[str, Any]] = []
        for line in res.items:
            # Сначала пробуем привязать к существующей канонической карточке продукта
            cat_card = self.db.find_catalog_entry(line.clean_name)
            canonical_name = cat_card["display_name"] if cat_card else line.clean_name
            cat = cat_card["category"] if (cat_card and cat_card["category"] != "other") else normalize_category(line.category)
            if cat == "other":
                cat = guess_category(canonical_name)
            unit = line.unit if line.unit in VALID_UNITS else "шт"
            qty = float(line.quantity) if line.quantity > 0 else 1.0
            qty_clean: int | float = int(qty) if qty.is_integer() else round(qty, 3)
            price_clean: int | float = int(line.price) if float(line.price).is_integer() else round(float(line.price), 2)

            match = None
            for cand in unchecked:
                if cand["id"] in used_ids:
                    continue
                if (
                    fuzzy_name_match(cand["name"], canonical_name)
                    or fuzzy_name_match(canonical_name, cand["name"])
                    or fuzzy_name_match(cand["name"], line.clean_name)
                ):
                    match = cand
                    used_ids.add(cand["id"])
                    break

            matched_lines.append(
                {
                    "receipt_name": line.receipt_name,
                    "clean_name": canonical_name,
                    "quantity": qty_clean,
                    "unit": unit,
                    "category": cat,
                    "price": price_clean,
                    "is_packaged": bool(line.is_packaged),
                    "matched_item_id": match["id"] if match else None,
                    "matched_item_name": match["name"] if match else None,
                }
            )

        total_f = float(res.receipt_total or 0.0)
        if total_f <= 0 and matched_lines:
            total_f = sum(float(x["price"]) for x in matched_lines)
        total_clean: int | float = int(total_f) if total_f.is_integer() else round(total_f, 2)

        return {
            "store": res.store or "Magnum",
            "receipt_date": res.receipt_date,
            "receipt_total": total_clean,
            "list_id": active_list["id"],
            "list_title": active_list["title"],
            "items": matched_lines,
        }
