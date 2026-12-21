from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
from typing import Any

from pydantic import BaseModel, Field

from .analytics import compute_offer_unit_price, guess_is_packaged
from .categories import CATEGORIES, VALID_UNITS, guess_category, normalize_category
from .config import Settings
from .db import ShoppingDB, fuzzy_name_match, normalize_name
from .platforms import build_store_links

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
    store: str = Field(default="Магазин", description="Название сети/магазина с чека или скриншота корзины (например: 'Magnum', 'Magnum Go', 'Small', 'Galmart', 'Kaspi', 'Arbuz', 'Wolt').")
    receipt_date: str = Field(default="", description="Дата на чеке, если видна (например: '19.12.2026').")
    receipt_total: float = Field(default=0.0, description="Общая итоговая сумма по чеку/корзине.")
    items: list[ReceiptLine] = Field(default_factory=list, description="Все товарные позиции с чека или корзины (без пакетов/доставки/скидочных строк-итогов).")


class OnlinePriceOffer(BaseModel):
    store: str = Field(description="Площадка / супермаркет: 'Magnum', 'Kaspi Магазин', 'Arbuz.kz', 'Small', 'Galmart' и т.п.")
    product_title: str = Field(description="Точное название товара с брендом и весом/объёмом.")
    pack_size_text: str = Field(default="", description="Размер упаковки, например '930 мл', '1 л', '450 г', '180 г', '10 шт'.")
    price: float = Field(description="Актуальная цена в тенге (числом).")
    old_price: float | None = Field(default=None, description="Старая цена до скидки, если идёт акция.")
    is_promo: bool = Field(default=False, description="True, если товар сейчас по акции/скидке.")
    url: str = Field(default="", description="Прямая ссылка на страницу товара или каталога, если найдена в поиске.")
    notes: str = Field(default="", description="Короткая пометка (например: 'акция Magnum Club', 'бесплатная доставка Kaspi').")


class OnlinePriceComparison(BaseModel):
    product_query: str = Field(description="Название искомого фасованного товара.")
    city: str = Field(default="Алматы")
    best_deal_summary: str = Field(description="Короткий практический вывод (1-2 предложения): где сейчас выгоднее всего и на что обратить внимание по фасовке.")
    offers: list[OnlinePriceOffer] = Field(default_factory=list, description="Найденные предложения по магазинам Алматы (6-10 позиций).")


class MagnumPromoItem(BaseModel):
    item_name: str = Field(description="К какому товару из списка относится акция.")
    promo_title: str = Field(description="Название акционного товара / бренда / фасовки в Magnum.")
    promo_price: float | None = Field(default=None, description="Акционная цена в тенге, если найдена.")
    old_price: float | None = Field(default=None, description="Обычная цена до скидки, если указана.")
    discount_text: str = Field(default="", description="Например: '-25%', '2 по цене 1', 'по карте Magnum Club'.")
    valid_until: str = Field(default="", description="Срок действия акции, если известен.")
    source_url: str = Field(default="", description="Ссылка на источник акции, если найдена.")


class MagnumPromosResult(BaseModel):
    summary: str = Field(description="Краткая сводка по найденным акциям Magnum в Алматы (1-2 предложения).")
    promos: list[MagnumPromoItem] = Field(default_factory=list, description="Найденные акции и выгодные предложения.")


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

                self._client = genai.Client(
                    api_key=settings.gemini_api_key,
                    http_options={"retry_options": {"attempts": 1}},
                )
            except Exception as exc:
                logger.warning("CulinaryAIService: failed to init Gemini client: %s", exc)

    def get_stats(self) -> dict[str, Any]:
        with self._stats_lock:
            ok = self._stats["calls_ok"]
            avg_ms = round(self._stats["total_latency_ms"] / ok, 1) if ok > 0 else 0.0
            base = {
                "enabled": self._client is not None,
                "calls_total": self._stats["calls_total"],
                "calls_ok": ok,
                "calls_failed": self._stats["calls_failed"],
                "cache_hits": self._stats["cache_hits"],
                "avg_latency_ms": avg_ms,
                "last_model": self._stats["last_model"],
                "last_error": self._stats["last_error"],
            }
        try:
            base["tokens"] = self.db.get_ai_usage_summary()
        except Exception:
            pass
        return base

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
        use_google_search: bool = False,
    ) -> tuple[Any, list[dict[str, str]]]:
        client = self._ensure_client()
        kwargs: dict[str, Any] = {
            "model": model,
            "system_instruction": system_instruction,
            "input": input_data,
            "store": False,
        }
        if use_google_search:
            kwargs["tools"] = [{"type": "google_search"}]

        schema_dict = schema_cls.model_json_schema()
        try:
            interaction = client.interactions.create(
                **kwargs,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema_dict,
                },
            )
            parsed = schema_cls.model_validate_json(interaction.output_text or "{}")
        except Exception as exc:
            err_l = str(exc).lower()
            if (
                not use_google_search
                or "429" in err_l
                or "too_many_requests" in err_l
                or "resource_exhausted" in err_l
                or "quota" in err_l
            ):
                raise
            # Некоторые модели/версии не совмещают tools + response_format — запрашиваем строгий JSON в промпте
            logger.info("Structured + google_search fallback for %s (%s)", model, exc)
            json_hint = (
                f"{system_instruction}\n\n"
                "ВАЖНО: верни ТОЛЬКО валидный JSON-объект без markdown-блоков, строго соответствующий схеме:\n"
                f"{json.dumps(schema_dict, ensure_ascii=False)}"
            )
            interaction = client.interactions.create(
                model=model,
                system_instruction=json_hint,
                input=input_data,
                tools=[{"type": "google_search"}],
                store=False,
            )
            raw = (interaction.output_text or "").strip()
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            parsed = schema_cls.model_validate_json(m.group(0) if m else "{}")

        sources: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for step in getattr(interaction, "steps", None) or []:
            if getattr(step, "type", None) == "google_search_result":
                for res_item in getattr(step, "result", None) or []:
                    url = str(getattr(res_item, "url", "") or "").strip()
                    title = str(getattr(res_item, "title", "") or "").strip()
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        sources.append({"title": title or url, "url": url})

        usage_obj = getattr(interaction, "usage", None)
        usage_dict = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        if usage_obj is not None:
            def _u(keys: tuple[str, ...]) -> int:
                for k in keys:
                    val = usage_obj.get(k) if isinstance(usage_obj, dict) else getattr(usage_obj, k, None)
                    if val is not None:
                        try:
                            return int(val)
                        except (TypeError, ValueError):
                            pass
                return 0

            inp_t = _u(("total_input_tokens", "input_tokens", "prompt_token_count"))
            out_t = _u(("total_output_tokens", "output_tokens", "candidates_token_count"))
            tot_t = _u(("total_tokens", "total_token_count")) or (inp_t + out_t)
            usage_dict = {"input_tokens": inp_t, "output_tokens": out_t, "total_tokens": tot_t}

        return parsed, sources, usage_dict

    async def _call_structured(
        self,
        *,
        primary_model: str,
        system_instruction: str,
        input_data: Any,
        schema_cls: type[BaseModel],
        per_model_timeout: float = 18.0,
        use_google_search: bool = False,
        return_sources: bool = False,
        feature: str = "unknown",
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
                result, sources, usage = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._call_single_model_sync,
                        model=m,
                        system_instruction=system_instruction,
                        input_data=input_data,
                        schema_cls=schema_cls,
                        use_google_search=use_google_search,
                    ),
                    timeout=per_model_timeout,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                with self._stats_lock:
                    self._stats["calls_ok"] += 1
                    self._stats["total_latency_ms"] += elapsed_ms
                    self._stats["last_model"] = m
                    self._stats["last_error"] = None
                try:
                    self.db.record_ai_usage(
                        feature=feature,
                        model=m,
                        input_tokens=usage.get("input_tokens", 0),
                        output_tokens=usage.get("output_tokens", 0),
                        total_tokens=usage.get("total_tokens", 0),
                    )
                except Exception as rec_exc:
                    logger.debug("record_ai_usage failed: %s", rec_exc)
                return (result, sources) if return_sources else result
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
            feature="recipe",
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
            feature="holiday_menu",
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

    async def lookup_nutrition(
        self,
        product_name: str,
        timeout: float | None = None,
        *,
        household_id: str = "home",
    ) -> dict[str, Any]:
        clean = product_name.strip()
        # 1. Проверяем кеш в item_catalog
        cat = self.db.find_catalog_entry(clean, household_id=household_id)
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
            feature="nutrition",
        )

        self.db.save_catalog_nutrition(
            name=clean,
            kcal_100g=res.kcal_100g,
            protein_100g=round(res.protein_100g, 1),
            fat_100g=round(res.fat_100g, 1),
            carbs_100g=round(res.carbs_100g, 1),
            household_id=household_id,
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
        household_id: str = "home",
    ) -> dict[str, Any]:
        sys_prompt = (
            "Ты — точный OCR-парсер чеков супермаркетов и скриншотов корзин онлайн-доставки Казахстана "
            "(Magnum, Magnum Go, Small, Galmart, Kaspi Магазин, Arbuz.kz, Wolt). "
            "Распознай ВСЕ товарные позиции с фотографии бумажного чека ИЛИ скриншота корзины/заказа. "
            "Для каждой позиции: "
            "1) раскрой сокращения в понятное русское название с указанием фасовки, если она видна "
            "(например 'МОЛ.ПРОСТОКВ.3.2% 930МЛ' -> 'Молоко Простоквашино 3.2% 930 мл'), "
            "2) выдели количество и единицу (для весовых товаров типа 0.456 кг укажи quantity=0.456, unit='кг'), "
            "3) в поле price укажи ИТОГОВУЮ стоимость именно этой строки с учётом скидки (в тенге, числом), "
            "4) определи отдел супермаркета и is_packaged (true строго для заводской упаковки/фасовки, false для развесных овощей/фруктов/мяса). "
            "Не включай строки итогов, доставки, НДС, оплаты картой и бонусов в items."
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
            feature="receipt_scan",
        )

        # Сопоставляем строки чека с некупленными товарами текущего активного списка
        active_list = self.db.get_list(list_id) if list_id else self.db.get_active_list(household_id=household_id)
        if not active_list or active_list["household_id"] != household_id:
            active_list = self.db.get_active_list(household_id=household_id)
        unchecked = self.db.list_items(include_checked=False, list_id=active_list["id"], household_id=household_id)
        used_ids: set[int] = set()

        matched_lines: list[dict[str, Any]] = []
        for line in res.items:
            # Сначала пробуем привязать к существующей канонической карточке продукта
            cat_card = self.db.find_catalog_entry(line.clean_name, household_id=household_id)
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

    # --- Этап 2: Онлайн-сравнение цен фасованных товаров и акции Magnum.kz (Алматы) ---

    async def compare_online_prices(
        self,
        *,
        product_name: str,
        note: str = "",
        catalog_id: int | None = None,
        price_mode: str = "",
        force_refresh: bool = False,
        city: str = "Алматы",
        household_id: str = "home",
    ) -> dict[str, Any]:
        clean = product_name.strip()
        card = (
            self.db.get_catalog_entry(catalog_id, household_id=household_id)
            if catalog_id
            else self.db.find_catalog_entry(clean, household_id=household_id)
        )
        display_name = card["display_name"] if card else clean
        resolved_cat_id = card["id"] if card else catalog_id
        mode = price_mode or (card["price_mode"] if card else "") or "generic"
        preferred_sku = (card["preferred_sku"] if card else "") or ""

        matched_favorites = self.db.find_matching_favorites(
            display_name,
            catalog_id=resolved_cat_id,
            household_id=household_id,
        )
        fav_titles = [f["brand_title"] for f in matched_favorites]
        past_purchases = self.db.get_recent_product_purchases(
            display_name,
            limit=5,
            currency=self.settings.currency,
            household_id=household_id,
        )

        if mode == "sku" and preferred_sku:
            full_query = preferred_sku
        else:
            full_query = f"{display_name} {note or (card['default_note'] if card else '')}".strip()

        fav_sig = "|".join(sorted(normalize_name(t) for t in fav_titles))
        cache_key = f"compare:{normalize_name(full_query)}" + (f":fav:{fav_sig}" if fav_sig else "")

        norm_disp_words = {w[:4] for w in normalize_name(display_name).split() if len(w) >= 3}

        def _is_offer_favorite(title: str) -> bool:
            nt = normalize_name(title)
            if not nt:
                return False
            for ft in fav_titles:
                nft = normalize_name(ft)
                if not nft:
                    continue
                if nft in nt or nt in nft:
                    return True
                # Выделяем отличительные слова бренда (не цифры и не слова из общего названия товара)
                brand_words = [
                    w for w in nft.split()
                    if len(w) >= 3 and not w.isdigit() and w[:4] not in norm_disp_words
                ]
                if brand_words:
                    if all(w[:4] in nt for w in brand_words):
                        return True
                else:
                    ft_words = [w for w in nft.split() if len(w) >= 3 and not w.isdigit()]
                    if ft_words and all(w[:4] in nt for w in ft_words):
                        return True
            return False

        if not force_refresh:
            cached = self.db.get_online_cache(cache_key, ttl_hours=12)
            if cached:
                with self._stats_lock:
                    self._stats["cache_hits"] += 1
                cached["catalog_id"] = resolved_cat_id
                cached["price_mode"] = mode
                cached["preferred_sku"] = preferred_sku
                cached["matched_favorites"] = matched_favorites
                cached["past_purchases"] = past_purchases
                for o in cached.get("offers") or []:
                    o["is_favorite"] = _is_offer_favorite(o.get("product_title", ""))
                return cached

        fav_prompt_block = ""
        if fav_titles:
            fav_list_str = "; ".join(fav_titles[:5])
            fav_prompt_block = (
                f"ПРИОРИТЕТ — ИЗБРАННЫЕ МАРКИ СЕМЬИ: [{fav_list_str}]. "
                "В ПЕРВУЮ ОЧЕРЕДЬ найди цены именно на эти избранные марки в магазинах Алматы, "
                "а затем добавь лучшие альтернативы по рейтингу и цене за кг/л. "
            )

        mode_hint = (
            f"{fav_prompt_block}"
            f"Пользователь ищет КОНКРЕТНЫЙ БРЕНД / МАРКУ: «{full_query}». "
            "Ищи строго этот бренд/продукт в разных магазинах Алматы и сопоставимых фасовках, чтобы сравнить цены на один и тот же товар."
            if (mode == "sku" and preferred_sku)
            else f"{fav_prompt_block}"
            f"Пользователь ещё НЕ уточнил один бренд для «{full_query}». "
            "Покажи 6-10 популярных в Алматы вариантов — по 2-3 разных бренда/фасовки из разных ценовых сегментов (бюджет / средний / премиум) "
            "в Magnum, Kaspi, Arbuz.kz, Galmart, Small — с точным названием бренда и весом/объёмом упаковки, чтобы пользователь мог выбрать нужную марку или сравнить по цене за кг/л."
        )

        sys_prompt = (
            f"Ты — эксперт по выгодному шопингу в городе {city} (Казахстан). "
            "Используй Google Search, чтобы найти АКТУАЛЬНЫЕ цены на фасованный товар в заводской упаковке "
            "в витринах Казахстана: Magnum (magnum.kz / Magnum в Kaspi Магазин), Kaspi Магазин (kaspi.kz), "
            "Arbuz.kz (arbuz.kz), Galmart, Small. "
            f"{mode_hint} "
            "Обязательно указывай точный объём/вес упаковки в pack_size_text ('930 мл', '1 л', '180 г', '450 г', '800 г', '1 кг' и т.п.) "
            "и реальные цены в тенге (₸), отмечая акции (is_promo=true, old_price)."
        )
        prompt = (
            f"Подбери и сравни онлайн-цены в Алматы для позиции: «{full_query}».\n"
            "Проверь Magnum (и Magnum на Kaspi), Kaspi Магазин, Arbuz.kz, Galmart, Small.\n"
            + (
                "Верни 4-6 предложений по этому конкретному бренду в разных магазинах с весом/объёмом упаковки и ценой в тенге."
                if (mode == "sku" and preferred_sku)
                else "Верни 6-10 предложений разных популярных брендов и фасовок (можно несколько вариантов от одного магазина) с точным названием, весом/объёмом упаковки и ценой в тенге."
            )
        )
        res = None
        sources: list[dict[str, str]] = []
        grounded = False
        try:
            res, sources = await self._call_structured(
                primary_model=self.settings.gemini_smart_model,
                system_instruction=sys_prompt,
                input_data=prompt,
                schema_cls=OnlinePriceComparison,
                per_model_timeout=25.0,
                use_google_search=True,
                return_sources=True,
                feature="price_compare_search",
            )
            grounded = True
        except Exception as exc:
            logger.warning("compare_online_prices: Google Search unavailable (%s), falling back to Almaty estimate", exc)
            fallback_sys = (
                f"Ты — эксперт по ценам супермаркетов города {city} (Казахстан): Magnum, Small, Arbuz.kz, Kaspi Магазин. "
                "Сейчас живой веб-поиск временно недоступен, поэтому дай максимально реалистичное ОРИЕНТИРОВОЧНОЕ сравнение "
                "типичных заводских фасовок этого товара в сетях Алматы (обязательно укажи реальные объёмы/веса вроде 930 мл / 1 л / 180 г / 450 г "
                "и реальные диапазоны цен в тенге для Алматы). В best_deal_summary честно укажи, что это ориентир и точную акцию лучше проверить по кнопке магазина. "
                "Поле url оставь пустым."
            )
            res = await self._call_structured(
                primary_model=self.settings.gemini_smart_model,
                system_instruction=fallback_sys,
                input_data=prompt,
                schema_cls=OnlinePriceComparison,
                per_model_timeout=25.0,
                use_google_search=False,
                feature="price_compare",
            )

        offers_out: list[dict[str, Any]] = []
        for off in res.offers:
            price_f = float(off.price or 0)
            if price_f <= 0:
                continue
            calc = compute_offer_unit_price(
                price=price_f,
                pack_size_text=off.pack_size_text,
                product_title=off.product_title,
                currency=self.settings.currency,
            )
            old_p = float(off.old_price) if (off.old_price and float(off.old_price) > price_f) else None
            discount_pct = round((1.0 - price_f / old_p) * 100) if old_p else None
            offers_out.append(
                {
                    "store": off.store.strip() or "Магазин",
                    "product_title": off.product_title.strip(),
                    "pack_size_text": off.pack_size_text.strip(),
                    "price": int(price_f) if price_f.is_integer() else round(price_f, 2),
                    "old_price": (int(old_p) if old_p.is_integer() else round(old_p, 2)) if old_p else None,
                    "discount_pct": discount_pct,
                    "is_promo": bool(off.is_promo or old_p is not None),
                    "unit_price": calc["unit_price"],
                    "base_kind": calc["base_kind"],
                    "base_label": calc["base_label"],
                    "shrinkflation_note": calc["shrinkflation_note"],
                    "url": off.url.strip(),
                    "notes": off.notes.strip(),
                    "is_favorite": _is_offer_favorite(off.product_title.strip()),
                }
            )

        # Сначала избранные марки семьи, затем от самой выгодной честной цены за единицу
        offers_out.sort(
            key=lambda o: (
                0 if o["is_favorite"] else 1,
                0 if o["unit_price"] is not None else 1,
                float(o["unit_price"] or 1e12),
                float(o["price"]),
            )
        )

        payload = {
            "product": display_name,
            "catalog_id": resolved_cat_id,
            "price_mode": mode,
            "preferred_sku": preferred_sku,
            "matched_favorites": matched_favorites,
            "past_purchases": past_purchases,
            "query": full_query,
            "city": city,
            "currency": self.settings.currency,
            "your_last_price": card["last_price"] if card else None,
            "best_deal_summary": res.best_deal_summary,
            "offers": offers_out,
            "links": build_store_links(full_query),
            "sources": sources[:6],
            "grounded": grounded,
            "cached": False,
        }
        self.db.set_online_cache(cache_key, payload)
        return payload

    async def check_magnum_promos(
        self,
        *,
        items: list[str],
        force_refresh: bool = False,
        city: str = "Алматы",
    ) -> dict[str, Any]:
        # Оставляем уникальные фасованные/супермаркетные позиции (до 12 штук за 1 проход)
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in items:
            s = raw.strip()
            norm = normalize_name(s)
            if not norm or norm in seen:
                continue
            seen.add(norm)
            cleaned.append(s)
            if len(cleaned) >= 12:
                break

        if not cleaned:
            return {
                "city": city,
                "currency": self.settings.currency,
                "checked_items": [],
                "summary": "В списке пока нет фасованных товаров для проверки акций Magnum.",
                "promos": [],
                "catalog_url": "https://magnum.kz/catalog?city=almaty",
                "sources": [],
                "cached": False,
            }

        cache_key = "magnum_promos:" + ",".join(sorted(normalize_name(x) for x in cleaned))
        if not force_refresh:
            cached = self.db.get_online_cache(cache_key, ttl_hours=12)
            if cached:
                with self._stats_lock:
                    self._stats["cache_hits"] += 1
                return cached

        sys_prompt = (
            f"Ты — помощник по акциям сети супермаркетов Magnum (magnum.kz / Magnum Go / Magnum в Kaspi) в городе {city}, Казахстан. "
            "Используй Google Search, чтобы найти текущие скидки, жёлтые ценники и акции каталога Magnum на указанные товары. "
            "Указывай только реальные предложения из найденных результатов поиска (не выдумывай скидки, если их не найдено). "
            "Приоритет — фасованные товары в заводской упаковке."
        )
        prompt = (
            f"Проверь актуальные акции и скидки Magnum.kz ({city}) по этим товарам из нашего списка покупок:\n"
            + "\n".join(f"- {x}" for x in cleaned)
            + "\nВерни найденные акции с ценами в тенге и кратким советом по закупке."
        )
        res = None
        sources: list[dict[str, str]] = []
        grounded = False
        try:
            res, sources = await self._call_structured(
                primary_model=self.settings.gemini_smart_model,
                system_instruction=sys_prompt,
                input_data=prompt,
                schema_cls=MagnumPromosResult,
                per_model_timeout=18.0,
                use_google_search=True,
                return_sources=True,
                feature="magnum_promos_search",
            )
            grounded = True
        except Exception as exc:
            logger.warning("check_magnum_promos: Google Search unavailable (%s), falling back to Almaty shopping tips", exc)
            fallback_sys = (
                f"Ты — эксперт по покупкам в сети Magnum ({city}, Казахстан). "
                "Живой веб-поиск по каталогу временно недоступен (лимит API), поэтому НЕ выдумывай несуществующие скидки с датами. "
                "Вместо этого для самых показательных фасованных товаров из списка дай ориентировочные регулярные/акционные цены Magnum Алматы "
                "(в discount_text укажи 'ориентир Magnum Club' или 'проверить в каталоге', valid_until и source_url оставь пустыми), "
                "а в summary честно укажи, что это ориентир и актуальный каталог скидок открывается по кнопке «Каталог Magnum»."
            )
            res = await self._call_structured(
                primary_model=self.settings.gemini_smart_model,
                system_instruction=fallback_sys,
                input_data=prompt,
                schema_cls=MagnumPromosResult,
                per_model_timeout=15.0,
                use_google_search=False,
                feature="magnum_promos",
            )

        promos_out = []
        for p in res.promos:
            pp = float(p.promo_price) if (p.promo_price is not None and float(p.promo_price) > 0) else None
            op = float(p.old_price) if (p.old_price is not None and float(p.old_price) > 0) else None
            promos_out.append(
                {
                    "item_name": p.item_name.strip(),
                    "promo_title": p.promo_title.strip(),
                    "promo_price": (int(pp) if pp.is_integer() else round(pp, 2)) if pp else None,
                    "old_price": (int(op) if op.is_integer() else round(op, 2)) if op else None,
                    "discount_text": p.discount_text.strip(),
                    "valid_until": p.valid_until.strip(),
                    "source_url": p.source_url.strip(),
                    "links": build_store_links(p.promo_title.strip() or p.item_name.strip()),
                }
            )

        payload = {
            "city": city,
            "currency": self.settings.currency,
            "checked_items": cleaned,
            "summary": res.summary,
            "promos": promos_out,
            "catalog_url": "https://magnum.kz/catalog?city=almaty",
            "sources": sources[:6],
            "grounded": grounded,
            "cached": False,
        }
        self.db.set_online_cache(cache_key, payload)
        return payload
