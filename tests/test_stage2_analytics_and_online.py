from __future__ import annotations

from fastapi.testclient import TestClient

from alice_shopping.ai_features import (
    MagnumPromoItem,
    MagnumPromosResult,
    OnlinePriceComparison,
    OnlinePriceOffer,
)
from alice_shopping.analytics import compute_unit_price, guess_is_packaged
from alice_shopping.api import create_app
from alice_shopping.config import Settings


def test_unit_price_and_shrinkflation_detector():
    milk = compute_unit_price(
        price=651,
        quantity=1,
        unit="бут",
        name="Молоко Простоквашино 3.2% 930 мл",
    )
    assert milk is not None
    assert milk.base_kind == "l"
    assert milk.base_label == "₸/л"
    assert milk.unit_price == 700
    assert milk.shrinkflation_note is not None
    assert "930 мл" in milk.shrinkflation_note

    butter = compute_unit_price(
        price=1080,
        quantity=1,
        unit="пач",
        name="Масло сливочное 180 г",
    )
    assert butter is not None
    assert butter.base_kind == "kg"
    assert butter.unit_price == 6000
    assert butter.shrinkflation_note is not None

    buckwheat = compute_unit_price(price=1200, quantity=2, unit="кг", name="Гречка")
    assert buckwheat is not None
    assert buckwheat.unit_price == 600
    assert buckwheat.shrinkflation_note is None

    assert guess_is_packaged("Молоко 930 мл", "бут") is True
    assert guess_is_packaged("Кофе растворимый 250г", "бан") is True
    assert guess_is_packaged("Помидоры", "кг") is False
    assert guess_is_packaged("Картофель", "кг") is False


def test_packaged_analytics_strictly_excludes_market_goods_and_compares_stores(tmp_path):
    settings = Settings(db_path=str(tmp_path / "shop.db"), mqtt_enabled=False, gemini_api_key="")
    app = create_app(settings)
    with TestClient(app) as client:
        # 1. Рыночный товар с ценой (is_packaged=False) — НЕ должен попадать в аналитику фасовки
        r_tom = client.post("/api/items", json={"name": "Помидоры", "quantity": 2, "unit": "кг"})
        tom_id = r_tom.json()["item"]["id"]
        client.patch(f"/api/items/{tom_id}", json={"checked": True, "price": 1800, "store": "Базар"})

        # 2. Фасованный товар через чек (автоматически проставляет is_packaged=True!)
        res_apply = client.post(
            "/api/receipts/apply",
            json={
                "store": "Magnum",
                "items": [
                    {
                        "clean_name": "Молоко Простоквашино 930 мл",
                        "quantity": 1,
                        "unit": "бут",
                        "category": "dairy",
                        "price": 651,
                        "is_packaged": True,
                        "include": True,
                    }
                ],
            },
        )
        assert res_apply.status_code == 200

        # 3. Вторая покупка того же молока в Small дороже (1 л за 820 ₸)
        r_m2 = client.post(
            "/api/items",
            json={"name": "Молоко Простоквашино 930 мл", "quantity": 1, "unit": "бут"},
        )
        m2_id = r_m2.json()["item"]["id"]
        client.patch(f"/api/items/{m2_id}", json={"checked": True, "price": 744, "store": "Small"})

        # 4. Проверяем /api/analytics/packaged
        r_an = client.get("/api/analytics/packaged?days=90")
        assert r_an.status_code == 200
        data = r_an.json()
        assert data["packaged_count"] == 1
        assert data["shrinkflation_alerts"] == 1

        prod = data["products"][0]
        assert prod["display_name"] == "Молоко Простоквашино 930 мл"
        assert prod["base_label"] == "₸/л"
        assert prod["min_unit_price"] == 700
        assert prod["max_unit_price"] == 800
        assert prod["best_store"] == "Magnum"
        assert len(prod["stores"]) == 2
        assert len(prod["links"]) == 4

        # Убеждаемся, что Помидоры исключены из products
        assert all("помидор" not in p["normalized_name"] for p in data["products"])


def test_online_price_compare_and_magnum_promos_with_cache(tmp_path, monkeypatch):
    settings = Settings(db_path=str(tmp_path / "shop.db"), mqtt_enabled=False, gemini_api_key="")
    app = create_app(settings)

    call_counter = {"n": 0}

    async def fake_call_structured(*, schema_cls, return_sources=False, **_kwargs):
        call_counter["n"] += 1
        if schema_cls is OnlinePriceComparison:
            res = OnlinePriceComparison(
                product_query="Масло подсолнечное Шедевр",
                best_deal_summary="В Magnum сейчас акция на 1 л — выгоднее Arbuz на 120 ₸/л.",
                offers=[
                    OnlinePriceOffer(
                        store="Arbuz.kz",
                        product_title="Масло Шедевр 0.9 л",
                        pack_size_text="0.9 л",
                        price=810,
                        is_promo=False,
                        url="https://arbuz.kz/item/1",
                    ),
                    OnlinePriceOffer(
                        store="Magnum",
                        product_title="Масло Шедевр 1 л",
                        pack_size_text="1 л",
                        price=780,
                        old_price=950,
                        is_promo=True,
                        url="https://magnum.kz/item/1",
                    ),
                ],
            )
            sources = [{"title": "Magnum", "url": "https://magnum.kz/catalog?city=almaty"}]
            return (res, sources) if return_sources else res

        res = MagnumPromosResult(
            summary="Найдена скидка на молоко в Magnum Алматы.",
            promos=[
                MagnumPromoItem(
                    item_name="Молоко Простоквашино",
                    promo_title="Молоко Простоквашино 3.2% 930 мл",
                    promo_price=599,
                    old_price=720,
                    discount_text="-17%",
                    valid_until="25 дек",
                )
            ],
        )
        return (res, []) if return_sources else res

    monkeypatch.setattr(app.state.ai, "_call_structured", fake_call_structured)

    with TestClient(app) as client:
        # 1. Первый запрос compare идёт в ИИ, сортирует по честной цене за 1 л (780 < 900!)
        r1 = client.post("/api/prices/compare", json={"product": "Масло Шедевр"})
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["cached"] is False
        assert len(d1["offers"]) == 2
        assert d1["offers"][0]["store"] == "Magnum"
        assert d1["offers"][0]["unit_price"] == 780
        assert d1["offers"][0]["discount_pct"] == 18
        assert d1["offers"][1]["store"] == "Arbuz.kz"
        assert d1["offers"][1]["unit_price"] == 900
        assert d1["offers"][1]["shrinkflation_note"] is not None
        assert call_counter["n"] == 1

        # 2. Повторный запрос берётся из 12-часового кеша SQLite
        r2 = client.post("/api/prices/compare", json={"product": "Масло Шедевр"})
        assert r2.status_code == 200
        assert r2.json()["cached"] is True
        assert call_counter["n"] == 1

        # 3. Акции Magnum
        rp = client.post("/api/prices/magnum-promos", json={"items": ["Молоко Простоквашино"]})
        assert rp.status_code == 200
        dp = rp.json()
        assert dp["cached"] is False
        assert len(dp["promos"]) == 1
        assert dp["promos"][0]["promo_price"] == 599
        assert call_counter["n"] == 2

        # 4. Deep Links эндпоинт (проверяем исправленный URL Arbuz.kz /search/show)
        rl = client.get("/api/platforms/links?q=Кофе")
        assert rl.status_code == 200
        links = rl.json()["links"]
        assert len(links) == 4
        arbuz = next(l for l in links if l["id"] == "arbuz")
        assert "/ru/almaty/search/show?q=" in arbuz["url"]


def test_active_list_deals_pipeline_3_modes_sku_and_batch_analyze(tmp_path, monkeypatch):
    settings = Settings(db_path=str(tmp_path / "shop.db"), mqtt_enabled=False, gemini_api_key="")
    app = create_app(settings)

    async def fake_call_structured(*, schema_cls, input_data="", return_sources=False, **_kwargs):
        if schema_cls is OnlinePriceComparison:
            res = OnlinePriceComparison(
                product_query="test",
                best_deal_summary="В Magnum выгоднее.",
                offers=[
                    OnlinePriceOffer(
                        store="Magnum",
                        product_title="Пельмени Барон Говядина 800 г",
                        pack_size_text="800 г",
                        price=2400,
                        old_price=2900,
                        is_promo=True,
                    ),
                    OnlinePriceOffer(
                        store="Arbuz.kz",
                        product_title="Пельмени Барон Говядина 800 г",
                        pack_size_text="800 г",
                        price=2800,
                        is_promo=False,
                    ),
                ],
            )
            return (res, []) if return_sources else res
        raise AssertionError("Unexpected schema")

    monkeypatch.setattr(app.state.ai, "_call_structured", fake_call_structured)

    with TestClient(app) as client:
        # 1. Добавляем 3 товара в активный список: Пельмени, Помидоры, Сахар
        client.post("/api/items", json={"name": "Пельмени", "quantity": 1, "unit": "пач"})
        client.post("/api/items", json={"name": "Помидоры", "quantity": 2, "unit": "кг"})
        client.post("/api/items", json={"name": "Сахар", "quantity": 1, "unit": "кг"})

        # Сначала все 3 в unclassified_items
        d0 = client.get("/api/deals/active").json()
        assert d0["unchecked_total"] == 3
        assert len(d0["unclassified_items"]) == 3

        by_name = {x["name"]: x["catalog_id"] for x in d0["unclassified_items"]}

        # 2. Задаём 3 разных режима:
        # - Пельмени -> ⭐ SKU с эталоном «Пельмени Барон Говядина 800 г»
        # - Сахар -> 🏷️ Общий (generic по ₸/кг)
        # - Помидоры -> 🥬 Базар (market)
        client.patch(
            f"/api/catalog/{by_name['Пельмени']}",
            json={"price_mode": "sku", "preferred_sku": "Пельмени Барон Говядина 800 г"},
        )
        client.patch(f"/api/catalog/{by_name['Сахар']}", json={"price_mode": "generic"})
        client.patch(f"/api/catalog/{by_name['Помидоры']}", json={"price_mode": "market"})

        d1 = client.get("/api/deals/active").json()
        assert len(d1["unclassified_items"]) == 0
        assert len(d1["supermarket_items"]) == 2
        assert len(d1["market_items"]) == 1
        assert d1["market_items"][0]["name"] == "Помидоры"

        pelm = next(x for x in d1["supermarket_items"] if x["name"] == "Пельмени")
        assert pelm["price_mode"] == "sku"
        assert pelm["search_query"] == "Пельмени Барон Говядина 800 г"

        # 3. Запускаем пакетный анализ конвейера POST /api/prices/analyze-list
        an = client.post("/api/prices/analyze-list", json={})
        assert an.status_code == 200
        d2 = an.json()
        assert d2["analyzed_count"] == 2
        assert len(d2["basket_stores"]) >= 2
        assert d2["basket_stores"][0]["store"] == "Magnum"
        assert d2["basket_stores"][0]["total"] == 4800

        # 4. Проверяем закрепление эталона прямо из сканера чеков (set_as_sku=True)
        r_rcpt = client.post(
            "/api/receipts/apply",
            json={
                "store": "Magnum",
                "items": [
                    {
                        "clean_name": "Кофе Jacobs Monarch 190 г",
                        "quantity": 1,
                        "unit": "бан",
                        "category": "drinks",
                        "price": 3200,
                        "is_packaged": True,
                        "set_as_sku": True,
                        "include": True,
                    }
                ],
            },
        )
        assert r_rcpt.status_code == 200
        cat_coffee = app.state.db.find_catalog_entry("Кофе Jacobs Monarch 190 г")
        assert cat_coffee is not None
        assert cat_coffee["price_mode"] == "sku"
        assert cat_coffee["preferred_sku"] == "Кофе Jacobs Monarch 190 г"


def test_favorite_brands_priority_and_past_purchases(tmp_path, monkeypatch):
    settings = Settings(db_path=str(tmp_path / "shop.db"), mqtt_enabled=False, gemini_api_key="")
    app = create_app(settings)

    async def fake_call_structured(*, schema_cls, return_sources=False, **_kwargs):
        assert schema_cls is OnlinePriceComparison
        res = OnlinePriceComparison(
            product_query="Колбаски говяжьи",
            best_deal_summary="Сначала ваши избранные колбаски Беккер, затем альтернативы.",
            offers=[
                OnlinePriceOffer(
                    store="Small",
                    product_title="Колбаски говяжьи Эконом 400 г",
                    pack_size_text="400 г",
                    price=1000,
                ),
                OnlinePriceOffer(
                    store="Magnum",
                    product_title="Колбаски говяжьи Беккер 400 г",
                    pack_size_text="400 г",
                    price=1600,
                ),
            ],
        )
        return (res, []) if return_sources else res

    monkeypatch.setattr(app.state.ai, "_call_structured", fake_call_structured)

    with TestClient(app) as client:
        # 1. Реальная покупка в прошлом -> должна появиться в past_purchases («Вы раньше брали»)
        r_item = client.post("/api/items", json={"name": "Колбаски говяжьи", "quantity": 1, "unit": "уп"})
        item_id = r_item.json()["item"]["id"]
        client.patch(f"/api/items/{item_id}", json={"checked": True, "price": 1550, "store": "Magnum"})

        # 2. Добавляем любимую марку в «⭐ Избранное» вручную
        r_fav = client.post("/api/favorites/brands", json={"brand_title": "Колбаски говяжьи Беккер 400 г"})
        assert r_fav.status_code == 200
        fav_id = r_fav.json()["favorite"]["id"]

        r_list = client.get("/api/favorites/brands")
        assert r_list.status_code == 200
        assert len(r_list.json()["favorites"]) == 1
        assert len(r_list.json()["favorites"][0]["links"]) == 4

        # 3. Запрашиваем сравнение цен: Беккер должен встать ПЕРВЫМ (is_favorite=True), несмотря на более высокую цену
        r_cmp = client.post("/api/prices/compare", json={"product": "Колбаски говяжьи"})
        assert r_cmp.status_code == 200
        data = r_cmp.json()
        assert len(data["past_purchases"]) == 1
        assert data["past_purchases"][0]["store"] == "Magnum"
        assert data["past_purchases"][0]["price"] == 1550
        assert len(data["matched_favorites"]) == 1
        assert data["offers"][0]["product_title"] == "Колбаски говяжьи Беккер 400 г"
        assert data["offers"][0]["is_favorite"] is True
        assert data["offers"][1]["is_favorite"] is False

        # 4. Удаляем из избранного
        r_del = client.delete(f"/api/favorites/brands/{fav_id}")
        assert r_del.status_code == 200
        assert client.get("/api/favorites/brands").json()["favorites"] == []
