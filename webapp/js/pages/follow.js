import { api, tg } from "../api.js";
import { esc, toast } from "../ui.js";
import { topbar } from "./home.js";

// Majburiy obuna: Telegram kanal (a'zolikni server tekshiradi) va Instagram
// (obunani tekshirib bo'lmaydi: tugma bosilganini server eslab qoladi)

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
    <p class="sub">Ilovadan foydalanish uchun ikkala sahifamizga ham obuna bo'ling. Yangi testlar, olimpiadalar va video yechimlar haqida birinchi bo'lib bilasiz.</p>
    <div class="card">
      <button class="btn primary block" data-open="tg">📢 Telegram kanal: @${esc(f.telegram)}</button>
      ${f.instagram_url ? `<button class="btn ghost block mt" data-open="ig">📷 Instagram: @${esc(f.instagram)}</button>` : ""}
    </div>
    <button class="btn primary block mt" data-check>✅ Obuna bo'ldim, tekshirish</button>
    <p class="small muted center mt">Kanaldan chiqib ketilsa, ilova yana yopiladi.</p>`;

  el.querySelector("[data-open=tg]").onclick = () => open(f.telegram_url);
  let opened = null;
  const ig = el.querySelector("[data-open=ig]");
  if (ig) ig.onclick = () => {
    opened = api("/api/me/instagram", { method: "POST" }).catch(() => {});  // avval belgilanadi, keyin ilova almashadi
    open(f.instagram_url);
  };

  const btn = el.querySelector("[data-check]");
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      await opened;
      const r = await api("/api/me/follow-check", { method: "POST" });
      if (!r.ok) {
        toast(r.telegram ? "Instagram sahifamizga ham obuna bo'ling: 📷 tugmasini bosing" : "Siz hali Telegram kanalga obuna bo'lmagansiz", true);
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
