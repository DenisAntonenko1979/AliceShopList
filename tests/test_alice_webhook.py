import asyncio

from alice_shopping.alice import AliceDialogHandler
from alice_shopping.config import Settings
from alice_shopping.db import ShoppingDB
from alice_shopping.parser import HybridParser


def _make_handler(tmp_path):
    settings = Settings(db_path=tmp_path / "test.db", gemini_api_key="", mqtt_host="")
    db = ShoppingDB(settings.db_path)
    parser = HybridParser(settings)
    changes = []
    handler = AliceDialogHandler(db=db, parser=parser, settings=settings, on_change=lambda: changes.append(1))
    return handler, db, changes


def _req(command: str, *, is_new: bool = False):
    return {
        "session": {"new": is_new, "skill_id": "test-skill"},
        "request": {"command": command, "original_utterance": command},
    }


def test_ping_and_empty_entry(tmp_path):
    handler, db, _ = _make_handler(tmp_path)
    try:
        pong = asyncio.run(handler.handle(_req("ping", is_new=True)))
        assert pong["response"]["text"] == "pong"
        assert pong["response"]["end_session"] is True

        welcome = asyncio.run(handler.handle(_req("", is_new=True)))
        assert welcome["response"]["end_session"] is False
        assert "Список пока пуст" in welcome["response"]["text"]
    finally:
        db.close()


def test_one_shot_multi_item_and_edit_flow(tmp_path):
    handler, db, changes = _make_handler(tmp_path)
    try:
        # Однофразовый запрос: "Алиса, попроси Купить пожрать добавить хлеб и два литра молока"
        r1 = asyncio.run(handler.handle(_req("добавить хлеб и два литра молока", is_new=True)))
        assert r1["response"]["end_session"] is True
        assert "Хлеб" in r1["response"]["text"]
        assert "Молоко" in r1["response"]["text"]
        assert len(changes) == 1

        # Пользователь в HA поправил детали хлеба
        items = db.list_items()
        bread = next(i for i in items if i["name"] == "Хлеб")
        db.update_item(bread["id"], quantity=2, unit="бух", note="Бородинский")

        # В диалоге спрашиваем что в списке — Алиса зачитывает уже с правками из HA!
        r2 = asyncio.run(handler.handle(_req("что в списке", is_new=False)))
        assert r2["response"]["end_session"] is False
        assert "Бородинский" in r2["response"]["text"]

        # Голосом меняем молоко на 3 литра
        r3 = asyncio.run(handler.handle(_req("исправь молоко на 3 литра", is_new=False)))
        assert "3 л" in r3["response"]["text"]

        # Голосом удаляем хлеб
        r4 = asyncio.run(handler.handle(_req("убери хлеб", is_new=False)))
        assert "Убрала: Хлеб" in r4["response"]["text"]
        assert len(db.list_items(include_checked=False)) == 1

        # Выход
        r5 = asyncio.run(handler.handle(_req("хватит", is_new=False)))
        assert r5["response"]["end_session"] is True
    finally:
        db.close()
