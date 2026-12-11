import { api } from "../api.js";
import { esc, money, sheet, toast } from "../ui.js";

export function limitBar(status) {
  if (!status.paid) return "";
  if (status.subscribed) return `<span class="chip gold">💎 Obuna faol — videolar cheklovsiz</span>`;
  const used = status.free_limit - status.free_left;
  return `
    <div class="small"><b>${status.free_left} / ${status.free_limit}</b> bepul video qoldi (shu oy)</div>
    <div class="limit mt" style="margin-top:6px">${Array.from({ length: status.free_limit }, (_, i) => `<i class="${i < used ? "used" : ""}"></i>`).join("")}</div>`;
}

export async function openVideo(videoId, title = "Video yechim") {
  const { close, el } = sheet(`<div class="loader"></div>`);
  try {
    const r = await api(`/api/videos/${videoId}/play`, { method: "POST" });
    window.APP.video = r.status;
    const st = r.status;
    el.innerHTML = `
      <div class="grab"></div>
      <h3 style="margin-bottom:10px">🎬 ${esc(title)}</h3>
      <video src="${r.url}" controls autoplay playsinline controlslist="nodownload" disablepictureinpicture oncontextmenu="return false"></video>
      <div class="mt">${!st.paid || st.subscribed ? "" : `<p class="small muted" style="margin:0">Bu oy yana <b>${st.free_left}</b> ta bepul video ko'rishingiz mumkin.</p>`}</div>
      <button class="btn ghost block mt" data-close>Yopish</button>`;
  } catch (e) {
    if (e.status === 402) {
      window.APP.video = e.data.status;
      el.innerHTML = subscribeOffer();
      return;
    }
    close();
    toast(e.message, true);
  }
}

export function subscribeOffer() {
  const { config } = window.APP;
  const cheapest = config.plans[0];
  return `
    <div class="grab"></div>
    <div class="center">
      <div style="font-size:46px">🎬</div>
      <h2>Bu oygi bepul videolar tugadi</h2>
      <p class="muted small">Har oy ${window.APP.video.free_limit} ta video bepul. Barcha savollarning video yechimlarini cheklovsiz ko'rish uchun obuna bo'ling.</p>
    </div>
    <a class="btn primary block mt" href="#/subscribe" data-close>💎 Obuna bo'lish · ${money(cheapest.price)} dan</a>
    <button class="btn ghost block mt" data-close>Keyinroq</button>`;
}
