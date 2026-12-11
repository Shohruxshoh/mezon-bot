import { api } from "../api.js";
import { bookPromo, esc, fmtDur, haptic, scoreClass, sheet, toast } from "../ui.js";
import { limitBar, openVideo } from "./video.js";

// ---------- Boblar ro'yxati ----------

export async function renderList(el) {
  const chapters = await api("/api/chapters");
  const done = chapters.filter((c) => c.best !== null).length;
  const admin = window.APP.user.is_admin;
  const open = chapters.filter((c) => c.published).length;
  if (!chapters.length) {
    el.innerHTML = `
      <h1 class="page-title">Testlar</h1>
      <div class="empty mt">✏️<br>Testlar tez orada qo'shiladi</div>
      <div class="mt2">${bookPromo("Kitobning 25 bobida rasmli testlar bor")}</div>`;
    return;
  }
  el.innerHTML = `
    <h1 class="page-title">Testlar</h1>
    <p class="sub">MEZON kitobidagi rasmli testlar. Yechib bo'lgach, har bir savolning video yechimini ko'rasiz.</p>
    ${admin ? `<div class="card small" style="background:#eef4fb">⚙️ Admin: ${open} ta bob ochiq, ${chapters.length - open} ta yopiq (🔒 — faqat sizga ko'rinadi). <a href="#/admin/questions">Boshqarish ›</a></div>` : ""}
    <div class="card row mt" style="padding:12px 14px">
      <div class="grow"><b>${done} / ${chapters.length}</b> bob yechildi
        <div class="progress"><i style="width:${(done / chapters.length) * 100}%"></i></div>
      </div>
      <a class="btn ghost sm" href="#/videos">🎬 Videolar</a>
    </div>
    <a class="card row mt" href="#/rating" style="padding:12px 14px;text-decoration:none;color:inherit">
      <span class="medal">🏆</span>
      <div class="grow"><b>Reyting</b><div class="small muted">Eng ko'p to'g'ri javob topganlar</div></div>
      <span class="score-pill">›</span>
    </a>
    <div class="mt">
      ${chapters
        .map(
          (c) => `
        <a class="chapter" href="#/test/${c.num}">
          <div class="n">${c.published ? c.num : "🔒"}</div>
          <div class="t">${esc(c.title)}<small>${c.published ? "" : `${c.num}-bob · yopiq · `}${c.questions} ta savol${c.videos ? ` · 🎬 ${c.videos} ta video` : ""} · kitobda ${c.page}-bet</small></div>
          ${c.best !== null ? `<span class="score-pill ${scoreClass(c.best, c.questions)}">${c.best}/${c.questions}</span>` : `<span class="score-pill">›</span>`}
        </a>`
        )
        .join("")}
    </div>
    ${open < 25 && !admin ? `<div class="mt2">${bookPromo("Qolgan boblarning testlari — MEZON kitobida")}</div>` : ""}`;
}

// ---------- Test yechish ----------

export async function renderTake(el, [num]) {
  const data = await api(`/api/chapters/${num}/test`);
  const qs = data.questions;
  const key = `mezon_test_${num}`;
  const saved = JSON.parse(sessionStorage.getItem(key) || "null");
  const st = saved && saved.ids?.join() === qs.map((q) => q.id).join() ? saved : { ids: qs.map((q) => q.id), answers: {}, started: Date.now(), cur: 0 };
  st.token ||= data.token; // test boshlangan vaqt (server imzolagan) — davom ettirganda ham birinchisi qoladi
  const save = () => sessionStorage.setItem(key, JSON.stringify(st));
  save();
  qs.forEach((q) => { new Image().src = q.image; });

  function draw() {
    const q = qs[st.cur];
    const answered = Object.keys(st.answers).length;
    el.innerHTML = `
      <div class="row" style="padding-top:12px">
        <div class="grow"><span class="chip">${data.chapter.num}-bob</span></div>
        <span class="timer muted small">⏱ <span id="tm">0:00</span></span>
      </div>
      <h2 style="margin-top:8px;font-size:16px">${esc(data.chapter.title)}</h2>
      <div class="progress"><i style="width:${(answered / qs.length) * 100}%"></i></div>
      <div class="qnav">${qs
        .map((x, i) => `<button data-go="${i}" class="${i === st.cur ? "cur" : st.answers[x.id] ? "done" : ""}">${i + 1}</button>`)
        .join("")}</div>
      <div class="qimg"><div class="qwrap"><img src="${q.image}" alt="${q.num}-savol"><span class="qno">${st.cur + 1}</span></div></div>
      <div class="opts">${["a", "b", "c", "d"]
        .map((o) => `<button class="opt ${st.answers[q.id] === o ? "sel" : ""}" data-opt="${o}">${o}</button>`)
        .join("")}</div>
      <div class="btns">
        <button class="btn ghost" data-prev ${st.cur === 0 ? "disabled" : ""}>‹ Oldingi</button>
        ${st.cur < qs.length - 1 ? `<button class="btn primary" data-next>Keyingi ›</button>` : `<button class="btn gold" data-finish>Yakunlash ✓</button>`}
      </div>
      ${st.cur < qs.length - 1 && answered === qs.length ? `<button class="btn gold block mt" data-finish>Yakunlash ✓</button>` : ""}
      <p class="small muted center mt">To'g'ri javob harfini tanlang. Kalkulyatordan foydalanmang 🙂</p>`;
    tick();
  }

  const tick = () => {
    const t = el.querySelector("#tm");
    if (t) t.textContent = fmtDur((Date.now() - st.started) / 1000);
  };
  const timer = setInterval(tick, 1000);

  async function finish() {
    const left = qs.length - Object.keys(st.answers).length;
    if (left > 0) {
      const ok = await confirmSheet(`${left} ta savolga javob bermadingiz. Baribir yakunlaysizmi?`, "Ha, yakunlash", "Davom etish");
      if (!ok) return;
    }
    el.querySelectorAll("[data-finish]").forEach((b) => (b.disabled = true));
    try {
      const r = await api(`/api/chapters/${num}/submit`, {
        method: "POST",
        body: { answers: st.answers, token: st.token },
      });
      sessionStorage.removeItem(key);
      sessionStorage.setItem(`mezon_result_${r.id}`, JSON.stringify(r));
      haptic("success");
      window.APP.go(`result/${r.id}`, true);
    } catch (e) {
      toast(e.message, true);
      el.querySelectorAll("[data-finish]").forEach((b) => (b.disabled = false));
    }
  }

  el.onclick = (e) => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.dataset.opt) {
      st.answers[qs[st.cur].id] = t.dataset.opt;
      haptic("light");
      save();
      draw();
      if (st.cur < qs.length - 1) setTimeout(() => { st.cur++; save(); draw(); }, 280);
    } else if (t.dataset.go) { st.cur = +t.dataset.go; save(); draw(); }
    else if ("prev" in t.dataset) { st.cur--; save(); draw(); }
    else if ("next" in t.dataset) { st.cur++; save(); draw(); }
    else if ("finish" in t.dataset) finish();
  };
  draw();
  return () => { clearInterval(timer); el.onclick = null; };
}

export function confirmSheet(text, yes, no) {
  return new Promise((resolve) => {
    let answered = false;
    const { el, close } = sheet(
      `<p style="font-size:16px;font-weight:600;text-align:center;margin:6px 0 16px">${esc(text)}</p>
       <div class="btns"><button class="btn ghost" data-no>${esc(no)}</button><button class="btn primary" data-yes>${esc(yes)}</button></div>`,
      { onClose: () => !answered && resolve(false) }
    );
    el.querySelector("[data-yes]").onclick = () => { answered = true; close(); resolve(true); };
    el.querySelector("[data-no]").onclick = () => { answered = true; close(); resolve(false); };
  });
}

// ---------- Natija ----------

const verdict = (score, total) => {
  const p = score / total;
  if (p >= 0.9) return ["Ajoyib! 🎉", "Keyingi bobga o'tishingiz mumkin."];
  if (p >= 0.7) return ["Yaxshi natija! 👍", "Xato qilgan savollaringiz videosini ko'ring va o'sha bo'limlarni qayta o'qing."];
  return ["Mashq qilish kerak 💪", "Kitobdagi namunalarni qayta yeching va video yechimlarni ko'ring."];
};

export function resultItems(items, filter = "all") {
  const list = items.filter((i) => filter === "all" || (filter === "bad" ? !i.ok : i.ok));
  if (!list.length) return `<div class="empty">${filter === "bad" ? "Xato yo'q — barakalla! 🎉" : "Bu yerda hozircha hech narsa yo'q"}</div>`;
  return list
    .map(
      (i) => `
    <div class="ritem ${i.ok ? "ok" : "bad"}">
      <div class="head">
        <span class="mark">${i.ok ? "✓" : "✗"}</span>
        <div class="grow">${i.index}-savol <span class="muted">· ${i.chapter}-bob, ${i.num}</span></div>
        <span class="small">${i.your ? `Siz: <b>${i.your}</b>` : `<span class="muted">javobsiz</span>`}${i.ok ? "" : ` · To'g'ri: <b>${i.correct}</b>`}</span>
      </div>
      <div class="body">
        <details ${i.ok ? "" : "open"}><summary>Savolni ${i.ok ? "ko'rish" : "yashirish"}</summary><div class="qwrap"><img src="${i.image}" alt="" loading="lazy"><span class="qno">${i.index}</span></div></details>
        ${
          i.video_id
            ? `<button class="vbtn" data-video="${i.video_id}" data-title="${i.chapter}-bob, ${i.num}-savol"><span class="play">▶</span>Yechimni videoda ko'rish</button>`
            : `<div class="vbtn none">🎬 Video yechim tez orada qo'shiladi</div>`
        }
      </div>
    </div>`
    )
    .join("");
}

export function bindResult(el, items) {
  el.addEventListener("click", (e) => {
    const v = e.target.closest("[data-video]");
    if (v) openVideo(v.dataset.video, v.dataset.title);
    const f = e.target.closest("[data-filter]");
    if (f) {
      el.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("primary", b === f));
      el.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("ghost", b !== f));
      el.querySelector("#items").innerHTML = resultItems(items, f.dataset.filter);
    }
  });
  el.addEventListener("toggle", (e) => {
    const s = e.target.querySelector?.("summary");
    if (s) s.textContent = e.target.open ? "Savolni yashirish" : "Savolni ko'rish";
  }, true);
}

export async function renderResult(el, [id]) {
  const cached = sessionStorage.getItem(`mezon_result_${id}`);
  const r = cached ? JSON.parse(cached) : await api(`/api/attempts/${id}`);
  // keyingi ochiq bob (yopiq boblarga havola bermaslik uchun)
  const next = r.chapter ? (await api("/api/chapters").catch(() => [])).find((c) => c.num > r.chapter && c.published) : null;
  const [title, tip] = verdict(r.score, r.total);
  const wrong = r.items.filter((i) => !i.ok).length;
  const pct = Math.round((r.score / r.total) * 100);
  const color = pct >= 90 ? "var(--ok)" : pct >= 60 ? "var(--gold-d)" : "var(--bad)";
  el.innerHTML = `
    <div class="result-hero mt">
      <div class="ring" style="--p:${pct};--c:${color}"><div><div><b>${r.score}/${r.total}</b><small>to'g'ri</small></div></div></div>
      <h2>${title}</h2>
      <p class="muted small" style="margin:4px 0 0">${tip}</p>
      <p class="small" style="margin:10px 0 0">${r.chapter ? `${r.chapter}-bob · ` : ""}⏱ ${fmtDur(r.duration_sec)}</p>
    </div>

    ${window.APP.video.paid ? `<div class="card mt">${limitBar(window.APP.video)}</div>` : ""}

    <div class="btns mt">
      <button class="btn sm ${wrong ? "primary" : "ghost"}" data-filter="bad">Xatolar (${wrong})</button>
      <button class="btn sm ghost" data-filter="ok">To'g'ri (${r.score})</button>
      <button class="btn sm ${wrong ? "ghost" : "primary"}" data-filter="all">Hammasi</button>
    </div>
    <div id="items" class="mt">${resultItems(r.items, wrong ? "bad" : "all")}</div>

    <div class="mt2">${bookPromo(r.chapter ? `Bu savollar MEZON kitobining ${r.chapter}-bobidan` : undefined)}</div>
    <div class="btns mt">
      ${r.chapter ? `<a class="btn ghost" href="#/test/${r.chapter}">↻ Qayta yechish</a>` : ""}
      ${next ? `<a class="btn primary" href="#/test/${next.num}">${next.num}-bob ›</a>` : ""}
    </div>`;
  bindResult(el, r.items);
}

// ---------- Video yechimlar kutubxonasi ----------

export async function renderVideos(el) {
  const r = await api("/api/videos");
  window.APP.video = r.status;
  el.innerHTML = `
    <h1 class="page-title">Video yechimlar</h1>
    <p class="sub">Kitobdagi test savollarining bosqichma-bosqich video yechimlari. Bobning videolari uning testini yechgandan keyin ochiladi.</p>
    ${
      r.status.paid
        ? `<div class="card">${limitBar(r.status)}
      ${r.status.subscribed ? "" : `<a class="btn primary block mt" href="#/subscribe">💎 Cheklovsiz ko'rish — obuna</a>`}
    </div>`
        : ""
    }
    ${
      r.chapters.length
        ? r.chapters
            .map(
              (c) => `
      <div class="section"><h3>${c.unlocked ? "" : "🔒 "}${c.chapter}-bob. ${esc(c.title)}</h3></div>
      ${
        c.unlocked
          ? ""
          : `<a class="card row" href="#/test/${c.chapter}" style="text-decoration:none;color:inherit">
          <span class="medal">🔒</span>
          <div class="grow"><b>${c.count} ta video yechim</b><div class="small muted">Avval ${c.chapter}-bob testini yeching — natijadan keyin videolar ochiladi</div></div>
          <span class="btn primary sm">✏️ Testni yechish</span>
        </a>`
      }
      <div class="stack">${c.items
        .map(
          (i) => `
        <div class="card row" style="padding:10px">
          <img src="${i.image}" alt="" style="width:92px;height:64px;object-fit:cover;object-position:top;border-radius:8px;border:1px solid #eee" loading="lazy">
          <div class="grow"><b>${i.num}-savol</b><div class="small muted">${c.chapter}-bob testi</div></div>
          <button class="btn primary sm" data-video="${i.video_id}" data-title="${c.chapter}-bob, ${i.num}-savol">▶</button>
        </div>`
        )
        .join("")}</div>`
            )
            .join("")
        : `<div class="empty"><div class="big">🎬</div>Video yechimlar tez orada qo'shiladi.<br>Hozircha testlarni yechib turing!</div>
           <a class="btn primary block" href="#/tests">✏️ Testlarga o'tish</a>`
    }`;
  el.addEventListener("click", (e) => {
    const v = e.target.closest("[data-video]");
    if (v) openVideo(v.dataset.video, v.dataset.title);
  });
}


// ---------- Umumiy reyting ----------

export async function renderRating(el) {
  const { user } = window.APP;
  let region = "";
  const medal = (k) => (k === 1 ? "🥇" : k === 2 ? "🥈" : k === 3 ? "🥉" : k);
  const load = async () => {
    const r = await api(`/api/rating${region ? `?region=${encodeURIComponent(region)}` : ""}`);
    el.innerHTML = `
      <h1 class="page-title">Reyting</h1>
      <p class="sub">Ko'p to'g'ri javob topgan yuqorida, teng bo'lsa — tezroq yechgan. Har bobning birinchi urinishi hisoblanadi. ${r.total} ishtirokchi</p>
      <div class="btns">
        <button class="btn sm ${region ? "ghost" : "primary"}" data-region="">🇺🇿 Respublika</button>
        <button class="btn sm ${region ? "primary" : "ghost"}" data-region="${esc(user.region)}">📍 ${esc(user.region.replace(" viloyati", ""))}</button>
      </div>
      ${
        r.me
          ? `<div class="card mt row"><span class="medal">${medal(r.me.rank)}</span><div class="grow"><b>Sizning o'rningiz: ${r.me.rank}</b><div class="small muted">${r.me.score} ta to'g'ri · ${r.me.chapters} bob · ${fmtDur(r.me.duration_sec)}</div></div></div>`
          : `<div class="card mt small">Reytingga kirish uchun <a href="#/tests">testlarni yeching</a>.</div>`
      }
      <div class="card mt" style="padding:6px 10px">
        ${
          r.top.length
            ? `<table class="lb">${r.top
                .map(
                  (x) => `<tr class="${x.user_id === user.id ? "me" : ""}">
              <td class="rk">${x.rank <= 3 ? `<span class="medal">${medal(x.rank)}</span>` : x.rank}</td>
              <td>${esc(x.name)}<div class="small muted">${esc((x.region || "").replace(" viloyati", ""))} · ${x.chapters} bob</div></td>
              <td class="sc">${x.score} ta<div class="small muted" style="font-weight:500">${fmtDur(x.duration_sec)}</div></td></tr>`
                )
                .join("")}</table>`
            : `<div class="empty">Hali hech kim test yechmagan</div>`
        }
      </div>`;
  };
  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-region]");
    if (b) { region = b.dataset.region; load().catch((err) => toast(err.message, true)); }
  });
  await load();
}
