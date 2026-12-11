import { api, tg } from "../api.js";
import { esc, fmtDate, money, toast } from "../ui.js";
import { limitBar } from "./video.js";

const PAY_STATUS = {
  new: ["gold", "Chek kutilmoqda"],
  pending: ["", "Tekshirilmoqda"],
  approved: ["ok", "Tasdiqlandi"],
  rejected: ["bad", "Rad etildi"],
  cancelled: ["", "Bekor qilingan"],
};

export async function render(el) {
  const { config } = window.APP;
  if (!config.subscriptions) return void (location.hash = "#/");
  const [me, payments] = await Promise.all([api("/api/me"), api("/api/payments")]);
  window.APP.video = me.video;
  const st = me.video;
  const plans = config.plans;
  const monthly = plans.find((p) => p.months === 1)?.price || plans[0].price;
  let sel = plans.find((p) => p.months === 3)?.id || plans[0].id;
  const draw = () => {
    const open = payments.find((p) => p.status === "new" || p.status === "pending");
    el.innerHTML = `
      <h1 class="page-title">💎 Obuna</h1>
      <p class="sub">Barcha test savollarining video yechimlarini cheklovsiz ko'ring. Obunasiz — har oy ${st.free_limit} ta video bepul.</p>
      <div class="card">${limitBar(st)}${st.subscribed && st.expires_at ? `<p class="small muted" style="margin:8px 0 0">Amal qiladi: <b>${fmtDate(st.expires_at, false)}</b> gacha. Yangi obuna shu sanadan keyin qo'shiladi.</p>` : ""}</div>

      ${open ? payBox(open) : ""}

      <div class="section"><h2>Rejani tanlang</h2></div>
      ${plans
        .map((p) => {
          const full = monthly * p.months;
          const save = full - p.price;
          return `
        <button class="plan ${p.id === sel ? "sel" : ""}" data-plan="${p.id}">
          ${p.months === 3 ? `<span class="badge">Mashhur</span>` : p.months === 12 ? `<span class="badge">Eng foydali</span>` : ""}
          <span class="radio"></span>
          <div><div class="name">${esc(p.name)}</div><div class="per">${money(Math.round(p.price / p.months))} / oy${save > 0 ? ` · ${money(save)} tejaysiz` : ""}</div></div>
          <div class="price">${money(p.price)}</div>
        </button>`;
        })
        .join("")}
      <button class="btn primary block mt" data-buy>To'lovga o'tish</button>

      <div class="card mt small">
        <b>Qanday ishlaydi?</b>
        <ol style="margin:6px 0 0;padding-left:18px;color:var(--muted)">
          <li>Rejani tanlab, ko'rsatilgan kartaga pul o'tkazasiz.</li>
          <li>To'lov chekini (skrinshot) botga yuborasiz.</li>
          <li>Admin tekshirib, obunangizni faollashtiradi — odatda 1 soat ichida.</li>
        </ol>
      </div>
      ${
        payments.length
          ? `<div class="section"><h3>To'lovlarim</h3></div><div class="card" style="padding:6px 14px">${payments
              .map((p) => {
                const [c, t] = PAY_STATUS[p.status] || ["", p.status];
                return `<div class="row" style="padding:8px 0;border-bottom:1px dashed var(--line)"><div class="grow small"><b>${esc(p.plan_name)}</b> · ${money(p.amount)}<div class="muted">${fmtDate(p.created_at)}</div></div><span class="chip ${c}">${t}</span></div>`;
              })
              .join("")}</div>`
          : ""
      }`;
  };

  function payBox(p) {
    if (p.status === "pending")
      return `<div class="card mt" style="border:2px solid var(--blue-l)"><b>🧾 Chekingiz tekshirilmoqda</b><p class="small muted" style="margin:4px 0 0">${esc(p.plan_name)} · ${money(p.amount)}. Tasdiqlangach, bot orqali xabar beramiz.</p></div>`;
    return `
      <div class="card mt" style="border:2px solid var(--gold)">
        <div class="row"><b class="grow">${esc(p.plan_name)} obuna</b><b>${money(p.amount)}</b></div>
        <p class="small muted" style="margin:10px 0 4px">1. Shu kartaga o'tkazing:</p>
        <div class="row"><span class="card-no grow">${esc(p.card_number)}</span><button class="btn ghost sm" data-copy="${esc(p.card_number.replace(/\s/g, ""))}">Nusxa</button></div>
        <div class="small">${esc(p.card_holder)}</div>
        <p class="small muted" style="margin:12px 0 6px">2. Chek rasmini botga yuboring:</p>
        <button class="btn gold block" data-receipt="${esc(p.bot_link || "")}">🧾 Chekni yuborish</button>
      </div>`;
  }

  el.addEventListener("click", async (e) => {
    const plan = e.target.closest("[data-plan]");
    if (plan) { sel = plan.dataset.plan; draw(); return; }
    const copy = e.target.closest("[data-copy]");
    if (copy) {
      try { await navigator.clipboard.writeText(copy.dataset.copy); toast("Karta raqami nusxalandi"); }
      catch { toast(copy.dataset.copy); }
      return;
    }
    const rc = e.target.closest("[data-receipt]");
    if (rc) {
      const link = rc.dataset.receipt;
      if (!link) return toast("Bot hali sozlanmagan", true);
      if (tg) tg.openTelegramLink(link);
      else window.open(link, "_blank");
      return;
    }
    if (e.target.closest("[data-buy]")) {
      e.target.disabled = true;
      try {
        const p = await api("/api/payments", { method: "POST", body: { plan: sel } });
        payments.forEach((x) => { if (x.status === "new") x.status = "cancelled"; });
        payments.unshift(p);
        draw();
        el.querySelector("[data-receipt]")?.scrollIntoView({ behavior: "smooth", block: "center" });
      } catch (err) {
        toast(err.message, true);
        e.target.disabled = false;
      }
    }
  });
  draw();
}
