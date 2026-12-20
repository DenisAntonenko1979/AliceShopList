from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from ..analytics import guess_is_packaged
from ..categories import categories_as_dicts
from ..platforms import KNOWN_STORES, build_store_links
from ..schemas import MagnumPromosBody, PriceCompareBody

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/analytics/packaged")
def get_packaged_analytics(
    request: Request,
    days: int = Query(default=90, ge=0, le=3650),
) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    data = db.get_packaged_value_analytics(days=None if days == 0 else days, currency=cfg.currency)
    data["categories"] = categories_as_dicts()
    data["known_stores"] = list(KNOWN_STORES)
    return data


@router.get("/api/platforms/links")
def get_platform_links(q: str = Query(default="", max_length=160)) -> dict[str, Any]:
    return {"query": q, "links": build_store_links(q)}


@router.post("/api/prices/compare")
async def compare_online_prices(request: Request, body: PriceCompareBody) -> dict[str, Any]:
    ai_service = request.app.state.ai
    try:
        return await ai_service.compare_online_prices(
            product_name=body.product,
            note=body.note,
            catalog_id=body.catalog_id,
            force_refresh=body.force_refresh,
        )
    except Exception as exc:
        logger.exception("compare_online_prices failed")
        msg = str(exc) or type(exc).__name__
        raise HTTPException(status_code=502, detail=f"Не удалось сравнить онлайн-цены: {msg}")


@router.post("/api/prices/magnum-promos")
async def check_magnum_promos(request: Request, body: MagnumPromosBody) -> dict[str, Any]:
    db = request.app.state.db
    ai_service = request.app.state.ai

    items_to_check: list[str] = []
    if body.items:
        items_to_check = [s.strip() for s in body.items if s and s.strip()]
    else:
        active_list = db.get_list(body.list_id) if body.list_id else db.get_active_list()
        if active_list:
            for it in db.list_items(include_checked=False, list_id=active_list["id"]):
                card = db.find_catalog_entry(it["name"])
                is_pack = (card["is_packaged"] if card else False) or guess_is_packaged(it["name"], it["unit"], it["note"])
                if is_pack:
                    label = f"{it['name']} {it['note']}".strip()
                    items_to_check.append(label)
        # Если в текущем списке мало фасовки — дополняем популярными фасованными карточками
        if len(items_to_check) < 6:
            for card in db.list_all_catalog(limit=80):
                if card["is_packaged"]:
                    label = f"{card['display_name']} {card['default_note']}".strip()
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
