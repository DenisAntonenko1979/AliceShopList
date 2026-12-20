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
                      <div class="empty-title">Gemini читает позиции и цены с чека...</div>
                      <div class="empty-sub">Обычно занимает 4–8 секунд</div>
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
                            <div class="rcpt-name">${escapeHtml(it.clean_name)} <span class="who-tag">${escapeHtml(formatQtyNum(it.quantity))} ${escapeHtml(it.unit)}</span></div>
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
            <label class="check-opt">
              <input name="is_packaged" type="checkbox" ${card._editingCatalog.is_packaged ? "checked" : ""} />
              <span>📦 Заводская упаковка / фасовка (для сравнения цен в аналитике)</span>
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
    ? `<div id="buy-modal-backdrop" class="modal-backdrop">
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
                  value="${card._buyingItem.last_price !== null && card._buyingItem.last_price !== undefined ? escapeHtml(card._buyingItem.last_price) : ""}"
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
            ${
              card._buyingItem.last_price !== null && card._buyingItem.last_price !== undefined
                ? `<div class="modal-hint">💡 Подставлена прошлая цена (${escapeHtml(formatMoney(card._buyingItem.last_price, currency))}) — можно сразу нажать «Куплено» или поправить.</div>`
                : `<div class="modal-hint">💡 Цена попадёт в аналитику расходов и запомнится на будущее.</div>`
            }
            <div class="modal-actions">
              <button id="btn-buy-no-price" type="button" class="btn-ghost">⏭️ Без цены</button>
              <button type="submit" class="btn-primary">✅ В купленное</button>
            </div>
          </form>
        </div>
      </div>`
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
              <span>Заметка (магазин, бренд)</span>
              <input name="note" type="text" placeholder="Например: Magnum, акция" value="${escapeHtml(card._editingHistoryEntry.note || "")}" />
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

  return `
    ${modalHtml}
    ${buyModalHtml}
    ${newListModalHtml}
    ${histModalHtml}
    ${catModalHtml}
    ${mergeModalHtml}
    ${receiptModalHtml}
  `;
}
