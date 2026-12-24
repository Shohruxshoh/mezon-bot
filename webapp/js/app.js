import { api, tg } from "./api.js";
import { errorBox, loader, toast } from "./ui.js";
import * as home from "./pages/home.js";
import * as about from "./pages/about.js";
import * as register from "./pages/register.js";
import * as tests from "./pages/tests.js";
import * as olympiad from "./pages/olympiad.js";
import * as subscribe from "./pages/subscribe.js";
import * as order from "./pages/order.js";
import * as profile from "./pages/profile.js";
import * as admin from "./pages/admin.js";
import * as follow from "./pages/follow.js";

// [naqsh, sahifa funksiyasi, pastki menyudagi bo'lim, ro'yxatdan o'tish shartmi]
const routes = [
  [/^$/, home.render, "home", false],
  [/^about$/, about.render, "home", false],
  [/^order$/, order.render, "home", false],
  [/^tests$/, tests.renderList, "tests", true],
  [/^test\/(\d+)$/, tests.renderTake, null, true],
  [/^result\/(\d+)$/, tests.renderResult, "tests", true],
  [/^videos$/, tests.renderVideos, "tests", true],
  [/^rating$/, tests.renderRating, "tests", true],
  [/^olympiads$/, olympiad.renderList, "olympiads", true],
  [/^olympiad\/(\d+)$/, olympiad.renderOne, "olympiads", true],
  [/^olympiad\/(\d+)\/take$/, olympiad.renderTake, null, true],
  [/^olympiad\/(\d+)\/rating$/, olympiad.renderRating, "olympiads", true],
  [/^subscribe$/, subscribe.render, "profile", true],
  [/^profile$/, profile.render, "profile", false],
  [/^profile\/edit$/, register.render, "profile", false],
  [/^admin(?:\/(\w+))?$/, admin.render, null, false],
];

const el = document.getElementById("app");
let cleanup = null;
let booted = false;
let locked = null; // boshlangan test yo'li: tugamaguncha boshqa sahifaga o'tib bo'lmaydi

const currentPath = () => location.hash.replace(/^#\/?/, "").split("?")[0];
const lockedMsg = () => toast("Test tugamaguncha chiqib bo'lmaydi", true);

function lock(path) {
  locked = path;
  try {
    if (path) tg?.enableClosingConfirmation?.();  // ilovani yopishda Telegram ogohlantiradi
    else tg?.disableClosingConfirmation?.();
  } catch {}
}

function onHash() {
  if (!locked) return route();
  if (currentPath() === locked) return;
  history.pushState({ mezon: true }, "", "#/" + locked);  // brauzerning orqaga tugmasi: sahifa joyida qoladi
  lockedMsg();
}

function back() {
  if (window.APP.overlay) return window.APP.overlay();   // katta ekrandagi video
  const modal = document.querySelector(".modal");
  if (modal) return modal.click();                      // ochiq pastki oyna (video, rasm)
  if (locked) return lockedMsg();
  const path = currentPath();
  if (!path) return tg?.close();                       // bosh sahifa: ilovani yopamiz
  if (history.state?.mezon && !history.state.root) history.back();  // ilova ichidagi oldingi sahifa
  else go("", true);                                    // havola orqali ichki sahifadan ochilgan
}

window.APP = { user: null, video: null, config: null, refresh: loadMe, go, lock };

export function go(path, replace = false) {
  const h = "#/" + path.replace(/^#?\/?/, "");
  if (replace) history.replaceState(history.state, "", h);
  else location.hash = h;
  if (replace) route();
}

async function loadMe() {
  const me = await api("/api/me");
  Object.assign(window.APP, me);
  return me;
}

async function route() {
  if (typeof cleanup === "function") cleanup();
  cleanup = null;
  const path = currentPath();
  const match = routes.find(([re]) => re.test(path)) || routes[0];
  const [re, fn, tab, needReg] = match;
  const params = path.match(re)?.slice(1) || [];

  const gated = window.APP.follow && !window.APP.follow.ok;
  document.body.classList.toggle("no-tabs", tab === null || gated);
  document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("on", a.dataset.tab === tab));

  // ilova ichidagi har bir qadam belgilanadi: birinchisi "root", qolganlari — orqaga qaytsa bo'ladigan
  if (!history.state) history.replaceState({ mezon: true, root: !booted }, "", location.href);
  booted = true;
  // Orqaga tugmasi doim ko'rinadi: bosh sahifada u ilovani yopadi
  tg?.BackButton.show();

  // har sahifa yangi konteynerda: eski sahifaning hodisa tinglovchilari qolib ketmaydi
  const page = document.createElement("div");
  el.replaceChildren(page);
  window.scrollTo(0, 0);
  if (gated) {
    await follow.render(page, route);
    return;
  }
  if (needReg && !window.APP.user.registered) {
    cleanup = await register.render(page, [], path);
    return;
  }
  page.innerHTML = loader;
  try {
    cleanup = await fn(page, params);
  } catch (e) {
    console.error(e);
    // sessiya davomida kanaldan chiqib ketgan bo'lsa: obuna sahifasiga qaytaramiz
    if (e.status === 403 && /kanal/i.test(e.message) && window.APP.follow) {
      window.APP.follow.ok = false;
      return route();
    }
    page.innerHTML = errorBox(e);
  }
}

async function boot() {
  if (tg) {
    tg.ready();
    tg.expand();
    try {
      tg.setHeaderColor("#f2b632");
      tg.setBackgroundColor("#fff8ea");
      tg.disableVerticalSwipes?.();
    } catch {}
    tg.BackButton.onClick(back);
    // bot havolasi orqali ochilganda: t.me/bot?startapp=order
    const sp = tg.initDataUnsafe?.start_param;
    if (sp && !location.hash) location.hash = "#/" + sp.replace(/_/g, "/");
  }
  try {
    await loadMe();
  } catch (e) {
    let msg = e;
    if (e.status === 401) {
      // pastki klaviatura tugmasidan ochilganda Telegram initData bermaydi
      msg = tg && !tg.initData
        ? "Bu tugma eskirgan. Botga /start yozing yoki chap pastdagi MEZON tugmasi orqali oching"
        : tg ? e.message : "Ilovani Telegram'dagi MEZON boti orqali oching";
    }
    el.innerHTML = errorBox(msg, e.status !== 401);
    return;
  }
  // boshlangan test bor: ilova qayta ochilganda ham to'g'ri testga
  if (window.APP.active_test) history.replaceState(null, "", `#/test/${window.APP.active_test}`);
  window.addEventListener("hashchange", onHash);
  route();
}

boot();
