from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from ..categories import categories_as_dicts
from ..schemas import MergeCatalogBody, UpdateCatalogBody, UpdateHistoryBody
from .deps import notify_household_change, resolve_household_id

router = APIRouter()


@router.get("/api/catalog")
def list_catalog(request: Request, q: str = Query(default="", max_length=120)) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    return {
        "catalog": db.list_all_catalog(query=q, limit=200, household_id=hh_id),
        "currency": cfg.currency,
        "categories": categories_as_dicts(),
    }


@router.patch("/api/catalog/{entry_id}")
def update_catalog(request: Request, entry_id: int, body: UpdateCatalogBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    if not db.get_catalog_entry(entry_id, household_id=hh_id):
        raise HTTPException(status_code=404, detail="Catalog entry not found")
    updated = db.update_catalog_entry(
        entry_id,
        display_name=body.display_name,
        default_qty=body.default_qty,
        default_unit=body.default_unit,
        category=body.category,
        default_note=body.default_note,
        aliases=body.aliases,
        is_packaged=body.is_packaged,
        price_mode=body.price_mode,
        preferred_sku=body.preferred_sku,
        last_price=body.last_price,
        clear_price=body.clear_price,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Catalog entry not found")
    notify_household_change(request, hh_id)
    return {"entry": updated, "version": db.get_version()}


@router.post("/api/catalog/merge")
def merge_catalog(request: Request, body: MergeCatalogBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    if not db.get_catalog_entry(body.source_id, household_id=hh_id) or not db.get_catalog_entry(
        body.target_id, household_id=hh_id
    ):
        raise HTTPException(status_code=404, detail="Catalog entry not found")
    merged = db.merge_catalog_entries(body.source_id, body.target_id)
    if not merged:
        raise HTTPException(status_code=404, detail="Catalog entry not found")
    notify_household_change(request, hh_id)
    return {"entry": merged, "version": db.get_version()}


@router.delete("/api/catalog/{entry_id}")
def delete_catalog_entry(request: Request, entry_id: int) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    ok = db.delete_catalog_entry(entry_id, household_id=hh_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Catalog entry not found")
    return {"deleted": True}


@router.get("/api/history")
def get_history(request: Request, days: int = Query(default=30, ge=0, le=3650)) -> dict[str, Any]:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    stats = db.get_history_stats(days=None if days == 0 else days, household_id=hh_id)
    stats["currency"] = cfg.currency
    stats["categories"] = categories_as_dicts()
    return stats


@router.patch("/api/history/{entry_id}")
def update_history(request: Request, entry_id: int, body: UpdateHistoryBody) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    updated = db.update_history_entry(
        entry_id,
        price=body.price,
        clear_price=body.clear_price,
        quantity=body.quantity,
        unit=body.unit,
        note=body.note,
        store=body.store,
        household_id=hh_id,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="History entry not found")
    return {"entry": updated}


@router.delete("/api/history/{entry_id}")
def delete_history(request: Request, entry_id: int) -> dict[str, Any]:
    db = request.app.state.db
    hh_id = resolve_household_id(request)
    ok = db.delete_history_entry(entry_id, household_id=hh_id)
    if not ok:
        raise HTTPException(status_code=404, detail="History entry not found")
    return {"deleted": True}


@router.get("/api/history/export.csv")
def export_history_csv(request: Request, days: int = Query(default=0, ge=0, le=3650)) -> Response:
    db = request.app.state.db
    cfg = request.app.state.settings
    hh_id = resolve_household_id(request)
    entries = db.list_history(days=None if days == 0 else days, limit=10000, household_id=hh_id)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        ["Дата (UTC)", "Товар", "Количество", "Ед.", "Отдел", "Цена", "Валюта", "Заметка", "Кто добавил", "Источник"]
    )
    for e in entries:
        writer.writerow(
            [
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
            ]
        )
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="shopping_history.csv"'},
    )
