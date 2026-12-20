function renderHistoryTab(card, ctx) {
  const { categories, currency } = ctx;
  const h = card._history;
  const cats = h?.categories || categories;
  const allCatalog = card._state?.catalog || [];

  const histSubBar = `
    <div class="period-pills" style="margin-bottom:12px">
      <button class="period-pill ${card._historySubTab === "analytics" ? "active" : ""}" data-hist-sub="analytics">📈 Расходы и чеки</button>
      <button class="period-pill ${card._historySubTab === "deals" ? "active" : ""}" data-hist-sub="deals">🏷️ Выгода и онлайн</button>
      <button class="period-pill ${card._historySubTab === "catalog" ? "active" : ""}" data-hist-sub="catalog">📦 Карточки (${allCatalog.length})</button>
    </div>
  `;

  if (card._historySubTab === "deals") {
    const pkg = card._packagedAnalytics;
    const promos = card._magnumPromos;

    const magnumBox = `
      <section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🔴 Акции Magnum.kz (Алматы)</span>
          <a class="store-link-btn" href="https://magnum.kz/catalog?city=almaty" target="_blank" rel="noopener">Каталог ↗</a>
        </div>
        <div class="menu-body">
          <div class="menu-desc">
            Проверяем актуальные скидки и жёлтые ценники Magnum по фасованным товарам из вашего активного списка и частых покупок.
          </div>
          <div class="menu-actions" style="margin-bottom:${promos ? "10px" : "0"}">
            <button id="btn-check-magnum-promos" class="btn-primary" type="button" ${card._magnumPromosLoading ? "disabled" : ""}>
              ${card._magnumPromosLoading ? "⏳ Ищу акции Magnum..." : "🏷️ Проверить акции Magnum"}
            </button>
            ${
              promos
                ? `<button id="btn-refresh-magnum-promos" class="btn-ghost" type="button" ${card._magnumPromosLoading ? "disabled" : ""}>🔄 Свежий поиск</button>`
                : ""
            }
          </div>
          ${
            promos
              ? `
                <div class="macro-row">
                  <span class="macro-pill">${promos.grounded ? "🌐 Живой поиск Google" : "💡 Ориентир Magnum Алматы"}</span>
                  <span class="macro-pill">${escapeHtml(promos.summary || "Готово")}</span>
                  ${promos.cached ? `<span class="who-tag">⚡ из кеша (12ч)</span>` : ""}
                </div>
                ${
                  (promos.promos || []).length
                    ? `<div class="item-list" style="border:1px solid var(--divider-color, rgba(128,128,128,0.16));border-radius:12px;overflow:hidden">
                        ${promos.promos
                          .map(
                            (pr) => `
                          <div class="promo-card">
                            <div class="offer-head">
                              <div>
                                <div class="item-name" style="font-size:14px">${escapeHtml(pr.promo_title || pr.item_name)}</div>
                                <div class="who-tag">Для позиции: ${escapeHtml(pr.item_name)}${pr.valid_until ? ` · до ${escapeHtml(pr.valid_until)}` : ""}</div>
                              </div>
                              <div class="deal-price-col">
                                ${pr.old_price ? `<span class="old-price">${escapeHtml(formatMoney(pr.old_price, currency))}</span>` : ""}
                                ${pr.promo_price ? `<span class="deal-price-big">${escapeHtml(formatMoney(pr.promo_price, currency))}</span>` : ""}
                                ${pr.discount_text ? `<div><span class="promo-badge">${escapeHtml(pr.discount_text)}</span></div>` : ""}
                              </div>
                            </div>
                            <div class="store-links">
                              ${pr.source_url ? `<a class="store-link-btn" href="${escapeHtml(pr.source_url)}" target="_blank" rel="noopener">🔗 Источник ↗</a>` : ""}
                              ${(pr.links || [])
                                .slice(0, 3)
                                .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                                .join("")}
                            </div>
                          </div>
                        `
                          )
                          .join("")}
                      </div>`
                    : `<div class="voice-hint">По текущим позициям явных скидок в поиске не найдено — загляните в каталог Magnum ↗.</div>`
                }
              `
              : ""
          }
        </div>
      </section>
    `;

    if (card._packagedLoading && !pkg) {
      return `${histSubBar}${magnumBox}<div class="empty-state"><div class="empty-title">⏳ Считаю цены за кг / литр...</div></div>`;
    }

    const products = pkg?.products || [];
    const candidates = pkg?.candidates || [];

    const kpiPack = pkg
      ? `<div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-val">${pkg.packaged_count}</div>
            <div class="kpi-lbl">📦 Фасованных товаров</div>
          </div>
          <div class="kpi-card accent">
            <div class="kpi-val">${pkg.priced_packaged_count}</div>
            <div class="kpi-lbl">С ценой за ед.</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-val">${pkg.shrinkflation_alerts}</div>
            <div class="kpi-lbl">⚠️ Шринкфляция</div>
          </div>
        </div>`
      : "";

    const productsHtml = products.length
      ? `<section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">⚖️ Честная цена за единицу (только 📦 заводская фасовка)</span>
            <span class="cat-badge">${products.length}</span>
          </div>
          <div>
            ${products
              .map((p) => {
                const meta = cats.find((x) => x.id === p.category) || { emoji: "📦" };
                const trendBadge =
                  p.trend_pct <= -3
                    ? `<span class="trend-pill good">↓ ${Math.abs(p.trend_pct)}% выгоднее</span>`
                    : p.trend_pct >= 3
                    ? `<span class="trend-pill bad">↑ +${p.trend_pct}% дороже</span>`
                    : "";
                const storesHtml = (p.stores || []).length
                  ? `<div class="item-meta">
                      ${p.stores
                        .map(
                          (st, idx) =>
                            `<span class="store-badge">${idx === 0 && p.stores.length > 1 ? "🏆 " : "🏪 "}${escapeHtml(st.store)}: ${escapeHtml(formatQtyNum(st.avg_unit_price))} ${escapeHtml(p.base_label)}</span>`
                        )
                        .join("")}
                    </div>`
                  : "";
                return `
                  <div class="deal-card">
                    <div class="deal-top">
                      <div class="item-main" data-edit-cat="${p.catalog_id}">
                        <div class="item-name">${escapeHtml(meta.emoji)} ${escapeHtml(p.display_name)}</div>
                        <div class="item-meta">
                          <span class="note-pill">${escapeHtml(formatQtyNum(p.default_qty))} ${escapeHtml(p.default_unit)}</span>
                          ${p.default_note ? `<span class="who-tag">${escapeHtml(p.default_note)}</span>` : ""}
                          ${trendBadge}
                        </div>
                      </div>
                      <div class="deal-price-col">
                        <div class="deal-price-big">
                          ${p.last_unit_price !== null ? `${escapeHtml(Number(p.last_unit_price).toLocaleString("ru-RU"))} ${escapeHtml(p.base_label)}` : "нет цены"}
                        </div>
                        ${
                          p.min_unit_price !== null && p.max_unit_price !== null && p.min_unit_price !== p.max_unit_price
                            ? `<div class="deal-sub-nums">мин ${escapeHtml(Number(p.min_unit_price).toLocaleString("ru-RU"))} · макс ${escapeHtml(Number(p.max_unit_price).toLocaleString("ru-RU"))}</div>`
                            : p.last_price !== null
                            ? `<div class="deal-sub-nums">уп. ${escapeHtml(formatMoney(p.last_price, currency))}</div>`
                            : ""
                        }
                        ${renderMiniSparkline(p.points)}
                      </div>
                    </div>
                    ${p.shrinkflation_note ? `<div><span class="shrink-badge">${escapeHtml(p.shrinkflation_note)}</span></div>` : ""}
                    ${storesHtml}
                    <div class="deal-actions-row">
                      <div class="store-links">
                        ${(p.links || [])
                          .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                          .join("")}
                      </div>
                      <div style="display:flex;gap:6px;align-items:center">
                        <button class="btn-online-compare" type="button" data-compare-cat="${p.catalog_id}" data-compare-name="${escapeHtml(p.display_name)}" data-compare-note="${escapeHtml(p.default_note || "")}">
                          🔍 Где дешевле?
                        </button>
                        <button class="btn-ghost" type="button" data-unmark-packaged="${p.catalog_id}" title="Убрать из сравнения фасовок">✕</button>
                      </div>
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>
        </section>`
      : `<div class="empty-state">
          <div class="empty-icon">📦</div>
          <div class="empty-title">Пока нет товаров с отметкой «📦 Заводская фасовка»</div>
          <div class="empty-sub">Отметьте нужные фасованные товары ниже в 1 тап (рынок/базар не включаем, чтобы сравнение было честным) — или отсканируйте чек Magnum!</div>
        </div>`;

    const candHtml = candidates.length
      ? `<section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">⚡ Добавить в сравнение (отметить как 📦 фасовку)</span>
            <span class="cat-badge">${candidates.length}</span>
          </div>
          <div class="item-list">
            ${candidates
              .map((c) => {
                const meta = cats.find((x) => x.id === c.category) || { emoji: "📦" };
                return `
                  <div class="item-row">
                    <div class="item-main">
                      <div class="item-name" style="font-size:14px">${escapeHtml(meta.emoji)} ${escapeHtml(c.display_name)}</div>
                      <div class="who-tag">${escapeHtml(formatQtyNum(c.default_qty))} ${escapeHtml(c.default_unit)}${c.last_price ? ` · ${escapeHtml(formatMoney(c.last_price, currency))}` : ""}</div>
                    </div>
                    <button class="btn-ghost" type="button" data-mark-packaged="${c.catalog_id}">+ 📦 Фасовка</button>
                  </div>
                `;
              })
              .join("")}
          </div>
        </section>`
      : "";

    return `${histSubBar}${magnumBox}${kpiPack}${productsHtml}${candHtml}`;
  }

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
                            ${c.is_packaged ? `<span class="who-tag">📦</span>` : ""}
                          </div>
                          <div class="item-meta">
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
