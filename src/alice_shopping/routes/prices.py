from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from ..analytics import guess_is_packaged
from ..categories import categories_as_dicts
from ..platforms import KNOWN_STORES, build_store_links
from ..schemas import AnalyzeListBody, FavoriteBrandBody, MagnumPromosBody, PriceCompareBody
from .deps import require_owned_list, resolve_household_id

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/deals/active")
def get_active_list_deals(
    request: Request,
    list_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """Конвейер «Выгода СЕЙЧАС»: анализ некупленных позиций текущего активного списка."""
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    require_owned_list(db, list_id, hh_id)
    data = db.get_active_list_deals(list_id=list_id, currency=cfg.currency, household_id=hh_id)
    data["categories"] = categories_as_dicts()
    data["known_stores"] = list(KNOWN_STORES)
    return data


@router.post("/api/prices/analyze-list")
async def analyze_active_list(request: Request, body: AnalyzeListBody) -> dict[str, Any]:
    """Пакетный конвейер: анализирует все супермаркетные позиции активного списка (с 12ч кешем)."""
    db = request.app.state.db
    cfg = request.app.state.settings
    ai_service = request.app.state.ai
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)

    deals = db.get_active_list_deals(list_id=body.list_id, currency=cfg.currency, household_id=hh_id)
    targets = (deals["supermarket_items"] + deals["unclassified_items"])[:8]
    if not targets:
        deals["categories"] = categories_as_dicts()
        deals["known_stores"] = list(KNOWN_STORES)
        deals["analyzed_count"] = 0
        deals["errors"] = []
        return deals

    sem = asyncio.Semaphore(3)
    errors: list[str] = []

    async def _run_one(item: dict[str, Any]) -> None:
        async with sem:
            try:
                await ai_service.compare_online_prices(
                    product_name=item["name"],
                    note=item["note"],
                    catalog_id=item["catalog_id"],
                    price_mode=item["price_mode"],
                    force_refresh=body.force_refresh,
                    household_id=hh_id,
                )
            except Exception as exc:
                logger.warning("analyze_active_list failed for %s: %s", item["name"], exc)
                errors.append(f"{item['name']}: {str(exc) or type(exc).__name__}")

    await asyncio.gather(*[_run_one(t) for t in targets])

    refreshed = db.get_active_list_deals(list_id=body.list_id, currency=cfg.currency, household_id=hh_id)
    refreshed["categories"] = categories_as_dicts()
    refreshed["known_stores"] = list(KNOWN_STORES)
    refreshed["analyzed_count"] = len(targets) - len(errors)
    refreshed["errors"] = errors
    return refreshed


@router.get("/api/analytics/packaged")
def get_packaged_analytics(
    request: Request,
    days: int = Query(default=90, ge=0, le=3650),
) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    data = db.get_packaged_value_analytics(days=None if days == 0 else days, currency=cfg.currency, household_id=hh_id)
    data["categories"] = categories_as_dicts()
    data["known_stores"] = list(KNOWN_STORES)
    return data


@router.get("/api/platforms/links")
def get_platform_links(q: str = Query(default="", max_length=160)) -> dict[str, Any]:
    return {"query": q, "links": build_store_links(q)}


@router.post("/api/prices/compare")
async def compare_online_prices(request: Request, body: PriceCompareBody) -> dict[str, Any]:
    hh_id = resolve_household_id(request)
    ai_service = request.app.state.ai
    try:
        return await ai_service.compare_online_prices(
            product_name=body.product,
            note=body.note,
            catalog_id=body.catalog_id,
            price_mode=body.price_mode,
            force_refresh=body.force_refresh,
            household_id=hh_id,
        )
    except Exception as exc:
        logger.exception("compare_online_prices failed")
        msg = str(exc) or type(exc).__name__
        raise HTTPException(status_code=502, detail=f"Не удалось сравнить онлайн-цены: {msg}")


@router.post("/api/prices/magnum-promos")
async def check_magnum_promos(request: Request, body: MagnumPromosBody) -> dict[str, Any]:
    db = request.app.state.db
    ai_service = request.app.state.ai
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)

    items_to_check: list[str] = []
    if body.items:
        items_to_check = [s.strip() for s in body.items if s and s.strip()]
    else:
        active_list = db.get_list(body.list_id) if body.list_id else db.get_active_list(household_id=hh_id)
        if active_list:
            for it in db.list_items(include_checked=False, list_id=active_list["id"], household_id=hh_id):
                card = db.find_catalog_entry(it["name"], household_id=hh_id)
                mode = (card["price_mode"] if card else "") or ""
                if mode == "market":
                    continue
                if mode == "sku" and card and card["preferred_sku"]:
                    items_to_check.append(card["preferred_sku"])
                elif mode == "generic" or guess_is_packaged(it["name"], it["unit"], it["note"]):
                    items_to_check.append(f"{it['name']} {it['note']}".strip())
        if len(items_to_check) < 6:
            for card in db.list_all_catalog(limit=80, household_id=hh_id):
                if card["price_mode"] in ("sku", "generic") or card["is_packaged"]:
                    label = card["preferred_sku"] or f"{card['display_name']} {card['default_note']}".strip()
                    if label not in items_to_check:
                        items_to_check.append(label)
                if len(items_to_check) >= 10:
                    break

    try:
        return await ai_service.check_magnum_promos(
            items=items_to_check,
            force_refresh=body.force_refresh,
        )
    except Exception as exc:
        logger.exception("check_magnum_promos failed")
        msg = str(exc) or type(exc).__name__
        raise HTTPException(status_code=502, detail=f"Не удалось проверить акции Magnum: {msg}")


@router.get("/api/favorites/brands")
def list_favorite_brands(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    favs = db.list_favorite_brands(household_id=hh_id)
    for f in favs:
        f["links"] = build_store_links(f["brand_title"])
    return {"favorites": favs}


@router.post("/api/favorites/brands")
def add_favorite_brand(request: Request, body: FavoriteBrandBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    try:
        fav = db.add_favorite_brand(
            brand_title=body.brand_title,
            product_name=body.product_name,
            catalog_id=body.catalog_id,
            note=body.note,
            household_id=hh_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    fav["links"] = build_store_links(fav["brand_title"])
    return {"favorite": fav}


@router.delete("/api/favorites/brands/{fav_id}")
def delete_favorite_brand(request: Request, fav_id: int) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    deleted = db.delete_favorite_brand(fav_id, household_id=hh_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Избранная позиция не найдена")
    return {"deleted": True, "id": fav_id}
