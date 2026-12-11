import { api } from "../api.js";
import { contacts, esc, fmtDate, money } from "../ui.js";

export function topbar(right = "") {
  return `<div class="topbar"><img src="/static/img/logo.svg" alt=""><span class="wordmark">MEZON</span><span class="sp"></span>${right}</div>`;
}

export async function render(el) {
  const { user, config, video } = window.APP;
  const hello = user.first_name ? `Salom, ${esc(user.first_name)}!` : "Xush kelibsiz!";
  el.innerHTML = `
    ${topbar(video.paid && video.subscribed ? `<span class="chip gold">💎 Obuna</span>` : "")}
    <p class="sub" style="margin:0 0 12px">${hello} Bugun nimani o'rganamiz?</p>

    <section class="hero">
      <div>
        <div class="kicker">Matematika · 3–5-sinf</div>
        <h1>MEZON</h1>
        <p>Prezident maktablari, al-Xorazmiy va Mirzo Ulug'bek maktablari imtihoniga tayyorgarlik kitobi</p>
        <div class="price">${money(config.book_price)}</div>
        <a class="btn primary mt" href="#/order" style="width:100%">📚 Buyurtma qilish</a>
      </div>
      <a href="#/about"><img class="cover" src="/static/img/cover.jpg" alt="MEZON kitobi muqovasi"></a>
    </section>

    <div id="oly-banner"></div>

    <div class="section"><h2>Bo'limlar</h2></div>
    <div class="tiles">
      <a class="tile" href="#/tests"><div class="ico">✏️</div><b>Testlar</b><span>Kitobdagi rasmli testlar</span></a>
      <a class="tile g" href="#/olympiads"><div class="ico">🏆</div><b>Olimpiada</b><span>Viloyat va respublika reytingi</span></a>
      <a class="tile g" href="#/videos"><div class="ico">🎬</div><b>Video yechimlar</b><span>${
        !video.paid ? "Har bir test savolining yechimi" : video.subscribed ? "Cheklovsiz" : `Oyiga ${video.free_limit} ta bepul`
      }</span></a>
      <a class="tile" href="#/about"><div class="ico">📖</div><b>Kitob haqida</b><span>Mundarija, namuna sahifalar</span></a>
    </div>

    <div class="section"><h2>Kitob nimasi bilan foydali?</h2></div>
    <div class="card">
      <div class="feature"><div class="ico">📐</div><div><b>Qoida → namuna → mashq</b><span>Har bir mavzu bosqichma-bosqich tushuntirilgan</span></div></div>
      <div class="feature"><div class="ico">🧩</div><div><b>Imtihon formatidagi testlar</b><span>Rasmli testlar va PM darajasidagi masalalar</span></div></div>
      <div class="feature"><div class="ico">✅</div><div><b>Barcha javoblar</b><span>Har bob oxirida — o'zingizni tekshirasiz</span></div></div>
      <a class="btn gold block mt" href="#/order">Kitobni buyurtma qilish</a>
    </div>

    <div class="card mt small center muted">
      ${contacts(config)}
    </div>`;

  if (user.registered) {
    api("/api/olympiads")
      .then((list) => {
        const o = list.find((x) => x.status === "active") || list.filter((x) => x.status === "upcoming").at(-1);
        if (!o) return;
        const box = el.querySelector("#oly-banner");
        if (!box) return;
        box.innerHTML = `
          <a class="banner mt" href="#/olympiad/${o.id}">
            <span class="ico">🏆</span>
            <div><b>${esc(o.title)}</b><span>${o.status === "active" ? "Hozir davom etmoqda — qatnashing!" : fmtDate(o.start_at)}</span></div>
            <span class="arrow">›</span>
          </a>`;
      })
      .catch(() => {});
  }
}
