function renderListTab(card, ctx) {
  const { title, categories, frequent, unchecked, checked, currentList, activeLists, currency } = ctx;

  const listBarHtml = currentList
    ? `<div class="list-bar">
        <div class="list-bar-left">
          ${
            activeLists.length > 1
              ? activeLists
                  .map(
                    (l) =>
                      `<button class="list-pill ${l.id === currentList.id ? "active" : ""}" data-select-list="${l.id}">📋 ${escapeHtml(l.title)} (${l.unchecked_count})</button>`
                  )
                  .join("")
              : `<span class="list-current-name">📋 ${escapeHtml(currentList.title)}</span>`
          }
          <button id="btn-rename-list" class="icon-mini" title="Переименовать список">✏️</button>
        </div>
        <button class="btn-new-list" data-open-new-list="1">➕ Новый список</button>
      </div>`
    : "";

  const allDoneBannerHtml =
    unchecked.length === 0 && checked.length > 0
      ? `<div class="done-banner">
          <div>
            <b>🎉 Поход завершён!</b>
            ${currentList?.total_spent > 0 ? ` Итого: <b>${escapeHtml(formatMoney(currentList.total_spent, currency))}</b>.` : ""}
            <div class="done-sub">При следующем добавлении товара (через Алису или тут) автоматически откроется чистый новый список, а этот уйдёт в архив чеков.</div>
          </div>
          <button class="btn-primary" data-open-new-list="1">➕ Новый список</button>
        </div>`
      : "";

  const grouped = [];
  for (const cat of categories) {
    const catItems = unchecked.filter((i) => i.category === cat.id);
    if (catItems.length > 0) {
      grouped.push({ cat, items: catItems });
    }
  }

  const favs = card._favoriteBrands || card._state?.favorite_brands || [];
  const findFavForItem = (it) => {
    const label = `${it.name || ""} ${it.note || ""}`.trim().toLowerCase().replace(/ё/g, "е");
    const nameOnly = (it.name || "").trim().toLowerCase().replace(/ё/g, "е");
    return favs.find((f) => {
      const fb = (f.brand_title || "").trim().toLowerCase().replace(/ё/g, "е");
      const fp = (f.product_name || "").trim().toLowerCase().replace(/ё/g, "е");
      return fb === label || fb === nameOnly || (fp && fp === nameOnly);
    });
  };

  const activeHtml = grouped.length
    ? grouped
        .map(
          ({ cat, items: catItems }) => `
      <section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">${escapeHtml(cat.emoji)} ${escapeHtml(cat.name)}</span>
          <span class="cat-badge">${catItems.length}</span>
        </div>
        <div class="item-list">
          ${catItems
            .map((it) => {
              const matchedFav = findFavForItem(it);
              const favTitle = `${it.name || ""}${it.note ? ` ${it.note}` : ""}`.trim();
              return `
            <div class="item-row">
              <button class="check-btn" data-toggle-id="${it.id}" title="Отметить купленным" aria-label="Куплено">
                <span class="check-circle"></span>
              </button>
              <div class="item-main" data-edit-id="${it.id}">
                <div class="item-name">${escapeHtml(it.name)}</div>
                <div class="item-meta">
                  ${it.note ? `<span class="note-pill">${escapeHtml(it.note)}</span>` : ""}
                  <span class="who-tag">${it.source === "alice" ? "🎙️" : "👤"} ${escapeHtml(it.added_by)}</span>
                </div>
              </div>
              <button
                class="step-btn"
                type="button"
                data-toggle-fav-name="${escapeHtml(favTitle)}"
                data-toggle-fav-prod="${escapeHtml(it.name || "")}"
                data-fav-id="${matchedFav ? matchedFav.id : ""}"
                title="${matchedFav ? "Убрать из избранного" : "Добавить в избранное"}"
                aria-label="${matchedFav ? "Убрать из избранного" : "Добавить в избранное"}"
                style="font-size:16px;margin-right:4px;color:${matchedFav ? "#ffd54f" : "var(--primary-text-color, #e0f7fa)"};border-color:${matchedFav ? "rgba(255,213,79,0.75)" : "var(--divider-color, rgba(128,128,128,0.35))"};opacity:${matchedFav ? "1" : "0.8"}"
              >${matchedFav ? "★" : "☆"}</button>
              <div class="stepper">
                <button class="step-btn" data-dec-id="${it.id}" aria-label="Уменьшить">−</button>
                <button class="qty-pill" data-edit-id="${it.id}" title="Нажмите для правки деталей">
                  ${escapeHtml(formatQtyNum(it.quantity))} ${escapeHtml(it.unit)}
                </button>
                <button class="step-btn" data-inc-id="${it.id}" aria-label="Увеличить">+</button>
              </div>
            </div>
          `;
            })
            .join("")}
        </div>
      </section>
    `
        )
        .join("")
    : checked.length > 0
    ? ""
    : `<div class="empty-state">
        <div class="empty-icon">🛒</div>
        <div class="empty-title">Список пуст — готов к покупкам!</div>
        <div class="empty-sub">Скажите: «Алиса, попроси ${escapeHtml(card._state?.skill_name || title)} добавить хлеб и два литра молока»</div>
      </div>`;

  const frequentHtml = frequent.length
    ? `<section class="frequent-bar">
        <div class="section-label">⚡ Часто берём (в 1 тап)</div>
        <div class="chips">
          ${frequent
            .map((f) => {
              const cat = categories.find((c) => c.id === f.category);
              return `<button class="chip" data-catalog-id="${f.id}">
                <span>+ ${escapeHtml(cat?.emoji || "")} ${escapeHtml(f.display_name)}</span>
                <span class="chip-qty">${escapeHtml(formatQtyNum(f.default_qty))} ${escapeHtml(f.default_unit)}</span>
              </button>`;
            })
            .join("")}
        </div>
      </section>`
    : "";

  const checkedHtml = checked.length
    ? `<section class="checked-section">
        <div class="checked-header">
          <button id="toggle-checked" class="checked-toggle">
            ${card._showChecked ? "▾" : "▸"} ✅ Куплено (${checked.length})
          </button>
          <button id="btn-clear-checked" class="btn-danger-ghost">🧹 Очистить купленное</button>
        </div>
        ${
          card._showChecked
            ? `<div class="item-list checked-list">
              ${checked
                .map(
                  (it) => `
                <div class="item-row is-checked">
                  <button class="check-btn" data-toggle-id="${it.id}" title="Вернуть в список">
                    <span class="check-circle checked">✓</span>
                  </button>
                  <div class="item-main" data-edit-id="${it.id}">
                    <div class="item-name">${escapeHtml(it.name)}</div>
                    ${it.note ? `<div class="item-meta"><span class="note-pill">${escapeHtml(it.note)}</span></div>` : ""}
                  </div>
                  <div class="qty-readonly">
                    ${escapeHtml(formatQtyNum(it.quantity))} ${escapeHtml(it.unit)}
                    ${it.price !== null && it.price !== undefined ? `<span class="bought-price-tag">${escapeHtml(formatMoney(it.price, card._state?.currency || "₸"))}</span>` : ""}
                  </div>
                </div>
              `
                )
                .join("")}
            </div>`
            : ""
        }
      </section>`
    : "";

  const dealsCtaHtml =
    unchecked.length > 0
      ? `<button id="btn-go-deals" type="button" class="pipeline-cta">
          <div>
            <div class="pipeline-cta-title">🏷️ Где выгоднее купить этот список (${unchecked.length} поз.)?</div>
            <div class="pipeline-cta-sub">Ваши прошлые цены, избранные марки, магазины Алматы и ИИ-поиск</div>
          </div>
          <span style="font-size:16px">→</span>
        </button>`
      : "";

  return `
    ${listBarHtml}
    ${allDoneBannerHtml}
    <div class="quick-card">
      <div class="quick-row">
        <input
          id="quick-input"
          type="text"
          placeholder="Добавить: хлеб, 2 л молока, сыр 300 г..."
          value="${escapeHtml(card._quickText)}"
          autocomplete="off"
        />
        <button id="quick-btn" class="btn-primary" ${card._busy ? "disabled" : ""}>
          ${card._busy ? "..." : "Добавить"}
        </button>
      </div>
      <div id="quick-suggestions" class="suggest-box"></div>
      <div class="voice-hint">
        🎙️ Голосом: «Алиса, попроси <b>${escapeHtml(card._state?.skill_name || title)}</b> добавить ...» или «сколько калорий в ...»
      </div>
    </div>
    ${dealsCtaHtml}
    ${frequentHtml}
    ${activeHtml}
    ${checkedHtml}
  `;
}
