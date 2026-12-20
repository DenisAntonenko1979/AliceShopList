function renderDealsTab(card, ctx) {
  const { categories, currency } = ctx;
  const d = card._activeDeals;
  const promos = card._magnumPromos;

  if (card._dealsLoading && !d) {
    return `<div class="empty-state"><div class="empty-title">⏳ Готовлю конвейер выгоды по вашему списку...</div></div>`;
  }

  const listTitle = d?.list?.title || card._state?.current_list?.title || "Текущий список";
  const uncheckedTotal = d?.unchecked_total ?? 0;
  const superItems = d?.supermarket_items || [];
  const marketItems = d?.market_items || [];
  const unclassItems = d?.unclassified_items || [];
  const basketStores = d?.basket_stores || [];
  const cats = d?.categories || categories;

  const headerCard = `
    <section class="cat-group">
      <div class="cat-header">
        <span class="cat-title">🏷️ Конвейер выгоды: ${escapeHtml(listTitle)}</span>
        <span class="cat-badge">${uncheckedTotal} к покупке</span>
      </div>
      <div class="menu-body">
        <div class="menu-desc">
          Анализируем <b>только текущий активный список</b> до похода: ⭐ эталонные бренды, 🏷️ общие фасовки по ₸/кг и ₸/л, а 🥬 базар — отдельно с ориентиром вашей обычной цены.
        </div>
        <div class="menu-actions" style="margin-bottom:${promos ? "10px" : "0"}">
          <button id="btn-analyze-active-list" class="btn-primary" type="button" ${card._dealsAnalyzing || superItems.length === 0 ? "disabled" : ""}>
            ${card._dealsAnalyzing ? "⏳ Анализирую список..." : `🚀 Где дешевле сейчас (${superItems.length})`}
          </button>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button id="btn-check-magnum-promos" class="btn-ghost" type="button" ${card._magnumPromosLoading ? "disabled" : ""}>
              ${card._magnumPromosLoading ? "⏳..." : "🔴 Акции Magnum"}
            </button>
            <a class="store-link-btn" style="padding:7px 10px" href="https://magnum.kz/catalog?city=almaty" target="_blank" rel="noopener">Каталог ↗</a>
          </div>
        </div>
        ${
          promos
            ? `
              <div class="macro-row" style="margin-top:8px">
                <span class="macro-pill">${promos.grounded ? "🌐 Живой поиск Google" : "💡 Ориентир Magnum Алматы"}</span>
                <span class="macro-pill">${escapeHtml(promos.summary || "Готово")}</span>
                ${promos.cached ? `<span class="who-tag">⚡ кеш 12ч</span>` : ""}
              </div>
              ${
                (promos.promos || []).length
                  ? `<div class="item-list" style="border:1px solid var(--divider-color, rgba(128,128,128,0.16));border-radius:12px;overflow:hidden;margin-top:6px">
                      ${promos.promos
                        .map(
                          (pr) => `
                        <div class="promo-card">
                          <div class="offer-head">
                            <div>
                              <div class="item-name" style="font-size:14px">${escapeHtml(pr.promo_title || pr.item_name)}</div>
                              <div class="who-tag">Для: ${escapeHtml(pr.item_name)}${pr.valid_until ? ` · до ${escapeHtml(pr.valid_until)}` : ""}</div>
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
                  : ""
              }
            `
            : ""
        }
      </div>
    </section>
  `;

  if (uncheckedTotal === 0) {
    return `
      ${headerCard}
      <div class="empty-state">
        <div class="empty-icon">🛒</div>
        <div class="empty-title">Активный список пуст — нечего сравнивать</div>
        <div class="empty-sub">Добавьте товары через Алису или на вкладке «🛒 Список», и конвейер сразу разложит их по магазинам и ценам.</div>
      </div>
    `;
  }

  const basketHtml = basketStores.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🧺 Сводка по текущему списку (супермаркеты)</span>
          <span class="cat-badge">${superItems.length} поз.</span>
        </div>
        <div class="basket-grid">
          ${basketStores
            .slice(0, 4)
            .map(
              (bs, idx) => `
            <div class="basket-card ${idx === 0 ? "winner" : ""}">
              <div style="font-size:13px;font-weight:700">${idx === 0 ? "🏆 " : "🏪 "}${escapeHtml(bs.store)}</div>
              <div class="deal-price-big" style="margin:4px 0">~${escapeHtml(formatMoney(bs.total, currency))}</div>
              <div class="who-tag">по ${bs.matched} из ${bs.of_total} поз.${bs.has_live ? " · 🌐" : ""}</div>
            </div>
          `
            )
            .join("")}
        </div>
      </section>`
    : "";

  const unclassHtml = unclassItems.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">❓ Выберите режим для новых товаров (1 раз — запомнится)</span>
          <span class="cat-badge">${unclassItems.length}</span>
        </div>
        <div class="item-list">
          ${unclassItems
            .map((it) => {
              const meta = cats.find((x) => x.id === it.category) || { emoji: "📦" };
              return `
                <div class="deal-card">
                  <div class="deal-top">
                    <div class="item-main">
                      <div class="item-name" style="font-size:15px">${escapeHtml(meta.emoji)} ${escapeHtml(it.name)} <span class="who-tag">${escapeHtml(formatQtyNum(it.quantity))} ${escapeHtml(it.unit)}</span></div>
                      <div class="who-tag">Как сравнивать этот товар перед походом?</div>
                    </div>
                  </div>
                  <div class="mode-pills">
                    <button class="mode-btn" type="button" data-set-mode="sku" data-mode-cat="${it.catalog_id || ""}" data-mode-name="${escapeHtml(it.name)}" data-mode-note="${escapeHtml(it.note || "")}">⭐ Бренд / эталон</button>
                    <button class="mode-btn ${it.suggested_mode === "generic" ? "suggested" : ""}" type="button" data-set-mode="generic" data-mode-cat="${it.catalog_id || ""}" data-mode-name="${escapeHtml(it.name)}">🏷️ Общий (по ₸/кг)</button>
                    <button class="mode-btn ${it.suggested_mode === "market" ? "suggested" : ""}" type="button" data-set-mode="market" data-mode-cat="${it.catalog_id || ""}" data-mode-name="${escapeHtml(it.name)}">🥬 Базар / развес</button>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  const superHtml = superItems.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🏪 Супермаркет и онлайн (⭐ эталоны и 🏷️ общие)</span>
          <span class="cat-badge">${superItems.length}</span>
        </div>
        <div>
          ${superItems
            .map((p) => {
              const meta = cats.find((x) => x.id === p.category) || { emoji: "📦" };
              const isSku = p.price_mode === "sku";
              const modeTag = isSku
                ? `<span class="sku-badge">⭐ Эталон${p.preferred_sku ? `: ${escapeHtml(p.preferred_sku)}` : " (выберите бренд)"}</span>`
                : `<span class="note-pill">🏷️ Общий · по ${escapeHtml(p.base_label)}</span>`;
              const storesHtml = (p.stores || []).length
                ? `<div class="item-meta">
                    ${p.stores
                      .map(
                        (st, idx) =>
                          `<span class="store-badge">${idx === 0 && p.stores.length > 1 ? "🏆 " : "🧾 "}${escapeHtml(st.store)}: ${escapeHtml(formatQtyNum(st.last_unit_price))} ${escapeHtml(p.base_label)}${st.days_ago !== null ? ` (${escapeHtml(formatDaysAgo(st.days_ago))})` : ""}</span>`
                      )
                      .join("")}
                  </div>`
                : "";
              const ob = p.online_best;
              const onlineBestHtml = ob
                ? `<div class="online-best-box">
                    <div>
                      <b>${ob.grounded ? "🌐" : "💡"} Лучшее: ${escapeHtml(ob.store)}</b> — ${escapeHtml(ob.product_title)}
                      ${ob.is_promo ? `<span class="promo-badge">🔥 Акция${ob.discount_pct ? ` -${ob.discount_pct}%` : ""}</span>` : ""}
                    </div>
                    <div style="font-weight:800;white-space:nowrap">
                      ${escapeHtml(formatMoney(ob.price, currency))}${ob.unit_price ? ` · ${escapeHtml(Number(ob.unit_price).toLocaleString("ru-RU"))} ${escapeHtml(ob.base_label)}` : ""}
                    </div>
                  </div>`
                : "";
              return `
                <div class="deal-card">
                  <div class="deal-top">
                    <div class="item-main" ${p.catalog_id ? `data-edit-cat="${p.catalog_id}"` : ""}>
                      <div class="item-name">${escapeHtml(meta.emoji)} ${escapeHtml(p.name)} <span class="who-tag">· ${escapeHtml(formatQtyNum(p.quantity))} ${escapeHtml(p.unit)}</span></div>
                      <div class="item-meta">${modeTag}</div>
                    </div>
                    <div class="deal-price-col">
                      <div class="deal-price-big">
                        ${p.last_unit_price !== null ? `${escapeHtml(Number(p.last_unit_price).toLocaleString("ru-RU"))} ${escapeHtml(p.base_label)}` : (p.last_price !== null ? escapeHtml(formatMoney(p.last_price, currency)) : "нет чеков")}
                      </div>
                      ${p.last_days_ago !== null ? `<div class="deal-sub-nums">брали ${escapeHtml(formatDaysAgo(p.last_days_ago))}</div>` : ""}
                      ${renderMiniSparkline(p.points)}
                    </div>
                  </div>
                  ${p.shrinkflation_note ? `<div><span class="shrink-badge">${escapeHtml(p.shrinkflation_note)}</span></div>` : ""}
                  ${storesHtml}
                  ${onlineBestHtml}
                  <div class="deal-actions-row">
                    <div class="store-links">
                      ${(p.links || [])
                        .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                        .join("")}
                    </div>
                    <div style="display:flex;gap:5px;align-items:center">
                      <button class="btn-online-compare" type="button" data-compare-cat="${p.catalog_id || ""}" data-compare-name="${escapeHtml(p.name)}" data-compare-note="${escapeHtml(p.note || "")}" data-compare-mode="${escapeHtml(p.price_mode)}">
                        ${isSku && !p.preferred_sku ? "⭐ Выбрать бренд" : "🔍 Варианты и цены"}
                      </button>
                      <button class="btn-ghost" type="button" data-set-mode="market" data-mode-cat="${p.catalog_id || ""}" title="Перенести в Базар / убрать из онлайн-сравнения">🥬</button>
                    </div>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  const marketHtml = marketItems.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🥬 На базар / свежий отдел (развес, без SKU)</span>
          <span class="cat-badge">${marketItems.length}</span>
        </div>
        <div class="item-list">
          ${marketItems
            .map((p) => {
              const meta = cats.find((x) => x.id === p.category) || { emoji: "🥬" };
              const rangeText =
                p.min_unit_price !== null && p.max_unit_price !== null && p.min_unit_price !== p.max_unit_price
                  ? `обычно ${Number(p.min_unit_price).toLocaleString("ru-RU")}–${Number(p.max_unit_price).toLocaleString("ru-RU")} ${p.base_label}`
                  : p.last_unit_price !== null
                  ? `обычно ~${Number(p.last_unit_price).toLocaleString("ru-RU")} ${p.base_label}`
                  : "ориентир появится после 1-й покупки с ценой";
              return `
                <div class="item-row">
                  <div class="item-main" ${p.catalog_id ? `data-edit-cat="${p.catalog_id}"` : ""}>
                    <div class="item-name" style="font-size:15px">${escapeHtml(meta.emoji)} ${escapeHtml(p.name)} <span class="who-tag">· ${escapeHtml(formatQtyNum(p.quantity))} ${escapeHtml(p.unit)}</span></div>
                    <div class="who-tag">💡 ${escapeHtml(rangeText)}${p.last_days_ago !== null ? ` · последний раз ${escapeHtml(formatDaysAgo(p.last_days_ago))}` : ""}</div>
                  </div>
                  <button class="btn-ghost" type="button" data-set-mode="generic" data-mode-cat="${p.catalog_id || ""}" title="Перевести в супермаркет (по ₸/кг)">🏪</button>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  return `${headerCard}${basketHtml}${unclassHtml}${superHtml}${marketHtml}`;
}
