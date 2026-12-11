import { api, tg } from "../api.js";
import { esc, toast } from "../ui.js";
import { topbar } from "./home.js";

// Majburiy obuna: Telegram kanal (server tekshiradi) va Instagram (tekshirib bo'lmaydi, faqat havola)
const SEEN = "mezon_ig_opened";

function open(url) {
  if (url.startsWith("https://t.me/") && tg?.openTelegramLink) tg.openTelegramLink(url);
  else if (tg?.openLink) tg.openLink(url);
  else window.open(url, "_blank");
}

export async function render(el, onDone) {
  const f = window.APP.follow;
  el.innerHTML = `
    ${topbar()}
    <h1 class="page-title">Obuna bo'ling</h1>
    <p class="sub">Ilovadan foydalanish uchun sahifalarimizga obuna bo'ling. Yangi testlar, olimpiadalar va video yechimlar haqida birinchi bo'lib bilasiz.</p>
    <div class="card">
      <button class="btn primary block" data-open="tg">📢 Telegram kanal: @${esc(f.telegram)}</button>
      ${f.instagram_url ? `<button class="btn ghost block mt" data-open="ig">📷 Instagram: @${esc(f.instagram)}</button>` : ""}
    </div>
    <button class="btn primary block mt" data-check>✅ Obuna bo'ldim, tekshirish</button>
    <p class="small muted center mt">Telegram kanalga obuna bo'lganingiz avtomatik tekshiriladi.</p>`;

  el.querySelector("[data-open=tg]").onclick = () => open(f.telegram_url);
  const ig = el.querySelector("[data-open=ig]");
  if (ig) ig.onclick = () => { localStorage.setItem(SEEN, "1"); open(f.instagram_url); };

  const btn = el.querySelector("[data-check]");
  btn.onclick = async () => {
    if (f.instagram_url && !localStorage.getItem(SEEN)) {
      toast("Instagram sahifamizga ham obuna bo'ling", true);
      return;
    }
    btn.disabled = true;
    try {
      const r = await api("/api/me/follow-check", { method: "POST" });
      if (!r.ok) {
        toast("Siz hali Telegram kanalga obuna bo'lmagansiz", true);
        return;
      }
      f.ok = true;
      toast("Rahmat! ✅");
      onDone();
    } catch (e) {
      toast(e.message, true);
    } finally {
      btn.disabled = false;
    }
  };
}
