from urllib.parse import quote

from fastapi.testclient import TestClient

from alice_shopping.api import create_app
from alice_shopping.config import Settings
from alice_shopping.formatter import format_telegram_keyboard, format_telegram_message


def test_api_crud_habits_and_telegram_preview(tmp_path):
    settings = Settings(db_path=tmp_path / "shop.db", gemini_api_key="", mqtt_host="")
    app = create_app(settings)

    with TestClient(app) as client:
        # 1. Быстрое добавление от пользователя с кириллическим именем в заголовке X-HA-User
        r = client.post(
            "/api/items/quick",
            json={"text": "хлеб, 2 л молока 3.2%", "use_ai": False},
            headers={"X-HA-User": quote("Денис", safe="")},
        )
        assert r.status_code == 200
        body = r.json()
        assert len(body["items"]) == 2
        assert body["items"][0]["added_by"] == "Денис"

        # 2. Редактируем хлеб в HA (уточняем вес и заметку) -> привычка должна запомниться
        bread = next(i for i in body["items"] if i["name"] == "Хлеб")
        r_upd = client.patch(
            f"/api/items/{bread['id']}",
            json={"quantity": 1, "unit": "бух", "note": "Бородинский"},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["item"]["unit"] == "бух"
        assert r_upd.json()["item"]["note"] == "Бородинский"

        # 3. Отмечаем хлеб купленным и очищаем купленное
        client.patch(f"/api/items/{bread['id']}", json={"checked": True})
        r_clr = client.post("/api/items/clear-checked")
        assert r_clr.json()["removed"] == 1

        # 4. Проверяем блок «Часто берём» — хлеб там с запомненной фасовкой
        st = client.get("/api/state").json()
        freq_bread = next(f for f in st["frequent"] if f["display_name"] == "Хлеб")
        assert freq_bread["default_unit"] == "бух"
        assert freq_bread["default_note"] == "Бородинский"

        # 5. Снова добавляем «хлеб» голосом без деталей — подтягиваются запомненные параметры!
        r_alice = client.post(
            "/alice/webhook",
            json={
                "session": {"new": True},
                "request": {"command": "добавь хлеб", "original_utterance": "добавь хлеб"},
            },
        )
        assert r_alice.status_code == 200
        st2 = client.get("/api/state").json()
        bread2 = next(i for i in st2["items"] if i["name"] == "Хлеб")
        assert bread2["unit"] == "бух"
        assert bread2["note"] == "Бородинский"

        # 6. Проверяем форматирование единого поста и inline-кнопок для Telegram
        tg_text = format_telegram_message(st2["items"])
        assert "🛒 Список покупок (2 к покупке)" in tg_text
        assert "🥖 Хлеб и выпечка:" in tg_text
        assert "⬜ Хлеб — 1 бух (Бородинский)" in tg_text
        assert "🥛 Молочка и яйца:" in tg_text
        assert "⬜ Молоко — 2 л (3.2%)" in tg_text

        kb = format_telegram_keyboard(st2["items"])
        assert len(kb) == 1  # 2 кнопки в одном ряду
        assert "⬜ Хлеб · 1 бух:/shop_toggle " in kb[0]
        assert "⬜ Молоко · 2 л:/shop_toggle " in kb[0]


def test_purchase_history_analytics_and_undo(tmp_path):
    settings = Settings(db_path=tmp_path / "hist.db", gemini_api_key="", mqtt_host="", currency="₸")
    app = create_app(settings)

    with TestClient(app) as client:
        r1 = client.post("/api/items", json={"name": "Пельмени", "quantity": 1, "unit": "пач", "category": "frozen"})
        r2 = client.post("/api/items", json={"name": "Вино", "quantity": 1, "unit": "бут", "category": "drinks"})
        id1 = r1.json()["item"]["id"]
        id2 = r2.json()["item"]["id"]

        # Купили пельмени -> запись в истории
        client.patch(f"/api/items/{id1}", json={"checked": True})
        h1 = client.get("/api/history?days=30").json()
        assert h1["total_purchases"] == 1

        # Случайно сняли галочку -> запись откатилась, нет дубля
        client.patch(f"/api/items/{id1}", json={"checked": False})
        h2 = client.get("/api/history?days=30").json()
        assert h2["total_purchases"] == 0

        # Снова отметили оба товара купленными и добавили цены
        client.patch(f"/api/items/{id1}", json={"checked": True})
        client.patch(f"/api/items/{id2}", json={"checked": True})
        h3 = client.get("/api/history?days=30").json()
        assert h3["total_purchases"] == 2
        assert h3["unique_products"] == 2

        e_pelmeni = next(e for e in h3["entries"] if e["name"] == "Пельмени")
        e_wine = next(e for e in h3["entries"] if e["name"] == "Вино")
        client.patch(f"/api/history/{e_pelmeni['id']}", json={"price": 2450, "note": "Magnum"})
        client.patch(f"/api/history/{e_wine['id']}", json={"price": 4500})

        h4 = client.get("/api/history?days=30").json()
        assert h4["total_spent"] == 6950
        assert h4["priced_count"] == 2
        assert h4["currency"] == "₸"
        assert h4["by_category"][0]["category"] == "drinks"
        assert h4["by_category"][0]["spent"] == 4500

        # CSV экспорт
        csv_resp = client.get("/api/history/export.csv?days=30")
        assert csv_resp.status_code == 200
        assert "Пельмени" in csv_resp.text
        assert "2450" in csv_resp.text

        # Проверяем check-off с ценой сразу + запоминание last_price в каталоге
        r3 = client.post("/api/items", json={"name": "Сыр", "quantity": 300, "unit": "г", "category": "dairy"})
        cheese_id = r3.json()["item"]["id"]
        client.patch(f"/api/items/{cheese_id}", json={"checked": True, "price": 1900})
        st = client.get("/api/state").json()
        cheese_checked = next(i for i in st["items"] if i["id"] == cheese_id)
        assert cheese_checked["price"] == 1900
        # Очищаем и добавляем Сыр снова -> last_price должен подставиться!
        client.post("/api/items/clear-checked")
        r4 = client.post("/api/items", json={"name": "Сыр"})
        assert r4.json()["item"]["last_price"] == 1900


def test_shopping_lists_auto_rollover_and_freeze(tmp_path):
    settings = Settings(db_path=tmp_path / "trips.db", gemini_api_key="", mqtt_host="", currency="₸")
    app = create_app(settings)

    with TestClient(app) as client:
        # 1. Добавляем 2 товара в первый список и покупаем оба с ценами
        st0 = client.get("/api/state").json()
        first_list_id = st0["current_list"]["id"]

        i1 = client.post("/api/items", json={"name": "Хлеб"}).json()["item"]["id"]
        i2 = client.post("/api/items", json={"name": "Молоко", "quantity": 2, "unit": "л"}).json()["item"]["id"]
        client.patch(f"/api/items/{i1}", json={"checked": True, "price": 250})
        client.patch(f"/api/items/{i2}", json={"checked": True, "price": 1200})

        # 2. Весь первый список куплен -> добавление нового товара автоматически закрывает старый поход и открывает новый!
        r_next = client.post("/api/items", json={"name": "Яблоки", "quantity": 1, "unit": "кг"})
        assert r_next.json()["action"] == "created_new_list"
        second_list_id = r_next.json()["item"]["list_id"]
        assert second_list_id != first_list_id

        # 3. Защита архивного списка: удалять/менять товары из закрытого чека нельзя (409)
        assert client.delete(f"/api/items/{i1}").status_code == 409
        assert client.patch(f"/api/items/{i1}", json={"checked": False}).status_code == 409

        # 4. В /api/history появился завершённый поход (чек) на 1450 ₸
        hist = client.get("/api/history?days=30").json()
        assert len(hist["trips"]) == 1
        assert hist["trips"][0]["id"] == first_list_id
        assert hist["trips"][0]["total_spent"] == 1450
        assert len(hist["trips"][0]["items"]) == 2

        # 5. Команда Алисе «начни новый список Аптека»
        r_alice = client.post(
            "/alice/webhook",
            json={"session": {"new": True}, "request": {"command": "начни новый список аптека"}},
        )
        assert r_alice.status_code == 200
        assert "Аптека" in r_alice.json()["response"]["text"]
        st_after = client.get("/api/state").json()
        assert st_after["current_list"]["title"] == "Аптека"


def test_recipes_favorites_receipt_apply_and_calories_parser(tmp_path):
    from alice_shopping.parser import parse_local

    # 1. Парсер калорийности для Алисы
    kcal_cmd = parse_local("сколько калорий в прошутто")
    assert kcal_cmd.intent == "calories"
    assert kcal_cmd.query_text == "прошутто"

    settings = Settings(db_path=tmp_path / "stage1.db", gemini_api_key="", mqtt_host="", currency="₸")
    app = create_app(settings)

    with TestClient(app) as client:
        # 2. Сохраняем избранный рецепт
        r_save = client.post(
            "/api/recipes",
            json={
                "title": "Оливье классический",
                "description": "Новогодний салат",
                "servings": 6,
                "prep_minutes": 40,
                "kcal_per_serving": 320,
                "kcal_per_100g": 165,
                "protein_g": 6.5,
                "fat_g": 12.0,
                "carbs_g": 8.0,
                "estimated_cost": 4500,
                "ingredients": [
                    {"name": "Картофель", "quantity": 500, "unit": "г", "category": "produce", "note": ""},
                    {"name": "Яйца", "quantity": 6, "unit": "шт", "category": "dairy", "note": ""},
                ],
                "steps": ["Отварить овощи и яйца", "Нарезать и заправить майонезом"],
            },
        )
        assert r_save.status_code == 200
        rid = r_save.json()["recipe"]["id"]
        assert len(client.get("/api/recipes").json()["recipes"]) == 1

        # 3. Переносим ингредиенты в отдельный список «Новый год»
        r_add = client.post(
            "/api/recipes/add-ingredients",
            json={
                "create_list_title": "🎄 Новый год",
                "ingredients": [
                    {"name": "Картофель", "quantity": 500, "unit": "г", "category": "produce"},
                    {"name": "Яйца", "quantity": 6, "unit": "шт", "category": "dairy"},
                ],
            },
        )
        assert r_add.status_code == 200
        assert r_add.json()["added"] == 2
        ny_list_id = r_add.json()["list_id"]

        # 4. Применяем распознанный чек из Magnum: 1 совпал (Яйца) + 1 доп. позиция (Горошек)
        st = client.get(f"/api/state?list_id={ny_list_id}").json()
        eggs = next(i for i in st["items"] if i["name"] == "Яйца")

        r_rcpt = client.post(
            "/api/receipts/apply",
            json={
                "store": "Magnum",
                "list_id": ny_list_id,
                "items": [
                    {
                        "clean_name": "Яйца С1",
                        "quantity": 6,
                        "unit": "шт",
                        "category": "dairy",
                        "price": 540,
                        "matched_item_id": eggs["id"],
                        "include": True,
                    },
                    {
                        "clean_name": "Горошек Bonduelle",
                        "quantity": 1,
                        "unit": "бан",
                        "category": "grocery",
                        "price": 620,
                        "matched_item_id": None,
                        "include": True,
                    },
                ],
            },
        )
        assert r_rcpt.status_code == 200
        assert r_rcpt.json()["matched"] == 1
        assert r_rcpt.json()["added"] == 1

        hist = client.get("/api/history?days=30").json()
        assert hist["total_spent"] == 1160
        assert all(e["store"] == "Magnum" for e in hist["entries"])

        assert client.delete(f"/api/recipes/{rid}").status_code == 200


def test_product_cards_typo_matching_and_merge(tmp_path):
    from alice_shopping.db import is_typo_match

    # Безопасность опечаток
    assert is_typo_match("сол", "соль") is True
    assert is_typo_match("прашуто", "прошутто") is True
    assert is_typo_match("хлб", "хлеб") is True
    assert is_typo_match("лук", "лак") is False
    assert is_typo_match("сыр", "сок") is False

    settings = Settings(db_path=tmp_path / "cards.db", gemini_api_key="", mqtt_host="", currency="₸")
    app = create_app(settings)

    with TestClient(app) as client:
        # 1. Создаём правильную карточку «Соль»
        r1 = client.post("/api/items", json={"name": "Соль", "quantity": 1, "unit": "пач"})
        assert r1.json()["item"]["name"] == "Соль"

        # 2. Добавляем с опечаткой «сол» -> автоматически матчится на «Соль» и увеличивает кол-во, дубля нет!
        r2 = client.post("/api/items", json={"name": "сол"})
        assert r2.json()["action"] == "merged"
        assert r2.json()["item"]["name"] == "Соль"
        assert r2.json()["item"]["quantity"] == 2

        # 3. Проверяем объединение карточек «Паршута» -> «Прошутто» (включая историю и синоним!)
        p1 = client.post("/api/items", json={"name": "Паршута", "quantity": 100, "unit": "г"}).json()["item"]
        client.patch(f"/api/items/{p1['id']}", json={"checked": True, "price": 1500})
        client.post("/api/items", json={"name": "Прошутто", "quantity": 150, "unit": "г"})

        cat = client.get("/api/catalog").json()["catalog"]
        c_src = next(c for c in cat if c["display_name"] == "Паршута")
        c_dst = next(c for c in cat if c["display_name"] == "Прошутто")

        m_res = client.post("/api/catalog/merge", json={"source_id": c_src["id"], "target_id": c_dst["id"]})
        assert m_res.status_code == 200
        assert "паршута" in [a.lower() for a in m_res.json()["entry"]["aliases"]]

        # История теперь показывает «Прошутто» вместо «Паршута»
        hist = client.get("/api/history?days=30").json()
        assert hist["entries"][0]["name"] == "Прошутто"

        # Следующий ввод «паршута» автоматически превращается в «Прошутто»!
        r_again = client.post("/api/items", json={"name": "паршута", "quantity": 50, "unit": "г"})
        assert r_again.json()["item"]["name"] == "Прошутто"
        assert r_again.json()["action"] == "merged"
