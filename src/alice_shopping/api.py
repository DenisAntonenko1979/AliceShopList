from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import __version__
from .ai_features import CulinaryAIService
from .alice import AliceDialogHandler
from .config import Settings, get_settings
from .db import ShoppingDB
from .mqtt_sync import MqttSync
from .parser import HybridParser
from .routes import (
    catalog_history_router,
    culinary_router,
    prices_router,
    shopping_router,
    webapp_router,
)
from .tg_bot import FamilyTelegramBot


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    db = ShoppingDB(cfg.db_path, tz_name=cfg.tz)
    parser = HybridParser(cfg)
    ai_service = CulinaryAIService(cfg, db)
    mqtt_sync = MqttSync(cfg, db)
    tg_bot = FamilyTelegramBot(cfg, db, parser, ai_service)

    def _on_alice_change(
        *,
        household_id: str = "home",
        immediate_telegram: bool = False,
        force_new_telegram: bool = False,
        debounce_seconds: float | None = None,
    ) -> None:
        if household_id == "home":
            mqtt_sync.notify_change(
                immediate_telegram=immediate_telegram,
                force_new_telegram=force_new_telegram,
                debounce_seconds=debounce_seconds,
            )
        tg_bot.schedule_notify_household(household_id, force_new=force_new_telegram)

    def _on_alice_session_end(*, household_id: str = "home") -> None:
        if household_id == "home":
            mqtt_sync.flush_telegram_if_changed()
        tg_bot.schedule_notify_household(household_id, force_new=False)

    alice_handler = AliceDialogHandler(
        db=db,
        parser=parser,
        settings=cfg,
        on_change=_on_alice_change,
        on_session_end=_on_alice_session_end,
        ai_service=ai_service,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        mqtt_sync.start()
        await tg_bot.start()
        yield
        await tg_bot.stop()
        mqtt_sync.stop()
        db.close()

    app = FastAPI(
        title="Alice Shopping List API",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.db = db
    app.state.mqtt = mqtt_sync
    app.state.tg_bot = tg_bot
    app.state.parser = parser
    app.state.ai = ai_service
    app.state.alice = alice_handler
    app.state.settings = cfg

    app.include_router(shopping_router)
    app.include_router(catalog_history_router)
    app.include_router(culinary_router)
    app.include_router(prices_router)
    app.include_router(webapp_router)

    return app
