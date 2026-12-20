function renderHistoryTab(card, ctx) {
  const { categories, currency } = ctx;
  const h = card._history;
  const cats = h?.categories || categories;
  const allCatalog = card._state?.catalog || [];

  const histSubBar = `
    <div class="period-pills" style="margin-bottom:12px">
      <button class="period-pill ${card._historySubTab === "analytics" ? "active" : ""}" data-hist-sub="analytics">📈 Расходы и чеки</button>
      <button class="period-pill ${card._historySubTab === "catalog" ? "active" : ""}" data-hist-sub="catalog">📦 Карточки (${allCatalog.length})</button>
    </div>
  `;

  if (card._historySubTab === "catalog") {
    const q = (card._catalogSearch || "").trim().toLowerCase().replace(/ё/g, "е");
    const filtered = q
      ? allCatalog.filter(
          (c) =>
            (c.normalized_name || "").includes(q) ||
            (c.aliases || []).some((a) => String(a).toLowerCase().replace(/ё/g, "е").includes(q))
        )
      : allCatalog;
    return `
      ${histSubBar}
      <div class="quick-card">
        <div class="quick-row">
          <input id="cat-search-input" type="text" placeholder="Поиск по карточкам и синонимам (например: соль, паршута)..." value="${escapeHtml(card._catalogSearch)}" autocomplete="off" />
        </div>
        <div class="voice-hint">💡 Единый справочник: опечатки (вроде «сол» → «Соль») и синонимы автоматически склеиваются в одну карточку.</div>
      </div>
      ${
        filtered.length
          ? `<section class="cat-group">
              <div class="item-list">
                ${filtered
                  .map((c) => {
                    const meta = cats.find((x) => x.id === c.category) || { emoji: "📦", name: c.category };
                    return `
                      <div class="item-row">
                        <div class="item-main" data-edit-cat="${c.id}">
                          <div class="item-name">
                            ${escapeHtml(meta.emoji)} ${escapeHtml(c.display_name)}
                            ${c.price_mode === "sku" ? `<span class="sku-badge">⭐ SKU</span>` : c.price_mode === "generic" ? `<span class="who-tag">🏷️ ₸/кг</span>` : c.price_mode === "market" ? `<span class="who-tag">🥬 базар</span>` : ""}
                          </div>
                          <div class="item-meta">
                            ${c.preferred_sku ? `<span class="sku-badge">⭐ ${escapeHtml(c.preferred_sku)}</span>` : ""}
                            <span class="note-pill">${escapeHtml(formatQtyNum(c.default_qty))} ${escapeHtml(c.default_unit)}</span>
                            ${c.last_price ? `<span class="who-tag">💰 ${escapeHtml(formatMoney(c.last_price, currency))}</span>` : ""}
                            ${c.kcal_100g ? `<span class="who-tag">🔥 ${c.kcal_100g} ккал</span>` : ""}
                            ${(c.aliases || []).length ? `<span class="who-tag">≈ ${escapeHtml(c.aliases.join(", "))}</span>` : ""}
                          </div>
                        </div>
                        ${
                          c.is_packaged
                            ? `<button class="btn-ghost" data-compare-cat="${c.id}" data-compare-name="${escapeHtml(c.display_name)}" data-compare-note="${escapeHtml(c.default_note || "")}" title="Где дешевле в Алматы?">🔍</button>`
                            : ""
                        }
                        <button class="btn-ghost" data-merge-cat="${c.id}" title="Объединить дубликат с другой карточкой">🔗</button>
                        <button class="btn-ghost" data-edit-cat="${c.id}" title="Редактировать карточку">✏️</button>
                      </div>
                    `;
                  })
                  .join("")}
              </div>
            </section>`
          : `<div class="empty-state"><div class="empty-title">Карточек не найдено</div></div>`
      }
    `;
  }

  const periods = [
    { days: 7, label: "7 дней" },
    { days: 30, label: "30 дней" },
    { days: 90, label: "90 дней" },
    { days: 0, label: "Всё время" },
  ];
  const periodBar = `
    ${histSubBar}
    <div class="period-bar">
      <div class="period-pills">
        ${periods
          .map(
            (p) =>
              `<button class="period-pill ${card._historyDays === p.days ? "active" : ""}" data-days="${p.days}">${p.label}</button>`
          )
          .join("")}
      </div>
      <button id="btn-export-csv" class="btn-ghost">📥 CSV</button>
    </div>
  `;

  if (card._historyLoading && !h) {
    return `${periodBar}<div class="empty-state"><div class="empty-title">⏳ Загружаю историю...</div></div>`;
  }
  if (!h || h.total_purchases === 0) {
    return `${periodBar}<div class="empty-state">
      <div class="empty-icon">📊</div>
      <div class="empty-title">История пока пуста</div>
      <div class="empty-sub">Отмечайте купленные товары в Telegram или на вкладке «Список» — они автоматически попадут сюда для аналитики!</div>
    </div>`;
  }

  const kpiHtml = `
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-val">${h.total_purchases}</div>
        <div class="kpi-lbl">Куплено позиций</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">${h.unique_products}</div>
        <div class="kpi-lbl">Разных товаров</div>
      </div>
      <div class="kpi-card accent">
        <div class="kpi-val">${h.total_spent > 0 ? escapeHtml(formatMoney(h.total_spent, currency)) : "—"}</div>
        <div class="kpi-lbl">Расходы (${h.priced_count} с ценой)</div>
      </div>
    </div>
  `;

  const maxCatMetric = Math.max(1, ...(h.by_category || []).map((c) => (h.total_spent > 0 ? c.spent : c.count)));
  const catBarsHtml = (h.by_category || []).length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🏷️ По отделам</span>
          <span class="cat-badge">${h.by_category.length}</span>
        </div>
        <div class="stats-body">
          ${h.by_category
            .map((c) => {
              const meta = cats.find((x) => x.id === c.category) || { emoji: "📦", name: c.category };
              const metric = h.total_spent > 0 ? c.spent : c.count;
              const pct = Math.max(4, Math.round((metric / maxCatMetric) * 100));
              return `
                <div class="bar-row">
                  <div class="bar-top">
                    <span>${escapeHtml(meta.emoji)} ${escapeHtml(meta.name)}</span>
                    <span class="bar-nums">
                      ${c.spent > 0 ? `<b>${escapeHtml(formatMoney(c.spent, currency))}</b> · ` : ""}${c.count} шт.
                    </span>
                  </div>
                  <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  const topHtml = (h.top_items || []).length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🏆 Топ покупок</span>
          <span class="cat-badge">ТОП-${h.top_items.length}</span>
        </div>
        <div class="item-list">
          ${h.top_items
            .map((t, idx) => {
              const meta = cats.find((x) => x.id === t.category) || { emoji: "📦" };
              return `
                <div class="item-row">
                  <span class="rank-num">${idx + 1}</span>
                  <div class="item-main">
                    <div class="item-name">${escapeHtml(meta.emoji)} ${escapeHtml(t.name)}</div>
                    <div class="item-meta">
                      <span class="note-pill">${escapeHtml(t.total_qty_text)}</span>
                      <span class="who-tag">брали ${t.times} раз</span>
                    </div>
                  </div>
                  ${t.spent > 0 ? `<div class="spent-pill">${escapeHtml(formatMoney(t.spent, currency))}</div>` : ""}
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  const byDay = [];
  const dayMap = new Map();
  for (const e of h.entries || []) {
    const dayLbl = formatLocalDay(e.bought_at);
    if (!dayMap.has(dayLbl)) {
      const arr = [];
      dayMap.set(dayLbl, arr);
      byDay.push([dayLbl, arr]);
    }
    dayMap.get(dayLbl).push(e);
  }

  const feedHtml = byDay
    .map(([dayLbl, list]) => {
      const daySum = list.reduce((acc, e) => acc + (Number(e.price) || 0), 0);
      return `
        <section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">📅 ${escapeHtml(dayLbl)}</span>
            <span class="cat-badge">${daySum > 0 ? `${escapeHtml(formatMoney(daySum, currency))} · ` : ""}${list.length}</span>
          </div>
          <div class="item-list">
            ${list
              .map((e) => {
                const meta = cats.find((x) => x.id === e.category) || { emoji: "📦" };
                const srcIcon = e.source === "telegram" ? "✈️ TG" : e.source === "alice" ? "🎙️ Алиса" : "🏠 HA";
                return `
                  <div class="item-row">
                    <div class="item-main">
                      <div class="item-name">${escapeHtml(meta.emoji)} ${escapeHtml(e.name)} <span class="hist-qty">${escapeHtml(formatQtyNum(e.quantity))} ${escapeHtml(e.unit)}</span></div>
                      <div class="item-meta">
                        ${e.store ? `<span class="store-badge">🏪 ${escapeHtml(e.store)}</span>` : ""}
                        ${e.note ? `<span class="note-pill">${escapeHtml(e.note)}</span>` : ""}
                        <span class="who-tag">${escapeHtml(formatLocalTime(e.bought_at))} · ${srcIcon}</span>
                      </div>
                    </div>
                    <button class="price-btn ${e.price !== null ? "has-price" : ""}" data-hist-price-id="${e.id}" title="Указать или изменить цену">
                      ${e.price !== null ? escapeHtml(formatMoney(e.price, currency)) : `+ ${escapeHtml(currency)}`}
                    </button>
                    <button class="del-mini" data-hist-del-id="${e.id}" title="Удалить из истории">×</button>
                  </div>
                `;
              })
              .join("")}
          </div>
        </section>
      `;
    })
    .join("");

  const tripsList = h.trips || [];
  const tripsHtml = tripsList.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🧾 Завершённые походы (чеки)</span>
          <span class="cat-badge">${tripsList.length}</span>
        </div>
        <div class="item-list">
          ${tripsList
            .map((tr) => {
              const expanded = card._expandedTrips.has(tr.id);
              return `
                <div class="trip-wrap">
                  <button class="trip-row" data-toggle-trip="${tr.id}">
                    <div class="trip-left">
                      <span class="trip-arrow">${expanded ? "▾" : "▸"}</span>
                      <div>
                        <div class="item-name">🧾 ${escapeHtml(tr.title)}</div>
                        <div class="who-tag">${escapeHtml(formatLocalDay(tr.completed_at || tr.created_at))} · куплено ${tr.checked_count} из ${tr.total_count}</div>
                      </div>
                    </div>
                    <div class="spent-pill">${tr.total_spent > 0 ? escapeHtml(formatMoney(tr.total_spent, currency)) : "без цен"}</div>
                  </button>
                  ${
                    expanded
                      ? `<div class="trip-items">
                        ${(tr.items || [])
                          .map((ti) => {
                            const meta = cats.find((x) => x.id === ti.category) || { emoji: "📦" };
                            return `<div class="trip-item-line">
                              <span>${ti.checked ? "✅" : "⬜"} ${escapeHtml(meta.emoji)} ${escapeHtml(ti.name)} — ${escapeHtml(formatQtyNum(ti.quantity))} ${escapeHtml(ti.unit)}</span>
                              <span class="trip-item-price">${ti.price !== null && ti.price !== undefined ? escapeHtml(formatMoney(ti.price, currency)) : "—"}</span>
                            </div>`;
                          })
                          .join("")}
                      </div>`
                      : ""
                  }
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  return `${periodBar}${kpiHtml}${tripsHtml}${catBarsHtml}${topHtml}${feedHtml}`;
}
