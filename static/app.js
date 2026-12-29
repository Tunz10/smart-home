const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids.filter(k => k != null));
  return n;
};
const COLORS = {white: "White", light: "Light", bright: "Bright", dark: "Dark"};
const FABRICS = {cotton: "Cotton", synthetic: "Synthetic", denim: "Denim", sportswear: "Sportswear", towels_bedding: "Towels, bedding",
  wool: "Wool", silk: "Silk", delicate: "Delicate, lace", dry_clean: "Dry clean only"};

async function api(url, body) {
  const form = body instanceof FormData;
  let r;
  try {
    r = await fetch(url, {method: "POST", body: form ? body : JSON.stringify(body),
      headers: form ? {} : {"Content-Type": "application/json"}});
  } catch { throw new Error("Could not reach the app. Check that the server is running."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request could not be processed. Check what you entered.");
  return data;
}
function say(node, text, err = false) { node.textContent = text; node.classList.toggle("err", err); }

/* Tabs */
const tabs = [...document.querySelectorAll("[role=tab]")];
function openTab(t) {
  tabs.forEach(b => {
    const on = b === t;
    b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1;
    $(b.getAttribute("aria-controls")).hidden = !on;
  });
  history.replaceState(null, "", "#" + t.getAttribute("aria-controls"));
}
tabs.forEach((t, i) => {
  t.onclick = () => openTab(t);
  t.onkeydown = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const n = tabs[(i + 1) % tabs.length]; openTab(n); n.focus();
  };
});
if (location.hash === "#kitchen") openTab(tabs[1]);

/* Laundry */
let parts = [], nextId = 1, planNo = 0, photoUrl = null;

$("photo").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const label = document.querySelector("label[for=photo]");
  label.classList.add("off"); $("photo").disabled = true;
  if (photoUrl) URL.revokeObjectURL(photoUrl);
  $("preview").src = photoUrl = URL.createObjectURL(file);
  $("frame").hidden = false; $("warning").hidden = true;
  parts = parts.filter(p => p.manual); drawParts(); plan();
  say($("l-status"), "Looking at your laundry. This can take a moment.");
  try {
    const fd = new FormData(); fd.append("image", file);
    const d = await api("/api/laundry/photo", fd);
    // Items added by hand survive a new photo.
    const manual = parts.map((p, i) => ({...p, id: d.items.length + i + 1}));
    parts = [...d.items, ...manual];
    nextId = parts.length + 1;
    $("warning").textContent = d.warning || ""; $("warning").hidden = !d.warning;
    say($("l-status"), d.items.length ? `${d.items.length} ${d.items.length === 1 ? "item" : "items"} found. Correct anything that looks wrong and the plan updates.` : "");
    drawParts(); plan();
  } catch (err) { say($("l-status"), err.message, true); }
  finally { label.classList.remove("off"); $("photo").disabled = false; }
};

$("add").onclick = () => {
  parts.push({id: nextId++, name: "New item", color: "light", fabric: "cotton", may_bleed: false, certain: true, stain: null, point: null, manual: true});
  drawParts(); plan();
  const inp = $("items").lastElementChild.querySelector(".name"); inp.focus(); inp.select();
};

const pick = (p, key, opts, name) => {
  const s = el("select", {ariaLabel: `${p.name}: ${name}`}, ...Object.entries(opts).map(([v, t]) => el("option", {value: v, textContent: t})));
  s.value = p[key];
  s.onchange = () => { p[key] = s.value; p.certain = true; s.closest("li").querySelector(".warn")?.remove(); plan(); };
  return s;
};

function drawParts() {
  $("i-empty").hidden = parts.length > 0;
  $("dots").replaceChildren(...parts.filter(p => p.point).map(p => {
    const d = el("span", {className: "dot", textContent: p.id});
    d.style.left = p.point[0] * 100 + "%"; d.style.top = p.point[1] * 100 + "%";
    return d;
  }));
  $("items").replaceChildren(...parts.map(p => {
    const name = el("input", {className: "name", value: p.name, maxLength: 80, ariaLabel: `Name of item ${p.id}`});
    name.onchange = () => { p.name = name.value.trim() || "Item"; name.value = p.name; plan(); };
    const bleed = el("input", {type: "checkbox", checked: p.may_bleed});
    bleed.onchange = () => { p.may_bleed = bleed.checked; plan(); };
    return el("li", {},
      el("span", {className: "num", textContent: p.id}), name,
      el("button", {className: "x", textContent: "×", ariaLabel: `Remove ${p.name}`,
        onclick: () => { parts = parts.filter(q => q !== p); drawParts(); plan(); }}),
      el("div", {className: "edit"}, pick(p, "color", COLORS, "color"), pick(p, "fabric", FABRICS, "fabric")),
      el("label", {className: "check"}, bleed, "New, or the dye may run"),
      p.certain ? null : el("p", {className: "warn", textContent: "Not certain from the photo. Check its label."}));
  }));
}

const svg = inner => { const d = el("div"); d.innerHTML = `<svg viewBox="0 0 64 58" aria-hidden="true">${inner}</svg>`; return d.firstChild; };
function care(l) {
  if (l.temp == null) return [[`<circle cx="32" cy="28" r="22"/><text x="32" y="36" font-size="22">P</text>`, "Dry clean"]];
  const bars = l.gentle ? `<path d="M12 50h40M12 56h40"/>` : l.spin < 1000 ? `<path d="M12 50h40"/>` : "";
  return [
    [`<path d="M4 8l7 34h42l7-34M4 14c7-6 11 5 18.500 0s11 5 18.500 0S53 20 60 14"/><text x="32" y="36" font-size="18">${l.temp}°</text>${bars}`, `${l.temp} °C`],
    [`<circle cx="32" cy="26" r="20"/><path d="M32 26c0-8 9-9 11-4M32 26c7 4 3 12-2 12M32 26c-7 4-13-2-10-7"/>`, `${l.spin} rpm`],
  ];
}

async function plan() {
  const no = ++planNo;
  $("p-empty").hidden = parts.length > 0;
  $("p-note").hidden = !parts.length;
  if (!parts.length) { $("loads").replaceChildren(); $("p-title").textContent = "Washing plan"; return; }
  let d;
  try { d = await api("/api/laundry/plan", {items: parts.map(({point, manual, ...p}) => p)}); }
  catch (err) { if (no === planNo) say($("l-status"), err.message, true); return; }
  if (no !== planNo) return;
  const n = d.loads.filter(l => l.temp != null).length;
  $("p-title").textContent = n ? `Washing plan: ${n} ${n === 1 ? "load" : "loads"}` : "Washing plan";
  $("loads").replaceChildren(...d.loads.map(l => el("li", {className: "label"},
    el("h3", {textContent: l.title}),
    el("p", {className: "prog", textContent: l.temp == null ? l.program : `${l.program} program. ${l.detergent}.`}),
    el("div", {className: "care"}, ...care(l).map(([s, t]) => el("div", {}, svg(s), t))),
    el("ul", {className: "chips"}, ...l.items.map(id => el("li", {},
      el("span", {className: "num", textContent: id}), parts.find(p => p.id === id)?.name ?? ""))),
    l.notes.length ? el("ul", {className: "notes"}, ...l.notes.map(t => el("li", {textContent: t}))) : null)));
}

/* Kitchen */
const KEY = "smart-home-freezer";
let freezer = [];
try { freezer = JSON.parse(localStorage.getItem(KEY)) || []; } catch {}
const today = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
const days = t => t ? Math.max(0, Math.round((Date.parse(today()) - Date.parse(t)) / 864e5)) : 0;
let cooking = false;
$("f-date").value = $("f-date").max = today();

function drawFreezer() {
  $("f-empty").hidden = freezer.length > 0;
  $("cook").disabled = cooking || !freezer.length;
  $("freezer").replaceChildren(...freezer.map(f => el("li", {}, el("b", {textContent: f.name}),
    el("span", {textContent: days(f.frozen) ? `${days(f.frozen)} ${days(f.frozen) === 1 ? "day" : "days"} ago` : "Today"}),
    el("button", {className: "x", textContent: "×", ariaLabel: `Remove ${f.name}`,
      onclick: () => { freezer = freezer.filter(q => q !== f); saveFreezer(); }}))));
}
function saveFreezer() { try { localStorage.setItem(KEY, JSON.stringify(freezer)); } catch {} drawFreezer(); }
$("f-form").onsubmit = e => {
  e.preventDefault();
  const name = $("f-name").value.trim();
  if (!name) return;
  freezer.push({name, frozen: $("f-date").value || today()});
  freezer.sort((a, b) => a.frozen.localeCompare(b.frozen));
  $("f-name").value = ""; $("f-name").focus(); saveFreezer();
};
$("cook").onclick = async () => {
  cooking = true; drawFreezer(); $("k-empty").hidden = true; $("recipes").replaceChildren();
  say($("k-status"), "Choosing meals from what's in your freezer.");
  try {
    const d = await api("/api/kitchen/recipes", {preferences: $("request").value.trim(),
      ingredients: freezer.slice(0, 60).map(f => ({name: f.name, days: days(f.frozen)}))});
    say($("k-status"), "");
    $("recipes").replaceChildren(...d.recipes.map(t => el("article", {className: "recipe"},
      el("h3", {textContent: t.name}),
      el("p", {className: "fine", textContent: `${t.minutes} minutes. From the freezer: ${t.uses.join(", ")}`}),
      t.missing.length ? el("p", {}, el("b", {textContent: "You also need: "}), t.missing.join(", ")) : null,
      t.thawing ? el("p", {}, el("b", {textContent: "Thawing: "}), t.thawing) : null,
      el("ol", {}, ...t.steps.map(a => el("li", {textContent: a}))),
      el("p", {}, el("b", {textContent: "Tip: "}), t.tip))));
  } catch (err) { say($("k-status"), err.message, true); }
  finally { cooking = false; drawFreezer(); }
};
$("q-form").onsubmit = async e => {
  e.preventDefault();
  const b = e.target.querySelector("button"); b.disabled = true;
  say($("answer"), "Working on your answer.");
  try { say($("answer"), (await api("/api/kitchen/tip", {question: $("question").value.trim()})).answer); }
  catch (err) { say($("answer"), err.message, true); }
  finally { b.disabled = false; }
};
drawFreezer();
