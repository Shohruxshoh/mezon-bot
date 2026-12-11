import { api } from "../api.js";
import { contacts, esc, fmtDate, scoreClass } from "../ui.js";
import { limitBar } from "./video.js";

const ORDER_STATUS = { new: "Qabul qilindi", contacted: "Bog'lanildi", delivered: "Yetkazildi", cancelled: "Bekor qilindi" };

export async function render(el) {
  const { user, config } = window.APP;
  const [me, attempts, orders] = await Promise.all([
    api("/api/me"),
    user.registered ? api("/api/attempts") : [],
    api("/api/orders"),
  ]);
  Object.assign(window.APP, me);
  const u = me.user;
  el.innerHTML = `
    <h1 class="page-title">Profil</h1>
    <div class="card mt">
      ${
        u.registered
          ? `<div class="row"><div style="width:52px;height:52px;border-radius:50%;background:var(--gold);display:grid;place-items:center;font-weight:800;font-size:20px;color:var(--blue-d)">${esc(u.first_name[0])}${esc(u.last_name[0])}</div>
             <div class="grow"><b>${esc(u.first_name)} ${esc(u.last_name)}</b><div class="small muted">${esc(u.phone)} · ${esc(u.region)}</div></div>
             <a class="btn ghost sm" href="#/profile/edit">✏️</a></div>`
          : `<p style="margin:0 0 10px">Siz hali ro'yxatdan o'tmagansiz.</p><a class="btn primary block" href="#/profile/edit">Ro'yxatdan o'tish</a>`
      }
    </div>

    ${
      me.video.paid
        ? `<div class="section"><h2>Video obuna</h2><a href="#/subscribe">Batafsil ›</a></div>
    <div class="card">${limitBar(me.video)}
      ${me.video.subscribed ? (me.video.expires_at ? `<p class="small muted" style="margin:8px 0 0">${fmtDate(me.video.expires_at, false)} gacha</p>` : "") : `<a class="btn primary block mt" href="#/subscribe">💎 Obuna bo'lish</a>`}
    </div>`
        : ""
    }

    ${u.is_admin ? `<a class="banner mt" href="#/admin"><span class="ico">⚙️</span><div><b>Admin panel</b><span>Buyurtmalar, testlar, olimpiadalar</span></div><span class="arrow">›</span></a>` : ""}

    <div class="section"><h2>Test natijalarim</h2></div>
    ${
      attempts.length
        ? `<div class="stack">${attempts
            .slice(0, 15)
            .map(
              (a) => `<a class="chapter" href="#/result/${a.id}"><div class="n">${a.chapter}</div><div class="t">${esc(a.chapter_title)}<small>${fmtDate(a.finished_at)}</small></div><span class="score-pill ${scoreClass(a.score, a.total)}">${a.score}/${a.total}</span></a>`
            )
            .join("")}</div>`
        : `<div class="card empty" style="padding:20px">Hali test yechmadingiz.<br><a href="#/tests">Birinchi testni boshlang ›</a></div>`
    }

    <div class="section"><h2>Buyurtmalarim</h2></div>
    ${
      orders.length
        ? `<div class="card" style="padding:6px 14px">${orders
            .map((o) => `<div class="row" style="padding:9px 0;border-bottom:1px dashed var(--line)"><div class="grow small"><b>#${o.id}</b> · ${o.quantity} ta kitob<div class="muted">${fmtDate(o.created_at)}</div></div><span class="chip ${o.status === "delivered" ? "ok" : ""}">${ORDER_STATUS[o.status] || o.status}</span></div>`)
            .join("")}</div>`
        : `<a class="btn gold block" href="#/order">📚 Kitobni buyurtma qilish</a>`
    }

    <div class="card mt small center muted">
      ${contacts(config)}
      <div class="mt"><a href="/privacy" target="_blank" data-ext>Maxfiylik siyosati</a></div>
    </div>`;
}
