from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from alice_shopping.api import create_app
from alice_shopping.config import Settings


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        db_path=str(tmp_path / "multi_hh.db"),
        mqtt_host="",
        gemini_api_key="",
        telegram_bot_token="",
        telegram_admin_ids="404505",
        public_base_url="https://example.ui.nabu.casa",
    )


def _alice_payload(command: str, *, user_id: str, is_new: bool = True) -> dict:
    return {
        "meta": {"locale": "ru-RU"},
        "session": {
            "new": is_new,
            "session_id": f"sess-{user_id}",
            "user": {"user_id": user_id},
        },
        "request": {
            "command": command,
            "original_utterance": command,
            "type": "SimpleUtterance",
        },
        "version": "1.0",
    }


def test_multi_household_strict_isolation_and_webapp_routes(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        db = app.state.db

        # 1. Создаём приглашение для новой семьи «Мама» и активируем его
        inv = db.create_new_household_invite("Мама", created_by="admin")
        assert inv["code"].startswith("FAM-")
        mom_hh, status = db.redeem_telegram_invite(inv["code"], chat_id=10001, user_name="Мама")
        assert status == "created"
        assert mom_hh is not None
        mom_token = mom_hh["webapp_token"]

        # 2. Добавляем товар в 'home' (без токена) и в семью «Мама» (с X-Webapp-Token)
        r_home = client.post("/api/items", json={"name": "Кофе домашний", "quantity": 1, "unit": "уп"})
        assert r_home.status_code == 200
        home_item_id = r_home.json()["item"]["id"]
        home_list_id = r_home.json()["item"]["list_id"]

        mom_headers = {"X-Webapp-Token": mom_token}
        r_mom = client.post(
            "/api/items",
            json={"name": "Кефир мамин", "quantity": 2, "unit": "л"},
            headers=mom_headers,
        )
        assert r_mom.status_code == 200
        mom_item_id = r_mom.json()["item"]["id"]

        # 3. Проверяем полную изоляцию state, catalog, history, recipes и deals
        home_state = client.get("/api/state").json()
        mom_state = client.get("/api/state", headers=mom_headers).json()
        assert [i["name"] for i in home_state["items"]] == ["Кофе домашний"]
        assert [i["name"] for i in mom_state["items"]] == ["Кефир мамин"]
        assert mom_state["household"]["name"] == "Мама"

        # Мама НЕ может прочитать/изменить/удалить товар или список из 'home'
        assert client.patch(f"/api/items/{home_item_id}", json={"checked": True}, headers=mom_headers).status_code == 404
        assert client.delete(f"/api/items/{home_item_id}", headers=mom_headers).status_code == 404
        assert client.patch(f"/api/lists/{home_list_id}", json={"title": "Взлом"}, headers=mom_headers).status_code == 404

        # И 'home' не может трогать чужой товар по ID
        assert client.delete(f"/api/items/{mom_item_id}").status_code == 404

        # Невалидный токен -> 403
        assert client.get("/api/state", headers={"X-Webapp-Token": "wrong_token"}).status_code == 403

        # 4. Проверяем Mini App HTML и статический JS
        page_ok = client.get(f"/webapp/{mom_token}")
        assert page_ok.status_code == 200
        assert "Мама" in page_ok.text
        assert "alice-shopping-card" in page_ok.text

        page_bad = client.get("/webapp/invalid-token")
        assert page_bad.status_code == 403

        js_resp = client.get("/webapp-static/alice-shopping-card.js")
        assert js_resp.status_code == 200
        assert "no-cache" in js_resp.headers.get("cache-control", "")

        # 5. Отзыв доступа (revoke) мгновенно блокирует и API, и Mini App
        assert db.revoke_household(mom_hh["id"]) is True
        assert client.get("/api/state", headers=mom_headers).status_code == 403
        assert client.get(f"/webapp/{mom_token}").status_code == 403

        # Восстановление (restore) возвращает доступ
        assert db.restore_household(mom_hh["id"]) is True
        assert client.get("/api/state", headers=mom_headers).status_code == 200


def test_alice_multi_household_auto_bind_and_4digit_linking(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        db = app.state.db

        # 1. Первый владелец с Яндекс ID автоматически привязывается к 'home' (бесшовный апгрейд)
        r1 = client.post("/alice/webhook", json=_alice_payload("добавь сыр", user_id="yandex-owner-1"))
        assert r1.status_code == 200
        assert "Сыр" in r1.json()["response"]["text"]
        assert len(db.list_items(household_id="home")) == 1

        # 2. Незнакомая Станция родственника -> просит 4-значный код из бота
        r2 = client.post("/alice/webhook", json=_alice_payload("добавь яблоки", user_id="yandex-sister-2"))
        assert r2.status_code == 200
        assert "четырёхзначный код" in r2.json()["response"]["text"]
        assert len(db.list_items(household_id="home")) == 1

        # 3. Создаём семью «Сестра» и генерируем 4-значный код привязки Алисы
        inv = db.create_new_household_invite("Сестра")
        sister_hh, _ = db.redeem_telegram_invite(inv["code"], chat_id=20002, user_name="Ольга")
        assert sister_hh is not None
        code_info = db.create_alice_link_code(sister_hh["id"])
        code = code_info["code"]
        assert len(code) == 4

        # Сестра диктует код Алисе
        r3 = client.post(
            "/alice/webhook",
            json=_alice_payload(f"код {code}", user_id="yandex-sister-2", is_new=False),
        )
        assert r3.status_code == 200
        assert "Сестра" in r3.json()["response"]["text"]

        # Теперь её голосовые покупки попадают строго в семью «Сестра», а не в 'home'!
        r4 = client.post(
            "/alice/webhook",
            json=_alice_payload("добавь яблоки 1 кг и творог", user_id="yandex-sister-2"),
        )
        assert r4.status_code == 200
        home_names = [i["name"] for i in db.list_items(household_id="home")]
        sister_names = [i["name"] for i in db.list_items(household_id=sister_hh["id"])]
        assert home_names == ["Сыр"]
        assert sorted(sister_names) == ["Творог", "Яблоки"]


def test_family_telegram_bot_invite_and_shopping_flow(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    bot = app.state.tg_bot
    bot.bot_username = "TestFamily_bot"
    sent_calls: list[tuple[str, dict]] = []

    async def fake_tg(method: str, payload: dict | None = None):
        sent_calls.append((method, payload or {}))
        if method == "sendMessage":
            return {"message_id": len(sent_calls) + 100}
        return True

    bot._tg = fake_tg  # type: ignore[method-assign]

    async def _run() -> None:
        # 1. Чужой пользователь без приглашения получает вежливый отказ
        await bot.handle_update(
            {
                "message": {
                    "message_id": 1,
                    "chat": {"id": 99999, "type": "private"},
                    "from": {"id": 99999, "first_name": "Чужой"},
                    "text": "/start",
                }
            }
        )
        assert any("только по приглашению" in c[1].get("text", "") for c in sent_calls)

        # 2. Админ создаёт приглашение /invite Брат
        sent_calls.clear()
        await bot.handle_update(
            {
                "message": {
                    "message_id": 2,
                    "chat": {"id": 404505, "type": "private"},
                    "from": {"id": 404505, "first_name": "Админ"},
                    "text": "/invite Брат",
                }
            }
        )
        invite_msg = sent_calls[-1][1]["text"]
        assert "FAM-" in invite_msg
        code = [w.strip("()") for w in invite_msg.split() if w.strip("()").startswith("FAM-")][0]

        # 3. Брат активирует /start FAM-...
        sent_calls.clear()
        await bot.handle_update(
            {
                "message": {
                    "message_id": 3,
                    "chat": {"id": 55501, "type": "private"},
                    "from": {"id": 55501, "first_name": "Сергей"},
                    "text": f"/start {code}",
                }
            }
        )
        assert any("Добро пожаловать" in c[1].get("text", "") for c in sent_calls)
        binding = app.state.db.get_telegram_binding(55501)
        assert binding is not None
        assert binding["household_name"] == "Брат"

        # 4. Брат пишет список обычным текстом
        sent_calls.clear()
        await bot.handle_update(
            {
                "message": {
                    "message_id": 4,
                    "chat": {"id": 55501, "type": "private"},
                    "from": {"id": 55501, "first_name": "Сергей"},
                    "text": "хлеб и молоко 2л",
                }
            }
        )
        bro_items = app.state.db.list_items(household_id=binding["household_id"])
        assert sorted(i["name"] for i in bro_items) == ["Молоко", "Хлеб"]
        assert app.state.db.list_items(household_id="home") == []

        # 5. Брат запрашивает код подключения Алисы
        sent_calls.clear()
        await bot.handle_update(
            {
                "message": {
                    "message_id": 5,
                    "chat": {"id": 55501, "type": "private"},
                    "from": {"id": 55501, "first_name": "Сергей"},
                    "text": "🎙️ Подключить Алису",
                }
            }
        )
        assert any("Привязка Яндекс Станции" in c[1].get("text", "") for c in sent_calls)

    asyncio.run(_run())
