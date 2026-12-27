"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const link = u => (/^https?:\/\//.test(u || "") ? esc(u) : "");
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const num = n => n.toLocaleString("en");
const day = (s, y) => new Date(s + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(y && { year: "numeric" }) });
const BANDS = { strong: "Strong", track: "On track", building: "Building", open: "Open only", none: "None merged", no: "No GSoC org yet" };
const BASIS = { last: () => "last year's average", all: () => `${meta.years[0]} to ${meta.year} average`, gsoc: () => "last year's GSoC-wide average" };
const nth = n => n + (["th", "st", "nd", "rd"][n % 100 > 10 && n % 100 < 14 ? 0 : n % 10] || "th");
const span = o => o.span[0] === o.span[1] ? o.span[0] : `${o.span[0]} to ${o.span[1]}`;
const STEP = 24;
let members = [], orgs = [], bySlug = {}, meta = {}, ranks = {}, here = {}, band = "", shownM = STEP, shownO = 18;

const standing = u => u.orgs[0]?.band || "no";
const tag = b => `<span class="tag ${b}">${BANDS[b]}</span>`;
const avatar = (u, s) => `<img src="${link(u.a)}" alt="" width="${s}" height="${s}" loading="lazy">`;

function drawMembers() {
  const q = $("q").value.toLowerCase().trim(), slug = $("fo").value;
  const list = members.filter(u => (!band || standing(u) === band) && (!slug || u.orgs.some(r => r.o === slug)) &&
    (!q || [u.l, u.n, ...u.orgs.map(r => bySlug[r.o].name)].join(" ").toLowerCase().includes(q)));
  if (slug) list.sort((a, b) => b.orgs.find(r => r.o === slug).all - a.orgs.find(r => r.o === slug).all);
  $("mt").innerHTML = list.slice(0, shownM).map(u => {
    const r = u.orgs.find(x => x.o === slug) || u.orgs[0], g = r && bySlug[r.o], t = g?.target, more = u.orgs.length - 1;
    return `<button class="m" data-m="${esc(u.l)}"><span class="who">${avatar(u, 44)}<div><b>${esc(u.n || u.l)}</b><small>${esc(u.l)}</small></div></span>
      ${r ? `<span class="line"><span>${esc(bySlug[r.o].name)}</span><span>${r.all} of ${t} merged</span></span><span class="bar"><i style="width:${Math.min(100, 100 * r.all / t)}%"></i></span><span class="line"><span class="dim">Target is ${BASIS[g.basis]()}</span></span>${r.at && r.at.all ? `<span class="line"><span><b>${nth(r.at.rank)}</b> of ${num(ranks[r.at.repo].people)} in ${esc(r.at.repo.split("/")[1])}</span></span>` : ""}`
        : `<span class="line"><span class="dim">${plural(u.ext, "PR")} merged outside GSoC orgs</span></span>`}
      <span class="foot">${tag(r ? r.band : "no")}${more > 0 ? `<span>and ${plural(more, "more org")}</span>` : ""}${u.sel ? "<span>Selected in 2026</span>" : ""}</span></button>`;
  }).join("") || '<p class="dim">No members match. Clear the search or filters.</p>';
  $("mc").textContent = `Showing ${Math.min(shownM, list.length)} of ${plural(list.length, "account")}`;
  $("mm").hidden = list.length <= shownM;
}

function drawOrgs() {
  const q = $("oq").value.toLowerCase().trim(), last = o => o.projects.at(-1), n = o => (here[o.slug] || []).length;
  const sort = { club: (a, b) => n(b) - n(a) || last(b) - last(a), p: (a, b) => last(b) - last(a),
    up: (a, b) => (last(b) - b.projects.at(-2)) - (last(a) - a.projects.at(-2)), low: (a, b) => b.own - a.own || a.target - b.target || last(b) - last(a),
    exp: (a, b) => (b.next !== false) - (a.next !== false) || b.exp - a.exp, az: (a, b) => a.name.localeCompare(b.name) }[$("os").value];
  const list = orgs.filter(o => !q || [o.name, ...o.tech, ...o.cat].join(" ").toLowerCase().includes(q)).sort(sort);
  $("ot").innerHTML = list.slice(0, shownO).map(o => {
    const max = Math.max(...o.projects, 1), people = here[o.slug] || [], any = o.vals.filter(Boolean).length;
    return `<article class="o"><div><h3>${esc(o.name)}</h3><p class="dim">${esc(o.tech.slice(0, 4).join(", "))}</p></div>
      <div class="mini" role="img" aria-label="Projects: ${o.projects.map((p, i) => `${meta.years[i]}, ${p}`).join("; ")}">${o.projects.map((p, i) => `<div>${p}<i style="height:${Math.max(2, 24 * p / max)}px"></i>${"’" + String(meta.years[i]).slice(2)}</div>`).join("")}</div>
      <div class="nums"><div><b>${o.target}</b>target, ${BASIS[o.basis]()}</div><div>${o.next === null ? `<b>${o.back}%</b>chance it returns` : `<b>${o.next ? "Yes" : "No"}</b>in GSoC ${meta.year + 1}`}</div>
        <div><b>${o.avg}</b>projects a year on average, ${o.took === 1 ? "1 year" : `${o.took} years`}</div><div>${o.next === false ? "<b>0</b>" : `<b>About ${o.exp}</b>`}expected in ${meta.year + 1}${o.next === false ? "" : `, likely ${span(o)}`}</div></div>
      <p class="dim">${o.own ? `From ${o.vals.length} people selected ${o.basis === "last" ? `in ${meta.year}` : `from ${meta.years[0]} to ${meta.year}, as ${meta.year} alone had too few`}: ${any} had PRs merged that season, up to ${o.vals.at(-1)}.` : "Too few past contributors here to work out an average."}</p>
      ${people.length ? `<div class="ppl">${people.slice(0, 5).map(u => `<button data-m="${esc(u.l)}">${esc(u.n || u.l)}</button>`).join("")}${people.length > 5 ? `<button data-org="${esc(o.slug)}">See all ${people.length}</button>` : ""}</div>` : ""}
      <div class="lnk">${[["Ideas", o.ideas], ["Guide", o.guide], ["AI policy", o.ai], ["Past projects", o.page]].filter(l => link(l[1])).map(l => `<a href="${link(l[1])}" target="_blank" rel="noopener">${l[0]}</a>`).join("")}</div></article>`;
  }).join("") || '<p class="dim">No orgs match.</p>';
  $("om").hidden = list.length <= shownO;
}

function scale(o, merged) {
  const max = Math.max(...o.vals, merged, o.target), at = v => 100 * Math.sqrt(v / max), x = at(merged);
  return `<div class="scale" role="img" aria-label="${merged} merged in total. Past selected contributors ranged from ${o.vals[0]} to ${o.vals.at(-1)}.">${o.vals.map(v => `<i style="left:${at(v)}%"></i>`).join("")}<b style="left:${x}%"></b><span style="${x > 55 ? `right:${100 - x}%` : `left:${x}%`}">Total: ${merged}</span></div>
    <p class="note">Each grey mark is one person the org selected ${o.basis === "last" ? `in ${meta.year}` : `from ${meta.years[0]} to ${meta.year}`}, by PRs merged in their season (${o.vals[0]} to ${o.vals.at(-1)}).</p>`;
}

function place(r) {
  if (!r.at) return "";
  const a = r.at, s = ranks[a.repo], repo = `<a href="https://github.com/${esc(a.repo)}" target="_blank" rel="noopener">${esc(a.repo)}</a>`;
  return `<b>Where they stand</b><p>${a.all ? `<b>${nth(a.rank)} of ${num(s.people)}</b> in ${repo} by total merged PRs (${a.all}). ${a.m ? `${nth(a.fresh)} on PRs opened and merged since ${day(s.since)} (${a.m}).` : `Nothing opened and merged since ${day(s.since)}.`}` : `Nothing merged yet in ${repo}, where ${num(s.people)} people are contributing.`}</p>
    ${s.top.length ? `<table><thead><tr><th>Rank</th><th>Top contributors</th><th>Total</th><th>Since ${day(s.since)}</th></tr></thead><tbody>${s.top.map(t => `<tr><td>${t[0]}</td><td><a href="https://github.com/${esc(t[1])}" target="_blank" rel="noopener">${esc(t[1])}</a></td><td>${t[2]}</td><td>${t[3]}</td></tr>`).join("")}</tbody></table>` : ""}
    <p class="note">Everyone who opened a PR there since ${day(s.since)}, without known maintainers and bots. For other repos or periods, use <a href="https://gsoc-spy.vercel.app/" target="_blank" rel="noopener">GSoC Spy</a>.</p>`;
}

function show(login) {
  const u = members.find(m => m.l.toLowerCase() === login.toLowerCase());
  if (!u) return;
  const facts = [u.loc, `on GitHub since ${u.j}`, plural(u.r, "original public repo"), plural(u.f, "follower"), u.lang.join(", "), `found as ${u.src.join(", ")}`].filter(Boolean);
  const rows = u.orgs.map(r => {
    const o = bySlug[r.o], p = o.projects;
    return `<section class="org"><h3>${esc(o.name)} ${tag(r.band)}</h3><p><b>${r.all} merged in total</b>, against a target of ${o.target} (${BASIS[o.basis]()}). ${r.m} of them since 1 September. ${r.op} open, ${r.cl} closed. Last PR ${day(r.last, true)}.</p>
      ${o.own ? scale(o, r.all) : `<p class="note">Too few past contributors to compare here, so the target is last year's average across all of GSoC.</p>`}
      ${place(r)}
      <b>Projects in this org</b><p>${p.at(-1)} in 2026, ${p.at(-2)} in 2025, and ${o.avg} a year on average over ${plural(o.took, "year")}. ${o.next === false ? `Not on the ${meta.year + 1} list.` : `Expect about ${o.exp} in ${meta.year + 1} (likely ${span(o)})${o.next ? ", and it's confirmed for that year." : `, if it returns: ${o.back}% chance.`}`}${link(o.page) ? ` <a href="${link(o.page)}" target="_blank" rel="noopener">See past projects</a>` : ""}</p>
      ${r.tips.length ? `<b>How to improve</b><ul>${r.tips.map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
      ${r.prs.length ? `<b>Largest merged PRs</b><ul>${r.prs.map(x => `<li><a href="${link(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a> <small>${plural(x.s, "line")}</small></li>`).join("")}</ul>` : ""}</section>`;
  }).join("");
  const start = u.orgs.some(r => r.all) ? "" : `<section class="org"><h3>${u.orgs.length ? "Nothing merged in a GSoC org yet" : "No GSoC org yet"}</h3>
    <p>${plural(u.ext, "PR")} merged outside GSoC orgs.</p><b>How to start</b><ul><li>Pick one org and get its project running on your computer this week.</li><li>Fix one small, confirmed issue first, then build up steadily until proposals close on ${day(meta.timeline.proposal_deadline)}.</li><li>Join the org's chat and read its ideas list early.</li></ul>
    ${u.sug.length ? `<b>Orgs that match their languages</b><ul>${u.sug.map(s => `<li><a href="${link(bySlug[s].ideas)}" target="_blank" rel="noopener">${esc(bySlug[s].name)}</a> <small>${plural(bySlug[s].projects.at(-1), "project")} in 2026, target ${bySlug[s].target}</small></li>`).join("")}</ul>` : ""}</section>`;
  $("in").innerHTML = `<header class="dh">${avatar(u, 60)}<div><h2 id="dn">${esc(u.n || u.l)}</h2><a href="https://github.com/${esc(u.l)}" target="_blank" rel="noopener">github.com/${esc(u.l)}</a></div><button id="x">Close</button></header>
    <p class="note" style="margin-top:14px">${facts.map(esc).join(" · ")}</p>
    ${u.sel ? `<p><b>Selected for GSoC 2026</b> with ${esc(u.sel.org)}: ${esc(u.sel.title)}. Check the GSoC rules before applying for another term.</p>` : ""}${rows}${start}`;
  $("x").onclick = () => $("dlg").close();
  if (!$("dlg").open) $("dlg").showModal();
  $("dlg").scrollTop = 0;
}

function route() {
  if (location.hash.startsWith("#gh-")) show(location.hash.slice(4));
  else if ($("dlg").open) $("dlg").close();
}

function fill() {
  const t = meta.timeline, zero = Math.round(100 * meta.early[0] / meta.measuredLatest), withOrg = members.filter(u => u.orgs.length).length;
  const left = Math.ceil((new Date(t.proposal_deadline + "T18:00:00Z") - Date.now()) / 864e5);
  $("stats").innerHTML = [[members.length, "GitHub accounts"], [withOrg, "have a PR in a GSoC org"], [members.filter(u => u.orgs.some(r => r.all)).length, "have one merged"],
    [left > 0 ? left : "Closed", left > 0 ? "days to the proposal deadline" : "proposals for this season"]].map(s => `<div><b>${s[0]}</b><span>${s[1]}</span></div>`).join("");
  $("fh").textContent = `${zero}% of the ${meta.year} class had nothing merged by ${day(meta.then)}`;
  $("fp").textContent = `PRs merged in their org since 1 September, for the ${num(meta.measuredLatest)} selected contributors who could be measured.`;
  const max = Math.max(...meta.early, ...meta.final);
  $("hist").innerHTML = ["None", "1 to 2", "3 to 9", "10 to 24", "25 or more"].map((l, i) => `<div><b>${l}</b><div>${[meta.early[i], meta.final[i]].map(v => `<span><i style="width:${100 * v / max}%"></i>${v}</span>`).join("")}</div></div>`).join("");
  $("k1").textContent = `By ${day(meta.then, true)}`;
  $("k2").textContent = `By the ${meta.year} deadline`;
  const top = Math.max(...meta.listed, meta.expected);
  $("years").innerHTML = meta.years.map((y, i) => `<div><b>${num(meta.listed[i])}</b><i style="height:${88 * meta.listed[i] / top}px"></i>${y}</div>`).join("") + `<div class="est"><b>~${num(meta.expected)}</b><i style="height:${88 * meta.expected / top}px"></i>${meta.year + 1}</div>`;
  $("pp").textContent = `Completed projects across all orgs, ${num(meta.average)} a year on average since ${meta.since}. Expect about ${num(meta.expected)} in ${meta.year + 1}, the average of the last three years. Google hasn't announced a number.`;
  $("dates").innerHTML = [["Accepted orgs announced", t.org_announce_public], ["Proposals open", t.contributor_proposals_open], ["Proposal deadline", t.proposal_deadline], ["Selections announced", t.project_announce_public]]
    .map(d => `<li class="${new Date(d[1]) < Date.now() ? "past" : ""}"><span>${d[0]}</span><b>${day(d[1], true)}</b></li>`).join("");
  $("msum").textContent = "Found through the club's repos, forks, stars, issues and rosters, so some may not be club members. Select anyone for details and tips.";
  const c = {};
  members.forEach(u => { c[standing(u)] = (c[standing(u)] || 0) + 1; });
  $("fb").innerHTML = [["", "All"], ...Object.entries(BANDS)].map(([k, l]) => `<button data-b="${k}" aria-pressed="${!k}">${l} ${k ? c[k] || 0 : members.length}</button>`).join("");
  $("fo").innerHTML += orgs.filter(o => members.some(u => u.orgs.some(r => r.o === o.slug))).sort((a, b) => a.name.localeCompare(b.name)).map(o => `<option value="${esc(o.slug)}">${esc(o.name)}</option>`).join("");
  $("miss").hidden = !meta.missing.length;
  $("miss").innerHTML = `<summary>${plural(meta.missing.length, "listed account")} no longer on GitHub</summary><p class="dim" style="margin-top:12px">Deleted or renamed, so their work can't be loaded.</p><ul>${meta.missing.map(m => `<li>${esc(m.login)}${m.name ? ` (${esc(m.name)})` : ""}</li>`).join("")}</ul>`;
  $("osum").textContent = `All ${orgs.length} orgs from ${meta.year}. ${meta.announced ? `The ${meta.year + 1} list is out, and each card says if the org is on it.` : `The ${meta.year + 1} list is announced on ${day(t.org_announce_public)}, so treat every org as likely, not certain.`}`;
  $("zero").textContent = `Of ${num(meta.measured)} past contributors measured, ${num(meta.measured - meta.active)} had no merged PR we could find in their org that season. The target is a goal to aim for, not a requirement.`;
  $("rets").textContent = `Based on who came back in 2025 and 2026: ${meta.back[3]}% of orgs with three or more years in a row returned, ${meta.back[2]}% with two, and ${meta.back[1]}% with one.`;
  $("upd").textContent = `Updated ${new Date(meta.updated).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.`;
}

$("q").oninput = $("fo").onchange = () => { shownM = STEP; drawMembers(); };
$("oq").oninput = $("os").onchange = () => { shownO = 18; drawOrgs(); };
$("mm").onclick = () => { shownM += 48; drawMembers(); };
$("om").onclick = () => { shownO += 48; drawOrgs(); };
$("fb").onclick = e => {
  const b = e.target.closest("button");
  if (!b) return;
  band = b.dataset.b; shownM = STEP;
  for (const x of $("fb").children) x.setAttribute("aria-pressed", x === b);
  drawMembers();
};
document.addEventListener("click", e => {
  const m = e.target.closest("[data-m]"), o = e.target.closest("[data-org]");
  if (m) { history.pushState(null, "", "#gh-" + m.dataset.m); show(m.dataset.m); }
  if (o) { $("q").value = ""; $("fo").value = o.dataset.org; $("fb").firstChild.click(); $("members").scrollIntoView(); }
  if (e.target === $("dlg")) $("dlg").close();
});
$("dlg").addEventListener("close", () => { if (location.hash.startsWith("#gh-")) history.replaceState(null, "", location.pathname); });
addEventListener("hashchange", route);
addEventListener("popstate", route);

Promise.all(["members", "orgs", "meta", "standing"].map(f => fetch(`/data/${f}.json`).then(r => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); })))
  .then(([m, o, x, s]) => {
    [members, orgs, meta, ranks] = [m, o, x, s];
    bySlug = Object.fromEntries(orgs.map(g => [g.slug, g]));
    for (const u of members) for (const r of u.orgs) if (r.all || r.op) (here[r.o] ??= []).push(u);
    fill(); drawMembers(); drawOrgs(); route();
  })
  .catch(err => { console.error(err); $("mt").innerHTML = '<p>The data didn\'t load. Check your connection and reload the page.</p>'; });
