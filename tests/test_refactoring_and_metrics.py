from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from alice_shopping import __version__
from alice_shopping.api import create_app
from alice_shopping.config import Settings
from alice_shopping.db.matching import (
    damerau_levenshtein,
    fuzzy_name_match,
    is_typo_match,
    normalize_name,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_matching_helpers_and_typo_guards():
    assert normalize_name("  Ёжики   В   Томате  ") == "ежики в томате"
    assert damerau_levenshtein("соль", "сол") == 1
    assert damerau_levenshtein("прошутто", "поршутто") == 1
    assert is_typo_match("сол", "соль") is True
    assert is_typo_match("прашуто", "прошутто") is True
    # Короткие разные слова не должны ложно склеиваться
    assert is_typo_match("сыр", "рис") is False
    assert is_typo_match("лук", "лак") is False
    assert fuzzy_name_match("молоко", "Молока") is True


def test_health_exposes_ai_stats_and_nutrition_cache_hit(tmp_path):
    settings = Settings(
        db_path=str(tmp_path / "shop.db"),
        mqtt_enabled=False,
        gemini_api_key="",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        body = h.json()
        assert body["status"] == "ok"
        assert body["version"] == __version__
        assert "ai" in body
        assert body["ai"]["enabled"] is False
        assert body["ai"]["calls_total"] == 0
        assert body["ai"]["cache_hits"] == 0

        # Заполняем кеш КБЖУ и проверяем, что lookup_nutrition увеличивает cache_hits
        app.state.db.save_catalog_nutrition(
            name="Прошутто",
            kcal_100g=250,
            protein_100g=26.0,
            fat_100g=16.0,
            carbs_100g=0.5,
        )
        r = client.post("/api/nutrition", json={"product": "прошутто"})
        assert r.status_code == 200
        assert r.json()["nutrition"]["cached"] is True

        h2 = client.get("/health").json()
        assert h2["ai"]["cache_hits"] == 1
        assert h2["ai"]["calls_total"] == 0


def test_frontend_card_bundle_is_in_sync():
    script = PROJECT_ROOT / "scripts" / "build_card.py"
    res = subprocess.run(
        [sys.executable, str(script), "--check"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Frontend bundle out of sync:\n{res.stdout}\n{res.stderr}"
