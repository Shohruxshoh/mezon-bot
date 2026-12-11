import { contacts, esc, money, sheet } from "../ui.js";
import { enlargeButton } from "./video.js";

const TOC = [
  "Natural sonlar va ular ustida amallar", "Hisoblash amallariga doir misol va masalalar", "Taqqoslashlar",
  "Qoldiqli bo'lish", "Oddiy kasrlar", "Aralash kasrlar", "O'nli kasrlar", "Sonning qismi", "Ketma-ketliklar",
  "Tenglamalar", "Sonlarni yaxlitlash", "Kattaliklar va ularning o'lchov birliklari", "Foizlar va foizga doir masalalar",
  "Sonli va harfli ifodalar", "Harakatga doir masalalar", "Statistika, ehtimollik va kombinatorika elementlari",
  "To'g'ri chiziq, nur va kesma", "To'rtburchaklar va kvadrat: burchaklar, perimetr va yuza",
  "Uchburchaklar: turlari, perimetri va yuzi", "Murakkab shakllar: yuza va perimetrga doir masalalar",
  "To'g'ri burchakli parallelepiped va kub", "Koordinata nuri va koordinata burchagi", "Diagrammalar va grafiklar",
  "Ishga doir masalalar", "O'rta arifmetik, mediana, moda va kenglik",
];

const PAGES = [
  ["page-bil", "Bil: qoida va rasm"],
  ["page-namuna", "Yechilgan masalalar"],
  ["page-test", "Rasmli test"],
  ["page-pm", "PM darajasidagi masalalar"],
];

const VIDEOS = [
  ["kitob-ichida", "Kitob ichida nima bor?"],
  ["masala-1", "3 ta PM masala"],
  ["masala-2", "3 ta PM masala (2)"],
];

export async function render(el) {
  const { config } = window.APP;
  el.innerHTML = `
    <h1 class="page-title">MEZON kitobi</h1>
    <p class="sub">Matematika · 3, 4, 5-sinflar · A. Nasriddinov, M. Hamdamov</p>

    <div class="card">
      <div class="row" style="align-items:flex-start">
        <img src="/static/img/cover.jpg" alt="" style="width:108px;border-radius:4px 8px 8px 4px;box-shadow:-3px 4px 0 rgba(23,57,111,.2)">
        <div class="grow">
          <p style="margin:0 0 8px;font-size:14px">Prezident maktablari, Muhammad al-Xorazmiy va Mirzo Ulug'bek nomidagi ixtisoslashtirilgan maktablarning kirish imtihonlariga tayyorgarlik qo'llanmasi.</p>
          <div class="chip">25 bob</div> <div class="chip">416 bet</div> <div class="chip">A4</div>
          <div style="font-size:22px;font-weight:800;color:var(--blue-d);margin-top:8px">${money(config.book_price)}</div>
        </div>
      </div>
      <a class="btn gold block mt" href="#/order">📚 Buyurtma qilish</a>
    </div>

    <div class="section"><h2>Videoda ko'ring</h2></div>
    <div class="vgrid">
      ${VIDEOS.map(([f, t]) => `<div><div class="vthumb" data-v="${f}"><img src="/media/promo/${f}.jpg" alt=""></div><div class="cap">${t}</div></div>`).join("")}
    </div>

    <div class="section"><h2>Ichidan namunalar</h2></div>
    <div class="pages">
      ${PAGES.map(([f, t]) => `<img src="/static/img/${f}.jpg" alt="${esc(t)}" data-page="${f}">`).join("")}
    </div>

    <div class="section"><h2>Har bir bob tuzilishi</h2></div>
    <div class="card">
      <div class="feature"><div class="ico">💡</div><div><b>Bil va Namuna</b><span>Qoida, ta'rif, rasmli tushuntirish va bosqichma-bosqich yechilgan misollar</span></div></div>
      <div class="feature"><div class="ico">✍️</div><div><b>Mashq va «Sakkiz holat»</b><span>Mavzuning 8 ta asosiy holati, har biriga 2 tadan topshiriq</span></div></div>
      <div class="feature"><div class="ico">🧪</div><div><b>10 ta rasmli test</b><span>Imtihon formatida, a–d javob variantlari bilan</span></div></div>
      <div class="feature"><div class="ico">🎯</div><div><b>PM darajasidagi masalalar</b><span>Saralash imtihonidagi qiyin savollar darajasi</span></div></div>
      <div class="feature"><div class="ico">📊</div><div><b>Natijani tahlil qiling</b><span>Qaysi bo'limni takrorlash kerakligini ko'rsatadi</span></div></div>
    </div>

    <div class="section"><h2>Mundarija</h2></div>
    <div class="card">
      <ol class="toc">${TOC.map((t, i) => `<li><b>${i + 1}.</b>${esc(t)}</li>`).join("")}</ol>
    </div>

    <div class="mt2">
      <a class="btn gold block" href="#/order">📚 Kitobni buyurtma qilish</a>
      <p class="center small muted mt">${contacts(config)}</p>
    </div>`;

  el.querySelectorAll("[data-v]").forEach((t) =>
    t.addEventListener("click", () => {
      const { el: sh } = sheet(`<video src="/media/promo/${t.dataset.v}.mp4" controls autoplay playsinline controlslist="nodownload"></video>
             <a class="btn gold block mt" href="#/order" data-close>📚 Kitobni buyurtma qilish</a>`);
      enlargeButton(sh.querySelector("video"));
    })
  );
  el.querySelectorAll("[data-page]").forEach((img) =>
    img.addEventListener("click", () => sheet(`<img src="${img.src}" alt="" style="border-radius:8px"><button class="btn ghost block mt" data-close>Yopish</button>`))
  );
}
