const CARD_VERSION = "2.0.0";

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
