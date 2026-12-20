function renderMenuTab(card, ctx) {
  const { currency } = ctx;
  const subTabs = [
    { id: "recipe", label: "📖 Рецепт" },
    { id: "holiday", label: "🎄 Новый год" },
    { id: "favorites", label: `⭐ Избранное (${card._favorites.length})` },
    { id: "nutrition", label: "🔥 КБЖУ" },
  ];
  const subBar = `
    <div class="period-pills" style="margin-bottom:12px">
      ${subTabs
        .map(
          (s) =>
            `<button class="period-pill ${card._menuSubTab === s.id ? "active" : ""}" data-menu-sub="${s.id}">${s.label}</button>`
        )
        .join("")}
    </div>
  `;

  if (card._menuSubTab === "recipe") {
    const r = card._generatedRecipe;
    const rCard = r
      ? `<section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">🍽️ ${escapeHtml(r.title)}</span>
            <span class="cat-badge">⏱ ${r.prep_minutes} мин · ${r.servings} порц.</span>
          </div>
          <div class="menu-body">
            <div class="menu-desc">${escapeHtml(r.description)}</div>
            <div class="macro-row">
              <span class="macro-pill">🔥 ${r.kcal_per_serving} ккал/порц. (${r.kcal_per_100g} / 100г)</span>
              <span class="macro-pill">Б ${r.protein_g} · Ж ${r.fat_g} · У ${r.carbs_g}</span>
              ${r.estimated_cost ? `<span class="macro-pill">💰 ~${escapeHtml(formatMoney(r.estimated_cost, currency))}</span>` : ""}
            </div>
            <div class="section-label" style="margin-top:10px">Ингредиенты (снимите то, что уже есть дома):</div>
            <div class="ing-list">
              ${(r.ingredients || [])
                .map(
                  (ing, idx) => `
                <label class="ing-row">
                  <input type="checkbox" data-rec-ing="${idx}" ${card._recipeIngSelected[idx] ? "checked" : ""} />
                  <span><b>${escapeHtml(ing.name)}</b> — ${escapeHtml(formatQtyNum(ing.quantity))} ${escapeHtml(ing.unit)}${ing.note ? ` <span class="who-tag">(${escapeHtml(ing.note)})</span>` : ""}</span>
                </label>
              `
                )
                .join("")}
            </div>
            <div class="menu-actions">
              <button id="btn-save-recipe" class="btn-ghost" type="button">⭐ В избранное</button>
              <button id="btn-add-rec-ings" class="btn-primary" type="button">🛒 В список покупок</button>
            </div>
            <details class="steps-box">
              <summary>👨‍🍳 Пошаговый рецепт (${(r.steps || []).length} шагов)</summary>
              <ol class="steps-list">
                ${(r.steps || []).map((st) => `<li>${escapeHtml(st)}</li>`).join("")}
              </ol>
            </details>
          </div>
        </section>`
      : "";

    return `
      ${subBar}
      <form id="recipe-gen-form" class="quick-card">
        <div class="quick-row">
          <input id="recipe-query-input" type="text" placeholder="Блюдо: Оливье, Плов, Том Ям, ужин из курицы..." value="${escapeHtml(card._recipeQuery)}" />
          <select id="recipe-servings-select" class="compact-select">
            ${[2, 4, 6, 8, 10]
              .map((n) => `<option value="${n}" ${card._recipeServings === n ? "selected" : ""}>${n} порц.</option>`)
              .join("")}
          </select>
          <button type="submit" class="btn-primary" ${card._recipeLoading ? "disabled" : ""}>
            ${card._recipeLoading ? "⏳..." : "✨ Найти"}
          </button>
        </div>
        <div class="voice-hint">ИИ соберёт точные веса продуктов, ккал/БЖУ и перенесёт в ваш список в 1 клик.</div>
      </form>
      ${rCard}
    `;
  }

  if (card._menuSubTab === "holiday") {
    const m = card._holidayMenu;
    const styles = [
      "Классический праздничный стол",
      "Лёгкий стол без тяжёлого майонеза",
      "Мясной / Шашлык и закуски",
      "Быстрый стол за 2 часа",
      "Семейный стол с детьми",
    ];
    const mCard = m
      ? `<section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">🎄 ${escapeHtml(m.title)}</span>
            <span class="cat-badge">~${escapeHtml(formatMoney(m.estimated_total, currency))}</span>
          </div>
          <div class="menu-body">
            <div class="menu-desc">${escapeHtml(m.summary)}</div>
            <div class="section-label" style="margin-top:8px">Блюда на столе (${(m.dishes || []).length}):</div>
            ${(m.dishes || [])
              .map(
                (d) => `
              <details class="dish-card">
                <summary>
                  <span><b>${escapeHtml(d.course)}:</b> ${escapeHtml(d.title)}</span>
                  <span class="who-tag">⏱ ${d.prep_minutes} мин · 🔥 ${d.kcal_per_serving} ккал</span>
                </summary>
                <div class="dish-inner">
                  <div class="menu-desc">${escapeHtml(d.description)}</div>
                  <ol class="steps-list">
                    ${(d.steps || []).map((st) => `<li>${escapeHtml(st)}</li>`).join("")}
                  </ol>
                </div>
              </details>
            `
              )
              .join("")}
            <div class="section-label" style="margin-top:12px">Сводный список продуктов (суммировано по всем блюдам):</div>
            <div class="ing-list">
              ${(m.consolidated_ingredients || [])
                .map(
                  (ing, idx) => `
                <label class="ing-row">
                  <input type="checkbox" data-hol-ing="${idx}" ${card._holidayIngSelected[idx] ? "checked" : ""} />
                  <span><b>${escapeHtml(ing.name)}</b> — ${escapeHtml(formatQtyNum(ing.quantity))} ${escapeHtml(ing.unit)}${ing.note ? ` <span class="who-tag">(${escapeHtml(ing.note)})</span>` : ""}</span>
                </label>
              `
                )
                .join("")}
            </div>
            <div class="menu-actions">
              <button id="btn-hol-cur-list" class="btn-ghost" type="button">➕ В текущий список</button>
              <button id="btn-hol-new-list" class="btn-primary" type="button">🎄 Отдельный список «Новый год»</button>
            </div>
          </div>
        </section>`
      : "";

    return `
      ${subBar}
      <form id="holiday-gen-form" class="quick-card">
        <div class="row-2" style="margin-bottom:8px">
          <label class="field">
            <span>Сколько гостей</span>
            <select id="hol-guests-select">
              ${[2, 4, 6, 8, 10, 12, 16]
                .map((n) => `<option value="${n}" ${card._holidayGuests === n ? "selected" : ""}>${n} чел.</option>`)
                .join("")}
            </select>
          </label>
          <label class="field">
            <span>Стиль стола</span>
            <select id="hol-style-select">
              ${styles
                .map((s) => `<option value="${escapeHtml(s)}" ${card._holidayStyle === s ? "selected" : ""}>${escapeHtml(s)}</option>`)
                .join("")}
            </select>
          </label>
        </div>
        <div class="quick-row">
          <input id="hol-wishes-input" type="text" placeholder="Пожелания: без рыбы, с красной икрой, любим манты..." value="${escapeHtml(card._holidayWishes)}" />
          <button type="submit" class="btn-primary" ${card._holidayLoading ? "disabled" : ""}>
            ${card._holidayLoading ? "⏳ Готовлю..." : "🎄 Собрать меню"}
          </button>
        </div>
      </form>
      ${mCard}
    `;
  }

  if (card._menuSubTab === "favorites") {
    if (card._activeFavRecipe) {
      const r = card._activeFavRecipe;
      const scale = card._favScaleServings / (r.servings || 4);
      return `
        ${subBar}
        <section class="cat-group">
          <div class="cat-header">
            <span class="cat-title">⭐ ${escapeHtml(r.title)}</span>
            <button id="btn-fav-back" class="btn-ghost" type="button">← Назад</button>
          </div>
          <div class="menu-body">
            <div class="menu-desc">${escapeHtml(r.description)}</div>
            <div class="row-2" style="margin-bottom:8px;align-items:center">
              <div class="macro-pill">🔥 ${r.kcal_per_serving || "—"} ккал/порц.</div>
              <label class="field">
                <span>Пересчитать порции</span>
                <select id="fav-scale-select">
                  ${[2, 4, 6, 8, 10, 12]
                    .map((n) => `<option value="${n}" ${card._favScaleServings === n ? "selected" : ""}>${n} порц.</option>`)
                    .join("")}
                </select>
              </label>
            </div>
            <div class="ing-list">
              ${(r.ingredients || [])
                .map((ing, idx) => {
                  const scaledQty = Math.round(Number(ing.quantity) * scale * 100) / 100;
                  return `<label class="ing-row">
                    <input type="checkbox" data-fav-ing="${idx}" ${card._favIngSelected[idx] ? "checked" : ""} />
                    <span><b>${escapeHtml(ing.name)}</b> — ${escapeHtml(formatQtyNum(scaledQty))} ${escapeHtml(ing.unit)}</span>
                  </label>`;
                })
                .join("")}
            </div>
            <div class="menu-actions">
              <span></span>
              <button id="btn-add-fav-ings" class="btn-primary" type="button">🛒 В список покупок</button>
            </div>
            <details class="steps-box">
              <summary>👨‍🍳 Пошаговый рецепт</summary>
              <ol class="steps-list">
                ${(r.steps || []).map((st) => `<li>${escapeHtml(st)}</li>`).join("")}
              </ol>
            </details>
          </div>
        </section>
      `;
    }

    return `
      ${subBar}
      ${
        card._favorites.length
          ? `<section class="cat-group">
              <div class="item-list">
                ${card._favorites
                  .map(
                    (f) => `
                  <div class="item-row" data-open-fav="${f.id}" style="cursor:pointer">
                    <div class="item-main">
                      <div class="item-name">⭐ ${escapeHtml(f.title)}</div>
                      <div class="item-meta">
                        <span class="note-pill">${f.servings} порц. · ⏱ ${f.prep_minutes} мин</span>
                        ${f.kcal_per_serving ? `<span class="who-tag">🔥 ${f.kcal_per_serving} ккал</span>` : ""}
                      </div>
                    </div>
                    <button class="del-mini" data-del-fav="${f.id}" title="Удалить">×</button>
                  </div>
                `
                  )
                  .join("")}
              </div>
            </section>`
          : `<div class="empty-state">
              <div class="empty-icon">⭐</div>
              <div class="empty-title">Избранных рецептов пока нет</div>
              <div class="empty-sub">Подберите блюдо на вкладке «📖 Рецепт» и нажмите «⭐ В избранное».</div>
            </div>`
      }
    `;
  }

  const n = card._nutritionResult;
  return `
    ${subBar}
    <form id="nutr-form" class="quick-card">
      <div class="quick-row">
        <input id="nutr-input" type="text" placeholder="Продукт или блюдо: прошутто, оливье, банан..." value="${escapeHtml(card._nutritionQuery)}" />
        <button type="submit" class="btn-primary" ${card._nutritionLoading ? "disabled" : ""}>
          ${card._nutritionLoading ? "⏳..." : "🔥 Узнать"}
        </button>
      </div>
      <div class="voice-hint">🎙️ Можно и голосом: «Алиса, спроси у Купить пожрать сколько калорий в прошутто»</div>
    </form>
    ${
      n
        ? `<section class="cat-group">
            <div class="cat-header">
              <span class="cat-title">🔥 ${escapeHtml(n.product)} (на 100 г)</span>
              ${n.cached ? `<span class="cat-badge">⚡ из кеша</span>` : ""}
            </div>
            <div class="kpi-grid" style="padding:12px">
              <div class="kpi-card accent"><div class="kpi-val">${n.kcal_100g}</div><div class="kpi-lbl">ккал</div></div>
              <div class="kpi-card"><div class="kpi-val">${n.protein_100g} г</div><div class="kpi-lbl">Белки</div></div>
              <div class="kpi-card"><div class="kpi-val">${n.fat_100g} / ${n.carbs_100g} г</div><div class="kpi-lbl">Жиры / Угл.</div></div>
            </div>
            ${n.note ? `<div class="voice-hint" style="padding:0 14px 12px">${escapeHtml(n.note)}</div>` : ""}
          </section>`
        : ""
    }
  `;
}
