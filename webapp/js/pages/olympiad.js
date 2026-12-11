import { api } from "../api.js";
import { bookPromo, countdownParts, esc, fmtDate, fmtDur, haptic, toast } from "../ui.js";
import { bindResult, confirmSheet, resultItems } from "./tests.js";

const pad = (n) => String(n).padStart(2, "0");
let skew = 0; // server va telefon soati farqi
const now = () => Date.now() + skew;
const syncClock = (o) => { if (o?.server_now) skew = Date.parse(o.server_now) - Date.now(); };

function countdown(ms) {
  const c = countdownParts(ms);
  return `<div class="countdown">
    ${c.d ? `<div><b>${c.d}</b><span>kun</span></div>` : ""}
    <div><b>${pad(c.h)}</b><span>soat</span></div>
    <div><b>${pad(c.m)}</b><span>daqiqa</span></div>
    <div><b>${pad(c.s)}</b><span>soniya</span></div>
  </div>`;
}

const STATUS = {
  upcoming: `<span class="chip gold">⏳ Kutilmoqda</span>`,
  active: `<span class="chip ok">🟢 Davom etmoqda</span>`,
  finished: `<span class="chip">🏁 Yakunlangan</span>`,
};

// ---------- Ro'yxat ----------

export async function renderList(el) {
  const list = await api("/api/olympiads");
  syncClock(list[0]);
  const order = { active: 0, upcoming: 1, finished: 2 };
  list.sort((a, b) => order[a.status] - order[b.status] || (a.status === "upcoming" ? Date.parse(a.start_at) - Date.parse(b.start_at) : 0));

  const draw = () => {
    el.innerHTML = `
      <h1 class="page-title">Olimpiada</h1>
      <p class="sub">Belgilangan vaqtda hamma bir xil savollarni yechadi. Savollar MEZON kitobidan. Eng yaxshilar reytingda!</p>
      ${window.APP.user.is_admin ? `<a class="btn ghost block" href="#/admin/olympiads" style="margin-bottom:12px">⚙️ Olimpiada yaratish (admin)</a>` : ""}
      ${
        list.length
          ? list
              .map(
                (o) => `
        <a class="oly ${o.status === "active" ? "active" : ""}" href="#/olympiad/${o.id}">
          <div class="row"><div class="grow">${STATUS[o.status]}</div><span class="small ${o.status === "active" ? "" : "muted"}">${o.questions} savol · ${o.duration_min} daq</span></div>
          <h3 style="margin-top:10px">${esc(o.title)}</h3>
          <div class="small muted">${fmtDate(o.start_at)}</div>
          ${o.status === "upcoming" ? countdown(Date.parse(o.start_at) - now()) : ""}
          ${o.status === "active" ? `<div class="small" style="margin-top:6px">Tugashiga: <b>${fmtDur((Date.parse(o.end_at) - now()) / 1000)}</b></div>` : ""}
          ${o.status === "finished" && o.my.submitted ? `<div class="small" style="margin-top:6px">Natijangiz: <b>${o.my.score}/${o.questions}</b></div>` : ""}
        </a>`
              )
              .join("")
          : `<div class="empty"><div class="big">🏆</div>Hozircha olimpiada e'lon qilinmagan.<br>E'lon chiqqanda bot orqali xabar beramiz.</div>
             <a class="btn primary block" href="#/tests">✏️ Hozircha testlarda mashq qiling</a>`
      }`;
  };
  draw();
  const t = list.some((o) => o.status !== "finished") ? setInterval(draw, 1000) : null;
  return () => clearInterval(t);
}

// ---------- Bitta olimpiada ----------

export async function renderOne(el, [id]) {
  let o = await api(`/api/olympiads/${id}`);
  syncClock(o);

  const draw = () => {
    const startIn = Date.parse(o.start_at) - now();
    const endIn = Date.parse(o.end_at) - now();
    if ((o.status === "upcoming" && startIn <= 0) || (o.status === "active" && endIn <= 0)) {
      clearInterval(t);
      return reload();
    }
    let action = "";
    if (o.status === "upcoming") {
      action = `<p class="center small muted">Boshlanishiga:</p>${countdown(startIn)}
        <p class="small muted center mt">Boshlanganda bot orqali xabar yuboramiz.</p>`;
    } else if (o.status === "active") {
      if (o.my.submitted) action = `<div class="empty"><div class="big">✅</div>Javoblaringiz qabul qilindi!<br>Natijalar <b>${fmtDate(o.end_at)}</b> da e'lon qilinadi.</div>`;
      else
        action = `<p class="center">Tugashiga: <b class="timer">${fmtDur(endIn / 1000)}</b></p>
          <button class="btn gold block" data-start>${o.my.joined ? "▶️ Davom etish" : "🚀 Boshlash"}</button>`;
    } else {
      action = o.my.submitted
        ? `<div class="center"><div style="font-size:40px">🏅</div><h2>${o.my.score} / ${o.questions}</h2><p class="muted small">Sizning natijangiz</p></div>
           <div class="btns mt"><a class="btn primary" href="#/olympiad/${o.id}/rating">📊 Reyting</a><button class="btn ghost" data-mine>🎬 Xatolarim</button></div>`
        : `<p class="center muted">Siz bu olimpiadada qatnashmagansiz.</p><a class="btn primary block" href="#/olympiad/${o.id}/rating">📊 Reytingni ko'rish</a>`;
    }
    el.innerHTML = `
      <div class="mt">${STATUS[o.status]}</div>
      <h1 class="page-title">${esc(o.title)}</h1>
      <div class="card">
        <dl class="kv">
          <dt>Boshlanish</dt><dd>${fmtDate(o.start_at)}</dd>
          <dt>Davomiyligi</dt><dd>${o.duration_min} daqiqa</dd>
          <dt>Savollar</dt><dd>${o.questions} ta (a, b, c, d)</dd>
        </dl>
        ${o.description ? `<p class="small" style="margin:12px 0 0;white-space:pre-line">${esc(o.description)}</p>` : ""}
      </div>
      <div class="card mt">${action}</div>
      <div class="card mt small">
        <b>Qoidalar</b>
        <ul style="margin:6px 0 0;padding-left:18px;color:var(--muted)">
          <li>Har bir ishtirokchi bir marta qatnashadi.</li>
          <li>Javoblar avtomatik saqlanadi; vaqt tugaganda ham hisobga olinadi.</li>
          <li>Reyting: ko'p to'g'ri javob, teng bo'lsa — tezroq yechgan oldinda.</li>
          <li>Video yechimlar olimpiada tugagach ochiladi.</li>
        </ul>
      </div>
      <div class="mt">${bookPromo("Olimpiadaga MEZON kitobi bilan tayyorlaning")}</div>`;
  };

  async function reload() {
    o = await api(`/api/olympiads/${id}`);
    syncClock(o);
    draw();
    clearInterval(t);
    if (o.status !== "finished") t = setInterval(draw, 1000);
  }

  el.addEventListener("click", async (e) => {
    if (e.target.closest("[data-start]")) {
      if (!o.my.joined) {
        const ok = await confirmSheet(`Olimpiada boshlanadi. Vaqt ${fmtDur((Date.parse(o.end_at) - now()) / 1000)} qoldi. Tayyormisiz?`, "Boshlash", "Keyinroq");
        if (!ok) return;
      }
      window.APP.go(`olympiad/${o.id}/take`);
    }
    if (e.target.closest("[data-mine]")) {
      const r = await api(`/api/attempts/${o.my.attempt_id}`);
      const wrong = r.items.filter((i) => !i.ok).length;
      el.innerHTML = `
        <h1 class="page-title">Natijam: ${r.score}/${r.total}</h1>
        <p class="sub">${esc(o.title)} · ⏱ ${fmtDur(r.duration_sec)}</p>
        <div class="btns">
          <button class="btn sm ${wrong ? "primary" : "ghost"}" data-filter="bad">Xatolar (${wrong})</button>
          <button class="btn sm ghost" data-filter="ok">To'g'ri (${r.score})</button>
          <button class="btn sm ${wrong ? "ghost" : "primary"}" data-filter="all">Hammasi</button>
        </div>
        <div id="items" class="mt">${resultItems(r.items, wrong ? "bad" : "all")}</div>
        <div class="mt2">${bookPromo()}</div>`;
      clearInterval(t);
      bindResult(el, r.items);
    }
  });

  let t = null;
  draw();
  if (o.status !== "finished") t = setInterval(draw, 1000);
  return () => clearInterval(t);
}

// ---------- Olimpiadani yechish ----------

export async function renderTake(el, [id]) {
  let o = await api(`/api/olympiads/${id}/start`, { method: "POST" }).catch((e) => {
    toast(e.message, true);
    window.APP.go(`olympiad/${id}`, true);
    return null;
  });
  if (!o) return;
  syncClock(o);
  const qs = o.paper.questions;
  const answers = { ...o.paper.answers };
  let cur = qs.findIndex((q) => !answers[q.id]);
  if (cur < 0) cur = 0;
  let done = false;
  qs.forEach((q) => { new Image().src = q.image; });

  let saveTimer;
  const save = () => {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => api(`/api/olympiads/${id}/save`, { method: "POST", body: { answers } }).catch(() => {}), 600);
  };

  function draw() {
    const q = qs[cur];
    const answered = Object.keys(answers).length;
    el.innerHTML = `
      <div class="row" style="padding-top:12px">
        <div class="grow"><span class="chip gold">🏆 ${esc(o.title)}</span></div>
        <span class="timer" id="tm"></span>
      </div>
      <div class="progress"><i style="width:${(answered / qs.length) * 100}%"></i></div>
      <div class="qnav">${qs.map((x, i) => `<button data-go="${i}" class="${i === cur ? "cur" : answers[x.id] ? "done" : ""}">${i + 1}</button>`).join("")}</div>
      <div class="qimg"><div class="qwrap"><img src="${q.image}" alt=""><span class="qno">${cur + 1}</span></div></div>
      <div class="opts">${["a", "b", "c", "d"].map((x) => `<button class="opt ${answers[q.id] === x ? "sel" : ""}" data-opt="${x}">${x}</button>`).join("")}</div>
      <div class="btns">
        <button class="btn ghost" data-prev ${cur === 0 ? "disabled" : ""}>‹ Oldingi</button>
        ${cur < qs.length - 1 ? `<button class="btn primary" data-next>Keyingi ›</button>` : `<button class="btn gold" data-finish>Topshirish ✓</button>`}
      </div>
      ${cur < qs.length - 1 ? `<button class="btn gold block mt" data-finish>Topshirish (${answered}/${qs.length})</button>` : ""}`;
    tick();
  }

  function tick() {
    const left = Date.parse(o.end_at) - now();
    const tm = el.querySelector("#tm");
    if (tm) {
      tm.textContent = "⏱ " + fmtDur(left / 1000);
      tm.classList.toggle("warn", left < 60000);
    }
    if (left <= 0 && !done) submit(true);
  }

  async function submit(auto = false) {
    if (done) return;
    if (!auto) {
      const left = qs.length - Object.keys(answers).length;
      const ok = await confirmSheet(left ? `${left} ta savol javobsiz. Topshirasizmi?` : "Javoblarni topshirasizmi? Keyin o'zgartirib bo'lmaydi.", "Topshirish", "Qaytish");
      if (!ok) return;
    }
    done = true;
    clearInterval(timer);
    try {
      await api(`/api/olympiads/${id}/submit`, { method: "POST", body: { answers } });
      haptic("success");
      toast(auto ? "Vaqt tugadi — javoblaringiz topshirildi" : "Javoblaringiz qabul qilindi!");
    } catch (e) {
      // vaqt tugagan bo'lsa ham saqlangan javoblar server tomonidan hisoblanadi
      toast(e.message, true);
    }
    window.APP.go(`olympiad/${id}`, true);
  }

  el.onclick = (e) => {
    const t = e.target.closest("button");
    if (!t || done) return;
    if (t.dataset.opt) {
      answers[qs[cur].id] = t.dataset.opt;
      haptic("light");
      save();
      draw();
      if (cur < qs.length - 1) setTimeout(() => { cur++; draw(); }, 280);
    } else if (t.dataset.go) { cur = +t.dataset.go; draw(); }
    else if ("prev" in t.dataset) { cur--; draw(); }
    else if ("next" in t.dataset) { cur++; draw(); }
    else if ("finish" in t.dataset) submit(false);
  };
  const timer = setInterval(tick, 1000);
  draw();
  return () => {
    clearInterval(timer);
    clearTimeout(saveTimer);
    if (!done) api(`/api/olympiads/${id}/save`, { method: "POST", body: { answers } }).catch(() => {});
  };
}

// ---------- Reyting ----------

export async function renderRating(el, [id]) {
  const { user } = window.APP;
  let region = "";
  const load = async () => {
    const r = await api(`/api/olympiads/${id}/leaderboard${region ? `?region=${encodeURIComponent(region)}` : ""}`);
    const medal = (k) => (k === 1 ? "🥇" : k === 2 ? "🥈" : k === 3 ? "🥉" : k);
    el.innerHTML = `
      <h1 class="page-title">Reyting</h1>
      <p class="sub">${esc(r.olympiad.title)} · ${r.total} ishtirokchi</p>
      <div class="btns">
        <button class="btn sm ${region ? "ghost" : "primary"}" data-region="">🇺🇿 Respublika</button>
        <button class="btn sm ${region ? "primary" : "ghost"}" data-region="${esc(user.region)}">📍 ${esc(user.region.replace(" viloyati", ""))}</button>
      </div>
      ${r.me ? `<div class="card mt row"><span class="medal">${medal(r.me.rank)}</span><div class="grow"><b>Sizning o'rningiz: ${r.me.rank}</b><div class="small muted">${r.me.score}/${r.me.total} · ${fmtDur(r.me.duration_sec)}</div></div></div>` : ""}
      <div class="card mt" style="padding:6px 10px">
        ${
          r.top.length
            ? `<table class="lb">${r.top
                .map(
                  (x) => `<tr class="${x.user_id === user.id ? "me" : ""}">
              <td class="rk">${x.rank <= 3 ? `<span class="medal">${medal(x.rank)}</span>` : x.rank}</td>
              <td>${esc(x.name)}<div class="small muted">${esc((x.region || "").replace(" viloyati", ""))}</div></td>
              <td class="sc">${x.score}/${x.total}<div class="small muted" style="font-weight:500">${fmtDur(x.duration_sec)}</div></td></tr>`
                )
                .join("")}</table>`
            : `<div class="empty">Bu hududdan ishtirokchi yo'q</div>`
        }
      </div>
      <div class="mt">${bookPromo("G'oliblar MEZON kitobi bilan tayyorlanadi")}</div>`;
  };
  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-region]");
    if (b) { region = b.dataset.region; load().catch((err) => toast(err.message, true)); }
  });
  await load();
}
