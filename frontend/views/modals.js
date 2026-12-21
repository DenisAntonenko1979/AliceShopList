function renderModals(card, ctx) {
  const { categories, units, unchecked, currentList, currency } = ctx;

  const receiptModalHtml =
    card._receiptScanning || card._receiptResult
      ? `<div id="receipt-modal-backdrop" class="modal-backdrop">
          <div class="modal" style="max-width:540px;max-height:88vh;display:flex;flex-direction:column">
            <div class="modal-header">
              <span>📸 ${card._receiptScanning ? "Распознаю чек..." : `Чек: ${escapeHtml(card._receiptResult.store)}`}</span>
              ${!card._receiptScanning ? `<button id="receipt-modal-close" class="icon-btn" type="button">✕</button>` : ""}
            </div>
            <div class="modal-body" style="overflow-y:auto">
              ${
                card._receiptScanning
                  ? `<div class="empty-state" style="border:none;padding:24px 8px">
                      <div class="empty-icon">🧾</div>
                      <div class="empty-title">Gemini читает чек или скриншот корзины...</div>
                      <div class="empty-sub">Поддерживаются чеки Magnum/Small и скриншоты Magnum Go, Kaspi, Arbuz, Wolt (4–8 сек)</div>
                    </div>`
                  : `
                    <div class="macro-row">
                      <span class="macro-pill">🏪 ${escapeHtml(card._receiptResult.store)}</span>
                      <span class="macro-pill">💰 Итого: ${escapeHtml(formatMoney(card._receiptResult.receipt_total, currency))}</span>
                      <span class="macro-pill">📦 Позиций: ${(card._receiptResult.items || []).length}</span>
                    </div>
                    <div class="ing-list">
                      ${(card._receiptResult.items || [])
                        .map(
                          (it, idx) => `
                        <div class="rcpt-row">
                          <input type="checkbox" data-rcpt-chk="${idx}" ${it.include ? "checked" : ""} />
                          <div class="rcpt-main">
                            <div class="rcpt-name">
                              ${escapeHtml(it.clean_name)}
                              <span class="who-tag">${escapeHtml(formatQtyNum(it.quantity))} ${escapeHtml(it.unit)}</span>
                              ${it.is_packaged ? `<span class="store-badge">📦 фасовка</span>` : ""}
                            </div>
                            ${
                              it.is_packaged
                                ? `<label class="who-tag" style="display:inline-flex;align-items:center;gap:4px;cursor:pointer;margin-top:2px">
                                    <input type="checkbox" data-rcpt-sku="${idx}" ${it.set_as_sku ? "checked" : ""} />
                                    <span>⭐ Запомнить этот бренд для поиска цен</span>
                                  </label>`
                                : ""
                            }
                            ${
                              it.matched_item_name
                                ? `<div class="rcpt-match">🔗 Совпало со списком: ${escapeHtml(it.matched_item_name)}</div>`
                                : `<div class="who-tag">➕ Новая позиция в чек/историю</div>`
                            }
                          </div>
                          <input class="rcpt-price" type="text" inputmode="decimal" data-rcpt-price="${idx}" value="${escapeHtml(it.price ?? "")}" />
                        </div>
                      `
                        )
                        .join("")}
                    </div>
                    <div class="modal-actions">
                      <span class="who-tag">Цены попадут в историю и аналитику</span>
                      <button id="btn-apply-receipt" class="btn-primary" type="button" ${card._receiptApplying ? "disabled" : ""}>
                        ${card._receiptApplying ? "Сохраняю..." : "✅ Применить чек"}
                      </button>
                    </div>
                  `
              }
            </div>
          </div>
        </div>`
      : "";

  const catModalHtml = card._editingCatalog
    ? `<div id="cat-modal-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>📦 Карточка продукта</span>
            <button id="cat-modal-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="cat-edit-form" class="modal-body">
            <label class="field">
              <span>Каноническое название</span>
              <input name="display_name" type="text" required value="${escapeHtml(card._editingCatalog.display_name)}" />
            </label>
            <div class="row-2">
              <label class="field">
                <span>Привычное кол-во</span>
                <input name="default_qty" type="text" inputmode="decimal" required value="${escapeHtml(formatQtyNum(card._editingCatalog.default_qty))}" />
              </label>
              <label class="field">
                <span>Единица</span>
                <select name="default_unit">
                  ${units
                    .map((u) => `<option value="${escapeHtml(u)}" ${card._editingCatalog.default_unit === u ? "selected" : ""}>${escapeHtml(u)}</option>`)
                    .join("")}
                </select>
              </label>
            </div>
            <div class="row-2">
              <label class="field">
                <span>Отдел магазина</span>
                <select name="category">
                  ${categories
                    .map((c) => `<option value="${escapeHtml(c.id)}" ${card._editingCatalog.category === c.id ? "selected" : ""}>${escapeHtml(c.emoji)} ${escapeHtml(c.name)}</option>`)
                    .join("")}
                </select>
              </label>
              <label class="field">
                <span>Последняя цена (${escapeHtml(currency)})</span>
                <input name="last_price" type="text" inputmode="decimal" placeholder="Пусто" value="${card._editingCatalog.last_price !== null && card._editingCatalog.last_price !== undefined ? escapeHtml(card._editingCatalog.last_price) : ""}" />
              </label>
            </div>
            <label class="field">
              <span>Синонимы / варианты произношения (через запятую)</span>
              <input name="aliases" type="text" placeholder="Например: паршута, картошка, сол" value="${escapeHtml((card._editingCatalog.aliases || []).join(", "))}" />
            </label>
            <label class="field">
              <span>Заметка по умолчанию</span>
              <input name="default_note" type="text" placeholder="Бренд, жирность..." value="${escapeHtml(card._editingCatalog.default_note || "")}" />
            </label>
            <label class="field">
              <span>Где искать в «🏷️ Выгода»</span>
              <select name="price_mode">
                <option value="" ${!card._editingCatalog.price_mode ? "selected" : ""}>🛒 Супермаркеты и онлайн</option>
                <option value="sku" ${card._editingCatalog.price_mode === "sku" ? "selected" : ""}>⭐ Конкретный бренд / марка</option>
                <option value="generic" ${card._editingCatalog.price_mode === "generic" ? "selected" : ""}>🏷️ Любой бренд (по цене за кг/л)</option>
                <option value="market" ${card._editingCatalog.price_mode === "market" ? "selected" : ""}>🥬 Базар / развес (без онлайн-поиска)</option>
              </select>
            </label>
            <label class="field">
              <span>⭐ Любимый бренд / марка (необязательно)</span>
              <input name="preferred_sku" type="text" placeholder="Например: Пельмени Барон Говядина 800 г" value="${escapeHtml(card._editingCatalog.preferred_sku || "")}" />
            </label>
            <div class="modal-actions">
              <button id="btn-del-cat-card" type="button" class="btn-danger">🗑 Удалить</button>
              <button type="submit" class="btn-primary">💾 Сохранить</button>
            </div>
          </form>
        </div>
      </div>`
    : "";

  const mergeModalHtml = card._mergingCatalog
    ? `<div id="merge-modal-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>🔗 Объединить дубликат</span>
            <button id="merge-modal-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="merge-cat-form" class="modal-body">
            <div class="menu-desc">
              Объединить карточку <b>«${escapeHtml(card._mergingCatalog.display_name)}»</b> в правильную карточку.
              Вся история, списки и синонимы склеятся, а слово «${escapeHtml(card._mergingCatalog.display_name.toLowerCase())}» станет синонимом — в будущем опечатка сама исправится!
            </div>
            <label class="field">
              <span>В какую карточку объединить:</span>
              <select name="target_id" required>
                ${(card._state?.catalog || [])
                  .filter((c) => c.id !== card._mergingCatalog.id)
                  .map((c) => `<option value="${c.id}">${escapeHtml(c.display_name)} (${escapeHtml(formatQtyNum(c.default_qty))} ${escapeHtml(c.default_unit)})</option>`)
                  .join("")}
              </select>
            </label>
            <div class="modal-actions">
              <span></span>
              <button type="submit" class="btn-primary">🔗 Объединить</button>
            </div>
          </form>
        </div>
      </div>`
    : "";

  const buyModalHtml = card._buyingItem
    ? (() => {
        const prefillPrice =
          card._buyingItem.price !== null && card._buyingItem.price !== undefined
            ? card._buyingItem.price
            : card._buyingItem.last_price;
        const noteStoreMatch = String(card._buyingItem.note || "").match(/🏪\s*([^·]+)/);
        const prefillStore = (noteStoreMatch ? noteStoreMatch[1].trim() : "") || card._lastUsedStore || "";
        return `<div id="buy-modal-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>💰 Куплено: ${escapeHtml(card._buyingItem.name)}</span>
            <button id="buy-modal-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="buy-form" class="modal-body">
            <div class="row-2">
              <label class="field">
                <span>Цена (${escapeHtml(currency)})</span>
                <input
                  name="price"
                  type="text"
                  inputmode="decimal"
                  placeholder="Например: 1850"
                  value="${prefillPrice !== null && prefillPrice !== undefined ? escapeHtml(prefillPrice) : ""}"
                />
              </label>
              <label class="field">
                <span>Кол-во (${escapeHtml(card._buyingItem.unit)})</span>
                <input
                  name="quantity"
                  type="text"
                  inputmode="decimal"
                  value="${escapeHtml(formatQtyNum(card._buyingItem.quantity))}"
                />
              </label>
            </div>
            <label class="field">
              <span>Магазин (для сравнения цен по сетям)</span>
              <input name="store" type="text" placeholder="Например: Magnum, Small, Arbuz..." value="${escapeHtml(prefillStore)}" />
              <div class="store-chips">
                ${KNOWN_STORES.map(
                  (st) =>
                    `<button type="button" class="store-chip ${prefillStore === st ? "active" : ""}" data-store-chip="buy:${escapeHtml(st)}">${escapeHtml(st)}</button>`
                ).join("")}
              </div>
            </label>
            ${
              prefillPrice !== null && prefillPrice !== undefined
                ? `<div class="modal-hint">💡 Подставлена ориентировочная/прошлая цена (${escapeHtml(formatMoney(prefillPrice, currency))}) — можно сразу нажать «В купленное» или поправить.</div>`
                : `<div class="modal-hint">💡 Цена попадёт в аналитику расходов и запомнится на будущее.</div>`
            }
            <div class="modal-actions">
              <button id="btn-buy-no-price" type="button" class="btn-ghost">⏭️ Без цены</button>
              <button type="submit" class="btn-primary">✅ В купленное</button>
            </div>
          </form>
        </div>
      </div>`;
      })()
    : "";

  const newListModalHtml = card._newListModal
    ? `<div id="new-list-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>➕ Новый список покупок</span>
            <button id="new-list-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="new-list-form" class="modal-body">
            <label class="field">
              <span>Название (можно оставить пустым — подставится дата)</span>
              <input name="title" type="text" placeholder="Например: Magnum, Базар, Аптека..." />
            </label>
            <label class="check-opt">
              <input name="close_previous" type="checkbox" checked />
              <span>Завершить текущий список «${escapeHtml(currentList?.title || "")}» и убрать в архив чеков</span>
            </label>
            ${
              unchecked.length > 0
                ? `<label class="check-opt">
                    <input name="carry_over" type="checkbox" />
                    <span>Перенести некупленные товары (${unchecked.length} шт.) в новый список</span>
                  </label>`
                : ""
            }
            <div class="modal-hint">💡 В Telegram автоматически откроется новый чистый пост для этого списка.</div>
            <div class="modal-actions">
              <span></span>
              <button type="submit" class="btn-primary">➕ Создать список</button>
            </div>
          </form>
        </div>
      </div>`
    : "";

  const histModalHtml = card._editingHistoryEntry
    ? `<div id="hist-modal-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>💰 Цена: ${escapeHtml(card._editingHistoryEntry.name)}</span>
            <button id="hist-modal-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="hist-price-form" class="modal-body">
            <label class="field">
              <span>Стоимость покупки (${escapeHtml(currency)})</span>
              <input name="price" type="text" inputmode="decimal" placeholder="Например: 1850" value="${card._editingHistoryEntry.price !== null && card._editingHistoryEntry.price !== undefined ? escapeHtml(card._editingHistoryEntry.price) : ""}" autofocus />
            </label>
            <label class="field">
              <span>Магазин</span>
              <input name="store" type="text" placeholder="Magnum, Small, Kaspi, Arbuz..." value="${escapeHtml(card._editingHistoryEntry.store || "")}" />
              <div class="store-chips">
                ${KNOWN_STORES.map(
                  (st) =>
                    `<button type="button" class="store-chip ${card._editingHistoryEntry.store === st ? "active" : ""}" data-store-chip="hist:${escapeHtml(st)}">${escapeHtml(st)}</button>`
                ).join("")}
              </div>
            </label>
            <label class="field">
              <span>Заметка (бренд, акция)</span>
              <input name="note" type="text" placeholder="Например: акция, 3.2%" value="${escapeHtml(card._editingHistoryEntry.note || "")}" />
            </label>
            <div class="modal-hint">Оставьте цену пустой, чтобы очистить сумму.</div>
            <div class="modal-actions">
              <span></span>
              <button type="submit" class="btn-primary">💾 Сохранить</button>
            </div>
          </form>
        </div>
      </div>`
    : "";

  const modalHtml = card._editingItem
    ? `<div id="modal-backdrop" class="modal-backdrop">
        <div class="modal">
          <div class="modal-header">
            <span>✏️ Редактировать позицию</span>
            <button id="modal-close" class="icon-btn" type="button">✕</button>
          </div>
          <form id="edit-form" class="modal-body">
            <label class="field">
              <span>Название</span>
              <input name="name" type="text" required value="${escapeHtml(card._editingItem.name)}" />
            </label>
            <div class="row-2">
              <label class="field">
                <span>Количество / вес</span>
                <input name="quantity" type="text" inputmode="decimal" required value="${escapeHtml(formatQtyNum(card._editingItem.quantity))}" />
              </label>
              <label class="field">
                <span>Единица</span>
                <select name="unit">
                  ${units
                    .map(
                      (u) =>
                        `<option value="${escapeHtml(u)}" ${card._editingItem.unit === u ? "selected" : ""}>${escapeHtml(u)}</option>`
                    )
                    .join("")}
                </select>
              </label>
            </div>
            <div class="unit-chips">
              ${["шт", "кг", "г", "л", "мл", "уп", "пач", "бух", "пуч"]
                .map(
                  (u) =>
                    `<button type="button" class="unit-chip ${card._editingItem.unit === u ? "active" : ""}" data-unit-chip="${escapeHtml(u)}">${escapeHtml(u)}</button>`
                )
                .join("")}
            </div>
            <label class="field">
              <span>Отдел магазина</span>
              <select name="category">
                ${categories
                  .map(
                    (c) =>
                      `<option value="${escapeHtml(c.id)}" ${card._editingItem.category === c.id ? "selected" : ""}>${escapeHtml(c.emoji)} ${escapeHtml(c.name)}</option>`
                  )
                  .join("")}
              </select>
            </label>
            <label class="field">
              <span>Заметка (бренд, жирность, детали)</span>
              <input name="note" type="text" placeholder="Например: 3.2%, Простоквашино, спелые..." value="${escapeHtml(card._editingItem.note || "")}" />
            </label>
            <div class="modal-hint">💡 Изменения запомнятся — в следующий раз Алиса подставит их сама.</div>
            <div class="modal-actions">
              <button id="btn-delete-item" type="button" class="btn-danger">🗑 Удалить</button>
              <button type="submit" class="btn-primary">💾 Сохранить</button>
            </div>
          </form>
        </div>
      </div>`
    : "";

  const compareModalHtml =
    card._priceCompareLoading || card._priceCompareResult
      ? `<div id="compare-modal-backdrop" class="modal-backdrop">
          <div class="modal" style="max-width:540px;max-height:88vh;display:flex;flex-direction:column">
            <div class="modal-header">
              <span>🤖 ${card._priceCompareLoading ? "Ищу цены в Алматы..." : `Цены через ИИ: ${escapeHtml(card._priceCompareResult.product)}`}</span>
              ${!card._priceCompareLoading ? `<button id="compare-modal-close" class="icon-btn" type="button">✕</button>` : ""}
            </div>
            <div class="modal-body" style="overflow-y:auto">
              ${
                card._priceCompareLoading
                  ? `<div class="empty-state" style="border:none;padding:24px 8px">
                      <div class="empty-icon">🤖</div>
                      <div class="empty-title">Ищу варианты в Magnum, Kaspi, Arbuz.kz и Small...</div>
                      <div class="empty-sub">Пересчитываю цены в ₸/кг и ₸/л для удобного сравнения</div>
                    </div>`
                  : `
                    <div class="macro-row">
                      <span class="macro-pill">${card._priceCompareResult.grounded ? "🌐 Поиск Google" : "💡 Примерный ориентир (Алматы)"}</span>
                      ${card._priceCompareResult.preferred_sku ? `<span class="sku-badge">⭐ Бренд: ${escapeHtml(card._priceCompareResult.preferred_sku)}</span>` : ""}
                      ${
                        card._priceCompareResult.your_last_price !== null && card._priceCompareResult.your_last_price !== undefined
                          ? `<span class="macro-pill">🏠 Вы брали за: ${escapeHtml(formatMoney(card._priceCompareResult.your_last_price, currency))}</span>`
                          : ""
                      }
                      ${card._priceCompareResult.cached ? `<span class="who-tag">⚡ кеш 12ч</span>` : ""}
                    </div>
                    ${card._priceCompareResult.best_deal_summary ? `<div class="menu-desc">${escapeHtml(card._priceCompareResult.best_deal_summary)}</div>` : ""}
                    ${
                      (card._priceCompareResult.past_purchases || []).length
                        ? `<div style="margin:6px 0 8px;padding:8px 10px;border-radius:10px;background:var(--secondary-background-color, rgba(128,128,128,0.08));border:1px solid var(--divider-color, rgba(128,128,128,0.16))">
                            <div class="section-label" style="margin:0 0 5px">🏠 Вы раньше брали:</div>
                            ${card._priceCompareResult.past_purchases
                              .map(
                                (pp) => `
                              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:12px;padding:3px 0">
                                <div style="min-width:0">
                                  <b>${escapeHtml(pp.name)}</b>${pp.note ? ` <span class="who-tag">(${escapeHtml(pp.note)})</span>` : ""}
                                  <span class="who-tag"> · ${escapeHtml(pp.store)}${pp.days_ago !== null && pp.days_ago !== undefined ? `, ${escapeHtml(formatDaysAgo(pp.days_ago))}` : ""}</span>
                                </div>
                                <div style="white-space:nowrap;font-weight:700">
                                  ${escapeHtml(formatMoney(pp.price, currency))}${pp.unit_price ? ` <span class="who-tag">(${escapeHtml(Number(pp.unit_price).toLocaleString("ru-RU"))} ${escapeHtml(pp.base_label)})</span>` : ""}
                                </div>
                              </div>
                            `
                              )
                              .join("")}
                          </div>`
                        : ""
                    }
                    ${
                      (card._priceCompareResult.offers || []).length
                        ? (() => {
                            const allOffers = card._priceCompareResult.offers || [];
                            const showAll = Boolean(card._compareShowAllOffers);
                            const visibleOffers = showAll ? allOffers : allOffers.slice(0, 3);
                            const hiddenCount = Math.max(0, allOffers.length - 3);
                            return `<div class="ing-list">
                              ${visibleOffers
                                .map(
                                  (off, idx) => `
                                <div class="offer-row ${idx === 0 ? "is-best" : ""}">
                                  <div class="offer-head">
                                    <div>
                                      <div style="font-size:13px;font-weight:700">
                                        ${off.is_favorite ? "⭐ " : idx === 0 ? "🏆 " : "🏪 "}${escapeHtml(off.store)}
                                        ${off.is_favorite ? `<span class="sku-badge" style="margin-left:4px">Избранное</span>` : ""}
                                        ${off.is_promo ? `<span class="promo-badge">🔥 Акция${off.discount_pct ? ` -${off.discount_pct}%` : ""}</span>` : ""}
                                      </div>
                                      <div style="font-size:13px">${escapeHtml(off.product_title)}</div>
                                      <div class="who-tag">
                                        ${off.pack_size_text ? `📦 ${escapeHtml(off.pack_size_text)}` : ""}
                                        ${off.notes ? ` · ${escapeHtml(off.notes)}` : ""}
                                      </div>
                                    </div>
                                    <div class="deal-price-col">
                                      <div>
                                        ${off.old_price ? `<span class="old-price">${escapeHtml(formatMoney(off.old_price, currency))}</span>` : ""}
                                        <span class="deal-price-big">${escapeHtml(formatMoney(off.price, currency))}</span>
                                      </div>
                                      ${off.unit_price ? `<div class="deal-sub-nums"><b>${escapeHtml(Number(off.unit_price).toLocaleString("ru-RU"))} ${escapeHtml(off.base_label)}</b></div>` : ""}
                                    </div>
                                  </div>
                                  ${off.shrinkflation_note ? `<div><span class="shrink-badge">${escapeHtml(off.shrinkflation_note)}</span></div>` : ""}
                                  <div class="deal-actions-row">
                                    ${off.url ? `<a class="store-link-btn" href="${escapeHtml(off.url)}" target="_blank" rel="noopener">Открыть товар ↗</a>` : `<span></span>`}
                                    <div style="display:flex;gap:5px;align-items:center;flex-wrap:wrap">
                                      <button
                                        class="btn-primary"
                                        type="button"
                                        style="padding:5px 10px;font-size:12px"
                                        data-apply-offer-item="${card._priceCompareTarget?.itemId || ""}"
                                        data-apply-offer-title="${escapeHtml(off.product_title)}"
                                        data-apply-offer-store="${escapeHtml(off.store || "")}"
                                        data-apply-offer-price="${off.price ?? ""}"
                                        data-apply-offer-prod="${escapeHtml(card._priceCompareResult.product || "")}"
                                      >🛒 В список</button>
                                      ${
                                        off.is_favorite
                                          ? `<span class="who-tag">★ В избранном</span>`
                                          : `<button class="btn-sku-pick" type="button" data-add-fav-title="${escapeHtml(off.product_title)}" data-add-fav-prod="${escapeHtml(card._priceCompareResult.product || "")}" data-add-fav-cat="${card._priceCompareResult.catalog_id || ""}">⭐ В избранное</button>`
                                      }
                                    </div>
                                  </div>
                                </div>
                              `
                                )
                                .join("")}
                            </div>
                            ${
                              hiddenCount > 0
                                ? `<button id="btn-toggle-more-offers" class="btn-ghost" type="button" style="width:100%;margin-top:6px">
                                    ${showAll ? "▲ Свернуть лишние варианты" : `▼ Показать ещё ${hiddenCount} вариантов`}
                                  </button>`
                                : ""
                            }`;
                          })()
                        : `<div class="empty-state" style="padding:18px"><div class="empty-sub">ИИ не нашёл точных цен — откройте магазины напрямую ниже.</div></div>`
                    }
                    <div class="section-label" style="margin-top:4px">Посмотреть все варианты напрямую в магазине:</div>
                    <div class="store-links">
                      ${(card._priceCompareResult.links || buildStoreLinksLocal(card._priceCompareResult.query))
                        .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                        .join("")}
                    </div>
                    ${
                      card._priceCompareResult.catalog_id
                        ? `<form id="manual-sku-form" data-sku-cat="${card._priceCompareResult.catalog_id}" style="margin-top:6px">
                            <div class="section-label">Искать конкретный бренд / марку (необязательно):</div>
                            <div class="quick-row">
                              <input name="manual_sku" type="text" placeholder="Например: Колбаски Беккер говяжьи 400 г" value="${escapeHtml(card._priceCompareResult.preferred_sku || "")}" style="flex:1;min-width:0;padding:8px 10px;border-radius:10px;border:1px solid var(--divider-color, rgba(128,128,128,0.3));background:var(--primary-background-color, #f5f5f5);color:var(--primary-text-color, #212121);font-size:13px" />
                              <button class="btn-sku-pick" type="submit" style="padding:8px 11px;font-size:12px">💾 Запомнить</button>
                              ${card._priceCompareResult.preferred_sku ? `<button id="btn-clear-sku" class="btn-ghost" type="button" data-clear-sku-cat="${card._priceCompareResult.catalog_id}" style="padding:8px 9px;font-size:12px" title="Сбросить бренд">✕</button>` : ""}
                            </div>
                          </form>`
                        : ""
                    }
                    <div class="modal-actions">
                      <button id="btn-refresh-compare" class="btn-ghost" type="button">🔄 Обновить цены</button>
                      <button id="btn-close-compare-ok" class="btn-primary" type="button">Готово</button>
                    </div>
                  `
              }
            </div>
          </div>
        </div>`
      : "";

  return `
    ${modalHtml}
    ${buyModalHtml}
    ${newListModalHtml}
    ${histModalHtml}
    ${catModalHtml}
    ${mergeModalHtml}
    ${receiptModalHtml}
    ${compareModalHtml}
  `;
}
