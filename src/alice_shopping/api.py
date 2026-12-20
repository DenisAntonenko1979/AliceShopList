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
from .routes import catalog_history_router, culinary_router, prices_router, shopping_router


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

    app.include_router(shopping_router)
    app.include_router(catalog_history_router)
    app.include_router(culinary_router)
    app.include_router(prices_router)

    return app
