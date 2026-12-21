/* Alice Shopping Card — нативный дашборд списка покупок «Купить пожрать» для Home Assistant.
 * АВТОСБОРКА: редактируйте исходники в frontend/ и запускайте `python scripts/build_card.py`.
 */
(() => {
  "use strict";

// ==================== frontend/utils.js ====================
const CARD_VERSION = "3.0.0";
const KNOWN_STORES = ["Magnum", "Small", "Galmart", "Arbuz", "Kaspi", "Metro", "Базар"];

function resizeImageToBase64(file, maxSide = 1400, quality = 0.82) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Не удалось прочитать фото"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("Формат фото не поддерживается"));
      img.onload = () => {
        let { width, height } = img;
        if (width > maxSide || height > maxSide) {
          const ratio = Math.min(maxSide / width, maxSide / height);
          width = Math.round(width * ratio);
          height = Math.round(height * ratio);
        }
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, width, height);
        const dataUrl = canvas.toDataURL("image/jpeg", quality);
        resolve({ base64: dataUrl.split(",")[1], mime_type: "image/jpeg" });
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatQtyNum(q) {
  const n = Number(q);
  if (!Number.isFinite(n)) return "1";
  return Number.isInteger(n) ? String(n) : String(Math.round(n * 1000) / 1000);
}

function formatMoney(val, currency = "₸") {
  if (val === null || val === undefined || val === "") return "";
  const n = Number(val);
  if (!Number.isFinite(n)) return "";
  return `${n.toLocaleString("ru-RU")} ${currency}`;
}

function formatLocalDay(isoStr) {
  try {
    const d = new Date(isoStr);
    const today = new Date();
    const yesterday = new Date();
    yesterday.setDate(today.getDate() - 1);
    const key = (dt) => `${dt.getFullYear()}-${dt.getMonth()}-${dt.getDate()}`;
    if (key(d) === key(today)) return "Сегодня";
    if (key(d) === key(yesterday)) return "Вчера";
    return d.toLocaleDateString("ru-RU", {
      day: "numeric",
      month: "long",
      year: d.getFullYear() !== today.getFullYear() ? "numeric" : undefined,
    });
  } catch {
    return isoStr.slice(0, 10);
  }
}

function formatLocalTime(isoStr) {
  try {
    return new Date(isoStr).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

function stepForUnit(unit, currentQty) {
  if (unit === "г" || unit === "мл") {
    return currentQty <= 200 ? 50 : 100;
  }
  if (unit === "кг" || unit === "л") {
    return 0.5;
  }
  return 1;
}

function buildStoreLinksLocal(query) {
  const clean = (query || "").trim();
  const q = encodeURIComponent(clean);
  const qMag = encodeURIComponent(clean ? `Magnum ${clean}` : "");
  return [
    { id: "magnum", name: "Magnum", emoji: "🔴", url: clean ? `https://kaspi.kz/shop/search/?text=${qMag}` : "https://magnum.kz/catalog?city=almaty" },
    { id: "kaspi", name: "Kaspi", emoji: "🛒", url: clean ? `https://kaspi.kz/shop/search/?text=${q}` : "https://kaspi.kz/shop/" },
    { id: "arbuz", name: "Arbuz.kz", emoji: "🍉", url: clean ? `https://arbuz.kz/ru/almaty/search/show?q=${q}` : "https://arbuz.kz/ru/almaty" },
    { id: "galmart", name: "Galmart", emoji: "🟣", url: clean ? `https://galmart.kz/search/?q=${q}` : "https://galmart.kz/" },
  ];
}

function formatDaysAgo(days) {
  if (days === null || days === undefined) return "";
  const n = Number(days);
  if (!Number.isFinite(n)) return "";
  if (n <= 0) return "сегодня";
  if (n === 1) return "вчера";
  return `${n} дн. назад`;
}

function renderMiniSparkline(points) {
  if (!points || points.length < 2) return "";
  const vals = points.map((p) => Number(p.unit_price)).filter((n) => Number.isFinite(n) && n > 0);
  if (vals.length < 2) return "";
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || 1;
  const w = 104;
  const h = 26;
  const pad = 3;
  const coords = vals.map((v, i) => {
    const x = pad + (i / (vals.length - 1)) * (w - pad * 2);
    const y = h - pad - ((v - min) / span) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const last = vals[vals.length - 1];
  const prev = vals[vals.length - 2];
  const stroke = last <= prev ? "#2e7d32" : "#e53935";
  const lastPair = coords[coords.length - 1].split(",");
  return `<svg class="spark-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-label="Динамика цены">
    <polyline fill="none" stroke="${stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="${coords.join(" ")}" />
    <circle cx="${lastPair[0]}" cy="${lastPair[1]}" r="2.8" fill="${stroke}" />
  </svg>`;
}

// ==================== frontend/styles.js ====================
const CARD_STYLES = `
  :host {
    display: block;
    font-family: var(--paper-font-body1_-_font-family, system-ui, -apple-system, sans-serif);
    color: var(--primary-text-color, #212121);
    box-sizing: border-box;
  }
  * { box-sizing: border-box; }
  .wrap {
    max-width: 820px;
    margin: 0 auto;
    padding: 12px 12px 64px;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  }
  .header-left {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .title {
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.02em;
  }
  .count-badge {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    font-size: 13px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
  }
  .header-actions {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .btn-ghost {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 7px 11px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
  }
  .btn-ghost:active { transform: scale(0.97); }
  .quick-card {
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    padding: 12px;
    box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(0,0,0,0.06));
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    margin-bottom: 14px;
  }
  .quick-row {
    display: flex;
    gap: 8px;
  }
  #quick-input {
    flex: 1;
    min-width: 0;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 15px;
    outline: none;
  }
  #quick-input:focus {
    border-color: var(--primary-color, #03a9f4);
  }
  .btn-primary {
    border: none;
    background: var(--primary-color, #03a9f4);
    color: #fff;
    padding: 11px 16px;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn-primary:disabled { opacity: 0.6; }
  .voice-hint {
    margin-top: 7px;
    font-size: 12px;
    color: var(--secondary-text-color, #757575);
  }
  .error-banner {
    background: rgba(244, 67, 54, 0.12);
    color: #e53935;
    border: 1px solid rgba(244, 67, 54, 0.3);
    padding: 10px 14px;
    border-radius: 12px;
    margin-bottom: 12px;
    font-size: 13px;
  }
  .frequent-bar {
    margin-bottom: 14px;
  }
  .section-label {
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
    margin-bottom: 7px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    cursor: pointer;
  }
  .chip:active { transform: scale(0.96); }
  .chip-qty {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
  }
  .cat-group {
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    margin-bottom: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    overflow: hidden;
    box-shadow: var(--ha-card-box-shadow, 0 2px 6px rgba(0,0,0,0.04));
  }
  .cat-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background: rgba(128, 128, 128, 0.07);
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
  }
  .cat-title {
    font-size: 14px;
    font-weight: 700;
  }
  .cat-badge {
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
  }
  .item-list {
    display: flex;
    flex-direction: column;
  }
  .item-row {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 12px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.12));
  }
  .item-row:last-child { border-bottom: none; }
  .item-row.is-checked { opacity: 0.58; }
  .item-row.is-checked .item-name { text-decoration: line-through; }
  .check-btn {
    background: none;
    border: none;
    padding: 4px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .check-circle {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    border: 2px solid var(--primary-color, #03a9f4);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
    font-weight: 700;
    color: #fff;
  }
  .check-circle.checked {
    background: #43a047;
    border-color: #43a047;
  }
  .item-main {
    flex: 1;
    min-width: 0;
    cursor: pointer;
    padding: 2px 0;
  }
  .item-name {
    font-size: 16px;
    font-weight: 600;
    line-height: 1.25;
    word-break: break-word;
  }
  .item-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    margin-top: 3px;
  }
  .note-pill {
    font-size: 12px;
    padding: 1px 7px;
    border-radius: 6px;
    background: rgba(3, 169, 244, 0.12);
    color: var(--primary-color, #0288d1);
  }
  .who-tag {
    font-size: 11px;
    color: var(--secondary-text-color, #888);
  }
  .stepper {
    display: flex;
    align-items: center;
    gap: 4px;
    flex-shrink: 0;
  }
  .step-btn {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 18px;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .step-btn:active { transform: scale(0.92); }
  .qty-pill {
    min-width: 58px;
    padding: 6px 8px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: rgba(128, 128, 128, 0.1);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    text-align: center;
  }
  .qty-readonly {
    font-size: 13px;
    color: var(--secondary-text-color, #888);
    flex-shrink: 0;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .bought-price-tag {
    font-size: 12px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(67, 160, 71, 0.14);
    color: #2e7d32;
  }
  .empty-state {
    text-align: center;
    padding: 42px 18px;
    background: var(--card-background-color, #fff);
    border-radius: 16px;
    border: 1px dashed var(--divider-color, rgba(128,128,128,0.35));
    margin-bottom: 14px;
  }
  .empty-icon { font-size: 40px; margin-bottom: 8px; }
  .empty-title { font-size: 17px; font-weight: 700; margin-bottom: 6px; }
  .empty-sub { font-size: 13px; color: var(--secondary-text-color, #757575); }
  .checked-section {
    margin-top: 18px;
  }
  .checked-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }
  .checked-toggle {
    background: none;
    border: none;
    color: var(--secondary-text-color, #757575);
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    padding: 4px 2px;
  }
  .btn-danger-ghost {
    background: none;
    border: 1px solid rgba(229, 57, 53, 0.35);
    color: #e53935;
    padding: 5px 10px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .checked-list {
    background: var(--card-background-color, #fff);
    border-radius: 14px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.16));
    overflow: hidden;
  }
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.55);
    display: flex;
    align-items: flex-end;
    justify-content: center;
    z-index: 999;
    padding: 12px;
  }
  @media (min-width: 600px) {
    .modal-backdrop { align-items: center; }
  }
  .modal {
    width: 100%;
    max-width: 460px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    border-radius: 18px;
    box-shadow: 0 12px 36px rgba(0,0,0,0.35);
    overflow: hidden;
  }
  .modal-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 16px;
    font-size: 16px;
    font-weight: 700;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.2));
  }
  .icon-btn {
    background: none;
    border: none;
    font-size: 18px;
    color: var(--secondary-text-color, #757575);
    cursor: pointer;
    padding: 4px 8px;
  }
  .modal-body {
    padding: 14px 16px 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 12px;
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
  }
  .field input, .field select {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 15px;
  }
  .row-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .unit-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: -4px;
  }
  .unit-chip {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .unit-chip.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .modal-hint {
    font-size: 12px;
    color: var(--secondary-text-color, #757575);
  }
  .modal-actions {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    margin-top: 4px;
  }
  .btn-danger {
    border: none;
    background: rgba(229, 57, 53, 0.14);
    color: #e53935;
    padding: 11px 14px;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }
  .toast {
    position: fixed;
    bottom: 20px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(30, 30, 30, 0.92);
    color: #fff;
    padding: 10px 18px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    z-index: 1000;
    box-shadow: 0 4px 16px rgba(0,0,0,0.3);
  }
  .tabs {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 5px;
    background: rgba(128, 128, 128, 0.12);
    padding: 4px;
    border-radius: 13px;
    margin-bottom: 14px;
  }
  .tab-btn {
    border: none;
    background: transparent;
    color: var(--secondary-text-color, #757575);
    padding: 9px 4px;
    border-radius: 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .tab-btn.active {
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    box-shadow: 0 1px 4px rgba(0,0,0,0.12);
  }
  .period-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }
  .period-pills {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .period-pill {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .period-pill.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 12px;
  }
  .kpi-card {
    background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color, rgba(128,128,128,0.18));
    border-radius: 14px;
    padding: 12px 10px;
    text-align: center;
  }
  .kpi-card.accent {
    border-color: rgba(3, 169, 244, 0.35);
    background: rgba(3, 169, 244, 0.06);
  }
  .kpi-val {
    font-size: 18px;
    font-weight: 800;
    line-height: 1.2;
  }
  .kpi-lbl {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
    margin-top: 4px;
  }
  .stats-body {
    padding: 10px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .bar-row {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .bar-top {
    display: flex;
    justify-content: space-between;
    font-size: 13px;
    gap: 8px;
  }
  .bar-nums {
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .bar-track {
    height: 7px;
    background: rgba(128, 128, 128, 0.14);
    border-radius: 999px;
    overflow: hidden;
  }
  .bar-fill {
    height: 100%;
    background: var(--primary-color, #03a9f4);
    border-radius: 999px;
  }
  .rank-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: rgba(128,128,128,0.14);
    font-size: 12px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .spent-pill {
    font-size: 13px;
    font-weight: 700;
    color: var(--primary-color, #0288d1);
    white-space: nowrap;
  }
  .hist-qty {
    font-size: 13px;
    font-weight: 500;
    color: var(--secondary-text-color, #757575);
    margin-left: 4px;
  }
  .price-btn {
    border: 1px dashed var(--divider-color, rgba(128,128,128,0.4));
    background: transparent;
    color: var(--secondary-text-color, #757575);
    padding: 6px 10px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .price-btn.has-price {
    border-style: solid;
    border-color: rgba(67, 160, 71, 0.4);
    background: rgba(67, 160, 71, 0.1);
    color: #2e7d32;
  }
  .del-mini {
    border: none;
    background: none;
    color: var(--secondary-text-color, #999);
    font-size: 18px;
    padding: 4px 6px;
    cursor: pointer;
  }
  .list-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .list-bar-left {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }
  .list-current-name {
    font-size: 15px;
    font-weight: 700;
  }
  .list-pill {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color, #212121);
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .list-pill.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .icon-mini {
    border: none;
    background: none;
    font-size: 14px;
    cursor: pointer;
    padding: 3px 5px;
  }
  .btn-new-list {
    border: 1px solid var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.08);
    color: var(--primary-color, #0288d1);
    padding: 6px 12px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .done-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    background: rgba(67, 160, 71, 0.12);
    border: 1px solid rgba(67, 160, 71, 0.35);
    border-radius: 14px;
    padding: 12px 14px;
    margin-bottom: 12px;
    font-size: 14px;
  }
  .done-sub {
    font-size: 12px;
    color: var(--secondary-text-color, #666);
    margin-top: 3px;
  }
  .check-opt {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: 13px;
    cursor: pointer;
  }
  .check-opt input { margin-top: 2px; }
  .trip-wrap {
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.12));
  }
  .trip-wrap:last-child { border-bottom: none; }
  .trip-row {
    width: 100%;
    border: none;
    background: transparent;
    color: inherit;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 14px;
    cursor: pointer;
    text-align: left;
  }
  .trip-left {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .trip-arrow {
    font-size: 13px;
    color: var(--secondary-text-color, #757575);
  }
  .trip-items {
    background: rgba(128, 128, 128, 0.05);
    padding: 6px 14px 10px 32px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .trip-item-line {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
  }
  .trip-item-price {
    font-weight: 600;
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .compact-select {
    padding: 10px 8px;
    border-radius: 12px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
  }
  .menu-body {
    padding: 12px 14px 14px;
  }
  .menu-desc {
    font-size: 13px;
    color: var(--secondary-text-color, #666);
    line-height: 1.4;
    margin-bottom: 8px;
  }
  .macro-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 8px;
  }
  .macro-pill {
    font-size: 12px;
    font-weight: 600;
    padding: 4px 9px;
    border-radius: 8px;
    background: rgba(3, 169, 244, 0.1);
    color: var(--primary-color, #0288d1);
  }
  .ing-list {
    display: flex;
    flex-direction: column;
    gap: 7px;
    margin-bottom: 12px;
  }
  .ing-row {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: 14px;
    cursor: pointer;
  }
  .ing-row input { margin-top: 3px; }
  .menu-actions {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .steps-box, .dish-card {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.2));
    border-radius: 11px;
    padding: 8px 11px;
    margin-bottom: 8px;
  }
  .steps-box summary, .dish-card summary {
    cursor: pointer;
    font-size: 13px;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }
  .steps-list {
    margin: 8px 0 2px;
    padding-left: 18px;
    font-size: 13px;
    line-height: 1.45;
  }
  .steps-list li { margin-bottom: 5px; }
  .dish-inner { padding-top: 8px; }
  .rcpt-row {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 0;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
  }
  .rcpt-main { flex: 1; min-width: 0; }
  .rcpt-name { font-size: 14px; font-weight: 600; }
  .rcpt-match { font-size: 11px; color: #2e7d32; font-weight: 600; }
  .rcpt-price {
    width: 78px;
    padding: 6px 8px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.35));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 13px;
    font-weight: 700;
    text-align: right;
  }
  .suggest-box {
    display: none;
    flex-direction: column;
    margin-top: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.25));
    border-radius: 12px;
    overflow: hidden;
    background: var(--primary-background-color, #fafafa);
  }
  .suggest-item {
    border: none;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    background: transparent;
    color: var(--primary-text-color, #212121);
    padding: 9px 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 14px;
    cursor: pointer;
    text-align: left;
  }
  .suggest-item:last-child { border-bottom: none; }
  .deal-card {
    padding: 12px 14px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    display: flex;
    flex-direction: column;
    gap: 7px;
  }
  .deal-card:last-child { border-bottom: none; }
  .deal-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 10px;
  }
  .deal-price-col {
    text-align: right;
    flex-shrink: 0;
  }
  .deal-price-big {
    font-size: 16px;
    font-weight: 800;
    color: var(--primary-color, #0288d1);
    white-space: nowrap;
  }
  .deal-sub-nums {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
    white-space: nowrap;
  }
  .trend-pill {
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
  }
  .trend-pill.good {
    background: rgba(67, 160, 71, 0.14);
    color: #2e7d32;
  }
  .trend-pill.bad {
    background: rgba(229, 57, 53, 0.13);
    color: #c62828;
  }
  .shrink-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 8px;
    background: rgba(255, 152, 0, 0.15);
    color: #e65100;
    display: inline-block;
  }
  .store-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(128, 128, 128, 0.12);
    color: var(--primary-text-color, #333);
  }
  .deal-actions-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 2px;
  }
  .store-links {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .store-link-btn {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 8px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 11px;
    font-weight: 600;
    text-decoration: none;
  }
  .store-link-btn:hover {
    border-color: var(--primary-color, #03a9f4);
  }
  .btn-online-compare {
    border: 1px solid var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.09);
    color: var(--primary-color, #0288d1);
    padding: 5px 10px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .spark-svg {
    display: block;
    margin-left: auto;
    margin-top: 2px;
  }
  .offer-row {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.2));
    border-radius: 12px;
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    background: var(--primary-background-color, #fafafa);
  }
  .offer-row.is-best {
    border-color: rgba(67, 160, 71, 0.55);
    background: rgba(67, 160, 71, 0.06);
  }
  .offer-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
  }
  .old-price {
    text-decoration: line-through;
    color: var(--secondary-text-color, #888);
    font-size: 12px;
    margin-right: 5px;
  }
  .promo-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(229, 57, 53, 0.14);
    color: #d32f2f;
  }
  .promo-card {
    padding: 10px 12px;
    border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.14));
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .promo-card:last-child { border-bottom: none; }
  .store-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 4px;
  }
  .store-chip {
    padding: 4px 9px;
    border-radius: 8px;
    border: 1px solid var(--divider-color, rgba(128,128,128,0.28));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .store-chip.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .pipeline-cta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    border-radius: 14px;
    border: 1px solid rgba(3, 169, 244, 0.35);
    background: rgba(3, 169, 244, 0.08);
    margin-bottom: 12px;
    cursor: pointer;
    width: 100%;
    color: var(--primary-text-color, #212121);
    text-align: left;
  }
  .pipeline-cta-title {
    font-size: 13px;
    font-weight: 700;
  }
  .pipeline-cta-sub {
    font-size: 11px;
    color: var(--secondary-text-color, #757575);
  }
  .basket-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 8px;
    padding: 12px;
  }
  .basket-card {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.22));
    border-radius: 12px;
    padding: 10px;
    background: var(--primary-background-color, #fafafa);
    text-align: center;
  }
  .basket-card.winner {
    border-color: rgba(67, 160, 71, 0.55);
    background: rgba(67, 160, 71, 0.09);
  }
  .mode-pills {
    display: flex;
    gap: 5px;
    flex-wrap: wrap;
  }
  .mode-btn {
    border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
    background: var(--primary-background-color, #f5f5f5);
    color: var(--primary-text-color, #212121);
    padding: 5px 9px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .mode-btn.suggested {
    border-color: var(--primary-color, #03a9f4);
    background: rgba(3, 169, 244, 0.1);
    color: var(--primary-color, #0288d1);
  }
  .mode-btn.active {
    background: var(--primary-color, #03a9f4);
    color: #fff;
    border-color: var(--primary-color, #03a9f4);
  }
  .sku-badge {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 7px;
    background: rgba(255, 193, 7, 0.18);
    color: #b26a00;
  }
  .online-best-box {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    padding: 7px 10px;
    border-radius: 10px;
    background: rgba(67, 160, 71, 0.1);
    border: 1px solid rgba(67, 160, 71, 0.3);
    font-size: 12px;
  }
  .btn-sku-pick {
    border: 1px solid rgba(255, 160, 0, 0.55);
    background: rgba(255, 193, 7, 0.14);
    color: #b26a00;
    padding: 4px 9px;
    border-radius: 8px;
    font-size: 11px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
`;

// ==================== frontend/views/list_view.js ====================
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

// ==================== frontend/views/deals_view.js ====================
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

// ==================== frontend/views/menu_view.js ====================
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

// ==================== frontend/views/history_view.js ====================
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

// ==================== frontend/views/modals.js ====================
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

// ==================== frontend/card.js ====================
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

})();
