import { tg } from "./api.js";

export const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const money = (n) => `${Number(n).toLocaleString("ru-RU").replace(/,/g, " ")} so'm`;

const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
const pad = (n) => String(n).padStart(2, "0");

export function fmtDate(iso, withTime = true) {
  const d = new Date(iso);
  const s = `${d.getDate()}-${MONTHS[d.getMonth()]}`;
  return withTime ? `${s}, ${pad(d.getHours())}:${pad(d.getMinutes())}` : s;
}

export function fmtDur(sec) {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

export function countdownParts(ms) {
  const t = Math.max(0, Math.floor(ms / 1000));
  return { d: Math.floor(t / 86400), h: Math.floor((t % 86400) / 3600), m: Math.floor((t % 3600) / 60), s: t % 60 };
}

let toastTimer;
export function toast(msg, isErr = false) {
  document.querySelector(".toast")?.remove();
  const el = document.createElement("div");
  el.className = "toast" + (isErr ? " err" : "");
  el.textContent = msg;
  document.body.append(el);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.remove(), 3200);
  haptic(isErr ? "error" : "success");
}

export function haptic(type = "light") {
  const h = tg?.HapticFeedback;
  if (!h) return;
  if (["error", "success", "warning"].includes(type)) h.notificationOccurred(type);
  else h.impactOccurred(type);
}

export function sheet(html, { onClose } = {}) {
  const wrap = document.createElement("div");
  wrap.className = "modal";
  wrap.innerHTML = `<div class="sheet"><div class="grab"></div>${html}</div>`;
  const close = () => {
    wrap.querySelectorAll("video").forEach((v) => v.pause());
    wrap.remove();
    onClose?.();
  };
  wrap.addEventListener("click", (e) => {
    if (e.target === wrap || e.target.closest("[data-close]")) close();
  });
  document.body.append(wrap);
  return { el: wrap.querySelector(".sheet"), close };
}

export const loader = `<div class="loader"></div>`;

export function errorBox(err, retry = true) {
  return `<div class="empty"><div class="big">😕</div><p>${esc(err.message || err)}</p>${
    retry ? `<button class="btn ghost" onclick="location.reload()">Qayta urinish</button>` : ""
  }</div>`;
}

export function scoreClass(score, total) {
  const p = score / total;
  return p >= 0.9 ? "good" : p >= 0.6 ? "mid" : "low";
}

export function bookPromo(text = "Bu savollar MEZON kitobidan olingan") {
  const { config } = window.APP;
  return `
  <div class="promo">
    <img src="/static/img/cover.jpg" alt="MEZON kitobi">
    <div>
      <b>${esc(text)}</b>
      <p>Kitobda har bir mavzu qoida, yechilgan namunalar va PM darajasidagi masalalar bilan tushuntirilgan.</p>
      <a class="btn gold sm" href="#/order">📚 Buyurtma · ${money(config.book_price)}</a>
    </div>
  </div>`;
}

// ---------- Aloqa havolalari ----------
const handle = (v) => String(v || "").trim().replace(/^https?:\/\/(www\.)?(t\.me|instagram\.com)\//, "").replace(/[/@]/g, "");

export function tgChannel(config) {
  const h = handle(config.contact_telegram);
  return `<a href="https://t.me/${esc(h)}" data-ext>@${esc(h)}</a>`;
}

export function instagram(config) {
  const h = handle(config.instagram);
  return `<a href="https://www.instagram.com/${esc(h)}/" data-ext>@${esc(h)}</a>`;
}

export function phone(config) {
  return `<a href="tel:${esc(config.contact_phone.replace(/\s/g, ""))}">${esc(config.contact_phone)}</a>`;
}

export function contacts(config) {
  return `📞 ${phone(config)}<br>✈️ Telegram kanal: ${tgChannel(config)}<br>📷 Instagram: ${instagram(config)}`;
}

// Tashqi havolalar Telegram ichida to'g'ri ochilsin
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-ext]");
  const tg = window.Telegram?.WebApp;
  if (!a || !tg?.initData) return;
  e.preventDefault();
  if (a.href.startsWith("https://t.me/")) tg.openTelegramLink(a.href);
  else tg.openLink(a.href);
});
