from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Header, HTTPException, Query, Request

from .. import __version__
from ..categories import VALID_UNITS, categories_as_dicts
from ..formatter import format_telegram_message
from ..schemas import (
    CompleteListBody,
    CreateItemBody,
    CreateListBody,
    QuickAddBody,
    RenameListBody,
    TelegramSyncBody,
    UpdateItemBody,
)
from .deps import (
    notify_household_change,
    require_owned_list,
    resolve_household,
    resolve_household_id,
)

router = APIRouter()


def _resolve_actor(explicit: str | None, header_val: str | None, default: str = "Семья") -> str:
    return (explicit or (unquote(header_val) if header_val else "") or default).strip() or default


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    ai_service = request.app.state.ai
    tg_bot = getattr(request.app.state, "tg_bot", None)
    return {
        "status": "ok",
        "version": __version__,
        "list_version": db.get_version(),
        "unchecked_count": len(db.list_items(include_checked=False, household_id="home")),
        "households_count": len(db.list_households()),
        "tg_bot_running": bool(tg_bot and tg_bot.is_running),
        "ai": ai_service.get_stats(),
    }


@router.post("/alice/webhook")
async def alice_webhook(request: Request) -> dict[str, Any]:
    payload = await request.json()
    return await request.app.state.alice.handle(payload)


@router.get("/api/state")
def get_state(request: Request, list_id: int | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh = resolve_household(request)
    hh_id = str(hh["id"])

    active_lists = db.list_shopping_lists(status="active", household_id=hh_id, limit=20)
    current_list = None
    if list_id is not None:
        cand = db.get_list(list_id)
        if cand and cand["household_id"] == hh_id:
            current_list = cand
    if not current_list:
        current_list = db.get_active_list(household_id=hh_id)
        if not any(lst["id"] == current_list["id"] for lst in active_lists):
            active_lists = [current_list] + active_lists

    items = db.list_items(include_checked=True, list_id=current_list["id"], household_id=hh_id)
    frequent = db.list_frequent_catalog(limit=16, exclude_active=True, list_id=current_list["id"], household_id=hh_id)
    catalog_all = db.list_all_catalog(limit=200, household_id=hh_id)
    fav_brands = db.list_favorite_brands(household_id=hh_id)
    return {
        "version": db.get_version(),
        "skill_name": cfg.alice_skill_name,
        "currency": cfg.currency,
        "household": {"id": hh_id, "name": hh["name"]},
        "current_list": current_list,
        "active_lists": active_lists,
        "categories": categories_as_dicts(),
        "units": list(VALID_UNITS),
        "items": items,
        "frequent": frequent,
        "catalog": catalog_all,
        "favorite_brands": fav_brands,
        "unchecked_count": sum(1 for it in items if not it["checked"]),
        "checked_count": sum(1 for it in items if it["checked"]),
    }


@router.get("/api/lists")
def get_lists(request: Request, status: str | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    return {"lists": db.list_shopping_lists(status=status, household_id=hh_id, limit=50)}


@router.post("/api/lists")
def create_list(request: Request, body: CreateListBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    new_lst, carried = db.create_list(
        title=body.title,
        close_previous=body.close_previous,
        carry_over_unchecked=body.carry_over_unchecked,
        household_id=hh_id,
    )
    notify_household_change(request, hh_id, immediate_telegram=True, force_new_telegram=True)
    return {"list": new_lst, "carried": carried, "version": db.get_version()}


@router.patch("/api/lists/{list_id}")
def rename_list(request: Request, list_id: int, body: RenameListBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, list_id, hh_id)
    updated = db.rename_list(list_id, body.title)
    if not updated:
        raise HTTPException(status_code=404, detail="List not found")
    notify_household_change(request, hh_id)
    return {"list": updated, "version": db.get_version()}


@router.post("/api/lists/{list_id}/complete")
def complete_list(request: Request, list_id: int, body: CompleteListBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, list_id, hh_id)
    closed, next_lst, carried = db.complete_list(
        list_id,
        carry_over_unchecked=body.carry_over_unchecked,
        new_title=body.new_title,
    )
    if not closed:
        raise HTTPException(status_code=404, detail="List not found")
    notify_household_change(request, hh_id, immediate_telegram=True, force_new_telegram=True)
    return {"completed": closed, "next_list": next_lst, "carried": carried, "version": db.get_version()}


@router.post("/api/items")
def create_item(
    request: Request,
    body: CreateItemBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)
    actor = _resolve_actor(body.added_by, x_ha_user)
    item, action = db.add_item(
        name=body.name,
        quantity=body.quantity,
        unit=body.unit,
        category=body.category,
        note=body.note,
        added_by=actor,
        source="ha" if hh_id == "home" else "webapp",
        explicit_qty=body.quantity is not None,
        explicit_unit=body.unit is not None,
        explicit_category=body.category is not None,
        list_id=body.list_id,
        household_id=hh_id,
    )
    notify_household_change(request, hh_id, force_new_telegram=(action == "created_new_list"))
    return {"item": item, "action": action, "version": db.get_version()}


@router.post("/api/items/quick")
async def quick_add(
    request: Request,
    body: QuickAddBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    """Умный быстрый ввод одной строкой, например: 'хлеб, 2 л молока, сыр 300 г'."""
    db = request.app.state.db
    parser = request.app.state.parser
    hh_id = resolve_household_id(request)
    require_owned_list(db, body.list_id, hh_id)
    actor = _resolve_actor(body.added_by, x_ha_user)
    src = "ha" if hh_id == "home" else "webapp"
    parsed, used_ai = await parser.parse(body.text, use_ai=body.use_ai)
    if not parsed.items:
        item, action = db.add_item(
            name=body.text.strip(),
            added_by=actor,
            source=src,
            list_id=body.list_id,
            household_id=hh_id,
        )
        notify_household_change(request, hh_id, force_new_telegram=(action == "created_new_list"))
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
            source=src,
            explicit_qty=p_item.explicit_qty,
            explicit_unit=p_item.explicit_unit,
            explicit_category=used_ai,
            list_id=target_list_id,
            household_id=hh_id,
        )
        if action == "created_new_list":
            started_new = True
            target_list_id = item["list_id"]
        created.append(item)
        actions.append(action)

    notify_household_change(request, hh_id, force_new_telegram=started_new)
    return {"items": created, "actions": actions, "used_ai": used_ai, "version": db.get_version()}


@router.patch("/api/items/{item_id}")
def update_item(request: Request, item_id: int, body: UpdateItemBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    if not db.get_item(item_id, household_id=hh_id):
        raise HTTPException(status_code=404, detail="Item not found")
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
            event_source="ha" if hh_id == "home" else "webapp",
            store=body.store or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="Item not found")
    notify_household_change(request, hh_id)
    return {"item": updated, "version": db.get_version()}


@router.delete("/api/items/{item_id}")
def delete_item(request: Request, item_id: int) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    if not db.get_item(item_id, household_id=hh_id):
        raise HTTPException(status_code=404, detail="Item not found")
    try:
        ok = db.delete_item(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Item not found")
    notify_household_change(request, hh_id)
    return {"deleted": True, "version": db.get_version()}


@router.post("/api/items/clear-checked")
def clear_checked(request: Request, list_id: int | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, list_id, hh_id)
    removed = db.clear_checked(list_id=list_id, household_id=hh_id)
    if removed > 0:
        notify_household_change(request, hh_id)
    return {"removed": removed, "version": db.get_version()}


@router.post("/api/items/clear-all")
def clear_all(request: Request, list_id: int | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    require_owned_list(db, list_id, hh_id)
    removed = db.clear_all(list_id=list_id, household_id=hh_id)
    if removed > 0:
        notify_household_change(request, hh_id)
    return {"removed": removed, "version": db.get_version()}


@router.post("/api/telegram/sync")
def sync_telegram(request: Request, body: TelegramSyncBody) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    if hh_id == "home":
        mqtt_sync = request.app.state.mqtt
        text = mqtt_sync.trigger_telegram_sync(force_new=body.force_new)
        tg_bot = getattr(request.app.state, "tg_bot", None)
        if tg_bot is not None:
            tg_bot.schedule_notify_household(hh_id, force_new=body.force_new)
        return {"ok": True, "force_new": body.force_new, "preview": text}

    tg_bot = getattr(request.app.state, "tg_bot", None)
    if tg_bot is not None:
        tg_bot.schedule_notify_household(hh_id, force_new=body.force_new)
    active_list = db.get_active_list(household_id=hh_id)
    items = db.list_items(include_checked=True, list_id=active_list["id"], household_id=hh_id)
    text = format_telegram_message(
        items,
        tz_name=cfg.tz,
        currency=cfg.currency,
        list_title=active_list["title"],
    )
    return {"ok": True, "force_new": body.force_new, "preview": text}


@router.get("/api/telegram/preview")
def preview_telegram(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    active_list = db.get_active_list(household_id=hh_id)
    items = db.list_items(include_checked=True, list_id=active_list["id"], household_id=hh_id)
    return {
        "text": format_telegram_message(
            items,
            tz_name=cfg.tz,
            currency=cfg.currency,
            list_title=active_list["title"],
        )
    }
