# AliceShopList («Купить пожрать») — Project Context & Rules

## Overview
Standalone multi-household family shopping assistant (**v3.0.0**, Python / FastAPI + SQLite + Google Gemini API + Vanilla Web Component UI) integrating:
- **Yandex Alice (Yandex Dialogs)** voice input with multi-household 4-digit Station linking (`src/alice_shopping/alice.py`).
- **Home Assistant** native 4-tab Lovelace dashboard (`ha/custom_components/alice_shopping` + `ha/www/alice-shopping-card.js`) + MQTT Discovery (`src/alice_shopping/mqtt_sync.py`) for the owner's primary household (`home`).
- **Standalone Multi-Household Telegram Bot & Light-Theme Telegram Mini App** (`src/alice_shopping/tg_bot.py`, `src/alice_shopping/routes/webapp.py`) for invited relatives and friends, with complete per-household data isolation (`households`, `telegram_bindings`, `alice_bindings`, `invites`).
- **4-tab UI**: `Список` (trips/lists, product cards, typo matching, price on check), `Выгода` (active-list deals pipeline, 3 modes: `sku` / `generic` / `market`, shrinkflation detector, Almaty stores Magnum/Kaspi/Arbuz.kz/Galmart), `Меню и НГ` (AI recipes, favorites, holiday menus, nutrition, receipt OCR), `История` (archived trips, spending analytics, CSV export).

## Architecture Map
- `src/alice_shopping/db/`: modular SQLite repositories (`base.py`, `households_repo.py`, `lists_repo.py`, `catalog_repo.py`, `items_repo.py`, `history_repo.py`, `recipes_repo.py`, `matching.py`) composed into `ShoppingDB`.
- `src/alice_shopping/routes/`: FastAPI routers (`deps.py`, `shopping.py`, `catalog_history.py`, `culinary.py`, `prices.py`, `webapp.py`).
- `src/alice_shopping/ai_features.py`: `CulinaryAIService` (`google-genai`, `gemini-3.1-flash-lite`, single-attempt retry for fast fail-over on free-tier 429).
- `src/alice_shopping/tg_bot.py`: async long-polling Telegram bot (`FamilyTelegramBot`) with admin commands (`/invite`, `/families`, `/revoke`, `/restore`, `/bind_home`, `/alice_home`), member commands, interactive live list, price prompts, and receipt photo OCR.
- `frontend/` + `scripts/build_card.py` → builds single-file bundle `ha/www/alice-shopping-card.js` (zero-dependency IIFE; supports both HA `this._hass.callApi` and standalone Mini App `fetch` via `webapp_api_base`).
- `docs/`: `ARCHITECTURE.md`, `GLOSSARY.md`, `ROADMAP.md`.

## Development, Build & Deploy Workflow
1. **Rebuild frontend bundle** after any edit in `frontend/`:
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_card.py
   ```
2. **Run tests** (must pass before deploy/commit; includes bundle sync check):
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   ```
3. **Deploy to server (`ssh minipc`, path `~/alice-shopping`, Docker container `alice_shopping`, port `8126`)**:
   - Sync updated files (`scp -r src frontend scripts ha docs tests Dockerfile pyproject.toml README.md .env.example minipc:~/alice-shopping/`).
   - Validate JS syntax on server: `ssh minipc "cd ~/alice-shopping && node --check ha/www/alice-shopping-card.js"`.
   - Rebuild & restart container: `ssh minipc "cd ~/alice-shopping && docker compose up -d --build"`.
   - Verify: `GET http://127.0.0.1:8126/health` and `docker logs --tail 20 alice_shopping`.
4. **Home Assistant files (`/opt/ha/...`)**:
   - Never bypass `sudo`. Whenever `ha/custom_components/alice_shopping/__init__.py` or `ha/www/alice-shopping-card.js` changes, give the user the explicit `sudo cp` commands + reminder to restart HA (and bump `?v=N` for the HA Lovelace resource when card JS changes).
5. **Git workflow**:
   - Commit locally after tests and secret scan pass; the user runs `git push` manually.

## Security & Secret Hygiene (Mandatory)
- **NEVER commit secrets or PII** into git (including docs, comments, or tests): no Telegram bot tokens, no Telegram user IDs, no Nabu Casa URLs/IDs, no webhook tokens, no Gemini API keys, no LAN IPs, no personal emails.
- Real runtime secrets live **ONLY** in `~/alice-shopping/.env` on the server (never tracked by git).
- Never silence or bypass access controls; preserve strict `household_id` isolation across all DB and API endpoints.

## Communication & History
- Communicate with the user in **Russian**, concisely and practically.
- Original creation and v1.0–v3.0 history is in conversation `8a28d38b-65c7-4f4a-b1da-d9c09363e46d`.
