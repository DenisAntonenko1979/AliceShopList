# 📐 Архитектура AliceShopList

## Общая схема взаимодействия

```mermaid
flowchart LR
    A["Яндекс Станция / Алиса"] -->|"HTTPS POST<br/>Яндекс Диалоги"| NC["Nabu Casa Remote UI<br/>(*.ui.nabu.casa)"]
    UI["iPhone / Планшет<br/>(HA Companion App)"] -->|"HTTPS (LAN / 4G)"| NC
    TG_USER["Telegram<br/>(Живой пост + кнопки + цена)"] <-->|"Bot API"| HA

    NC --> HA["Home Assistant (:8123)"]

    subgraph HA_BOX["Внутри Home Assistant"]
        CC["custom_components/alice_shopping<br/>• /api/alice_shopping/webhook/{token} (no auth)<br/>• /api/alice_shopping/proxy/{path} (HA auth, X-HA-User)"]
        CARD["Lovelace Card<br/>/local/alice-shopping-card.js"]
        AUTO["Автоматизации Telegram<br/>(live sync, callbacks, price prompt)"]
    end

    HA --- CC
    CARD <-->|"hass.callApi"| CC
    CC <-->|"HTTP :8126"| API["Docker: alice_shopping (FastAPI)"]
    API <-->|"MQTT (:1883)<br/>Discovery + sync + callbacks"| HA
    API <--> DB[("SQLite (WAL)<br/>/data/shopping.db")]
    API -->|"Interactions API (v1)<br/>Structured JSON + Vision"| GEM["Google Gemini API<br/>(gemini-3.1-flash-lite)"]
```

### Почему прокси внутри Home Assistant, а не `iframe`?
1. **Удалённый доступ в магазине:** `iframe` на локальный `http://<SERVER_IP>:8126` не работает вне домашнего Wi-Fi и блокируется iOS (mixed content HTTP внутри HTTPS). Прокси `/api/alice_shopping/proxy/{path}` использует родную авторизацию HA и работает одинаково по LAN и через Nabu Casa.
2. **Ответы Яндекс Диалогам:** стандартные автоматизационные вебхуки HA (`hooks.nabu.casa`) возвращают пустой HTTP 200, тогда как Алисе требуется JSON-тело с фразой ответа. Вьюха `/api/alice_shopping/webhook/{token}` (`requires_auth = False`, проверка токена через `hmac.compare_digest`) синхронно проксирует запрос в FastAPI с таймаутом `2.7 с` и при сбое возвращает валидный JSON-ответ Алисе.
3. **Идентификация члена семьи:** прокси автоматически передаёт `X-HA-User` (URL-encoded имя текущего пользователя HA), поэтому каждый добавленный товар знает автора.

---

## Структура проекта

```text
AliceShopList/
├── Dockerfile                         # Кешированный слой зависимостей + быстрая сборка
├── docker-compose.yml                 # Автономный сервис с volume ./data и healthcheck
├── pyproject.toml                     # Зависимости и настройки pytest
├── .env.example                       # Обезличенный шаблон конфигурации
├── docs/
│   ├── ARCHITECTURE.md                # Этот файл
│   ├── GLOSSARY.md                    # Словарь терминов и голосовых команд
│   └── ROADMAP.md                     # План рефакторинга и развития
├── frontend/                          # Исходники Lovelace-карточки (модульно)
│   ├── utils.js                       # Форматирование, ресайз фото чека, шаги весов
│   ├── styles.js                      # CSS-стили Shadow DOM
│   ├── card.js                        # Web Component AliceShoppingCard (логика + события)
│   └── views/
│       ├── list_view.js               # Вкладка «Список» (походы, автодополнение, отделы)
│       ├── deals_view.js              # Главная вкладка «🏷️ Выгода» (конвейер от активного списка)
│       ├── menu_view.js               # Вкладка «Меню» (рецепты, Новый год, КБЖУ)
│       ├── history_view.js            # Вкладка «История» (расходы, чеки, Карточки)
│       └── modals.js                  # Все модальные окна (цена, карточка + SKU, чек, сравнение цен)
├── scripts/
│   └── build_card.py                  # Zero-dependency сборщик frontend/ → ha/www/alice-shopping-card.js
├── ha/
│   ├── custom_components/
│   │   └── alice_shopping/
│   │       ├── __init__.py            # HTTP-прокси (webhook + UI API, таймаут 60 с)
│   │       └── manifest.json
│   ├── www/
│   │   └── alice-shopping-card.js     # Собранный единый бандл дашборда (IIFE)
│   ├── automations.yaml               # 3 автоматизации HA для интерактивного Telegram
│   └── dashboard.yaml                 # YAML-конфиг отдельного дашборда HA
├── src/alice_shopping/
│   ├── config.py                      # Pydantic Settings (.env)
│   ├── categories.py                  # 12 отделов супермаркета + словарь эвристик
│   ├── analytics.py                   # Движок честной цены за кг/л/шт + детектор шринкфляции
│   ├── platforms.py                   # 1-тап Deep Links на Magnum, Kaspi, Arbuz.kz, Small
│   ├── schemas.py                     # Pydantic-схемы всех HTTP-запросов
│   ├── db/                            # Модульный слой SQLite (WAL)
│   │   ├── __init__.py                # Фасад ShoppingDB (композиция репозиториев)
│   │   ├── base.py                    # Подключение, блокировка, схема и автомиграции
│   │   ├── matching.py                # Нормализация, русский стеммер, Дамерау-Левенштейн
│   │   ├── lists_repo.py              # Походы/списки, авто-ротация и архивация
│   │   ├── catalog_repo.py            # Карточки продуктов, синонимы, слияние, кеш КБЖУ
│   │   ├── items_repo.py              # Позиции списка, отметка «Куплено», 30-мин undo
│   │   ├── history_repo.py            # История покупок, чеки, аналитика фасовок и кеш онлайн-цен
│   │   └── recipes_repo.py            # Книга избранных рецептов
│   ├── routes/                        # Модульные FastAPI APIRouter
│   │   ├── __init__.py
│   │   ├── shopping.py                # /health, /alice/webhook, /api/state, lists, items, telegram
│   │   ├── catalog_history.py         # /api/catalog/*, /api/history/* и CSV-экспорт
│   │   ├── culinary.py                # /api/recipes/*, /api/menu/holiday, /api/nutrition, /api/receipts/*
│   │   └── prices.py                  # /api/analytics/packaged, /api/prices/compare, /api/prices/magnum-promos
│   ├── parser.py                      # Гибридный парсер: локальный русский + Gemini (1.8 с)
│   ├── ai_features.py                 # Gemini: рецепты, НГ меню, КБЖУ, Vision-чек + Google Search Grounding (Magnum/Kaspi/Arbuz)
│   ├── alice.py                       # Обработчик протокола Яндекс Диалогов
│   ├── formatter.py                   # Форматирование текста и inline-клавиатуры Telegram / TTS
│   ├── mqtt_sync.py                   # MQTT Discovery, дебаунс, колбэки и запрос цены в Telegram
│   ├── api.py                         # Фабрика create_app(), wiring зависимостей и lifespan
│   └── main.py                        # Точка входа (uvicorn)
└── tests/
    ├── test_parser.py
    ├── test_alice_webhook.py
    ├── test_api_and_db.py
    ├── test_refactoring_and_metrics.py
    └── test_stage2_analytics_and_online.py
```

---

## Схема базы данных SQLite (`/data/shopping.db`)

| Таблица | Назначение | Ключевые поля |
| :--- | :--- | :--- |
| `shopping_lists` | Походы / списки покупок | `id`, `household_id` (задел под мульти-семью), `title`, `status` (`active` / `completed`), `created_at`, `completed_at` |
| `shopping_items` | Позиции внутри списков | `id`, `list_id`, `name`, `normalized_name`, `quantity`, `unit`, `category`, `note`, `price`, `checked`, `added_by`, `source` |
| `item_catalog` | Единые «Карточки продуктов» | `normalized_name` (UNIQUE), `display_name`, `default_qty`, `default_unit`, `category`, `default_note`, `last_price`, `kcal_100g`, `protein_100g`, `fat_100g`, `carbs_100g`, `aliases_json`, `is_packaged`, `price_mode` (`sku`/`generic`/`market`), `preferred_sku`, `use_count` |
| `purchase_history` | Журнал всех покупок для аналитики | `id`, `list_id`, `item_id`, `name`, `normalized_name`, `quantity`, `unit`, `category`, `note`, `price`, `store`, `added_by`, `source`, `bought_at` |
| `recipes` | Избранные рецепты | `id`, `household_id`, `title`, `description`, `servings`, `prep_minutes`, `kcal_per_serving`, `kcal_per_100g`, `protein_g`, `fat_g`, `carbs_g`, `estimated_cost`, `ingredients_json`, `steps_json` |
| `favorite_brands` | Избранные марки и товары семьи (приоритет в поиске цен) | `id`, `household_id`, `catalog_id`, `product_name`, `normalized_product`, `brand_title`, `normalized_brand`, `note`, `created_at` |
| `online_price_cache` | Кеш онлайн-цен и акций (TTL 12 ч) | `cache_key`, `payload_json`, `fetched_at` |
| `meta` | Служебные метаданные | `version` (инкрементируется при каждом изменении для реалтайм-синка UI) |

### Алгоритм сопоставления товаров с Карточкой продукта
При поступлении любого названия (голос, быстрый ввод, рецепт, сканер чека):
1. Точное совпадение по `normalized_name` (нижний регистр, `ё → е`).
2. Точное совпадение в `aliases` карточки (например, `паршута` → `Прошутто`).
3. Совпадение по русской основе слова (`молока` → `Молоко`).
4. **Дамерау-Левенштейн** (опечатки с совпадением первой буквы):
   - расстояние `1` при `max(len) ≥ 4` (`сол` → `соль`, `хлб` → `хлеб`);
   - расстояние `≤ 2` при `max(len) ≥ 7` (`прашуто` → `прошутто`);
   - короткие разные слова (`лук`/`лак`, `сыр`/`сок`) защищены от ложного склеивания.

---

## REST API эндпоинты

| Метод и путь | Описание |
| :--- | :--- |
| `GET /health` | Статус сервиса, версия списка, число некупленных позиций и статистика вызовов ИИ (`ai`) |
| `POST /alice/webhook` | Обработчик запросов Яндекс Диалогов |
| `GET /api/state?list_id=` | Полное состояние дашборда (активные списки, товары, частые, каталог, `favorite_brands`, отделы) |
| `GET/POST /api/lists` | Список походов / создание нового списка (с опцией закрытия и переноса остатков) |
| `PATCH /api/lists/{id}` | Переименование списка |
| `POST /api/lists/{id}/complete` | Закрытие похода в архив чеков |
| `POST /api/items` | Добавление структурированной позиции |
| `POST /api/items/quick` | Умный ввод одной строкой (`хлеб, 2 л молока, сыр 300 г`) |
| `PATCH/DELETE /api/items/{id}` | Правка позиции / отметка «Куплено» с ценой / удаление (запрещено `409` в закрытых чеках) |
| `POST /api/items/clear-checked` | Очистка купленных позиций в активном списке |
| `GET/PATCH/DELETE /api/catalog` | Просмотр, правка и удаление «Карточек продуктов» |
| `POST /api/catalog/merge` | Объединение дубликата/опечатки в каноническую карточку с перепривязкой истории |
| `GET /api/history?days=` | Аналитика за период (KPI, архивные чеки, отделы, Топ-15, лента покупок) |
| `PATCH/DELETE /api/history/{id}` | Правка цены/заметки или удаление записи истории |
| `GET /api/history/export.csv` | Выгрузка истории в UTF-8 BOM CSV (разделитель `;` для Excel) |
| `POST /api/recipes/generate` | Генерация рецепта через Gemini (ингредиенты, шаги, КБЖУ, смета) |
| `GET/POST/DELETE /api/recipes` | Книга избранных рецептов |
| `POST /api/recipes/add-ingredients` | Перенос выбранных ингредиентов в текущий или новый список |
| `POST /api/menu/holiday` | Генерация праздничного меню со сводным суммированным списком продуктов |
| `POST /api/nutrition` | Поиск и кеширование КБЖУ продукта |
| `POST /api/receipts/scan` | Gemini Vision-распознавание фото чека + авто-матчинг с активным списком |
| `POST /api/receipts/apply` | Применение подтверждённого чека / корзины (цены, история, тег магазина, авто-флаг `is_packaged` и `set_as_sku`) |
| `GET /api/deals/active` | Конвейер «Выгода СЕЙЧАС» от некупленных позиций активного списка (Супермаркет SKU/Общий, Базар, Новые + сводка корзины) |
| `POST /api/prices/analyze-list` | Пакетный анализ всех супермаркетных позиций активного списка (с 12ч кешем) |
| `GET /api/analytics/packaged` | Аналитика честной цены за кг/л/шт и шринкфляции СТРОГО для фасованных товаров (`is_packaged=true`) |
| `POST /api/prices/compare` | Онлайн-сравнение цен товара в Алматы (приоритет избранных марок + `past_purchases` «Вы раньше брали» + 6–10 вариантов) |
| `GET/POST/DELETE /api/favorites/brands` | Управление списком «⭐ Избранное» (любимые марки семьи для приоритетного поиска цен и добавления в список) |
| `POST /api/prices/magnum-promos` | Проверка актуальных акций и скидок Magnum.kz по текущему списку и фасованным карточкам |
| `GET /api/platforms/links` | Прямые 1-тап ссылки на поиск товара на Magnum/Kaspi/Arbuz/Small |
| `POST /api/telegram/sync` | Немедленное обновление живого поста или создание нового поста (`force_new`) |

---

## MQTT-топики и HA Discovery

| Топик | Направление | Назначение |
| :--- | :--- | :--- |
| `homeassistant/sensor/alice_shopping_version/config` | Service → HA | Discovery сенсора версии (триггерит мгновенный рефреш дашборда) |
| `homeassistant/sensor/alice_shopping_count/config` | Service → HA | Discovery счётчика некупленных товаров |
| `homeassistant/binary_sensor/alice_shopping_awaiting_price/config` | Service → HA | Флаг ожидания числовой цены в Telegram (защита от конфликта с чат-агентом) |
| `alice-shopping/state/version` | Service → HA | Номер версии списка (retained) |
| `alice-shopping/state/count` | Service → HA | Количество некупленных позиций (retained) |
| `alice-shopping/state/awaiting_price` | Service → HA | `ON` / `OFF` (retained) |
| `alice-shopping/telegram/sync` | Service → HA | Текст + `inline_keyboard` + `force_new` для живого поста |
| `alice-shopping/telegram/prompt` | Service → HA | Временный вопрос «Сколько стоило?» + кнопки прошлой цены |
| `alice-shopping/telegram/prompt_clear` | Service → HA | Сигнал удалить временный вопрос цены из чата |
| `alice-shopping/telegram/callback` | HA → Service | Нажатия inline-кнопок (`/shop_toggle`, `/shop_price`, `/shop_price_cancel`, `/shop_new_list`, `/shop_clear_checked`) |
| `alice-shopping/telegram/text` | HA → Service | Введённая пользователем цифровая цена в ответ на запрос |
