from __future__ import annotations

import csv
import io
import logging
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import unquote

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import __version__
from .ai_features import CulinaryAIService
from .alice import AliceDialogHandler
from .categories import VALID_UNITS, categories_as_dicts
from .config import Settings, get_settings
from .db import ShoppingDB
from .formatter import format_telegram_message
from .mqtt_sync import MqttSync
from .parser import HybridParser

logger = logging.getLogger(__name__)


class CreateItemBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    note: str | None = Field(default=None, max_length=300)
    added_by: str | None = None
    list_id: int | None = None


class QuickAddBody(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    use_ai: bool = True
    added_by: str | None = None
    list_id: int | None = None


class CreateListBody(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    close_previous: bool = True
    carry_over_unchecked: bool = False


class RenameListBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class CompleteListBody(BaseModel):
    carry_over_unchecked: bool = False
    new_title: str | None = Field(default=None, max_length=120)


class UpdateItemBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    note: str | None = Field(default=None, max_length=300)
    price: float | None = Field(default=None, ge=0)
    checked: bool | None = None


class TelegramSyncBody(BaseModel):
    force_new: bool = False


class UpdateCatalogBody(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    default_qty: float | None = Field(default=None, gt=0)
    default_unit: str | None = Field(default=None, max_length=16)
    category: str | None = None
    default_note: str | None = Field(default=None, max_length=300)
    aliases: list[str] | None = None
    is_packaged: bool | None = None
    last_price: float | None = Field(default=None, ge=0)
    clear_price: bool = False


class MergeCatalogBody(BaseModel):
    source_id: int
    target_id: int


class UpdateHistoryBody(BaseModel):
    price: float | None = Field(default=None, ge=0)
    clear_price: bool = False
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=16)
    note: str | None = Field(default=None, max_length=300)


class GenerateRecipeBody(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    servings: int = Field(default=4, ge=1, le=30)


class SaveRecipeBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    servings: int = Field(default=4, ge=1, le=50)
    prep_minutes: int = Field(default=30, ge=1, le=600)
    kcal_per_serving: int | None = None
    kcal_per_100g: int | None = None
    protein_g: float | None = None
    fat_g: float | None = None
    carbs_g: float | None = None
    estimated_cost: int | None = None
    is_holiday: bool = False
    ingredients: list[dict[str, Any]] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)


class AddIngredientsItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1.0, gt=0)
    unit: str = Field(default="шт", max_length=16)
    category: str | None = None
    note: str = ""


class AddIngredientsBody(BaseModel):
    ingredients: list[AddIngredientsItem] = Field(min_length=1)
    list_id: int | None = None
    create_list_title: str | None = Field(default=None, max_length=120)
    close_previous: bool = False
    added_by: str | None = None


class HolidayMenuBody(BaseModel):
    occasion: str = Field(default="Новый год", max_length=120)
    guests: int = Field(default=6, ge=1, le=40)
    style: str = Field(default="Классический праздничный стол", max_length=120)
    wishes: str = Field(default="", max_length=400)


class NutritionQueryBody(BaseModel):
    product: str = Field(min_length=1, max_length=160)


class ReceiptScanBody(BaseModel):
    image_base64: str = Field(min_length=20)
    mime_type: str = Field(default="image/jpeg", max_length=64)
    list_id: int | None = None


class ReceiptApplyLine(BaseModel):
    clean_name: str = Field(min_length=1, max_length=200)
    quantity: float = Field(default=1.0, gt=0)
    unit: str = Field(default="шт", max_length=16)
    category: str = "other"
    price: float | None = Field(default=None, ge=0)
    matched_item_id: int | None = None
    include: bool = True


class ReceiptApplyBody(BaseModel):
    store: str = Field(default="Magnum", max_length=80)
    list_id: int | None = None
    items: list[ReceiptApplyLine] = Field(default_factory=list)
    added_by: str | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    db = ShoppingDB(cfg.db_path, tz_name=cfg.tz)
    parser = HybridParser(cfg)
    ai_service = CulinaryAIService(cfg, db)
    mqtt_sync = MqttSync(cfg, db)
    alice_handler = AliceDialogHandler(
        db=db,
        parser=parser,
        settings=cfg,
        on_change=mqtt_sync.notify_change,
        on_session_end=mqtt_sync.flush_telegram_if_changed,
        ai_service=ai_service,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        mqtt_sync.start()
        yield
        mqtt_sync.stop()
        db.close()

    app = FastAPI(
        title="Alice Shopping List API",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.db = db
    app.state.mqtt = mqtt_sync
    app.state.parser = parser
    app.state.ai = ai_service
    app.state.alice = alice_handler
    app.state.settings = cfg

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "list_version": db.get_version(),
            "unchecked_count": len(db.list_items(include_checked=False)),
        }

    # --- Webhook для Яндекс Диалогов (навык «Купить пожрать») ---
    @app.post("/alice/webhook")
    async def alice_webhook(request: Request) -> dict[str, Any]:
        payload = await request.json()
        return await alice_handler.handle(payload)

    # --- REST API для Lovelace-дашборда Home Assistant ---
    @app.get("/api/state")
    def get_state(list_id: int | None = Query(default=None)) -> dict[str, Any]:
        active_lists = db.list_shopping_lists(status="active", limit=20)
        current_list = None
        if list_id is not None:
            current_list = db.get_list(list_id)
        if not current_list:
            current_list = db.get_active_list()
            if not any(l["id"] == current_list["id"] for l in active_lists):
                active_lists = [current_list] + active_lists

        items = db.list_items(include_checked=True, list_id=current_list["id"])
        frequent = db.list_frequent_catalog(limit=16, exclude_active=True, list_id=current_list["id"])
        catalog_all = db.list_all_catalog(limit=200)
        return {
            "version": db.get_version(),
            "skill_name": cfg.alice_skill_name,
            "currency": cfg.currency,
            "current_list": current_list,
            "active_lists": active_lists,
            "categories": categories_as_dicts(),
            "units": list(VALID_UNITS),
            "items": items,
            "frequent": frequent,
            "catalog": catalog_all,
            "unchecked_count": sum(1 for it in items if not it["checked"]),
            "checked_count": sum(1 for it in items if it["checked"]),
        }

    @app.get("/api/lists")
    def get_lists(status: str | None = Query(default=None)) -> dict[str, Any]:
        return {"lists": db.list_shopping_lists(status=status, limit=50)}

    @app.post("/api/lists")
    def create_list(body: CreateListBody) -> dict[str, Any]:
        new_lst, carried = db.create_list(
            title=body.title,
            close_previous=body.close_previous,
            carry_over_unchecked=body.carry_over_unchecked,
        )
        mqtt_sync.notify_change(immediate_telegram=True, force_new_telegram=True)
        return {"list": new_lst, "carried": carried, "version": db.get_version()}

    @app.patch("/api/lists/{list_id}")
    def rename_list(list_id: int, body: RenameListBody) -> dict[str, Any]:
        updated = db.rename_list(list_id, body.title)
        if not updated:
            raise HTTPException(status_code=404, detail="List not found")
        mqtt_sync.notify_change()
        return {"list": updated, "version": db.get_version()}

    @app.post("/api/lists/{list_id}/complete")
    def complete_list(list_id: int, body: CompleteListBody) -> dict[str, Any]:
        closed, next_lst, carried = db.complete_list(
            list_id,
            carry_over_unchecked=body.carry_over_unchecked,
            new_title=body.new_title,
        )
        if not closed:
            raise HTTPException(status_code=404, detail="List not found")
        mqtt_sync.notify_change(immediate_telegram=True, force_new_telegram=True)
        return {"completed": closed, "next_list": next_lst, "carried": carried, "version": db.get_version()}

    @app.post("/api/items")
    def create_item(
        body: CreateItemBody,
        x_ha_user: str | None = Header(default=None),
    ) -> dict[str, Any]:
        actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Семья").strip() or "Семья"
        item, action = db.add_item(
            name=body.name,
            quantity=body.quantity,
            unit=body.unit,
            category=body.category,
            note=body.note,
            added_by=actor,
            source="ha",
            explicit_qty=body.quantity is not None,
            explicit_unit=body.unit is not None,
            explicit_category=body.category is not None,
            list_id=body.list_id,
        )
        mqtt_sync.notify_change(force_new_telegram=(action == "created_new_list"))
        return {"item": item, "action": action, "version": db.get_version()}

    @app.post("/api/items/quick")
    async def quick_add(
        body: QuickAddBody,
        x_ha_user: str | None = Header(default=None),
    ) -> dict[str, Any]:
        """Умный быстрый ввод одной строкой, например: 'хлеб, 2 л молока, сыр 300 г'."""
        actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Семья").strip() or "Семья"
        parsed, used_ai = await parser.parse(body.text, use_ai=body.use_ai)
        if not parsed.items:
            item, action = db.add_item(
                name=body.text.strip(),
                added_by=actor,
                source="ha",
                list_id=body.list_id,
            )
            mqtt_sync.notify_change(force_new_telegram=(action == "created_new_list"))
            return {"items": [item], "actions": [action], "used_ai": used_ai, "version": db.get_version()}

        created: list[dict[str, Any]] = []
        actions: list[str] = []
        started_new = False
        target_list_id = body.list_id
        for p_item in parsed.items:
            item, action = db.add_item(
                name=p_item.name,
                quantity=p_item.quantity,
                unit=p_item.unit,
                category=p_item.category,
                note=p_item.note,
                added_by=actor,
                source="ha",
                explicit_qty=p_item.explicit_qty,
                explicit_unit=p_item.explicit_unit,
                explicit_category=used_ai,
                list_id=target_list_id,
            )
            if action == "created_new_list":
                started_new = True
                target_list_id = item["list_id"]
            created.append(item)
            actions.append(action)

        mqtt_sync.notify_change(force_new_telegram=started_new)
        return {"items": created, "actions": actions, "used_ai": used_ai, "version": db.get_version()}

    @app.patch("/api/items/{item_id}")
    def update_item(item_id: int, body: UpdateItemBody) -> dict[str, Any]:
        try:
            updated = db.update_item(
                item_id,
                name=body.name,
                quantity=body.quantity,
                unit=body.unit,
                category=body.category,
                note=body.note,
                price=body.price,
                checked=body.checked,
                event_source="ha",
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if not updated:
            raise HTTPException(status_code=404, detail="Item not found")
        mqtt_sync.notify_change()
        return {"item": updated, "version": db.get_version()}

    @app.delete("/api/items/{item_id}")
    def delete_item(item_id: int) -> dict[str, Any]:
        try:
            ok = db.delete_item(item_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if not ok:
            raise HTTPException(status_code=404, detail="Item not found")
        mqtt_sync.notify_change()
        return {"deleted": True, "version": db.get_version()}

    @app.post("/api/items/clear-checked")
    def clear_checked(list_id: int | None = Query(default=None)) -> dict[str, Any]:
        removed = db.clear_checked(list_id=list_id)
        if removed > 0:
            mqtt_sync.notify_change()
        return {"removed": removed, "version": db.get_version()}

    @app.post("/api/items/clear-all")
    def clear_all(list_id: int | None = Query(default=None)) -> dict[str, Any]:
        removed = db.clear_all(list_id=list_id)
        if removed > 0:
            mqtt_sync.notify_change()
        return {"removed": removed, "version": db.get_version()}

    @app.get("/api/catalog")
    def list_catalog(q: str = Query(default="", max_length=120)) -> dict[str, Any]:
        return {
            "catalog": db.list_all_catalog(query=q, limit=200),
            "currency": cfg.currency,
            "categories": categories_as_dicts(),
        }

    @app.patch("/api/catalog/{entry_id}")
    def update_catalog(entry_id: int, body: UpdateCatalogBody) -> dict[str, Any]:
        updated = db.update_catalog_entry(
            entry_id,
            display_name=body.display_name,
            default_qty=body.default_qty,
            default_unit=body.default_unit,
            category=body.category,
            default_note=body.default_note,
            aliases=body.aliases,
            is_packaged=body.is_packaged,
            last_price=body.last_price,
            clear_price=body.clear_price,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Catalog entry not found")
        mqtt_sync.notify_change()
        return {"entry": updated, "version": db.get_version()}

    @app.post("/api/catalog/merge")
    def merge_catalog(body: MergeCatalogBody) -> dict[str, Any]:
        merged = db.merge_catalog_entries(body.source_id, body.target_id)
        if not merged:
            raise HTTPException(status_code=404, detail="Catalog entry not found")
        mqtt_sync.notify_change()
        return {"entry": merged, "version": db.get_version()}

    @app.delete("/api/catalog/{entry_id}")
    def delete_catalog_entry(entry_id: int) -> dict[str, Any]:
        ok = db.delete_catalog_entry(entry_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Catalog entry not found")
        return {"deleted": True}

    @app.post("/api/telegram/sync")
    def sync_telegram(body: TelegramSyncBody) -> dict[str, Any]:
        text = mqtt_sync.trigger_telegram_sync(force_new=body.force_new)
        return {"ok": True, "force_new": body.force_new, "preview": text}

    @app.get("/api/telegram/preview")
    def preview_telegram() -> dict[str, Any]:
        active_list = db.get_active_list()
        items = db.list_items(include_checked=True, list_id=active_list["id"])
        return {
            "text": format_telegram_message(
                items,
                tz_name=cfg.tz,
                currency=cfg.currency,
                list_title=active_list["title"],
            )
        }

    # --- История покупок и аналитика расходов ---
    @app.get("/api/history")
    def get_history(days: int = Query(default=30, ge=0, le=3650)) -> dict[str, Any]:
        stats = db.get_history_stats(days=None if days == 0 else days)
        stats["currency"] = cfg.currency
        stats["categories"] = categories_as_dicts()
        return stats

    @app.patch("/api/history/{entry_id}")
    def update_history(entry_id: int, body: UpdateHistoryBody) -> dict[str, Any]:
        updated = db.update_history_entry(
            entry_id,
            price=body.price,
            clear_price=body.clear_price,
            quantity=body.quantity,
            unit=body.unit,
            note=body.note,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="History entry not found")
        return {"entry": updated}

    @app.delete("/api/history/{entry_id}")
    def delete_history(entry_id: int) -> dict[str, Any]:
        ok = db.delete_history_entry(entry_id)
        if not ok:
            raise HTTPException(status_code=404, detail="History entry not found")
        return {"deleted": True}

    @app.get("/api/history/export.csv")
    def export_history_csv(days: int = Query(default=0, ge=0, le=3650)) -> Response:
        entries = db.list_history(days=None if days == 0 else days, limit=10000)
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["Дата (UTC)", "Товар", "Количество", "Ед.", "Отдел", "Цена", "Валюта", "Заметка", "Кто добавил", "Источник"])
        for e in entries:
            writer.writerow([
                e["bought_at"],
                e["name"],
                e["quantity"],
                e["unit"],
                e["category"],
                "" if e["price"] is None else e["price"],
                cfg.currency,
                e["note"],
                e["added_by"],
                e["source"],
            ])
        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="shopping_history.csv"'},
        )

    # --- Рецепты, праздничное меню, КБЖУ и сканер чеков (Этап 1) ---
    @app.post("/api/recipes/generate")
    async def generate_recipe(body: GenerateRecipeBody) -> dict[str, Any]:
        try:
            recipe = await ai_service.generate_recipe(body.query, servings=body.servings)
            return {"recipe": recipe, "currency": cfg.currency}
        except Exception as exc:
            logger.exception("generate_recipe failed")
            raise HTTPException(status_code=502, detail=f"Не удалось сгенерировать рецепт: {exc}")

    @app.get("/api/recipes")
    def list_recipes() -> dict[str, Any]:
        return {"recipes": db.list_recipes(), "currency": cfg.currency}

    @app.post("/api/recipes")
    def save_recipe(body: SaveRecipeBody) -> dict[str, Any]:
        saved = db.save_recipe(body.model_dump())
        return {"recipe": saved}

    @app.delete("/api/recipes/{recipe_id}")
    def delete_recipe(recipe_id: int) -> dict[str, Any]:
        if not db.delete_recipe(recipe_id):
            raise HTTPException(status_code=404, detail="Recipe not found")
        return {"deleted": True}

    @app.post("/api/recipes/add-ingredients")
    def add_recipe_ingredients(
        body: AddIngredientsBody,
        x_ha_user: str | None = Header(default=None),
    ) -> dict[str, Any]:
        actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Меню").strip() or "Меню"
        target_list_id = body.list_id
        force_new_tg = False

        if body.create_list_title and body.create_list_title.strip():
            new_lst, _ = db.create_list(
                title=body.create_list_title.strip(),
                close_previous=body.close_previous,
                carry_over_unchecked=False,
            )
            target_list_id = new_lst["id"]
            force_new_tg = True

        added_items: list[dict[str, Any]] = []
        for ing in body.ingredients:
            item, action = db.add_item(
                name=ing.name,
                quantity=ing.quantity,
                unit=ing.unit,
                category=ing.category,
                note=ing.note,
                added_by=actor,
                source="recipe",
                explicit_qty=True,
                explicit_unit=True,
                explicit_category=bool(ing.category),
                list_id=target_list_id,
            )
            if action == "created_new_list":
                force_new_tg = True
                target_list_id = item["list_id"]
            added_items.append(item)

        mqtt_sync.notify_change(immediate_telegram=force_new_tg, force_new_telegram=force_new_tg)
        return {
            "added": len(added_items),
            "list_id": target_list_id,
            "items": added_items,
            "version": db.get_version(),
        }

    @app.post("/api/menu/holiday")
    async def generate_holiday_menu(body: HolidayMenuBody) -> dict[str, Any]:
        try:
            menu = await ai_service.generate_holiday_menu(
                occasion=body.occasion,
                guests=body.guests,
                style=body.style,
                wishes=body.wishes,
            )
            return {"menu": menu, "currency": cfg.currency}
        except Exception as exc:
            logger.exception("generate_holiday_menu failed")
            raise HTTPException(status_code=502, detail=f"Не удалось составить праздничное меню: {exc}")

    @app.post("/api/nutrition")
    async def lookup_nutrition(body: NutritionQueryBody) -> dict[str, Any]:
        try:
            info = await ai_service.lookup_nutrition(body.product)
            return {"nutrition": info}
        except Exception as exc:
            logger.exception("lookup_nutrition failed")
            raise HTTPException(status_code=502, detail=f"Не удалось определить калорийность: {exc}")

    @app.post("/api/receipts/scan")
    async def scan_receipt(body: ReceiptScanBody) -> dict[str, Any]:
        b64 = body.image_base64.strip()
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        try:
            result = await ai_service.scan_receipt(
                image_base64=b64,
                mime_type=body.mime_type,
                list_id=body.list_id,
            )
            result["currency"] = cfg.currency
            return result
        except Exception as exc:
            logger.exception("scan_receipt failed")
            raise HTTPException(status_code=502, detail=f"Не удалось распознать чек: {exc}")

    @app.post("/api/receipts/apply")
    def apply_receipt(
        body: ReceiptApplyBody,
        x_ha_user: str | None = Header(default=None),
    ) -> dict[str, Any]:
        actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Чек").strip() or "Чек"
        active_list = db.get_list(body.list_id) if body.list_id else db.get_active_list()
        if not active_list:
            active_list = db.get_active_list()
        target_list_id = active_list["id"]

        matched_count = 0
        added_count = 0
        for line in body.items:
            if not line.include:
                continue
            if line.matched_item_id:
                existing = db.get_item(line.matched_item_id)
                if existing and not existing["checked"]:
                    db.update_item(
                        line.matched_item_id,
                        quantity=line.quantity,
                        unit=line.unit,
                        price=line.price,
                        checked=True,
                        learn_catalog=False,
                        event_source="receipt",
                        store=body.store,
                    )
                    matched_count += 1
                    continue
            db.add_receipt_extra_item(
                list_id=target_list_id,
                name=line.clean_name,
                quantity=line.quantity,
                unit=line.unit,
                category=line.category,
                price=line.price,
                store=body.store,
                added_by=actor,
            )
            added_count += 1

        if matched_count > 0 or added_count > 0:
            mqtt_sync.notify_change(immediate_telegram=True)

        return {
            "matched": matched_count,
            "added": added_count,
            "store": body.store,
            "list_id": target_list_id,
            "version": db.get_version(),
        }

    return app
