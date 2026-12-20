from __future__ import annotations

import logging
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Header, HTTPException, Request

from ..schemas import (
    AddIngredientsBody,
    GenerateRecipeBody,
    HolidayMenuBody,
    NutritionQueryBody,
    ReceiptApplyBody,
    ReceiptScanBody,
    SaveRecipeBody,
)
from .deps import notify_household_change, require_owned_list, resolve_household_id

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/api/recipes/generate")
async def generate_recipe(request: Request, body: GenerateRecipeBody) -> dict[str, Any]:
    resolve_household_id(request)
    ai_service = request.app.state.ai
    cfg = request.app.state.settings
    try:
        recipe = await ai_service.generate_recipe(body.query, servings=body.servings)
        return {"recipe": recipe, "currency": cfg.currency}
    except Exception as exc:
        logger.exception("generate_recipe failed")
        raise HTTPException(status_code=502, detail=f"Не удалось сгенерировать рецепт: {exc}")


@router.get("/api/recipes")
def list_recipes(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    return {"recipes": db.list_recipes(household_id=hh_id), "currency": cfg.currency}


@router.post("/api/recipes")
def save_recipe(request: Request, body: SaveRecipeBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    saved = db.save_recipe(body.model_dump(), household_id=hh_id)
    return {"recipe": saved}


@router.delete("/api/recipes/{recipe_id}")
def delete_recipe(request: Request, recipe_id: int) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    if not db.delete_recipe(recipe_id, household_id=hh_id):
        raise HTTPException(status_code=404, detail="Recipe not found")
    return {"deleted": True}


@router.post("/api/recipes/add-ingredients")
def add_recipe_ingredients(
    request: Request,
    body: AddIngredientsBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)
    actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Меню").strip() or "Меню"
    target_list_id = body.list_id
    force_new_tg = False

    if body.create_list_title and body.create_list_title.strip():
        new_lst, _ = db.create_list(
            title=body.create_list_title.strip(),
            close_previous=body.close_previous,
            carry_over_unchecked=False,
            household_id=hh_id,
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
            household_id=hh_id,
        )
        if action == "created_new_list":
            force_new_tg = True
            target_list_id = item["list_id"]
        added_items.append(item)

    notify_household_change(request, hh_id, immediate_telegram=force_new_tg, force_new_telegram=force_new_tg)
    return {
        "added": len(added_items),
        "list_id": target_list_id,
        "items": added_items,
        "version": db.get_version(),
    }


@router.post("/api/menu/holiday")
async def generate_holiday_menu(request: Request, body: HolidayMenuBody) -> dict[str, Any]:
    resolve_household_id(request)
    ai_service = request.app.state.ai
    cfg = request.app.state.settings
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


@router.post("/api/nutrition")
async def lookup_nutrition(request: Request, body: NutritionQueryBody) -> dict[str, Any]:
    hh_id = resolve_household_id(request)
    ai_service = request.app.state.ai
    try:
        info = await ai_service.lookup_nutrition(body.product, household_id=hh_id)
        return {"nutrition": info}
    except Exception as exc:
        logger.exception("lookup_nutrition failed")
        raise HTTPException(status_code=502, detail=f"Не удалось определить калорийность: {exc}")


@router.post("/api/receipts/scan")
async def scan_receipt(request: Request, body: ReceiptScanBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)
    ai_service = request.app.state.ai
    cfg = request.app.state.settings
    b64 = body.image_base64.strip()
    if "," in b64 and b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    try:
        result = await ai_service.scan_receipt(
            image_base64=b64,
            mime_type=body.mime_type,
            list_id=body.list_id,
            household_id=hh_id,
        )
        result["currency"] = cfg.currency
        return result
    except Exception as exc:
        logger.exception("scan_receipt failed")
        raise HTTPException(status_code=502, detail=f"Не удалось распознать чек: {exc}")


@router.post("/api/receipts/apply")
def apply_receipt(
    request: Request,
    body: ReceiptApplyBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    actor = (body.added_by or (unquote(x_ha_user) if x_ha_user else "") or "Чек").strip() or "Чек"
    active_list = require_owned_list(db, body.list_id, hh_id) if body.list_id else db.get_active_list(household_id=hh_id)
    if not active_list:
        active_list = db.get_active_list(household_id=hh_id)
    target_list_id = active_list["id"]

    matched_count = 0
    added_count = 0
    for line in body.items:
        if not line.include:
            continue
        if line.matched_item_id:
            existing = db.get_item(line.matched_item_id, household_id=hh_id)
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
                    is_packaged=line.is_packaged,
                    preferred_sku=line.clean_name if line.set_as_sku else None,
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
            is_packaged=line.is_packaged,
            preferred_sku=line.clean_name if line.set_as_sku else None,
        )
        added_count += 1

    if matched_count > 0 or added_count > 0:
        notify_household_change(request, hh_id, immediate_telegram=True)

    return {
        "matched": matched_count,
        "added": added_count,
        "store": body.store,
        "list_id": target_list_id,
        "version": db.get_version(),
    }
