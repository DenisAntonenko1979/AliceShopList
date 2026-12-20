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
