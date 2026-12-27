"use strict";
// Same 13 themes as devforge.club. Runs in <head> so the saved theme shows from the first paint.
const THEMES = [
  ["mono", "Mono", "#fafafa", "#a3a3a3"], ["aurora", "Aurora", "#22d3ee", "#8b5cf6"], ["avengers", "Avengers", "#ef4444", "#fbbf24"],
  ["spiderverse", "Spider-Verse", "#ef4444", "#3b82f6"], ["hawkins", "Hawkins", "#ff4646", "#a855f7"], ["cyberpunk", "Cyberpunk", "#facc15", "#e879f9"],
  ["synthwave", "Synthwave", "#f472b6", "#818cf8"], ["ember", "Ember", "#fb923c", "#f43f5e"], ["matrix", "Matrix", "#4ade80", "#a3e635"],
  ["ocean", "Ocean", "#60a5fa", "#38bdf8"], ["orchid", "Orchid", "#c084fc", "#e879f9"], ["rose", "Rose", "#fb7185", "#e879f9"], ["solar", "Solar", "#fbbf24", "#fb923c"],
];
const THEME_KEY = "mergeboard-theme";

function setTheme(id, save) {
  const known = THEMES.some(t => t[0] === id) ? id : "mono";
  document.documentElement.dataset.theme = known;
  if (save) try { localStorage.setItem(THEME_KEY, known); } catch { /* private mode */ }
  document.querySelectorAll("[data-t]").forEach(b => b.setAttribute("aria-checked", b.dataset.t === known));
}

let savedTheme = null;
try { savedTheme = localStorage.getItem(THEME_KEY); } catch { /* private mode */ }
setTheme(savedTheme);

document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("tb"), menu = document.getElementById("tm");
  if (!button) return;
  menu.innerHTML = THEMES.map(([id, name, a, b]) => `<button role="radio" data-t="${id}"><i style="background:linear-gradient(135deg,${a} 50%,${b} 50%)"></i>${name}</button>`).join("");
  setTheme(document.documentElement.dataset.theme);
  const open = yes => {
    menu.hidden = !yes;
    button.setAttribute("aria-expanded", yes);
    if (yes) menu.querySelector("[aria-checked=true]").focus({ preventScroll: true });
  };
  button.onclick = () => open(menu.hidden);
  menu.onclick = e => { const b = e.target.closest("[data-t]"); if (b) setTheme(b.dataset.t, true); };
  menu.onkeydown = e => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const all = [...menu.children], next = all[(all.indexOf(document.activeElement) + step + all.length) % all.length];
    next.focus(); setTheme(next.dataset.t, true);
  };
  document.addEventListener("click", e => { if (!menu.hidden && !e.target.closest("#theme")) open(false); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !menu.hidden) { open(false); button.focus(); } });
  addEventListener("storage", e => { if (e.key === THEME_KEY) setTheme(e.newValue); });
});
