import { api, authedUrl, upload } from "../api.js";
import { esc, fmtDate, money, sheet, toast } from "../ui.js";
import { confirmSheet } from "./tests.js";

// "paid" belgili bo'limlar faqat obuna yoqilganda ko'rinadi (SUBSCRIPTIONS=1)
const TABS = [
  ["stats", "📊 Statistika"],
  ["orders", "📚 Buyurtmalar"],
  ["payments", "🧾 To'lovlar", "paid"],
  ["questions", "✏️ Testlar va video"],
  ["olympiads", "🏆 Olimpiadalar"],
  ["users", "👥 Foydalanuvchilar"],
  ["settings", "⚙️ Sozlamalar"],
];
const ORDER_ST = { new: "🆕 Yangi", contacted: "📞 Bog'lanildi", delivered: "✅ Yetkazildi", cancelled: "❌ Bekor" };
const PAY_ST = { new: "Chek kutilmoqda", pending: "Tekshirish kerak", approved: "Tasdiqlangan", rejected: "Rad etilgan", cancelled: "Bekor" };
const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;

export async function render(el, [tab = "stats"]) {
  if (!window.APP.user.is_admin) {
    el.innerHTML = `<div class="empty">Bu sahifa faqat admin uchun</div>`;
    return;
  }
  const paid = window.APP.config.subscriptions;
  const tabs = TABS.filter(([, , need]) => !need || paid);
  if (!tabs.some(([k]) => k === tab)) tab = "stats";
  el.innerHTML = `
    <h1 class="page-title">Admin panel</h1>
    <div class="atabs">${tabs.map(([k, t]) => `<a href="#/admin/${k}" class="${k === tab ? "on" : ""}">${t}</a>`).join("")}</div>
    <div id="pane"><div class="loader"></div></div>`;
  const pane = el.querySelector("#pane");
  const fn = { stats, orders, payments, questions, olympiads, users, settings }[tab] || stats;
  return fn(pane);
}

// ---------- Statistika ----------

async function stats(el) {
  const s = await api("/api/admin/stats");
  const o = s.orders;
  el.innerHTML = `
    <div class="stats">
      <div class="stat"><b>${s.users}</b><span>foydalanuvchi (+${s.new_today} bugun)</span></div>
      <div class="stat"><b>${s.registered}</b><span>ro'yxatdan o'tgan</span></div>
      <div class="stat"><b>${o.new || 0}</b><span>yangi buyurtma (${s.orders_today} bugun)</span></div>
      <div class="stat"><b>${o.delivered || 0}</b><span>yetkazilgan</span></div>
      ${window.APP.config.subscriptions ? `<div class="stat"><b>${s.payments_pending}</b><span>tekshiriladigan chek</span></div>
      <div class="stat"><b>${s.subs_active}</b><span>faol obunachi</span></div>` : ""}
      <div class="stat"><b>${s.attempts}</b><span>yechilgan test</span></div>
      <div class="stat"><b>${s.video_views_month}</b><span>video ko'rish (shu oy)</span></div>
      <div class="stat"><b>${s.videos} / ${s.questions}</b><span>savolga video yuklangan</span></div>
    </div>
    <div class="section"><h3>Viloyatlar</h3></div>
    <div class="card" style="padding:6px 14px">${s.regions
      .map((r) => `<div class="row small" style="padding:6px 0;border-bottom:1px dashed var(--line)"><span class="grow">${esc(r.region)}</span><b>${r.count}</b></div>`)
      .join("") || `<p class="muted small">Hali ma'lumot yo'q</p>`}</div>
    <div class="section"><h3>Hammaga xabar yuborish</h3></div>
    <div class="card">
      <textarea class="input" id="bc" rows="3" placeholder="Masalan: Yangi videolar qo'shildi!"></textarea>
      <button class="btn primary block mt" data-bc>Yuborish</button>
    </div>`;
  el.querySelector("[data-bc]").onclick = async () => {
    const text = el.querySelector("#bc").value.trim();
    if (!text) return;
    if (!(await confirmSheet(`${s.users} ta foydalanuvchiga yuborilsinmi?`, "Yuborish", "Bekor"))) return;
    const r = await api("/api/admin/broadcast", { method: "POST", body: { text } });
    toast(`${r.queued} ta foydalanuvchiga yuborilmoqda`);
    el.querySelector("#bc").value = "";
  };
}

// ---------- Buyurtmalar ----------

async function orders(el) {
  let filter = "new";
  const load = async () => {
    const list = await api(`/api/admin/orders${filter ? `?status=${filter}` : ""}`);
    el.innerHTML = `
      <div class="btns">${[["new", "Yangi"], ["contacted", "Bog'lanildi"], ["delivered", "Yetkazildi"], ["", "Hammasi"]]
        .map(([k, t]) => `<button class="btn sm ${k === filter ? "primary" : "ghost"}" data-f="${k}">${t}</button>`)
        .join("")}</div>
      <div class="stack mt">${
        list
          .map(
            (o) => `
        <div class="card">
          <div class="row"><b class="grow">#${o.id} · ${esc(o.name)}</b><span class="chip">${ORDER_ST[o.status]}</span></div>
          <dl class="kv mt" style="margin-top:8px">
            <dt>Telefon</dt><dd><a href="tel:${esc(o.phone.replace(/\s/g, ""))}">${esc(o.phone)}</a></dd>
            <dt>Viloyat</dt><dd>${esc(o.region)}</dd>
            <dt>Soni</dt><dd>${o.quantity} ta</dd>
            <dt>Vaqt</dt><dd>${fmtDate(o.created_at)} · ${o.source === "bot" ? "bot" : "web app"}</dd>
            ${o.comment ? `<dt>Izoh</dt><dd>${esc(o.comment)}</dd>` : ""}
          </dl>
          <div class="btns mt">${Object.entries(ORDER_ST)
            .filter(([k]) => k !== o.status && k !== "new")
            .map(([k, t]) => `<button class="btn sm ghost" data-st="${k}" data-id="${o.id}">${t}</button>`)
            .join("")}</div>
        </div>`
          )
          .join("") || `<div class="empty">Buyurtma yo'q</div>`
      }</div>`;
  };
  el.addEventListener("click", async (e) => {
    const f = e.target.closest("[data-f]");
    if (f) { filter = f.dataset.f; return load(); }
    const b = e.target.closest("[data-st]");
    if (b) {
      await api(`/api/admin/orders/${b.dataset.id}`, { method: "PATCH", body: { status: b.dataset.st } });
      toast("Saqlandi");
      load();
    }
  });
  await load();
}

// ---------- To'lovlar ----------

async function payments(el) {
  let filter = "pending";
  const load = async () => {
    const list = await api(`/api/admin/payments?status=${filter}`);
    el.innerHTML = `
      <div class="btns">${[["pending", "Tekshirish"], ["new", "Chek yo'q"], ["approved", "Tasdiqlangan"], ["rejected", "Rad etilgan"]]
        .map(([k, t]) => `<button class="btn sm ${k === filter ? "primary" : "ghost"}" data-f="${k}">${t}</button>`)
        .join("")}</div>
      <p class="small muted">Cheklar admin guruhiga ham keladi — u yerdan ham tasdiqlash mumkin.</p>
      <div class="stack">${
        list
          .map(
            (p) => `
        <div class="card">
          <div class="row"><b class="grow">#${p.id} · ${esc(p.user)}</b><span class="chip">${PAY_ST[p.status]}</span></div>
          <div class="small muted">${esc(p.phone)} ${p.username ? "· @" + esc(p.username) : ""} · ${fmtDate(p.created_at)}</div>
          <div class="mt"><b>${p.plan === "12m" ? "Yillik" : p.plan === "3m" ? "3 oylik" : "1 oylik"}</b> · ${money(p.amount)}</div>
          <div class="btns mt">
            ${p.has_receipt ? `<button class="btn sm ghost" data-rc="${p.id}">🧾 Chek</button>` : ""}
            ${p.status === "pending" || p.status === "new" ? `<button class="btn sm primary" data-ok="${p.id}">✅ Tasdiqlash</button><button class="btn sm danger" data-no="${p.id}">❌</button>` : ""}
          </div>
        </div>`
          )
          .join("") || `<div class="empty">Ro'yxat bo'sh</div>`
      }</div>`;
  };
  el.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.dataset.f !== undefined) { filter = t.dataset.f; return load(); }
    if (t.dataset.rc) {
      const { el: s } = sheet(`<div class="loader"></div>`);
      const url = await authedUrl(`/api/admin/payments/${t.dataset.rc}/receipt`);
      s.innerHTML = url ? `<img src="${url}" style="border-radius:10px"><button class="btn ghost block mt" data-close>Yopish</button>` : `<div class="empty">Chekni yuklab bo'lmadi</div>`;
    }
    const id = t.dataset.ok || t.dataset.no;
    if (id) {
      try {
        await api(`/api/admin/payments/${id}/decide`, { method: "POST", body: { approve: !!t.dataset.ok } });
        toast(t.dataset.ok ? "Obuna faollashtirildi" : "Rad etildi");
        load();
      } catch (err) { toast(err.message, true); }
    }
  });
  await load();
}

// ---------- Savollar va videolar ----------

async function questions(el) {
  let num = +(sessionStorage.getItem("adm_ch") || 1);
  const load = async () => {
    sessionStorage.setItem("adm_ch", num);
    const [r, chs] = await Promise.all([api(`/api/admin/chapters/${num}/questions`), api("/api/admin/chapters")]);
    const pub = r.chapter.published;
    const openCount = chs.filter((c) => c.published).length;
    el.innerHTML = `
      <p class="small muted" style="margin-top:0">Foydalanuvchilar faqat siz ochgan variantlarni ko'radi. Hozir <b>${openCount}</b> ta variant ochiq. Variantni bosib tanlang:</p>
      <div class="chgrid">${chs
        .map((c) => `<button class="${c.published ? "pub" : ""} ${c.num === num ? "cur" : ""}" data-ch="${c.num}" title="${esc(c.title)}">${c.num}${c.videos ? `<small>🎬${c.videos}</small>` : ""}</button>`)
        .join("")}</div>
      <div class="small muted" style="margin:6px 0 12px">🟩 ochiq · ⬜ yopiq · 🎬 videolar soni</div>
      <div class="card pubcard ${pub ? "on" : ""}">
        <div class="grow"><b>${num}-variant. ${esc(r.chapter.title)}</b>
          <div class="small">${pub ? "✅ Foydalanuvchilarga ochiq" : "🔒 Yopiq — faqat adminga ko'rinadi"}</div></div>
        <button class="btn sm ${pub ? "ghost" : "primary"}" data-pub="${pub ? 0 : 1}">${pub ? "Yopish" : "Ochish"}</button>
      </div>
      <p class="small muted">Har savolga MP4 video yuklang; to'g'ri javobni tekshiring.</p>
      <div class="stack">${r.questions
        .map(
          (q) => `
        <div class="card aq" data-q="${q.id}">
          <div class="row"><b class="grow">${q.num}-savol</b>
            <div class="ansel">${["a", "b", "c", "d"].map((a) => `<button class="${a === q.answer ? "on" : ""}" data-ans="${a}">${a}</button>`).join("")}</div>
          </div>
          <div class="qwrap"><img src="${q.image}" alt="" loading="lazy" style="border-radius:8px;border:1px solid #eee"><span class="qno">${q.num}</span></div>
          <div class="row">
            <div class="grow small">${q.video ? `🎬 Video bor · ${mb(q.video.size)}${q.video.optimized ? "" : ` · <span class="muted">⏳ siqilmoqda</span>`}` : `<span class="muted">Video yo'q</span>`}</div>
            ${q.video ? `<button class="btn sm ghost" data-del>🗑</button>` : ""}
            <label class="btn sm ${q.video ? "ghost" : "primary"} filebtn">${q.video ? "Almashtirish" : "⬆ Video yuklash"}<input type="file" accept="video/mp4,video/*" data-up></label>
          </div>
          <div class="upbar" hidden><i></i></div>
          <label class="small" style="color:var(--blue-m);cursor:pointer">Rasmni almashtirish<input type="file" accept="image/*" data-img hidden></label>
        </div>`
        )
        .join("")}</div>`;
  };
  el.addEventListener("click", async (e) => {
    const ch = e.target.closest("[data-ch]");
    if (ch) { num = +ch.dataset.ch; return load(); }
    const pb = e.target.closest("[data-pub]");
    if (pb) {
      const published = pb.dataset.pub === "1";
      await api(`/api/admin/chapters/${num}`, { method: "PATCH", body: { published } });
      toast(published ? `${num}-variant ochildi` : `${num}-variant yopildi`);
      return load();
    }
    const card = e.target.closest("[data-q]");
    if (!card) return;
    const qid = card.dataset.q;
    const ans = e.target.closest("[data-ans]");
    if (ans) {
      await api(`/api/admin/questions/${qid}`, { method: "PATCH", body: { answer: ans.dataset.ans } });
      card.querySelectorAll("[data-ans]").forEach((b) => b.classList.toggle("on", b === ans));
      toast("Javob saqlandi");
    }
    if (e.target.closest("[data-del]") && (await confirmSheet("Video o'chirilsinmi?", "O'chirish", "Bekor"))) {
      await api(`/api/admin/questions/${qid}/video`, { method: "DELETE" });
      load();
    }
  });
  el.addEventListener("change", async (e) => {
    const card = e.target.closest("[data-q]");
    const file = e.target.files?.[0];
    if (!card || !file) return;
    const qid = card.dataset.q;
    const bar = card.querySelector(".upbar");
    bar.hidden = false;
    try {
      if (e.target.matches("[data-up]")) {
        await upload(`/api/admin/questions/${qid}/video`, file, (p) => (bar.firstElementChild.style.width = `${p * 100}%`));
        toast("Video yuklandi");
      } else if (e.target.matches("[data-img]")) {
        await upload(`/api/admin/questions/${qid}/image`, file, (p) => (bar.firstElementChild.style.width = `${p * 100}%`));
        toast("Rasm almashtirildi");
      }
      load();
    } catch (err) {
      toast(err.message, true);
      bar.hidden = true;
    }
  });
  await load();
}

// ---------- Olimpiadalar ----------

async function olympiads(el) {
  const load = async () => {
    const [list, chs] = await Promise.all([api("/api/admin/olympiads"), api("/api/admin/chapters")]);
    const tomorrow = new Date(Date.now() + 86400000);
    const def = `${tomorrow.toISOString().slice(0, 10)}T10:00`;
    el.innerHTML = `
      <details class="card" ${list.length ? "" : "open"}>
        <summary style="font-weight:700;color:var(--blue-d);cursor:pointer">➕ Yangi olimpiada</summary>
        <form class="mt" id="of">
          <label class="field"><span>Nomi</span><input class="input" name="title" required placeholder="MEZON olimpiadasi — 1-bosqich"></label>
          <label class="field"><span>Tavsif (ixtiyoriy)</span><textarea class="input" name="description" rows="2" placeholder="Sovrinlar, shartlar..."></textarea></label>
          <div class="row">
            <label class="field grow"><span>Boshlanishi (Toshkent)</span><input class="input" type="datetime-local" name="start_local" value="${def}" required></label>
            <label class="field" style="width:110px"><span>Daqiqa</span><input class="input" type="number" name="duration_min" value="60" min="5" max="600"></label>
          </div>
          <label class="field"><span>Savollar soni</span><input class="input" type="number" name="count" value="20" min="1" max="100"></label>
          <div class="field"><span>Qaysi variantlardan (bo'sh = hammasidan)</span>
            <div class="btns" style="gap:6px">${chs.map((c) => `<label class="chip" style="cursor:pointer"><input type="checkbox" name="ch" value="${c.num}" style="margin:0"> ${c.num}</label>`).join("")}</div>
          </div>
          <label class="row small" style="margin-bottom:14px"><input type="checkbox" name="announce" checked> Barcha foydalanuvchilarga bot orqali e'lon qilish</label>
          <button class="btn primary block">Yaratish</button>
        </form>
      </details>
      <div class="stack mt">${
        list
          .map(
            (o) => `
        <div class="card">
          <div class="row"><b class="grow">${esc(o.title)}</b><span class="chip">${{ upcoming: "Kutilmoqda", active: "Faol", finished: "Tugagan" }[o.status]}</span></div>
          <div class="small muted">${fmtDate(o.start_at)} · ${o.duration_min} daq · ${o.questions} savol · ${o.participants} ishtirokchi</div>
          <div class="btns mt">
            <button class="btn sm ghost" data-res="${o.id}">📊 Natijalar</button>
            ${o.status === "upcoming" ? `<button class="btn sm danger" data-del="${o.id}">O'chirish</button>` : ""}
          </div>
        </div>`
          )
          .join("") || `<div class="empty">Hali olimpiada yo'q</div>`
      }</div>`;
    el.querySelector("#of").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      const body = {
        title: f.title.value.trim(),
        description: f.description.value.trim() || null,
        start_local: f.start_local.value,
        duration_min: +f.duration_min.value,
        count: +f.count.value,
        chapters: [...f.querySelectorAll("[name=ch]:checked")].map((c) => +c.value),
        announce: f.announce.checked,
      };
      try {
        const r = await api("/api/admin/olympiads", { method: "POST", body });
        toast(`Olimpiada yaratildi (${r.questions} savol)`);
        load();
      } catch (err) { toast(err.message, true); }
    };
  };
  el.addEventListener("click", async (e) => {
    const d = e.target.closest("[data-del]");
    if (d && (await confirmSheet("Olimpiada o'chirilsinmi?", "O'chirish", "Bekor"))) {
      await api(`/api/admin/olympiads/${d.dataset.del}`, { method: "DELETE" });
      load();
    }
    const r = e.target.closest("[data-res]");
    if (r) {
      const rows = await api(`/api/admin/olympiads/${r.dataset.res}/results`);
      sheet(`<h3>Natijalar (${rows.length})</h3>
        <table class="lb mt">${rows.map((x) => `<tr><td class="rk">${x.rank}</td><td>${esc(x.name)}<div class="small muted">${esc(x.phone)} · ${esc(x.region || "")}</div></td><td class="sc">${x.score}/${x.total}</td></tr>`).join("") || "<tr><td>Ishtirokchi yo'q</td></tr>"}</table>
        <button class="btn ghost block mt" data-close>Yopish</button>`);
    }
  });
  await load();
}

// ---------- Foydalanuvchilar ----------

async function users(el) {
  el.innerHTML = `
    <input class="input" id="uq" placeholder="Ism, telefon, @username yoki Telegram ID">
    <div id="ul" class="stack mt"></div>`;
  const list = el.querySelector("#ul");
  const load = async () => {
    const rows = await api(`/api/admin/users?q=${encodeURIComponent(el.querySelector("#uq").value.trim())}`);
    list.innerHTML = rows
      .map(
        (u) => `
      <div class="card">
        <div class="row"><b class="grow">${esc(u.name || "—")}</b>${u.sub_until ? `<span class="chip gold">💎 ${fmtDate(u.sub_until, false)}</span>` : ""}</div>
        <div class="small muted">${esc(u.phone)} · ${esc(u.region || "")} ${u.username ? "· @" + esc(u.username) : ""} · ID ${u.tg_id}</div>
        ${window.APP.config.subscriptions ? `<div class="btns mt"><button class="btn sm ghost" data-grant="${u.id}" data-name="${esc(u.name)}">💎 Obuna berish</button></div>` : ""}
      </div>`
      )
      .join("") || `<div class="empty">Topilmadi</div>`;
  };
  let t;
  el.querySelector("#uq").oninput = () => { clearTimeout(t); t = setTimeout(load, 350); };
  el.addEventListener("click", (e) => {
    const g = e.target.closest("[data-grant]");
    if (!g) return;
    const { el: s, close } = sheet(`
      <h3>${esc(g.dataset.name)} — obuna berish</h3>
      <p class="small muted">To'lovsiz qo'lda obuna (masalan, sovg'a yoki naqd to'lov uchun).</p>
      <div class="btns">${window.APP.config.plans.map((p) => `<button class="btn primary" data-plan="${p.id}">${esc(p.name)}</button>`).join("")}</div>
      <button class="btn ghost block mt" data-close>Bekor</button>`);
    s.addEventListener("click", async (ev) => {
      const p = ev.target.closest("[data-plan]");
      if (!p) return;
      const r = await api("/api/admin/subscriptions", { method: "POST", body: { user_id: +g.dataset.grant, plan: p.dataset.plan } });
      toast(`Obuna ${fmtDate(r.expires_at, false)} gacha`);
      close();
      load();
    });
  });
  await load();
}

// ---------- Sozlamalar ----------

async function settings(el) {
  const s = await api("/api/admin/settings");
  const paid = window.APP.config.subscriptions;
  const F = [
    ["book_price", "Kitob narxi (so'm)"],
    ...(paid
      ? [
          ["free_videos_per_month", "Oyiga bepul videolar soni"],
          ["price_1m", "Obuna: 1 oylik (so'm)"],
          ["price_3m", "Obuna: 3 oylik (so'm)"],
          ["price_12m", "Obuna: yillik (so'm)"],
          ["card_number", "To'lov kartasi raqami"],
          ["card_holder", "Karta egasi"],
        ]
      : []),
    ["contact_telegram", "Telegram kanal"],
    ["contact_phone", "Telefon (aloqa)"],
    ["instagram", "Instagram"],
  ];
  el.innerHTML = `
    <form class="card">
      ${F.map(([k, t]) => `<label class="field"><span>${t}</span><input class="input" name="${k}" value="${esc(s[k])}"></label>`).join("")}
      <label class="field"><span>Kanal va Instagram obunasi majburiy</span>
        <select class="input" name="require_follow">
          <option value="1" ${s.require_follow === "1" ? "selected" : ""}>Ha — obuna bo'lmagan foydalana olmaydi</option>
          <option value="0" ${s.require_follow !== "1" ? "selected" : ""}>Yo'q</option>
        </select>
        <small data-follow-status style="display:block;margin-top:6px;font-weight:600"></small>
        <small class="muted" style="display:block;margin-top:6px">Bot Telegram kanalga admin qilib qo'shilgan bo'lishi kerak. Instagram obunasini tekshirib bo'lmaydi, faqat Instagram tugmasi bosilgani tekshiriladi.</small>
      </label>
      <button class="btn primary block">Saqlash</button>
    </form>`;
  const status = el.querySelector("[data-follow-status]");
  const loadStatus = async () => {
    status.textContent = "Tekshirilmoqda…";
    try {
      const r = await api("/api/admin/follow-status");
      status.textContent = (r.ok ? "✅ " : "⚠️ ") + r.text;
      status.style.color = r.ok ? "#1d8a4a" : "#c0392b";
    } catch (err) { status.textContent = err.message; }
  };
  loadStatus();
  el.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/admin/settings", { method: "PUT", body: Object.fromEntries(new FormData(e.target)) });
      await window.APP.refresh();
      loadStatus();
      toast("Saqlandi");
    } catch (err) { toast(err.message, true); }
  };
}
