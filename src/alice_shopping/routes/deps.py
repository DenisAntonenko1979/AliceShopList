from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request


def resolve_household(request: Request) -> dict[str, Any]:
    """Определяет семью по заголовку X-Webapp-Token (или ?token=). Без токена — основная семья 'home'."""
    db = request.app.state.db
    token = (request.headers.get("x-webapp-token") or request.query_params.get("token") or "").strip()
    if not token:
        hh = db.get_household("home")
        if hh:
            return hh
        return {"id": "home", "name": "Мой дом", "webapp_token": "", "active": True}

    hh = db.get_household_by_token(token)
    if not hh:
        raise HTTPException(status_code=403, detail="Недействительный или отозванный токен семьи")
    return hh


def resolve_household_id(request: Request) -> str:
    return str(resolve_household(request)["id"])


def require_owned_list(db: Any, list_id: int | None, household_id: str) -> dict[str, Any] | None:
    if list_id is None:
        return None
    lst = db.get_list(list_id)
    if not lst or lst["household_id"] != household_id:
        raise HTTPException(status_code=404, detail="List not found")
    return lst


def notify_household_change(
    request: Request,
    household_id: str,
    *,
    immediate_telegram: bool = False,
    force_new_telegram: bool = False,
    debounce_seconds: float | None = None,
) -> None:
    """Уведомляет MQTT/HA (только для 'home') и Telegram-бота (для любой привязанной семьи)."""
    if household_id == "home":
        mqtt_sync = getattr(request.app.state, "mqtt", None)
        if mqtt_sync is not None:
            mqtt_sync.notify_change(
                immediate_telegram=immediate_telegram,
                force_new_telegram=force_new_telegram,
                debounce_seconds=debounce_seconds,
            )

    tg_bot = getattr(request.app.state, "tg_bot", None)
    if tg_bot is not None:
        tg_bot.schedule_notify_household(household_id, force_new=force_new_telegram)
