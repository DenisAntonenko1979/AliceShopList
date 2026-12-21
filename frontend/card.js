class AliceShoppingCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._state = null;
    this._loading = false;
    this._error = "";
    this._lastSensorVersion = null;
    this._editingItem = null;
    this._buyingItem = null;
    this._newListModal = false;
    this._selectedListId = null;
    this._expandedTrips = new Set();
    this._activeTab = "list"; // "list" | "deals" | "menu" | "history"
    this._activeDeals = null;
    this._dealsLoading = false;
    this._dealsAnalyzing = false;
    this._dealsSubTab = "list"; // "list" | "favorites"
    this._favoriteBrands = [];
    this._favoritesLoaded = false;
    this._editingBrandCatId = null;
    this._compareShowAllOffers = false;
    this._menuSubTab = "recipe"; // "recipe" | "holiday" | "favorites" | "nutrition"
    this._recipeQuery = "";
    this._recipeServings = 4;
    this._generatedRecipe = null;
    this._recipeIngSelected = [];
    this._recipeLoading = false;
    this._holidayGuests = 6;
    this._holidayStyle = "Классический праздничный стол";
    this._holidayWishes = "";
    this._holidayMenu = null;
    this._holidayIngSelected = [];
    this._holidayLoading = false;
    this._favorites = [];
    this._favoritesLoaded = false;
    this._activeFavRecipe = null;
    this._favScaleServings = 4;
    this._favIngSelected = [];
    this._nutritionQuery = "";
    this._nutritionResult = null;
    this._nutritionLoading = false;
    this._receiptScanning = false;
    this._receiptResult = null;
    this._receiptApplying = false;
    this._historyDays = 30;
    this._historySubTab = "analytics"; // "analytics" | "catalog"
    this._magnumPromos = null;
    this._magnumPromosLoading = false;
    this._priceCompareLoading = false;
    this._priceCompareResult = null;
    this._priceCompareTarget = null;
    this._lastUsedStore = "";
    this._catalogSearch = "";
    this._editingCatalog = null;
    this._mergingCatalog = null;
    this._history = null;
    this._historyLoading = false;
    this._editingHistoryEntry = null;
    this._showChecked = true;
    this._search = "";
    this._quickText = "";
    this._toast = "";
    this._toastTimer = null;
    this._pollTimer = null;
    this._busy = false;
    this._renderedOnce = false;
  }

  _isReady() {
    return Boolean(this._hass || this._config?.webapp_api_base);
  }

  disconnectedCallback() {
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
    if (this._toastTimer) {
      clearTimeout(this._toastTimer);
      this._toastTimer = null;
    }
  }

  setConfig(config) {
    this._config = {
      title: "Купить пожрать",
      version_entity: "sensor.alice_shopping_version",
      ...config,
    };
    this._render();
    if (this._config.webapp_api_base) {
      this._loadState();
      if (this._pollTimer) clearInterval(this._pollTimer);
      this._pollTimer = setInterval(() => {
        if (document.hidden || this._busy || this._buyingItem || this._editingItem || this._editingCatalog || this._receiptResult || this._priceCompareTarget) {
          return;
        }
        this._loadState(true);
      }, 5000);
    }
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;

    const verEntity = this._config.version_entity || "sensor.alice_shopping_version";
    const sensorState = hass?.states?.[verEntity]?.state;

    if (first) {
      this._lastSensorVersion = sensorState ?? null;
      this._loadState();
      return;
    }

    if (sensorState && sensorState !== "unknown" && sensorState !== "unavailable" && sensorState !== this._lastSensorVersion) {
      this._lastSensorVersion = sensorState;
      this._loadState(true);
      if (this._activeTab === "history") {
        this._loadHistory(true);
      } else if (this._activeTab === "deals") {
        this._loadActiveDeals(true);
      }
    }
  }

  getCardSize() {
    return 8;
  }

  async _api(method, path, body = undefined) {
    if (this._config?.webapp_api_base) {
      const base = this._config.webapp_api_base.replace(/\/$/, "");
      const cleanPath = String(path || "").replace(/^\//, "");
      const headers = {};
      if (body !== undefined) headers["Content-Type"] = "application/json";
      if (this._config.webapp_token) headers["X-Webapp-Token"] = this._config.webapp_token;
      if (this._config.webapp_user) headers["X-HA-User"] = encodeURIComponent(this._config.webapp_user);
      const resp = await fetch(`${base}/${cleanPath}`, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
      const text = await resp.text();
      let data = {};
      try {
        data = text ? JSON.parse(text) : {};
      } catch (_e) {
        data = { detail: text };
      }
      if (!resp.ok) {
        throw new Error(data?.detail || `HTTP ${resp.status}`);
      }
      return data;
    }
    if (!this._hass) throw new Error("Home Assistant не готов");
    return await this._hass.callApi(method, `alice_shopping/proxy/${path}`, body);
  }

  _showToast(msg) {
    this._toast = msg;
    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._render();
    this._toastTimer = setTimeout(() => {
      this._toast = "";
      this._render();
    }, 2600);
  }

  async _loadState(silent = false) {
    if (!this._isReady()) return;
    if (!silent) {
      this._loading = true;
      this._render();
    }
    try {
      const qs = this._selectedListId ? `?list_id=${this._selectedListId}` : "";
      const data = await this._api("GET", `state${qs}`);
      this._state = data;
      if (Array.isArray(data?.favorite_brands)) {
        this._favoriteBrands = data.favorite_brands;
        this._favoritesLoaded = true;
      }
      if (data?.current_list?.id) {
        this._selectedListId = data.current_list.id;
      }
      this._error = "";
    } catch (err) {
      this._error = err?.message || err?.body?.detail || "Не удалось подключиться к сервису списка покупок";
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _handleCreateNewList(ev) {
    ev.preventDefault();
    const form = ev.target;
    const title = form.querySelector('[name="title"]')?.value?.trim() || null;
    const closePrev = form.querySelector('[name="close_previous"]')?.checked ?? true;
    const carryOver = form.querySelector('[name="carry_over"]')?.checked ?? false;
    this._newListModal = false;
    this._render();
    try {
      const res = await this._api("POST", "lists", {
        title,
        close_previous: closePrev,
        carry_over_unchecked: carryOver,
      });
      if (res?.list?.id) this._selectedListId = res.list.id;
      this._showToast(`Открыт список: ${res?.list?.title || "Новый список"}`);
      await this._loadState(true);
    } catch (err) {
      this._showToast("Не удалось создать список");
    }
  }

  async _handleRenameCurrentList() {
    const cur = this._state?.current_list;
    if (!cur) return;
    const next = window.prompt("Новое название списка:", cur.title);
    if (!next || !next.trim() || next.trim() === cur.title) return;
    try {
      await this._api("PATCH", `lists/${cur.id}`, { title: next.trim() });
      this._showToast(`Переименовано: ${next.trim()}`);
      await this._loadState(true);
    } catch (err) {
      this._showToast("Ошибка переименования");
    }
  }

  async _handleQuickAdd(rawText) {
    const text = (rawText || "").trim();
    if (!text || this._busy) return;
    this._busy = true;
    this._render();
    try {
      const res = await this._api("POST", "items/quick", {
        text,
        list_id: this._selectedListId,
      });
      this._quickText = "";
      const rolled = (res.actions || []).includes("created_new_list");
      if (rolled && res.items?.[0]?.list_id) {
        this._selectedListId = res.items[0].list_id;
      }
      const names = (res.items || []).map((i) => i.name).join(", ");
      this._showToast(rolled ? `Новый список! Добавлено: ${names}` : names ? `Добавлено: ${names}` : "Добавлено");
      await this._loadState(true);
    } catch (err) {
      this._showToast(`Ошибка: ${err?.message || "не удалось добавить"}`);
    } finally {
      this._busy = false;
      this._render();
      const inp = this.shadowRoot?.querySelector("#quick-input");
      if (inp) inp.focus();
    }
  }

  async _handleAddFromCatalog(entry) {
    try {
      const res = await this._api("POST", "items", {
        name: entry.display_name,
        quantity: entry.default_qty,
        unit: entry.default_unit,
        category: entry.category,
        note: entry.default_note || "",
        list_id: this._selectedListId,
      });
      if (res?.action === "created_new_list" && res?.item?.list_id) {
        this._selectedListId = res.item.list_id;
      }
      this._showToast(
        res?.action === "created_new_list"
          ? `Новый список! Добавлено: ${entry.display_name}`
          : `Добавлено: ${entry.display_name}`
      );
      await this._loadState(true);
    } catch (err) {
      this._showToast("Не удалось добавить");
    }
  }

  async _handleToggle(item) {
    if (!item.checked) {
      this._buyingItem = { ...item };
      this._render();
      setTimeout(() => {
        const inp = this.shadowRoot?.querySelector('#buy-form [name="price"]');
        if (inp) {
          inp.focus();
          inp.select();
        }
      }, 30);
      return;
    }
    item.checked = false;
    this._render();
    try {
      await this._api("PATCH", `items/${item.id}`, { checked: false });
      await this._loadState(true);
    } catch (err) {
      item.checked = true;
      this._render();
      this._showToast("Ошибка сохранения");
    }
  }

  async _handleConfirmBuy(ev, skipPrice = false) {
    if (ev) ev.preventDefault();
    if (!this._buyingItem) return;
    const item = this._buyingItem;
    const form = this.shadowRoot?.querySelector("#buy-form");
    let priceVal = null;
    let qtyVal = Number(item.quantity);

    if (form) {
      const qtyRaw = form.querySelector('[name="quantity"]')?.value?.trim().replace(",", ".");
      if (qtyRaw) {
        const parsedQty = parseFloat(qtyRaw);
        if (Number.isFinite(parsedQty) && parsedQty > 0) qtyVal = parsedQty;
      }
      if (!skipPrice) {
        const rawPrice = form.querySelector('[name="price"]')?.value?.trim().replace(/\s+/g, "").replace(",", ".");
        if (rawPrice !== undefined && rawPrice !== "") {
          const parsed = parseFloat(rawPrice);
          if (Number.isFinite(parsed) && parsed >= 0) priceVal = parsed;
        }
      }
    }

    const payload = { checked: true, quantity: qtyVal };
    if (priceVal !== null) payload.price = priceVal;
    const storeVal = form?.querySelector('[name="store"]')?.value?.trim() || "";
    if (storeVal) {
      payload.store = storeVal;
      this._lastUsedStore = storeVal;
    }

    this._buyingItem = null;
    this._render();
    try {
      await this._api("PATCH", `items/${item.id}`, payload);
      const cur = this._state?.currency || "₸";
      this._showToast(
        priceVal !== null ? `✅ ${item.name} — ${formatMoney(priceVal, cur)}` : `✅ Куплено: ${item.name}`
      );
      await this._loadState(true);
    } catch (err) {
      this._showToast("Ошибка сохранения");
    }
  }

  async _handleStepQty(item, direction) {
    const step = stepForUnit(item.unit, Number(item.quantity));
    const current = Number(item.quantity);
    let next = Math.round((current + direction * step) * 1000) / 1000;
    if (next <= 0) {
      if (step < 1) next = step;
      else return;
    }
    item.quantity = next;
    this._render();
    try {
      await this._api("PATCH", `items/${item.id}`, { quantity: next });
      await this._loadState(true);
    } catch (err) {
      item.quantity = current;
      this._render();
      this._showToast("Ошибка обновления количества");
    }
  }

  async _handleSaveEdit(ev) {
    ev.preventDefault();
    if (!this._editingItem) return;
    const form = ev.target;
    const name = form.querySelector('[name="name"]').value.trim();
    const qtyRaw = form.querySelector('[name="quantity"]').value.replace(",", ".");
    const quantity = Math.max(0.05, parseFloat(qtyRaw) || 1);
    const unit = form.querySelector('[name="unit"]').value;
    const category = form.querySelector('[name="category"]').value;
    const note = form.querySelector('[name="note"]').value.trim();

    if (!name) return;

    const id = this._editingItem.id;
    this._editingItem = null;
    this._render();
    try {
      await this._api("PATCH", `items/${id}`, { name, quantity, unit, category, note });
      this._showToast(`Сохранено: ${name}`);
      await this._loadState(true);
    } catch (err) {
      this._showToast("Ошибка сохранения");
    }
  }

  async _handleDeleteItem(itemId) {
    this._editingItem = null;
    this._render();
    try {
      await this._api("DELETE", `items/${itemId}`);
      this._showToast("Позиция удалена");
      await this._loadState(true);
    } catch (err) {
      this._showToast("Ошибка удаления");
    }
  }

  async _handleClearChecked() {
    try {
      const qs = this._selectedListId ? `?list_id=${this._selectedListId}` : "";
      const res = await this._api("POST", `items/clear-checked${qs}`, {});
      this._showToast(`Очищено: ${res.removed || 0}`);
      await this._loadState(true);
    } catch (err) {
      this._showToast("Ошибка очистки");
    }
  }

  async _handleTelegramSync(forceNew) {
    if (forceNew && !window.confirm("Отправить НОВЫЙ пост в Telegram-канал? Старый останется в истории.")) {
      return;
    }
    try {
      await this._api("POST", "telegram/sync", { force_new: forceNew });
      this._showToast(forceNew ? "Отправлен новый пост в Telegram" : "Пост в Telegram обновлён");
    } catch (err) {
      this._showToast("Не удалось обновить Telegram");
    }
  }

  async _loadHistory(silent = false) {
    if (!this._isReady()) return;
    if (!silent) {
      this._historyLoading = true;
      this._render();
    }
    try {
      this._history = await this._api("GET", `history?days=${this._historyDays}`);
    } catch (err) {
      this._showToast("Не удалось загрузить историю");
    } finally {
      this._historyLoading = false;
      this._render();
    }
  }

  async _handleSaveHistoryPrice(ev) {
    ev.preventDefault();
    if (!this._editingHistoryEntry) return;
    const form = ev.target;
    const raw = form.querySelector('[name="price"]').value.trim().replace(/\s+/g, "").replace(",", ".");
    const note = form.querySelector('[name="note"]').value.trim();
    const store = form.querySelector('[name="store"]')?.value?.trim() ?? "";
    const id = this._editingHistoryEntry.id;
    const body = raw === "" ? { clear_price: true, note, store } : { price: Math.max(0, parseFloat(raw) || 0), note, store };
    this._editingHistoryEntry = null;
    this._render();
    try {
      await this._api("PATCH", `history/${id}`, body);
      this._showToast("Цена сохранена");
      await this._loadHistory(true);
    } catch (err) {
      this._showToast("Ошибка сохранения цены");
    }
  }

  async _handleDeleteHistory(entryId) {
    try {
      await this._api("DELETE", `history/${entryId}`);
      this._showToast("Запись удалена из истории");
      await this._loadHistory(true);
    } catch (err) {
      this._showToast("Ошибка удаления записи");
    }
  }

  async _handleExportCsv() {
    try {
      let resp;
      if (this._config?.webapp_api_base) {
        const base = this._config.webapp_api_base.replace(/\/$/, "");
        const headers = {};
        if (this._config.webapp_token) headers["X-Webapp-Token"] = this._config.webapp_token;
        resp = await fetch(`${base}/history/export.csv?days=${this._historyDays}`, { headers });
      } else {
        resp = await this._hass.fetchWithAuth(
          `/api/alice_shopping/proxy/history/export.csv?days=${this._historyDays}`
        );
      }
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `shopping_history_${this._historyDays || "all"}d.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      this._showToast("CSV выгружен");
    } catch (err) {
      this._showToast("Ошибка экспорта CSV");
    }
  }

  async _loadActiveDeals(silent = false) {
    if (!this._isReady()) return;
    if (!silent) {
      this._dealsLoading = true;
      this._render();
    }
    try {
      const qs = this._selectedListId ? `?list_id=${this._selectedListId}` : "";
      this._activeDeals = await this._api("GET", `deals/active${qs}`);
    } catch (err) {
      this._showToast("Не удалось загрузить конвейер выгоды");
    } finally {
      this._dealsLoading = false;
      this._render();
    }
  }

  async _handleAnalyzeActiveList(forceRefresh = false) {
    if (this._dealsAnalyzing) return;
    this._dealsAnalyzing = true;
    this._render();
    try {
      const res = await this._api("POST", "prices/analyze-list", {
        list_id: this._selectedListId,
        force_refresh: forceRefresh,
      });
      this._activeDeals = res;
      this._showToast(`🏷️ Проанализировано позиций: ${res.analyzed_count || 0}`);
    } catch (err) {
      this._showToast(`Ошибка анализа: ${err?.body?.detail || err?.message || "таймаут"}`);
    } finally {
      this._dealsAnalyzing = false;
      this._render();
    }
  }

  async _handleSetPriceMode(catalogId, mode, { openPickerFor = null } = {}) {
    if (!catalogId) return;
    // Для «⭐ Бренд / эталон» сначала открываем выбор бренда и НЕ сохраняем режим, пока пользователь не выберет эталон
    if (openPickerFor && mode === "sku") {
      await this._handleCompareOnlinePrice({
        catalogId,
        product: openPickerFor.name,
        note: openPickerFor.note || "",
        priceMode: "generic",
        forceRefresh: false,
      });
      return;
    }
    try {
      await this._api("PATCH", `catalog/${catalogId}`, { price_mode: mode });
      const labels = {
        sku: "⭐ Режим: Эталон / бренд",
        generic: "🏷️ Режим: Общий (по ₸/кг)",
        market: "🥬 Перенесено в Базар / развес",
      };
      this._showToast(labels[mode] || "Режим обновлён");
      await this._loadState(true);
      await this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Не удалось обновить режим товара");
    }
  }

  async _handlePickSku(catalogId, skuTitle) {
    if (!catalogId) return;
    const clean = (skuTitle || "").trim();
    try {
      if (clean) {
        await this._api("PATCH", `catalog/${catalogId}`, {
          price_mode: "sku",
          preferred_sku: clean,
          is_packaged: true,
        });
        this._showToast(`⭐ Бренд сохранён: ${clean}`);
      } else {
        await this._api("PATCH", `catalog/${catalogId}`, {
          price_mode: "generic",
          preferred_sku: "",
        });
        this._showToast("Бренд сброшен — ищем по названию товара");
      }
      this._editingBrandCatId = null;
      this._priceCompareResult = null;
      await this._loadState(true);
      if (this._activeTab === "deals") await this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Не удалось сохранить бренд");
    }
  }

  async _handleCheckMagnumPromos(forceRefresh = false) {
    if (this._magnumPromosLoading) return;
    this._magnumPromosLoading = true;
    this._render();
    try {
      this._magnumPromos = await this._api("POST", "prices/magnum-promos", {
        list_id: this._selectedListId,
        force_refresh: forceRefresh,
      });
    } catch (err) {
      this._showToast(`Ошибка: ${err?.body?.detail || err?.message || "не удалось проверить акции Magnum"}`);
    } finally {
      this._magnumPromosLoading = false;
      this._render();
    }
  }

  async _loadFavoriteBrands(silent = false) {
    if (!this._isReady()) return;
    try {
      const res = await this._api("GET", "favorites/brands");
      this._favoriteBrands = res.favorites || [];
      this._favoritesLoaded = true;
    } catch (err) {
      if (!silent) this._showToast("Не удалось загрузить избранное");
    } finally {
      this._render();
    }
  }

  async _handleAddFavoriteBrand({ brandTitle, productName = "", catalogId = null }) {
    const clean = (brandTitle || "").trim();
    if (!clean) return;
    try {
      await this._api("POST", "favorites/brands", {
        brand_title: clean,
        product_name: productName || "",
        catalog_id: catalogId || null,
      });
      this._showToast(`⭐ Добавлено в избранное: ${clean}`);
      if (this._priceCompareResult && Array.isArray(this._priceCompareResult.offers)) {
        const low = clean.toLowerCase();
        this._priceCompareResult.offers.forEach((o) => {
          if (String(o.product_title || "").toLowerCase() === low) o.is_favorite = true;
        });
      }
      await this._loadFavoriteBrands(true);
      if (this._activeTab === "deals") this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Не удалось добавить в избранное");
    }
  }

  async _handleDeleteFavoriteBrand(favId) {
    if (!favId) return;
    try {
      await this._api("DELETE", `favorites/brands/${favId}`);
      this._favoriteBrands = (this._favoriteBrands || []).filter((f) => f.id !== favId);
      this._showToast("Удалено из избранного");
      this._render();
      if (this._activeTab === "deals") this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Не удалось удалить из избранного");
    }
  }

  async _handleApplyOfferToList({ itemId = null, title, store = "", price = null, productName = "" }) {
    const cleanTitle = (title || "").trim();
    if (!cleanTitle) return;
    const currency = this._state?.currency || "₸";
    const priceNum = price !== null && price !== "" && Number.isFinite(Number(price)) && Number(price) > 0 ? Number(price) : null;
    const noteParts = [];
    if (store) noteParts.push(`🏪 ${store}`);
    if (priceNum !== null) noteParts.push(`~${formatMoney(priceNum, currency)}`);
    const offerNote = noteParts.join(" · ");

    // Ищем существующую некупленную позицию, чтобы заменить абстрактный товар без дублей
    const unchecked = (this._state?.items || []).filter((i) => !i.checked);
    const normStr = (s) => String(s || "").trim().toLowerCase().replace(/ё/g, "е");
    const normTitle = normStr(cleanTitle);
    const normProd = normStr(productName);

    let targetId = itemId && unchecked.some((i) => i.id === itemId) ? itemId : null;
    if (!targetId) {
      const matched = unchecked.find((i) => {
        const ni = normStr(i.name);
        if (!ni) return false;
        if (ni === normTitle) return true;
        if (normProd && (ni === normProd || ni.startsWith(normProd) || normProd.startsWith(ni))) return true;
        const iWords = ni.split(/\s+/).filter((w) => w.length >= 3);
        return iWords.length > 0 && iWords.every((w) => normTitle.includes(w.slice(0, 4)));
      });
      if (matched) targetId = matched.id;
    }

    try {
      if (targetId) {
        const body = { name: cleanTitle };
        if (offerNote) body.note = offerNote;
        if (priceNum !== null) body.price = priceNum;
        await this._api("PATCH", `items/${targetId}`, body);
        this._showToast(`🛒 В списке обновлено: ${cleanTitle}`);
      } else {
        const body = {
          name: cleanTitle,
          note: offerNote,
          list_id: this._selectedListId,
        };
        await this._api("POST", "items", body);
        this._showToast(`🛒 Добавлено в список: ${cleanTitle}`);
      }
      this._priceCompareResult = null;
      await this._loadState(true);
      if (this._activeTab === "deals") await this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Не удалось обновить товар в списке");
    }
  }

  async _handleCompareOnlinePrice({ itemId = null, catalogId = null, product, note = "", priceMode = "", forceRefresh = false }) {
    if (!product || this._priceCompareLoading) return;
    this._priceCompareTarget = { itemId, catalogId, product, note, priceMode };
    this._compareShowAllOffers = false;
    this._priceCompareLoading = true;
    this._priceCompareResult = null;
    this._render();
    try {
      this._priceCompareResult = await this._api("POST", "prices/compare", {
        product,
        catalog_id: catalogId,
        note,
        price_mode: priceMode,
        force_refresh: forceRefresh,
      });
      if (this._activeTab === "deals") {
        this._loadActiveDeals(true);
      }
    } catch (err) {
      this._showToast(`Ошибка: ${err?.body?.detail || err?.message || "не удалось сравнить цены"}`);
    } finally {
      this._priceCompareLoading = false;
      this._render();
    }
  }

  // --- Рецепты, Новый год, КБЖУ, Сканер чеков ---

  async _loadFavorites() {
    try {
      const res = await this._api("GET", "recipes");
      this._favorites = res.recipes || [];
      this._favoritesLoaded = true;
      this._render();
    } catch (err) {
      this._showToast("Не удалось загрузить избранные рецепты");
    }
  }

  async _handleGenerateRecipe(ev) {
    if (ev) ev.preventDefault();
    const q = (this._recipeQuery || "").trim();
    if (!q || this._recipeLoading) return;
    this._recipeLoading = true;
    this._render();
    try {
      const res = await this._api("POST", "recipes/generate", {
        query: q,
        servings: Number(this._recipeServings) || 4,
      });
      this._generatedRecipe = res.recipe;
      this._recipeIngSelected = (res.recipe.ingredients || []).map((i) => !i.pantry_staple);
    } catch (err) {
      this._showToast(`Ошибка: ${err?.body?.detail || err?.message || "не удалось подобрать рецепт"}`);
    } finally {
      this._recipeLoading = false;
      this._render();
    }
  }

  async _handleSaveGeneratedRecipe() {
    if (!this._generatedRecipe) return;
    try {
      await this._api("POST", "recipes", this._generatedRecipe);
      this._showToast("⭐ Рецепт сохранён в избранное");
      this._favoritesLoaded = false;
    } catch (err) {
      this._showToast("Не удалось сохранить рецепт");
    }
  }

  async _handleDeleteFavorite(id) {
    try {
      await this._api("DELETE", `recipes/${id}`);
      if (this._activeFavRecipe?.id === id) this._activeFavRecipe = null;
      this._showToast("Рецепт удалён");
      await this._loadFavorites();
    } catch (err) {
      this._showToast("Ошибка удаления");
    }
  }

  async _handleAddIngredientsToList(ingredients, selectedFlags, { createListTitle = null, scale = 1 } = {}) {
    const chosen = [];
    ingredients.forEach((ing, idx) => {
      if (!selectedFlags[idx]) return;
      const qty = Math.max(0.05, Math.round(Number(ing.quantity) * scale * 100) / 100);
      chosen.push({
        name: ing.name,
        quantity: qty,
        unit: ing.unit || "шт",
        category: ing.category || "other",
        note: ing.note || "",
      });
    });
    if (!chosen.length) {
      this._showToast("Выберите хотя бы один ингредиент");
      return;
    }
    try {
      const res = await this._api("POST", "recipes/add-ingredients", {
        ingredients: chosen,
        list_id: createListTitle ? null : this._selectedListId,
        create_list_title: createListTitle,
        close_previous: false,
      });
      if (res.list_id) this._selectedListId = res.list_id;
      this._showToast(
        createListTitle
          ? `🎄 Создан список «${createListTitle}» (${res.added} поз.)`
          : `🛒 Добавлено в список: ${res.added} поз.`
      );
      this._activeTab = "list";
      await this._loadState(true);
    } catch (err) {
      this._showToast("Не удалось перенести ингредиенты");
    }
  }

  async _handleGenerateHolidayMenu(ev) {
    if (ev) ev.preventDefault();
    if (this._holidayLoading) return;
    this._holidayLoading = true;
    this._render();
    try {
      const res = await this._api("POST", "menu/holiday", {
        occasion: "Новый год",
        guests: Number(this._holidayGuests) || 6,
        style: this._holidayStyle,
        wishes: this._holidayWishes,
      });
      this._holidayMenu = res.menu;
      this._holidayIngSelected = (res.menu.consolidated_ingredients || []).map((i) => !i.pantry_staple);
    } catch (err) {
      this._showToast(`Ошибка: ${err?.body?.detail || err?.message || "не удалось составить меню"}`);
    } finally {
      this._holidayLoading = false;
      this._render();
    }
  }

  async _handleLookupNutrition(ev) {
    if (ev) ev.preventDefault();
    const q = (this._nutritionQuery || "").trim();
    if (!q || this._nutritionLoading) return;
    this._nutritionLoading = true;
    this._render();
    try {
      const res = await this._api("POST", "nutrition", { product: q });
      this._nutritionResult = res.nutrition;
    } catch (err) {
      this._showToast("Не удалось определить калорийность");
    } finally {
      this._nutritionLoading = false;
      this._render();
    }
  }

  async _handleReceiptFilePicked(file) {
    if (!file || this._receiptScanning) return;
    this._receiptScanning = true;
    this._receiptResult = null;
    this._render();
    try {
      const { base64, mime_type } = await resizeImageToBase64(file, 1400, 0.82);
      const res = await this._api("POST", "receipts/scan", {
        image_base64: base64,
        mime_type,
        list_id: this._selectedListId,
      });
      res.items = (res.items || []).map((it) => ({ ...it, include: true, set_as_sku: false }));
      this._receiptResult = res;
    } catch (err) {
      this._showToast(`Ошибка сканирования чека: ${err?.body?.detail || err?.message || "таймаут"}`);
    } finally {
      this._receiptScanning = false;
      this._render();
    }
  }

  async _handleApplyReceipt() {
    if (!this._receiptResult || this._receiptApplying) return;
    this._receiptApplying = true;
    this._render();
    try {
      const res = await this._api("POST", "receipts/apply", {
        store: this._receiptResult.store || "Magnum",
        list_id: this._receiptResult.list_id || this._selectedListId,
        items: this._receiptResult.items.map((it) => ({
          clean_name: it.clean_name,
          quantity: Number(it.quantity) || 1,
          unit: it.unit || "шт",
          category: it.category || "other",
          price: it.price !== "" && it.price !== null && it.price !== undefined ? Number(it.price) : null,
          matched_item_id: it.matched_item_id || null,
          is_packaged: Boolean(it.is_packaged),
          set_as_sku: Boolean(it.set_as_sku),
          include: Boolean(it.include),
        })),
      });
      this._receiptResult = null;
      this._showToast(`🧾 Чек (${res.store}): совпало ${res.matched}, добавлено ${res.added}`);
      await this._loadState(true);
    } catch (err) {
      this._showToast("Не удалось применить чек");
    } finally {
      this._receiptApplying = false;
      this._render();
    }
  }

  _getQuickSuggestions(rawText) {
    const q = (rawText || "").trim().toLowerCase().replace(/ё/g, "е");
    if (!q || q.length < 2 || q.includes(",")) return [];
    const catalog = this._state?.catalog || [];
    const matches = [];
    for (const c of catalog) {
      const dn = (c.normalized_name || "").toLowerCase();
      const aliases = (c.aliases || []).map((a) => String(a).toLowerCase().replace(/ё/g, "е"));
      if (dn.startsWith(q) || dn.includes(q) || aliases.some((a) => a.includes(q))) {
        matches.push(c);
      }
      if (matches.length >= 6) break;
    }
    return matches;
  }

  async _handleSaveCatalogCard(ev) {
    ev.preventDefault();
    if (!this._editingCatalog) return;
    const form = ev.target;
    const display_name = form.querySelector('[name="display_name"]').value.trim();
    const default_qty = Math.max(0.05, parseFloat(form.querySelector('[name="default_qty"]').value.replace(",", ".")) || 1);
    const default_unit = form.querySelector('[name="default_unit"]').value;
    const category = form.querySelector('[name="category"]').value;
    const default_note = form.querySelector('[name="default_note"]').value.trim();
    const aliasesRaw = form.querySelector('[name="aliases"]').value;
    const aliases = aliasesRaw.split(",").map((s) => s.trim()).filter(Boolean);
    const price_mode = form.querySelector('[name="price_mode"]')?.value ?? "";
    const preferred_sku = form.querySelector('[name="preferred_sku"]')?.value?.trim() ?? "";
    const priceRaw = form.querySelector('[name="last_price"]').value.trim().replace(/\s+/g, "").replace(",", ".");
    const body = {
      display_name,
      default_qty,
      default_unit,
      category,
      default_note,
      aliases,
      price_mode,
      preferred_sku,
      ...(priceRaw === "" ? { clear_price: true } : { last_price: Math.max(0, parseFloat(priceRaw) || 0) }),
    };
    const id = this._editingCatalog.id;
    this._editingCatalog = null;
    this._render();
    try {
      await this._api("PATCH", `catalog/${id}`, body);
      this._showToast(`Карточка сохранена: ${display_name}`);
      await this._loadState(true);
      if (this._activeTab === "history") await this._loadHistory(true);
      if (this._activeTab === "deals") await this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Ошибка сохранения карточки");
    }
  }

  async _handleMergeCatalog(ev) {
    ev.preventDefault();
    if (!this._mergingCatalog) return;
    const targetId = Number(ev.target.querySelector('[name="target_id"]').value);
    const sourceId = this._mergingCatalog.id;
    const srcName = this._mergingCatalog.display_name;
    if (!targetId || targetId === sourceId) return;
    this._mergingCatalog = null;
    this._render();
    try {
      const res = await this._api("POST", "catalog/merge", { source_id: sourceId, target_id: targetId });
      this._showToast(`🔗 «${srcName}» объединено в «${res?.entry?.display_name || "карточку"}»`);
      await this._loadState(true);
      if (this._activeTab === "history") {
        await this._loadHistory(true);
        if (this._historySubTab === "deals") await this._loadPackagedAnalytics(true);
      }
    } catch (err) {
      this._showToast("Не удалось объединить карточки");
    }
  }

  async _handleDeleteCatalogCard(id) {
    this._editingCatalog = null;
    this._render();
    try {
      await this._api("DELETE", `catalog/${id}`);
      this._showToast("Карточка удалена");
      await this._loadState(true);
      if (this._activeTab === "deals") await this._loadActiveDeals(true);
    } catch (err) {
      this._showToast("Ошибка удаления карточки");
    }
  }

  _bindEvents() {
    const root = this.shadowRoot;
    if (!root) return;

    const quickInput = root.querySelector("#quick-input");
    if (quickInput) {
      quickInput.addEventListener("input", (e) => {
        this._quickText = e.target.value;
        this._renderSuggestionsOnly();
      });
      quickInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          this._handleQuickAdd(this._quickText);
        }
      });
    }
    this._bindSuggestionClicks();

    root.querySelector("#quick-btn")?.addEventListener("click", () => {
      this._handleQuickAdd(this._quickText);
    });

    root.querySelector("#btn-refresh")?.addEventListener("click", () => {
      if (this._activeTab === "history") this._loadHistory(false);
      else if (this._activeTab === "deals") this._loadActiveDeals(false);
      else this._loadState(false);
    });
    root.querySelector("#btn-tg-sync")?.addEventListener("click", () => this._handleTelegramSync(false));
    root.querySelector("#btn-tg-new")?.addEventListener("click", () => this._handleTelegramSync(true));

    root.querySelectorAll("[data-tab]").forEach((el) => {
      el.addEventListener("click", () => {
        const nextTab = el.dataset.tab;
        if (nextTab === this._activeTab) return;
        this._activeTab = nextTab;
        this._render();
        if (nextTab === "history") this._loadHistory(false);
        if (nextTab === "deals") this._loadActiveDeals(false);
        if (nextTab === "menu" && this._menuSubTab === "favorites" && !this._favoritesLoaded) {
          this._loadFavorites();
        }
      });
    });

    root.querySelector("#btn-go-deals")?.addEventListener("click", () => {
      this._activeTab = "deals";
      this._render();
      this._loadActiveDeals(false);
    });
    root.querySelector("#btn-analyze-active-list")?.addEventListener("click", () => this._handleAnalyzeActiveList(false));

    root.querySelector("#btn-scan-receipt")?.addEventListener("click", () => {
      root.querySelector("#receipt-file-input")?.click();
    });
    root.querySelector("#receipt-file-input")?.addEventListener("change", (e) => {
      const f = e.target.files?.[0];
      e.target.value = "";
      if (f) this._handleReceiptFilePicked(f);
    });
    root.querySelector("#receipt-modal-close")?.addEventListener("click", () => {
      this._receiptResult = null;
      this._render();
    });
    root.querySelector("#btn-apply-receipt")?.addEventListener("click", () => this._handleApplyReceipt());
    root.querySelectorAll("[data-rcpt-chk]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const idx = Number(el.dataset.rcptChk);
        if (this._receiptResult?.items?.[idx]) {
          this._receiptResult.items[idx].include = e.target.checked;
        }
      });
    });
    root.querySelectorAll("[data-rcpt-sku]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const idx = Number(el.dataset.rcptSku);
        if (this._receiptResult?.items?.[idx]) {
          this._receiptResult.items[idx].set_as_sku = e.target.checked;
        }
      });
    });
    root.querySelectorAll("[data-rcpt-price]").forEach((el) => {
      el.addEventListener("input", (e) => {
        const idx = Number(el.dataset.rcptPrice);
        if (this._receiptResult?.items?.[idx]) {
          this._receiptResult.items[idx].price = e.target.value.replace(",", ".");
        }
      });
    });

    root.querySelectorAll("[data-menu-sub]").forEach((el) => {
      el.addEventListener("click", () => {
        this._menuSubTab = el.dataset.menuSub;
        this._render();
        if (this._menuSubTab === "favorites" && !this._favoritesLoaded) {
          this._loadFavorites();
        }
      });
    });

    root.querySelector("#recipe-query-input")?.addEventListener("input", (e) => {
      this._recipeQuery = e.target.value;
    });
    root.querySelector("#recipe-servings-select")?.addEventListener("change", (e) => {
      this._recipeServings = Number(e.target.value) || 4;
    });
    root.querySelector("#recipe-gen-form")?.addEventListener("submit", (e) => this._handleGenerateRecipe(e));
    root.querySelectorAll("[data-rec-ing]").forEach((el) => {
      el.addEventListener("change", (e) => {
        this._recipeIngSelected[Number(el.dataset.recIng)] = e.target.checked;
      });
    });
    root.querySelector("#btn-save-recipe")?.addEventListener("click", () => this._handleSaveGeneratedRecipe());
    root.querySelector("#btn-add-rec-ings")?.addEventListener("click", () => {
      if (this._generatedRecipe) {
        this._handleAddIngredientsToList(this._generatedRecipe.ingredients || [], this._recipeIngSelected);
      }
    });

    root.querySelector("#hol-guests-select")?.addEventListener("change", (e) => {
      this._holidayGuests = Number(e.target.value) || 6;
    });
    root.querySelector("#hol-style-select")?.addEventListener("change", (e) => {
      this._holidayStyle = e.target.value;
    });
    root.querySelector("#hol-wishes-input")?.addEventListener("input", (e) => {
      this._holidayWishes = e.target.value;
    });
    root.querySelector("#holiday-gen-form")?.addEventListener("submit", (e) => this._handleGenerateHolidayMenu(e));
    root.querySelectorAll("[data-hol-ing]").forEach((el) => {
      el.addEventListener("change", (e) => {
        this._holidayIngSelected[Number(el.dataset.holIng)] = e.target.checked;
      });
    });
    root.querySelector("#btn-hol-new-list")?.addEventListener("click", () => {
      if (this._holidayMenu) {
        this._handleAddIngredientsToList(
          this._holidayMenu.consolidated_ingredients || [],
          this._holidayIngSelected,
          { createListTitle: `🎄 Новый год (${this._holidayMenu.guests} чел.)` }
        );
      }
    });
    root.querySelector("#btn-hol-cur-list")?.addEventListener("click", () => {
      if (this._holidayMenu) {
        this._handleAddIngredientsToList(
          this._holidayMenu.consolidated_ingredients || [],
          this._holidayIngSelected
        );
      }
    });

    root.querySelectorAll("[data-open-fav]").forEach((el) => {
      el.addEventListener("click", () => {
        const fid = Number(el.dataset.openFav);
        const fav = this._favorites.find((f) => f.id === fid);
        if (fav) {
          this._activeFavRecipe = fav;
          this._favScaleServings = fav.servings || 4;
          this._favIngSelected = (fav.ingredients || []).map((i) => !i.pantry_staple);
          this._render();
        }
      });
    });
    root.querySelectorAll("[data-del-fav]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        if (window.confirm("Удалить рецепт из избранного?")) {
          this._handleDeleteFavorite(Number(el.dataset.delFav));
        }
      });
    });
    root.querySelector("#fav-scale-select")?.addEventListener("change", (e) => {
      this._favScaleServings = Number(e.target.value) || 4;
      this._render();
    });
    root.querySelectorAll("[data-fav-ing]").forEach((el) => {
      el.addEventListener("change", (e) => {
        this._favIngSelected[Number(el.dataset.favIng)] = e.target.checked;
      });
    });
    root.querySelector("#btn-add-fav-ings")?.addEventListener("click", () => {
      if (this._activeFavRecipe) {
        const scale = this._favScaleServings / (this._activeFavRecipe.servings || 4);
        this._handleAddIngredientsToList(this._activeFavRecipe.ingredients || [], this._favIngSelected, { scale });
      }
    });
    root.querySelector("#btn-fav-back")?.addEventListener("click", () => {
      this._activeFavRecipe = null;
      this._render();
    });

    root.querySelector("#nutr-input")?.addEventListener("input", (e) => {
      this._nutritionQuery = e.target.value;
    });
    root.querySelector("#nutr-form")?.addEventListener("submit", (e) => this._handleLookupNutrition(e));

    root.querySelectorAll("[data-hist-sub]").forEach((el) => {
      el.addEventListener("click", () => {
        this._historySubTab = el.dataset.histSub;
        this._render();
      });
    });
    root.querySelectorAll("[data-deals-sub]").forEach((el) => {
      el.addEventListener("click", () => {
        this._dealsSubTab = el.dataset.dealsSub || "list";
        this._render();
        if (this._dealsSubTab === "favorites") {
          this._loadFavoriteBrands(true);
        }
      });
    });
    root.querySelector("#add-fav-brand-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = e.target.querySelector('[name="fav_brand"]');
      const val = inp?.value?.trim() || "";
      if (!val) return;
      if (inp) inp.value = "";
      this._handleAddFavoriteBrand({ brandTitle: val });
    });
    root.querySelectorAll("[data-del-fav-brand]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handleDeleteFavoriteBrand(Number(el.dataset.delFavBrand));
      });
    });
    root.querySelectorAll("[data-add-fav-title]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handleAddFavoriteBrand({
          brandTitle: el.dataset.addFavTitle || "",
          productName: el.dataset.addFavProd || "",
          catalogId: Number(el.dataset.addFavCat) || null,
        });
      });
    });
    root.querySelector("#btn-toggle-more-offers")?.addEventListener("click", () => {
      this._compareShowAllOffers = !this._compareShowAllOffers;
      this._render();
    });
    root.querySelector("#btn-check-magnum-promos")?.addEventListener("click", () => this._handleCheckMagnumPromos(false));
    root.querySelectorAll("[data-set-mode]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const mode = el.dataset.setMode;
        const cid = Number(el.dataset.modeCat);
        const name = el.dataset.modeName || "";
        const note = el.dataset.modeNote || "";
        this._handleSetPriceMode(cid, mode, {
          openPickerFor: mode === "sku" && name ? { name, note } : null,
        });
      });
    });
    root.querySelectorAll("[data-pick-sku-cat]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handlePickSku(Number(el.dataset.pickSkuCat), el.dataset.pickSkuTitle || "");
      });
    });
    root.querySelector("#manual-sku-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const cid = Number(e.target.dataset.skuCat);
      const val = e.target.querySelector('[name="manual_sku"]')?.value?.trim() || "";
      if (cid) this._handlePickSku(cid, val);
    });
    root.querySelector("#btn-clear-sku")?.addEventListener("click", (e) => {
      const cid = Number(e.currentTarget.dataset.clearSkuCat);
      if (cid) this._handlePickSku(cid, "");
    });
    root.querySelectorAll("[data-edit-brand-cat]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const cid = Number(el.dataset.editBrandCat);
        if (!cid) return;
        this._editingBrandCatId = this._editingBrandCatId === cid ? null : cid;
        this._render();
        if (this._editingBrandCatId) {
          root.querySelector(`.inline-brand-form[data-inline-brand-cat="${cid}"] input`)?.focus();
        }
      });
    });
    root.querySelectorAll("[data-cancel-brand]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._editingBrandCatId = null;
        this._render();
      });
    });
    root.querySelectorAll(".inline-brand-form").forEach((form) => {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const cid = Number(form.dataset.inlineBrandCat);
        const val = form.querySelector('[name="brand_query"]')?.value?.trim() || "";
        if (cid) this._handlePickSku(cid, val);
      });
    });
    root.querySelectorAll("[data-apply-offer-title]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handleApplyOfferToList({
          itemId: Number(el.dataset.applyOfferItem) || null,
          title: el.dataset.applyOfferTitle || "",
          store: el.dataset.applyOfferStore || "",
          price: el.dataset.applyOfferPrice || null,
          productName: el.dataset.applyOfferProd || "",
        });
      });
    });
    root.querySelectorAll("[data-fav-to-list-title]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handleApplyOfferToList({
          title: el.dataset.favToListTitle || "",
          productName: el.dataset.favToListProd || "",
        });
      });
    });
    root.querySelectorAll("[data-compare-cat]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        this._handleCompareOnlinePrice({
          itemId: Number(el.dataset.compareItemId) || null,
          catalogId: Number(el.dataset.compareCat) || null,
          product: el.dataset.compareName || "",
          note: el.dataset.compareNote || "",
          priceMode: el.dataset.compareMode || "",
          forceRefresh: false,
        });
      });
    });
    root.querySelector("#compare-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "compare-modal-backdrop" && !this._priceCompareLoading) {
        this._priceCompareResult = null;
        this._render();
      }
    });
    root.querySelector("#compare-modal-close")?.addEventListener("click", () => {
      this._priceCompareResult = null;
      this._render();
    });
    root.querySelector("#btn-close-compare-ok")?.addEventListener("click", () => {
      this._priceCompareResult = null;
      this._render();
    });
    root.querySelector("#btn-refresh-compare")?.addEventListener("click", () => {
      if (this._priceCompareTarget) {
        this._handleCompareOnlinePrice({ ...this._priceCompareTarget, forceRefresh: true });
      }
    });
    root.querySelectorAll("[data-store-chip]").forEach((el) => {
      el.addEventListener("click", () => {
        const [scope, stName] = String(el.dataset.storeChip || "").split(":");
        const formId = scope === "hist" ? "#hist-price-form" : "#buy-form";
        const inp = root.querySelector(`${formId} [name="store"]`);
        if (inp) inp.value = stName || "";
        root.querySelectorAll(`[data-store-chip^="${scope}:"]`).forEach((c) => c.classList.remove("active"));
        el.classList.add("active");
      });
    });
    root.querySelector("#cat-search-input")?.addEventListener("input", (e) => {
      const pos = e.target.selectionStart;
      this._catalogSearch = e.target.value;
      this._render();
      const nextInp = this.shadowRoot?.querySelector("#cat-search-input");
      if (nextInp) {
        nextInp.focus();
        nextInp.setSelectionRange(pos, pos);
      }
    });
    root.querySelectorAll("[data-edit-cat]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = Number(el.dataset.editCat);
        const card = (this._state?.catalog || []).find((c) => c.id === id);
        if (card) {
          this._editingCatalog = { ...card };
          this._render();
        }
      });
    });
    root.querySelectorAll("[data-merge-cat]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = Number(el.dataset.mergeCat);
        const card = (this._state?.catalog || []).find((c) => c.id === id);
        if (card) {
          this._mergingCatalog = { ...card };
          this._render();
        }
      });
    });
    root.querySelector("#cat-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "cat-modal-backdrop") {
        this._editingCatalog = null;
        this._render();
      }
    });
    root.querySelector("#cat-modal-close")?.addEventListener("click", () => {
      this._editingCatalog = null;
      this._render();
    });
    root.querySelector("#cat-edit-form")?.addEventListener("submit", (e) => this._handleSaveCatalogCard(e));
    root.querySelector("#btn-del-cat-card")?.addEventListener("click", () => {
      if (this._editingCatalog && window.confirm(`Удалить карточку «${this._editingCatalog.display_name}»?`)) {
        this._handleDeleteCatalogCard(this._editingCatalog.id);
      }
    });
    root.querySelector("#merge-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "merge-modal-backdrop") {
        this._mergingCatalog = null;
        this._render();
      }
    });
    root.querySelector("#merge-modal-close")?.addEventListener("click", () => {
      this._mergingCatalog = null;
      this._render();
    });
    root.querySelector("#merge-cat-form")?.addEventListener("submit", (e) => this._handleMergeCatalog(e));

    root.querySelectorAll("[data-days]").forEach((el) => {
      el.addEventListener("click", () => {
        this._historyDays = Number(el.dataset.days);
        this._loadHistory(false);
      });
    });

    root.querySelector("#btn-export-csv")?.addEventListener("click", () => this._handleExportCsv());

    root.querySelectorAll("[data-hist-price-id]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = Number(el.dataset.histPriceId);
        const entry = (this._history?.entries || []).find((e) => e.id === id);
        if (entry) {
          this._editingHistoryEntry = { ...entry };
          this._render();
        }
      });
    });

    root.querySelectorAll("[data-hist-del-id]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = Number(el.dataset.histDelId);
        if (window.confirm("Удалить запись из истории покупок?")) {
          this._handleDeleteHistory(id);
        }
      });
    });

    root.querySelector("#hist-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "hist-modal-backdrop") {
        this._editingHistoryEntry = null;
        this._render();
      }
    });
    root.querySelector("#hist-modal-close")?.addEventListener("click", () => {
      this._editingHistoryEntry = null;
      this._render();
    });
    root.querySelector("#hist-price-form")?.addEventListener("submit", (e) => this._handleSaveHistoryPrice(e));

    root.querySelector("#buy-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "buy-modal-backdrop") {
        this._buyingItem = null;
        this._render();
      }
    });
    root.querySelector("#buy-modal-close")?.addEventListener("click", () => {
      this._buyingItem = null;
      this._render();
    });
    root.querySelector("#buy-form")?.addEventListener("submit", (e) => this._handleConfirmBuy(e, false));
    root.querySelector("#btn-buy-no-price")?.addEventListener("click", () => this._handleConfirmBuy(null, true));

    root.querySelectorAll("[data-select-list]").forEach((el) => {
      el.addEventListener("click", () => {
        this._selectedListId = Number(el.dataset.selectList);
        this._loadState(false);
      });
    });

    root.querySelector("#btn-rename-list")?.addEventListener("click", () => this._handleRenameCurrentList());
    root.querySelectorAll("[data-open-new-list]").forEach((el) => {
      el.addEventListener("click", () => {
        this._newListModal = true;
        this._render();
      });
    });
    root.querySelector("#new-list-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "new-list-backdrop") {
        this._newListModal = false;
        this._render();
      }
    });
    root.querySelector("#new-list-close")?.addEventListener("click", () => {
      this._newListModal = false;
      this._render();
    });
    root.querySelector("#new-list-form")?.addEventListener("submit", (e) => this._handleCreateNewList(e));

    root.querySelectorAll("[data-toggle-trip]").forEach((el) => {
      el.addEventListener("click", () => {
        const tid = Number(el.dataset.toggleTrip);
        if (this._expandedTrips.has(tid)) this._expandedTrips.delete(tid);
        else this._expandedTrips.add(tid);
        this._render();
      });
    });
    root.querySelector("#btn-clear-checked")?.addEventListener("click", () => this._handleClearChecked());
    root.querySelector("#toggle-checked")?.addEventListener("click", () => {
      this._showChecked = !this._showChecked;
      this._render();
    });

    root.querySelectorAll("[data-catalog-id]").forEach((el) => {
      el.addEventListener("click", () => {
        const cid = Number(el.dataset.catalogId);
        const entry = (this._state?.frequent || []).find((f) => f.id === cid);
        if (entry) this._handleAddFromCatalog(entry);
      });
    });

    root.querySelectorAll("[data-toggle-id]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = Number(el.dataset.toggleId);
        const item = (this._state?.items || []).find((i) => i.id === id);
        if (item) this._handleToggle(item);
      });
    });

    root.querySelectorAll("[data-dec-id]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = Number(el.dataset.decId);
        const item = (this._state?.items || []).find((i) => i.id === id);
        if (item) this._handleStepQty(item, -1);
      });
    });

    root.querySelectorAll("[data-toggle-fav-name]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const favId = Number(el.dataset.favId);
        if (favId) {
          this._handleDeleteFavoriteBrand(favId);
        } else {
          this._handleAddFavoriteBrand({
            brandTitle: el.dataset.toggleFavName || "",
            productName: el.dataset.toggleFavProd || "",
          });
        }
      });
    });

    root.querySelectorAll("[data-inc-id]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = Number(el.dataset.incId);
        const item = (this._state?.items || []).find((i) => i.id === id);
        if (item) this._handleStepQty(item, +1);
      });
    });

    root.querySelectorAll("[data-edit-id]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = Number(el.dataset.editId);
        const item = (this._state?.items || []).find((i) => i.id === id);
        if (item) {
          this._editingItem = { ...item };
          this._render();
        }
      });
    });

    root.querySelector("#modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "modal-backdrop") {
        this._editingItem = null;
        this._render();
      }
    });

    root.querySelector("#modal-close")?.addEventListener("click", () => {
      this._editingItem = null;
      this._render();
    });

    root.querySelector("#edit-form")?.addEventListener("submit", (e) => this._handleSaveEdit(e));

    root.querySelector("#btn-delete-item")?.addEventListener("click", () => {
      if (this._editingItem) this._handleDeleteItem(this._editingItem.id);
    });

    root.querySelectorAll("[data-unit-chip]").forEach((el) => {
      el.addEventListener("click", () => {
        const sel = root.querySelector('#edit-form [name="unit"]');
        if (sel) sel.value = el.dataset.unitChip;
        root.querySelectorAll("[data-unit-chip]").forEach((c) => c.classList.remove("active"));
        el.classList.add("active");
      });
    });
  }

  _bindSuggestionClicks() {
    const root = this.shadowRoot;
    if (!root) return;
    root.querySelectorAll("[data-suggest-id]").forEach((el) => {
      el.addEventListener("click", () => {
        const cid = Number(el.dataset.suggestId);
        const entry = (this._state?.catalog || []).find((c) => c.id === cid);
        if (entry) {
          this._quickText = "";
          this._handleAddFromCatalog(entry);
        }
      });
    });
  }

  _renderSuggestionsOnly() {
    const box = this.shadowRoot?.querySelector("#quick-suggestions");
    if (!box) return;
    const sugs = this._getQuickSuggestions(this._quickText);
    const categories = this._state?.categories || [];
    const cur = this._state?.currency || "₸";
    if (!sugs.length) {
      box.innerHTML = "";
      box.style.display = "none";
      return;
    }
    box.style.display = "flex";
    box.innerHTML = sugs
      .map((c) => {
        const cat = categories.find((x) => x.id === c.category);
        return `<button type="button" class="suggest-item" data-suggest-id="${c.id}">
          <span>${escapeHtml(cat?.emoji || "📦")} <b>${escapeHtml(c.display_name)}</b> <span class="who-tag">· ${escapeHtml(formatQtyNum(c.default_qty))} ${escapeHtml(c.default_unit)}</span></span>
          <span class="who-tag">${c.last_price ? escapeHtml(formatMoney(c.last_price, cur)) : "карточка"}</span>
        </button>`;
      })
      .join("");
    this._bindSuggestionClicks();
  }

  _render() {
    if (!this.shadowRoot) return;

    const title = this._config.title || "Купить пожрать";
    const items = this._state?.items || [];
    const categories = this._state?.categories || [];
    const units = this._state?.units || ["шт", "кг", "г", "л", "мл", "уп", "пач", "бут", "бан", "бух", "пуч"];
    const frequent = this._state?.frequent || [];

    const unchecked = items.filter((i) => !i.checked);
    const checked = items.filter((i) => i.checked);
    const currentList = this._state?.current_list || null;
    const activeLists = this._state?.active_lists || [];
    const currency = this._history?.currency || this._state?.currency || "₸";

    const ctx = {
      title,
      items,
      categories,
      units,
      frequent,
      unchecked,
      checked,
      currentList,
      activeLists,
      currency,
    };

    const activeBodyHtml =
      this._activeTab === "list"
        ? renderListTab(this, ctx)
        : this._activeTab === "deals"
        ? renderDealsTab(this, ctx)
        : this._activeTab === "menu"
        ? renderMenuTab(this, ctx)
        : renderHistoryTab(this, ctx);

    const modalsHtml = renderModals(this, ctx);

    this.shadowRoot.innerHTML = `
      <style>${CARD_STYLES}</style>

      <input id="receipt-file-input" type="file" accept="image/*" style="display:none" />

      <div class="wrap">
        <div class="header">
          <div class="header-left">
            <span class="title">🛒 ${escapeHtml(title)}</span>
            <span class="count-badge">${unchecked.length}</span>
          </div>
          <div class="header-actions">
            <button id="btn-scan-receipt" class="btn-ghost" title="Сфотографировать чек или загрузить скриншот корзины Magnum Go / Kaspi / Arbuz">📸 Чек</button>
            <button id="btn-tg-sync" class="btn-ghost" title="Обновить живой пост в Telegram">📤 TG</button>
            <button id="btn-tg-new" class="btn-ghost" title="Создать новое сообщение в Telegram">🆕 Пост</button>
            <button id="btn-refresh" class="btn-ghost" title="Обновить">${this._loading || this._historyLoading ? "⏳" : "🔄"}</button>
          </div>
        </div>

        <div class="tabs">
          <button class="tab-btn ${this._activeTab === "list" ? "active" : ""}" data-tab="list">🛒 Список (${unchecked.length})</button>
          <button class="tab-btn ${this._activeTab === "deals" ? "active" : ""}" data-tab="deals">🏷️ Выгода</button>
          <button class="tab-btn ${this._activeTab === "menu" ? "active" : ""}" data-tab="menu">🍳 Меню</button>
          <button class="tab-btn ${this._activeTab === "history" ? "active" : ""}" data-tab="history">📊 История</button>
        </div>

        ${this._error ? `<div class="error-banner">⚠️ ${escapeHtml(this._error)}</div>` : ""}

        ${activeBodyHtml}
      </div>

      ${modalsHtml}
      ${this._toast ? `<div class="toast">${escapeHtml(this._toast)}</div>` : ""}
    `;

    this._bindEvents();
  }
}

if (!customElements.get("alice-shopping-card")) {
  customElements.define("alice-shopping-card", AliceShoppingCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "alice-shopping-card",
  name: "Alice Shopping (Купить пожрать)",
  description: "Семейный список покупок с Алисой, весами, отделами и Telegram",
});
