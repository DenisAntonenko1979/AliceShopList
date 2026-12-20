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

        # 4. Deep Links эндпоинт
        rl = client.get("/api/platforms/links?q=Кофе")
        assert rl.status_code == 200
        assert len(rl.json()["links"]) == 4
