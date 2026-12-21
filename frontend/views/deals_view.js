function renderDealsTab(card, ctx) {
  const { categories, currency } = ctx;
  const d = card._activeDeals;
  const promos = card._magnumPromos;
  const favs = card._favoriteBrands || [];
  const favCount = card._favoritesLoaded ? favs.length : (d?.favorites_count ?? favs.length);

  const dealsSubBar = `
    <div class="period-pills" style="margin-bottom:12px">
      <button class="period-pill ${card._dealsSubTab !== "favorites" ? "active" : ""}" data-deals-sub="list">🛒 По списку</button>
      <button class="period-pill ${card._dealsSubTab === "favorites" ? "active" : ""}" data-deals-sub="favorites">⭐ Избранное (${favCount})</button>
    </div>
  `;

  if (card._dealsSubTab === "favorites") {
    return `
      ${dealsSubBar}
      <section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">⭐ Избранные марки и товары</span>
          <span class="cat-badge">${favs.length}</span>
        </div>
        <div class="menu-body">
          <div class="menu-desc">
            Накидайте сюда любимые марки семьи — при поиске цен ИИ будет проверять их <b>в первую очередь</b>, а потом уже подбирать альтернативы по рейтингу.
          </div>
          <form id="add-fav-brand-form" class="quick-row" style="margin-top:8px">
            <input name="fav_brand" type="text" placeholder="Например: Колбаски говяжьи Беккер 400 г" autocomplete="off" style="flex:1;min-width:0;padding:8px 10px;border-radius:10px;border:1px solid var(--divider-color, rgba(128,128,128,0.3));background:var(--primary-background-color, #f5f5f5);color:var(--primary-text-color, #212121);font-size:13px" />
            <button class="btn-primary" type="submit" style="padding:8px 12px;font-size:13px">⭐ Добавить</button>
          </form>
        </div>
      </section>
      ${
        favs.length
          ? `<section class="cat-group">
              <div>
                ${favs
                  .map(
                    (f) => `
                  <div class="deal-card">
                    <div class="deal-top">
                      <div class="item-main">
                        <div class="item-name" style="font-size:15px">⭐ ${escapeHtml(f.brand_title)}</div>
                        ${f.product_name ? `<div class="who-tag">Для позиции: ${escapeHtml(f.product_name)}</div>` : ""}
                      </div>
                      <button class="icon-btn" type="button" data-del-fav-brand="${f.id}" title="Удалить из избранного">🗑</button>
                    </div>
                    <div class="deal-actions-row">
                      <div class="store-links">
                        ${(f.links || buildStoreLinksLocal(f.brand_title))
                          .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                          .join("")}
                      </div>
                      <div style="display:flex;gap:5px;align-items:center">
                        <button class="btn-sku-pick" type="button" data-fav-to-list-title="${escapeHtml(f.brand_title)}" data-fav-to-list-prod="${escapeHtml(f.product_name || "")}">
                          🛒 В список
                        </button>
                        <button class="btn-online-compare" type="button" data-compare-cat="${f.catalog_id || ""}" data-compare-name="${escapeHtml(f.brand_title)}" data-compare-note="" data-compare-mode="sku">
                          🤖 Цены ИИ
                        </button>
                      </div>
                    </div>
                  </div>
                `
                  )
                  .join("")}
              </div>
            </section>`
          : `<div class="empty-state">
              <div class="empty-icon">⭐</div>
              <div class="empty-title">В избранном пока пусто</div>
              <div class="empty-sub">Добавьте любимые бренды выше или нажмите «⭐ В избранное» на любом варианте в окне поиска цен.</div>
            </div>`
      }
    `;
  }

  if (card._dealsLoading && !d) {
    return `${dealsSubBar}<div class="empty-state"><div class="empty-title">⏳ Загружаю цены и ссылки по вашему списку...</div></div>`;
  }

  const listTitle = d?.list?.title || card._state?.current_list?.title || "Текущий список";
  const uncheckedTotal = d?.unchecked_total ?? 0;
  // Объединяем супермаркетные и новые (без режима) товары в один понятный список —
  // не заставляем пользователя вручную классифицировать каждый новый товар.
  const shopItems = [...(d?.supermarket_items || []), ...(d?.unclassified_items || [])];
  const marketItems = d?.market_items || [];
  const basketStores = d?.basket_stores || [];
  const cats = d?.categories || categories;

  const headerCard = `
    <section class="cat-group">
      <div class="cat-header">
        <span class="cat-title">🏷️ Цены и скидки: ${escapeHtml(listTitle)}</span>
        <span class="cat-badge">${uncheckedTotal} к покупке</span>
      </div>
      <div class="menu-body">
        <div class="menu-desc">
          Здесь ваши прошлые цены из чеков, быстрый поиск в магазинах Алматы в 1 клик и ориентир цен через ИИ.
        </div>
        <div class="menu-actions" style="margin-bottom:${promos ? "10px" : "0"}">
          <button id="btn-analyze-active-list" class="btn-primary" type="button" ${card._dealsAnalyzing || shopItems.length === 0 ? "disabled" : ""}>
            ${card._dealsAnalyzing ? "⏳ Ищу цены через ИИ..." : `🤖 Найти цены через ИИ (${shopItems.length})`}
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
                <span class="macro-pill">${promos.grounded ? "🌐 Поиск Google" : "💡 Ориентир Magnum Алматы"}</span>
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
      ${dealsSubBar}
      ${headerCard}
      <div class="empty-state">
        <div class="empty-icon">🛒</div>
        <div class="empty-title">Список покупок пуст</div>
        <div class="empty-sub">Добавьте товары через Алису или на вкладке «🛒 Список» — здесь сразу появятся цены и ссылки на магазины.</div>
      </div>
    `;
  }

  const basketHtml = basketStores.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🧺 Примерная сумма корзины</span>
          <span class="cat-badge">${shopItems.length} поз.</span>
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

  const shopHtml = shopItems.length
    ? `<section class="cat-group">
        <div class="cat-header">
          <span class="cat-title">🛒 Товары из списка</span>
          <span class="cat-badge">${shopItems.length}</span>
        </div>
        <div>
          ${shopItems
            .map((p) => {
              const meta = cats.find((x) => x.id === p.category) || { emoji: "📦" };
              const hasBrand = Boolean(p.preferred_sku);
              const isEditingBrand = Boolean(p.catalog_id && card._editingBrandCatId === p.catalog_id);
              const brandTag = hasBrand
                ? `<span class="sku-badge" style="cursor:pointer" data-edit-brand-cat="${p.catalog_id || ""}" title="Нажмите, чтобы изменить или сбросить бренд">⭐ Бренд: ${escapeHtml(p.preferred_sku)} ✏️</span>`
                : "";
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
                    <div style="min-width:0">
                      <b>${ob.grounded ? "🌐" : "💡"} ИИ нашёл: ${escapeHtml(ob.store)}</b> — ${escapeHtml(ob.product_title)}
                      ${ob.is_promo ? `<span class="promo-badge">🔥 Акция${ob.discount_pct ? ` -${ob.discount_pct}%` : ""}</span>` : ""}
                    </div>
                    <div style="display:flex;align-items:center;gap:6px;white-space:nowrap">
                      <span style="font-weight:800">${escapeHtml(formatMoney(ob.price, currency))}${ob.unit_price ? ` · ${escapeHtml(Number(ob.unit_price).toLocaleString("ru-RU"))} ${escapeHtml(ob.base_label)}` : ""}</span>
                      ${
                        p.item_id && ob.product_title
                          ? `<button class="btn-sku-pick" type="button" data-apply-offer-item="${p.item_id}" data-apply-offer-title="${escapeHtml(ob.product_title)}" data-apply-offer-store="${escapeHtml(ob.store || "")}" data-apply-offer-price="${ob.price ?? ""}" data-apply-offer-prod="${escapeHtml(p.name || "")}" title="Заменить позицию в списке покупок на этот товар">🛒 В список</button>`
                          : ""
                      }
                    </div>
                  </div>`
                : "";
              const inlineBrandForm = isEditingBrand
                ? `<form class="inline-brand-form" data-inline-brand-cat="${p.catalog_id}" style="margin-top:6px">
                    <div class="quick-row">
                      <input name="brand_query" type="text" placeholder="Уточните марку / вес (пусто = сбросить)" value="${escapeHtml(p.preferred_sku || "")}" style="flex:1;min-width:0;padding:7px 10px;border-radius:10px;border:1px solid var(--divider-color, rgba(128,128,128,0.3));background:var(--primary-background-color, #f5f5f5);color:var(--primary-text-color, #212121);font-size:13px" />
                      <button class="btn-sku-pick" type="submit" style="padding:7px 10px;font-size:12px">💾</button>
                      <button class="btn-ghost" type="button" data-cancel-brand="1" style="padding:7px 9px;font-size:12px">✕</button>
                    </div>
                  </form>`
                : "";
              return `
                <div class="deal-card">
                  <div class="deal-top">
                    <div class="item-main" ${p.catalog_id ? `data-edit-cat="${p.catalog_id}"` : ""}>
                      <div class="item-name">${escapeHtml(meta.emoji)} ${escapeHtml(p.name)} <span class="who-tag">· ${escapeHtml(formatQtyNum(p.quantity))} ${escapeHtml(p.unit)}</span></div>
                      ${brandTag ? `<div class="item-meta">${brandTag}</div>` : ""}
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
                  ${inlineBrandForm}
                  <div class="deal-actions-row">
                    <div class="store-links">
                      ${(p.links || [])
                        .map((lk) => `<a class="store-link-btn" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener">${escapeHtml(lk.emoji)} ${escapeHtml(lk.name)} ↗</a>`)
                        .join("")}
                    </div>
                    <div style="display:flex;gap:5px;align-items:center">
                      ${
                        p.catalog_id && !isEditingBrand
                          ? `<button class="btn-ghost" type="button" data-edit-brand-cat="${p.catalog_id}" title="Уточнить конкретную марку или вес для поиска">${hasBrand ? "✏️" : "✏️ Бренд"}</button>`
                          : ""
                      }
                      <button class="btn-online-compare" type="button" data-compare-item-id="${p.item_id || ""}" data-compare-cat="${p.catalog_id || ""}" data-compare-name="${escapeHtml(p.name)}" data-compare-note="${escapeHtml(p.note || "")}" data-compare-mode="${escapeHtml(p.price_mode || "")}">
                        🤖 Цены ИИ
                      </button>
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
          <span class="cat-title">🥬 Базар / развес</span>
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
                  <button class="btn-ghost" type="button" data-set-mode="generic" data-mode-cat="${p.catalog_id || ""}" title="Показать ссылки на магазины">🏪</button>
                </div>
              `;
            })
            .join("")}
        </div>
      </section>`
    : "";

  return `${dealsSubBar}${headerCard}${basketHtml}${shopHtml}${marketHtml}`;
}
