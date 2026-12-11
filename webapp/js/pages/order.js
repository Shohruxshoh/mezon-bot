import { api } from "../api.js";
import { esc, money, phone, toast } from "../ui.js";
import { bindContact, personFields } from "./register.js";

export async function render(el) {
  const { user, config } = window.APP;
  let qty = 1;
  el.innerHTML = `
    <h1 class="page-title">📚 Kitob buyurtmasi</h1>
    <p class="sub">Ma'lumotlaringizni qoldiring — siz bilan bog'lanib, yetkazib berishni kelishamiz.</p>
    <div class="promo" style="border-style:solid">
      <img src="/static/img/cover.jpg" alt="">
      <div><b>MEZON · Matematika</b><p style="margin:2px 0 0">3, 4, 5-sinflar · 25 bob · 416 bet</p>
      <div style="font-weight:800;font-size:18px;color:var(--blue-d);margin-top:4px">${money(config.book_price)}</div></div>
    </div>
    <form class="card mt" novalidate>
      ${personFields(user, config.regions)}
      <div class="field"><span>Soni</span>
        <div class="qty"><button type="button" data-q="-1">−</button><b id="qty">1</b><button type="button" data-q="1">+</button>
        <span class="grow muted small" style="flex:1;text-align:right">Jami: <b id="total" style="color:var(--blue-d);font-size:16px">${money(config.book_price)}</b></span></div>
      </div>
      <label class="field"><span>Izoh <span class="muted" style="font-weight:400">(ixtiyoriy)</span></span>
        <textarea class="input" name="comment" rows="2" placeholder="Masalan: manzil yoki qulay qo'ng'iroq vaqti"></textarea></label>
      <button class="btn gold block" type="submit">Buyurtma berish</button>
    </form>
    <p class="small muted center mt">Yoki qo'ng'iroq qiling: ${phone(config)}</p>`;

  const form = el.querySelector("form");
  bindContact(form);
  el.querySelectorAll("[data-q]").forEach((b) =>
    b.addEventListener("click", () => {
      qty = Math.min(50, Math.max(1, qty + +b.dataset.q));
      el.querySelector("#qty").textContent = qty;
      el.querySelector("#total").textContent = money(config.book_price * qty);
    })
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    for (const k of ["first_name", "last_name", "phone", "region"]) {
      const bad = !data[k] || data[k].trim().length < 2;
      form[k].classList.toggle("err", bad);
      if (bad) return toast("Barcha maydonlarni to'ldiring", true);
    }
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      const r = await api("/api/orders", { method: "POST", body: { ...data, quantity: qty } });
      if (!user.registered) await window.APP.refresh();
      el.innerHTML = `
        <div class="result-hero mt2">
          <div style="font-size:56px">🎉</div>
          <h2>Buyurtmangiz qabul qilindi!</h2>
          <p class="muted">Buyurtma #${r.id} · ${r.quantity} ta kitob<br>Tez orada <b>${esc(data.phone)}</b> raqamiga qo'ng'iroq qilamiz.</p>
        </div>
        <div class="card mt small center">Kitob kelguncha testlarni yechib, bilimingizni sinab ko'ring!</div>
        <a class="btn primary block mt" href="#/tests">✏️ Testlarga o'tish</a>
        <a class="btn ghost block mt" href="#/">Bosh sahifa</a>`;
    } catch (err) {
      toast(err.message, true);
      btn.disabled = false;
    }
  });
}
