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

router = APIRouter()


def _resolve_actor(explicit: str | None, header_val: str | None, default: str = "Семья") -> str:
    return (explicit or (unquote(header_val) if header_val else "") or default).strip() or default


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    ai_service = request.app.state.ai
    return {
        "status": "ok",
        "version": __version__,
        "list_version": db.get_version(),
        "unchecked_count": len(db.list_items(include_checked=False)),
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

    active_lists = db.list_shopping_lists(status="active", limit=20)
    current_list = db.get_list(list_id) if list_id is not None else None
    if not current_list:
        current_list = db.get_active_list()
        if not any(lst["id"] == current_list["id"] for lst in active_lists):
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


@router.get("/api/lists")
def get_lists(request: Request, status: str | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    return {"lists": db.list_shopping_lists(status=status, limit=50)}


@router.post("/api/lists")
def create_list(request: Request, body: CreateListBody) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    new_lst, carried = db.create_list(
        title=body.title,
        close_previous=body.close_previous,
        carry_over_unchecked=body.carry_over_unchecked,
    )
    mqtt_sync.notify_change(immediate_telegram=True, force_new_telegram=True)
    return {"list": new_lst, "carried": carried, "version": db.get_version()}


@router.patch("/api/lists/{list_id}")
def rename_list(request: Request, list_id: int, body: RenameListBody) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    updated = db.rename_list(list_id, body.title)
    if not updated:
        raise HTTPException(status_code=404, detail="List not found")
    mqtt_sync.notify_change()
    return {"list": updated, "version": db.get_version()}


@router.post("/api/lists/{list_id}/complete")
def complete_list(request: Request, list_id: int, body: CompleteListBody) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    closed, next_lst, carried = db.complete_list(
        list_id,
        carry_over_unchecked=body.carry_over_unchecked,
        new_title=body.new_title,
    )
    if not closed:
        raise HTTPException(status_code=404, detail="List not found")
    mqtt_sync.notify_change(immediate_telegram=True, force_new_telegram=True)
    return {"completed": closed, "next_list": next_lst, "carried": carried, "version": db.get_version()}


@router.post("/api/items")
def create_item(
    request: Request,
    body: CreateItemBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    actor = _resolve_actor(body.added_by, x_ha_user)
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


@router.post("/api/items/quick")
async def quick_add(
    request: Request,
    body: QuickAddBody,
    x_ha_user: str | None = Header(default=None),
) -> dict[str, Any]:
    """Умный быстрый ввод одной строкой, например: 'хлеб, 2 л молока, сыр 300 г'."""
    db = request.app.state.db
    parser = request.app.state.parser
    mqtt_sync = request.app.state.mqtt
    actor = _resolve_actor(body.added_by, x_ha_user)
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


@router.patch("/api/items/{item_id}")
def update_item(request: Request, item_id: int, body: UpdateItemBody) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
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
            store=body.store or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="Item not found")
    mqtt_sync.notify_change()
    return {"item": updated, "version": db.get_version()}


@router.delete("/api/items/{item_id}")
def delete_item(request: Request, item_id: int) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    try:
        ok = db.delete_item(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Item not found")
    mqtt_sync.notify_change()
    return {"deleted": True, "version": db.get_version()}


@router.post("/api/items/clear-checked")
def clear_checked(request: Request, list_id: int | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    removed = db.clear_checked(list_id=list_id)
    if removed > 0:
        mqtt_sync.notify_change()
    return {"removed": removed, "version": db.get_version()}


@router.post("/api/items/clear-all")
def clear_all(request: Request, list_id: int | None = Query(default=None)) -> dict[str, Any]:
    db = request.app.state.db
    mqtt_sync = request.app.state.mqtt
    removed = db.clear_all(list_id=list_id)
    if removed > 0:
        mqtt_sync.notify_change()
    return {"removed": removed, "version": db.get_version()}


@router.post("/api/telegram/sync")
def sync_telegram(request: Request, body: TelegramSyncBody) -> dict[str, Any]:
    mqtt_sync = request.app.state.mqtt
    text = mqtt_sync.trigger_telegram_sync(force_new=body.force_new)
    return {"ok": True, "force_new": body.force_new, "preview": text}


@router.get("/api/telegram/preview")
def preview_telegram(request: Request) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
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
