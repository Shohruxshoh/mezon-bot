// Server bilan aloqa. Telegram ichida initData yuboriladi; brauzerda sinash uchun ?dev=ID
export const tg = window.Telegram?.WebApp;

const devId = new URLSearchParams(location.search).get("dev") || localStorage.getItem("mezon_dev");
if (devId) localStorage.setItem("mezon_dev", devId);

export class ApiError extends Error {
  constructor(status, data) {
    super(typeof data?.detail === "string" ? data.detail : "Xatolik yuz berdi");
    this.status = status;
    this.data = data;
  }
}

function headers(extra = {}) {
  const h = { ...extra };
  if (tg?.initData) h["X-Init-Data"] = tg.initData;
  else if (devId) h["X-Dev-User"] = devId;
  return h;
}

export async function api(path, { method = "GET", body, form } = {}) {
  const opts = { method, headers: headers(), keepalive: method === "POST" && !form && body === undefined };
  if (form) opts.body = form;
  else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new ApiError(0, { detail: "Internet aloqasini tekshiring" });
  }
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) {
    if (res.status === 422 && Array.isArray(data?.detail)) data.detail = "Ma'lumotlarni to'g'ri to'ldiring";
    throw new ApiError(res.status, data);
  }
  return data;
}

// Katta fayl yuklash (progress bilan)
export function upload(path, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    for (const [k, v] of Object.entries(headers())) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch {}
      xhr.status < 300 ? resolve(data) : reject(new ApiError(xhr.status, data));
    };
    xhr.onerror = () => reject(new ApiError(0, { detail: "Yuklashda xato" }));
    const fd = new FormData();
    fd.append("file", file);
    xhr.send(fd);
  });
}

export function authedUrl(path) {
  // <img> uchun admin chek rasmi: sarlavha yuborib bo'lmaydi, shuning uchun blob qilib olamiz
  return fetch(path, { headers: headers() }).then((r) => (r.ok ? r.blob() : null)).then((b) => (b ? URL.createObjectURL(b) : null));
}
