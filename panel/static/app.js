"use strict";
let me = null, tab = "home";
const $ = s => document.querySelector(s);

// All text goes through textContent / text nodes: user data is never parsed as HTML.
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) n[k] = v; else if (v !== false && v != null) n.setAttribute(k, v);
  }
  n.append(...kids.flat().filter(x => x != null && x !== false));
  return n;
}
const card = (title, ...kids) => el("section", { class: "card" }, el("h3", {}, title), ...kids);
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.className = "show";
  clearTimeout(t.timer); t.timer = setTimeout(() => t.className = "", 2800);
}
async function api(path, body) {
  const res = await fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-CSRF": me ? me.csrf : "" }
  });
  const data = await res.json();
  if (!res.ok) { if (res.status === 401 && me) { me = null; render(); } throw new Error(data.error); }
  return data;
}
async function act(path, body, ok = "انجام شد") {
  try { await api(path, body); toast(ok); await render(); } catch (e) { toast(e.message); }
}
// Shrinks the picture in the browser to a small JPEG, so uploads stay tiny.
async function smallImage(file) {
  if (!file || !file.size) return "";
  const bmp = await createImageBitmap(file);
  const k = Math.min(1, 256 / Math.max(bmp.width, bmp.height));
  const c = el("canvas", { width: Math.round(bmp.width * k), height: Math.round(bmp.height * k) });
  c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
  for (const q of [0.85, 0.65, 0.45]) { const url = c.toDataURL("image/jpeg", q); if (url.length <= 28000) return url; }
  throw new Error("تصویر خیلی سنگین است");
}
async function exportLogs() {
  try {
    const x = await api("admin/logs/export");
    el("a", { href: URL.createObjectURL(new Blob(["\ufeff" + x.csv], { type: "text/csv" })), download: "ott-logs.csv" }).click();
  } catch (e) { toast(e.message); }
}
// Two taps to confirm: the launcher's WebView has no confirm() dialog.
function danger(label, run) {
  const b = el("button", { class: "red" }, label);
  b.onclick = () => {
    if (b.dataset.armed) return run();
    b.dataset.armed = 1; b.textContent = "مطمئنی؟";
    setTimeout(() => { delete b.dataset.armed; b.textContent = label; }, 3000);
  };
  return b;
}
function form(fields, label, submit) {
  const inputs = fields.map(([name, placeholder, type = "text", options]) =>
    type === "select" ? el("select", { name }, options.map(([v, t]) => el("option", { value: v }, t)))
      : el("input", { name, placeholder, type, value: options ?? "" }));
  return el("form", { onsubmit: e => { e.preventDefault(); submit(Object.fromEntries(new FormData(e.target))); } },
    inputs, el("button", {}, label));
}
const STATUS = { pending: "در انتظار", sent: "ارسال‌شده به سرور", delivered: "تحویل شد", refunded: "برگشت خورد" };

function sectionForm(x, run) {
  const yesNo = (name, value, yes, no) => [name, "", "select", value ? [[1, yes], [0, no]] : [[0, no], [1, yes]]];
  return form([["name", "نام بخش (مثلاً Prison)", "text", x.name], ["icon", "آیکون (ایموجی)", "text", x.icon],
    ["description", "توضیح", "text", x.description], ["address", "IP:Port", "text", x.address],
    ["announcement", "پیام بخش", "text", x.announcement], ["position", "ترتیب نمایش", "number", x.position],
    yesNo("enabled", x.enabled ?? 1, "فعال", "غیرفعال"), yesNo("maintenance", x.maintenance, "در حال تعمیر", "بدون تعمیرات")],
    "ذخیره", v => run({ ...v, id: x.id, position: Number(v.position), enabled: Number(v.enabled), maintenance: Number(v.maintenance) }));
}
const date = at => new Date(at * 1000).toLocaleString("fa-IR");
let logQuery = "", logPage = 0;

async function home() {
  const [cfg, servers, sections] = await Promise.all([api("public/config"), api("public/servers"), api("public/sections")]);
  return [
    ...sections.map(x => card(`${x.icon} ${x.name}`, el("p", {}, x.description), x.announcement && el("p", {}, "📢 " + x.announcement),
      el("span", { class: "dot" + (x.online ? " up" : "") }),
      x.maintenance ? "در حال تعمیر" : x.online ? `آنلاین ${x.players}/${x.max}` : "آفلاین",
      el("div", {}, el("small", { dir: "ltr" }, x.address)))),
    card("📢 اطلاعیه", cfg.announcement || "اطلاعیه‌ای نیست", el("div", {}, el("small", {}, "نسخه " + cfg.mc_version))),
    ...servers.map(s => card(s.name, el("span", { class: "dot" + (s.online ? " up" : "") }),
      s.online ? `آنلاین ${s.players}/${s.max}` : "آفلاین", el("div", {}, el("small", { dir: "ltr" }, s.address))))
  ];
}
function auth() {
  const go = path => async d => { try { me = await api(path, d); tab = me.role === "admin" ? "a-dash" : "shop"; render(); } catch (e) { toast(e.message); } };
  return [
    card("ورود", form([["name", "نام کاربری"], ["password", "رمز", "password"], ["code", "کد دومرحله‌ای (فقط مدیر)"]], "ورود", go("login"))),
    card("ثبت‌نام", form([["name", "نام داخل ماینکرافت"], ["password", "رمز (حداقل ۸)", "password"]], "ساخت حساب", go("register")))
  ];
}
async function shop() {
  const d = await api("shop");
  return [
    d.notes.length > 0 && card("🔔 اعلان‌ها", d.notes.map(n => el("div", {}, n.text + " · ", el("small", {}, date(n.at))))),
    ...d.items.map(i => card("🎁 " + i.title, i.image && el("img", { src: i.image, alt: "" }), el("p", {}, i.description), el("b", {}, `${i.price} سکه`), el("div", {},
      me.role === "player" && danger("خرید", () => act(`shop/${i.id}/buy`, {}, "سفارش ثبت شد"))))),
    card("سفارش‌های من", d.orders.length ? d.orders.map(o => el("div", {}, `#${o.id} ${o.title} — ${STATUS[o.status]}`)) : "هنوز خریدی نداری"),
    card("👛 تاریخچه کیف پول", d.history.length ? d.history.map(h => el("div", {}, `${h.delta > 0 ? "+" : ""}${h.delta} · ${h.reason} · `, el("small", {}, date(h.at)))) : "تراکنشی نیست"),
    me.role === "player" && card("🔑 تغییر رمز", form([["old", "رمز فعلی", "password"], ["new", "رمز جدید (حداقل ۸)", "password"]], "تغییر", v => act("password", v, "رمز عوض شد")))
  ].filter(Boolean);
}
async function admin() {
  if (tab === "a-dash") {
    const x = await api("admin/stats");
    return [["👥 کاربران", x.users], ["🟢 وارد شده", x.logged_in], ["🖥 سرورهای روشن", `${x.running} از ${x.servers}`],
      ["🛒 خریدها", x.purchases], ["🪙 سکه خرج‌شده", x.coins_spent], ["⏳ سفارش در انتظار", x.pending]]
      .map(([t, v]) => card(t, el("h3", {}, String(v))));
  }
  if (tab === "a-logs") {
    const x = await api(`admin/logs?page=${logPage}&q=${encodeURIComponent(logQuery)}`);
    return [card("گزارش فعالیت‌ها",
      form([["q", "جستجو: نام، IP یا کار", "text", logQuery]], "جستجو", v => { logQuery = v.q; logPage = 0; render(); }),
      el("button", { onclick: exportLogs }, "⬇ خروجی CSV"),
      x.rows.map(a => el("div", {}, el("small", {}, `${date(a.at)} · ${a.who} · ${a.ip} · ${a.action}`))),
      logPage > 0 && el("button", { onclick: () => { logPage--; render(); } }, "جدیدتر"),
      x.more && el("button", { onclick: () => { logPage++; render(); } }, "قدیمی‌تر"))];
  }
  const d = await api("admin/data"), s = d.settings;
  if (tab === "a-modes") {
    const list = await api("admin/sections");
    const save = v => act("admin/sections", v);
    return [card("➕ بخش جدید", sectionForm({ position: 0 }, save)),
      ...list.map(x => card(`${x.icon} ${x.name}`, sectionForm(x, save), danger("حذف", () => act(`admin/sections/${x.id}/delete`, {}))))];
  }
  if (tab === "a-servers") return [
    card("➕ سرور جدید", form([["name", "نام"], ["address", "IP:Port"],
      ["provider", "", "select", [["", "بدون API"], ...d.providers.map(p => [p, p])]], ["remote_id", "شناسه سرور در هاست"]],
      "افزودن", v => act("admin/servers", v))),
    ...d.servers.map(x => card(x.name, el("div", { dir: "ltr" }, x.address),
      x.provider && el("div", {}, el("button", { onclick: () => act(`admin/servers/${x.id}/power`, { action: "start" }, "دستور روشن شدن ارسال شد") }, "▶ روشن"),
        danger("■ خاموش", () => act(`admin/servers/${x.id}/power`, { action: "stop" })),
        danger("↻ ری‌استارت", () => act(`admin/servers/${x.id}/power`, { action: "restart" }))),
      x.provider && form([["command", "دستور کنسول، مثلاً say salam"]], "ارسال", v => act(`admin/servers/${x.id}/command`, v, "دستور ارسال شد")),
      danger("حذف", () => act(`admin/servers/${x.id}/delete`, {}))))
  ];
  if (tab === "a-shop") return [
    card("➕ آیتم جدید", form([["title", "نام آیتم"], ["description", "توضیح"], ["price", "قیمت (سکه)", "number"],
      ["command", "دستور تحویل، مثل: give {player} diamond 5"],
      ["server_id", "", "select", [["", "تحویل دستی"], ...d.servers.map(x => [x.id, x.name])]]],
      "افزودن", async v => {
        try { v.image = await smallImage($("#pic").files[0]); } catch (e) { return toast(e.message); }
        act("admin/items", { ...v, price: Number(v.price), server_id: Number(v.server_id) });
      }), el("label", {}, "تصویر آیتم (اختیاری)", el("input", { id: "pic", type: "file", accept: "image/*" }))),
    ...d.items.map(i => card(i.title, `${i.price} سکه`, el("div", { dir: "ltr" }, el("small", {}, i.command)),
      danger("حذف", () => act(`admin/items/${i.id}/delete`, {})))),
    card("سفارش‌ها", d.orders.map(o => el("div", {}, `#${o.id} ${o.name} ← ${o.title} (${STATUS[o.status]}) `,
      (o.status === "pending" || o.status === "sent") && el("button", { onclick: () => act(`admin/orders/${o.id}/deliver`, {}) }, "تحویل شد"),
      o.status !== "refunded" && danger("برگشت سکه", () => act(`admin/orders/${o.id}/refund`, {})))))
  ];
  if (tab === "a-users") return [card("➕ کاربر جدید", form([["name", "نام"], ["password", "رمز (حداقل ۸)", "password"]], "ساخت", v => act("admin/users", v)),
    el("input", { placeholder: "جستجوی پلیر…", oninput: e => document.querySelectorAll("#view > .card[data-name]").forEach(c => c.hidden = !c.dataset.name.includes(e.target.value.toLowerCase())) })),
    ...d.users.map(u => { const c = card(u.name + (u.banned ? " ⛔" : ""), `سکه: ${u.coins}`,
    form([["delta", "افزایش/کاهش سکه (مثلاً 100 یا -50)", "number"]], "اعمال", v => act(`admin/users/${u.id}/coins`, { delta: Number(v.delta) })),
    form([["new", "رمز جدید برای پلیر", "password"]], "بازنشانی رمز", v => act(`admin/users/${u.id}/password`, v, "رمز عوض شد")),
    danger(u.banned ? "رفع تعلیق" : "تعلیق", () => act(`admin/users/${u.id}/ban`, { banned: u.banned ? 0 : 1 })));
      c.dataset.name = u.name.toLowerCase(); return c; })];
  const labels = { server_name: "نام سرور", server_address: "IP سرور اصلی", mc_version: "نسخه", announcement: "اطلاعیه", voice_host: "IP ویس (فعلاً خالی)", voice_port: "پورت ویس" };
  return [
    card("⚙️ تنظیمات", form(Object.entries(labels).map(([k, l]) => [k, l, "text", s[k]]), "ذخیره", v => act("admin/settings", v))),
    card("🔔 اعلان به همه", form([["text", "متن اعلان"]], "ارسال", v => act("admin/notify", v, "ارسال شد")))
  ];
}
async function render() {
  const tabs = [["home", "خانه"]];
  if (!me) tabs.push(["auth", "ورود"]);
  else if (me.role === "player") tabs.push(["shop", "فروشگاه"]);
  else tabs.push(["a-dash", "داشبورد"], ["a-servers", "سرورها"], ["a-modes", "بخش‌ها"], ["a-shop", "فروشگاه"], ["a-users", "پلیرها"], ["a-logs", "گزارش"], ["a-settings", "تنظیمات"]);
  if (!tabs.some(t => t[0] === tab)) tab = "home";
  $("#tabs").replaceChildren(...tabs.map(([id, t]) => el("button", { class: id === tab ? "on" : "ghost", onclick: () => { tab = id; render(); } }, t)));
  $("#who").replaceChildren(...(me ? [`${me.name}${me.role === "player" ? " · " + me.coins + " سکه" : ""} `,
    el("button", { class: "ghost", onclick: async () => { await act("logout", {}); me = null; render(); } }, "خروج")] : []));
  try {
    const nodes = tab === "home" ? await home() : tab === "auth" ? auth() : tab === "shop" ? await shop() : await admin();
    $("#view").replaceChildren(...nodes);
    if (me && me.role === "player") { const fresh = await api("me"); if (fresh.coins !== me.coins) { me = fresh; render(); } }
  } catch (e) { toast(e.message); }
}
(async () => { try { me = await api("me"); } catch (e) { me = null; } render(); })();
