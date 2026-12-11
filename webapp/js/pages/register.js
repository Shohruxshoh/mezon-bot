import { api, tg } from "../api.js";
import { esc, haptic, toast } from "../ui.js";
import { topbar } from "./home.js";

export function personFields(u, regions) {
  return `
    <label class="field"><span>Ism</span><input class="input" name="first_name" autocomplete="given-name" value="${esc(u.first_name || "")}" required minlength="2"></label>
    <label class="field"><span>Familiya</span><input class="input" name="last_name" autocomplete="family-name" value="${esc(u.last_name || "")}" required minlength="2"></label>
    <label class="field"><span>Telefon raqam</span>
      <input class="input" name="phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="+998 90 123 45 67" value="${esc(u.phone || "")}" required>
      ${tg?.requestContact ? `<button type="button" class="btn ghost sm mt" data-contact>📱 Telegram raqamimni olish</button>` : ""}
    </label>
    <label class="field"><span>Viloyat</span>
      <select class="input" name="region" required>
        <option value="">Tanlang…</option>
        ${regions.map((r) => `<option ${r === u.region ? "selected" : ""}>${esc(r)}</option>`).join("")}
      </select>
    </label>`;
}

export function bindContact(form) {
  form.querySelector("[data-contact]")?.addEventListener("click", () => {
    tg.requestContact((ok, res) => {
      const phone = res?.responseUnsafe?.contact?.phone_number;
      if (ok && phone) {
        form.phone.value = phone.startsWith("+") ? phone : "+" + phone;
        haptic("success");
      }
    });
  });
}

export async function render(el, _params, nextPath) {
  const { user, config } = window.APP;
  const editing = user.registered;
  el.innerHTML = `
    ${editing ? "" : topbar()}
    <h1 class="page-title">${editing ? "Ma'lumotlarim" : "Ro'yxatdan o'ting"}</h1>
    <p class="sub">${editing ? "O'zgartirib, saqlang." : "Testlar, videolar va olimpiadada qatnashish uchun 4 ta ma'lumot kifoya."}</p>
    <form class="card" novalidate>
      ${personFields(user, config.regions)}
      <button class="btn primary block" type="submit">${editing ? "Saqlash" : "Davom etish"}</button>
    </form>
    ${editing ? "" : `<p class="small muted center mt">Ma'lumotlaringiz faqat kitob va olimpiada bo'yicha siz bilan bog'lanish uchun ishlatiladi.</p>`}`;

  const form = el.querySelector("form");
  bindContact(form);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    for (const [k, v] of Object.entries(data)) {
      const bad = !v || v.trim().length < 2;
      form[k].classList.toggle("err", bad);
      if (bad) return toast("Barcha maydonlarni to'ldiring", true);
    }
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      const r = await api("/api/me/register", { method: "POST", body: data });
      window.APP.user = r.user;
      toast(editing ? "Saqlandi" : "Xush kelibsiz! 🎉");
      if (editing) history.back();
      else window.APP.go(nextPath ?? "", true);
    } catch (err) {
      toast(err.message, true);
      btn.disabled = false;
    }
  });
}
