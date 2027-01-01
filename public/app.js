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
// Bars per year. next: { exp, low, high } draws the dashed estimate for the coming year.
function chart(counts, next, label) {
  const first = meta.since, max = Math.max(...counts, next ? next.high || next.exp : 0, 1), at = n => `${(100 * n / max).toFixed(1)}%`, year = y => `<span><i>20</i>${String(y).slice(2)}</span>`;
  const cols = counts.map((n, i) => `<div${i === counts.length - 1 ? ' class="last"' : ""}><div class="stack">${n ? `<b style="bottom:${at(n)}">${num(n)}</b><i style="height:${at(n)}"></i>` : ""}</div>${year(first + i)}</div>`);
  if (next) cols.push(`<div class="next"><div class="stack"><b style="bottom:${at(next.high || next.exp)}">~${num(next.exp)}</b><i style="height:${at(next.exp)}"></i>${next.high ? `<u style="bottom:${at(next.low)};height:${at(next.high - next.low)}"></u>` : ""}</div>${year(first + counts.length)}</div>`);
  return `<div class="chart" role="img" aria-label="${esc(label)}: ${counts.map((n, i) => (n ? `${first + i}, ${n}` : "")).filter(Boolean).join("; ")}${next ? `; expected in ${first + counts.length}, about ${next.exp}` : ""}">${cols.join("")}</div>`;
}
const orgChart = o => chart(o.hist, o.next === false ? null : { exp: o.exp, low: o.span[0], high: o.span[1] }, `${o.name} projects`);
const STEP = 24;
let members = [], orgs = [], bySlug = {}, meta = {}, ranks = {}, here = {}, band = "", shownM = STEP, shownO = 18;

const standing = u => u.orgs[0]?.band || "no";
const tag = b => `<span class="tag ${b}">${BANDS[b]}</span>`;
const avatar = (u, s) => `<img src="${link(u.a)}" alt="" width="${s}" height="${s}" loading="lazy">`;

// Time period. null means all time, else [first day, last day] as YYYY-MM-DD.
const PERIODS = [["", "All time"], ["7", "Last 7 days"], ["30", "Last 30 days"], ["90", "Last 90 days"], ["season", "Since 1 September"], ["own", "Choose dates"]];
let period = "", from = "", to = "";
const iso = ago => new Date(Date.now() - ago * 864e5).toISOString().slice(0, 10);
function dates() {
  if (!period) return null;
  if (period === "season") return [meta.season, iso(0)];
  if (period !== "own") return [iso(period - 1), iso(0)];
  return from && to && from > to ? [to, from] : [from || "2000-01-01", to || iso(0)];
}
const inside = (d, w) => d && d >= w[0] && d <= w[1];
const during = (r, w) => ({ merged: r.log.filter(x => inside(x[1], w)), opened: r.log.filter(x => inside(x[0], w)) });
const range = w => (period === "own" && !from && !to ? "all dates" : w[0] === "2000-01-01" ? `up to ${day(w[1], true)}` : w[0] === w[1] ? day(w[0], true) : `${day(w[0], w[0].slice(0, 4) !== w[1].slice(0, 4))} to ${day(w[1], true)}`);
const periodOptions = () => PERIODS.map(([k, l]) => `<option value="${k}"${k === period ? " selected" : ""}>${l}</option>`).join("");

// Member cards for one period: what was merged and opened in it, most merged first.
function drawPeriod(list, slug, w) {
  const q = $("q").value.trim(), rows = list.map(u => {
    const orgs = u.orgs.map(r => ({ r, ...during(r, w) })).filter(x => (!slug || x.r.o === slug) && (x.merged.length || x.opened.length))
      .sort((a, b) => b.merged.length - a.merged.length || b.opened.length - a.opened.length);
    const ext = slug ? 0 : u.extd.filter(d => inside(d, w)).length, sum = k => orgs.reduce((n, x) => n + x[k].length, 0);
    return { u, orgs, ext, merged: sum("merged"), opened: sum("opened") };
  }).sort((a, b) => b.merged - a.merged || b.opened - a.opened || b.ext - a.ext);
  const active = rows.filter(x => x.merged || x.opened || x.ext), shown = q ? rows : active, total = k => active.reduce((n, x) => n + x[k], 0);
  $("mt").innerHTML = shown.slice(0, shownM).map(({ u, orgs, ext, merged, opened }) => `<button class="m" data-m="${esc(u.l)}"><span class="who">${avatar(u, 44)}<span><b>${esc(u.n || u.l)}</b><small>${esc(u.l)}</small></span>
      ${orgs.length ? `<span class="rank"><b>${merged}</b><small>merged</small></span>` : ""}</span>
      ${orgs.slice(0, 3).map(x => `<span class="in"><span class="top"><span><b>${esc(bySlug[x.r.o].name)}</b><small>${period === "season" && x.r.at?.m ? `${nth(x.r.at.fresh)} of ${num(ranks[x.r.at.repo].people)} since 1 September` : `${x.opened.length} opened`}</small></span><span class="n"><b>${x.merged.length}</b> merged</span></span></span>`).join("")
        || `<span class="in"><small>${ext ? "No PRs in GSoC orgs in this period" : "No PRs opened or merged in this period"}</small></span>`}
      ${orgs.length > 3 || ext ? `<span class="foot">${orgs.length > 3 ? `<span>${plural(orgs.length - 3, "more org")}</span>` : ""}${ext ? `<span>${ext} merged outside GSoC orgs</span>` : ""}</span>` : ""}</button>`).join("")
    || `<p class="dim">Nobody here opened or merged a PR in this period. Choose a longer one.</p>`;
  $("mc").textContent = `${range(w)[0].toUpperCase()}${range(w).slice(1)}: ${plural(total("merged"), "PR")} merged and ${total("opened")} opened in GSoC orgs. Showing ${Math.min(shownM, shown.length)} of ${plural(shown.length, q ? "account" : "active account")}.`;
  $("mm").hidden = shown.length <= shownM;
}

// The period picker and PR list inside a profile.
function activity(u) {
  const w = dates() || ["2000-01-01", "9999-12-31"], items = u.orgs.map(r => ({ r, ...during(r, w) })), sum = k => items.reduce((n, x) => n + x[k].length, 0);
  const ext = u.extd.filter(d => inside(d, w)).length, state = { O: "open", C: "closed" };
  return `<div class="tools when"><label for="pper">Time period</label><select id="pper">${periodOptions()}</select>${period === "own" ? `<span><input id="pfrom" type="date" aria-label="From" value="${from}"><span>to</span><input id="pto" type="date" aria-label="To" value="${to}"></span>` : ""}</div>
    <p><b>${sum("merged")} merged</b> and ${sum("opened")} opened in GSoC orgs${period ? `, ${range(w)}` : ""}.${ext ? ` ${ext} more merged outside GSoC orgs.` : ""}</p>
    ${items.map(({ r, merged, opened }) => {
      const list = r.log.filter(x => inside(x[1], w) || inside(x[0], w));
      return list.length ? `<details><summary>${esc(bySlug[r.o].name)}: ${merged.length} merged, ${opened.length} opened</summary><ul>${list.map(x => `<li><a href="https://github.com/${esc(x[3])}" target="_blank" rel="noopener">${esc(x[4])}</a> <small>${x[1] ? `merged ${day(x[1], true)}` : `${state[x[2]]}, opened ${day(x[0], true)}`}</small></li>`).join("")}</ul></details>` : "";
    }).join("")}`;
}

function setPeriod(value, a = from, b = to) {
  [period, from, to] = [value, a, b];
  if (period === "own" && !from && !to) [from, to] = [iso(29), iso(0)];
  $("per").innerHTML = periodOptions();
  $("own").hidden = period !== "own";
  $("from").value = from; $("to").value = to;
  $("so").hidden = !!period;
  shownM = STEP;
  drawMembers();
}

function drawMembers() {
  if (!members.length) return;  // still loading
  const q = $("q").value.toLowerCase().trim(), slug = $("fo").value;
  const list = members.filter(u => (!band || standing(u) === band) && (!slug || u.orgs.some(r => r.o === slug)) &&
    (!q || [u.l, u.n, ...u.orgs.map(r => bySlug[r.o].name)].join(" ").toLowerCase().includes(q)));
  const w = dates();
  if (w) return drawPeriod(list, slug, w);
  const by = $("so").value, spot = r => r?.at?.all ? r.at.rank : 1e9;
  const pick = u => u.orgs.find(x => x.o === slug) || (by === "pos" ? [...u.orgs].sort((a, b) => spot(a) - spot(b)) : by === "all" ? [...u.orgs].sort((a, b) => b.all - a.all) : u.orgs)[0];
  if (by === "all") list.sort((a, b) => (pick(b)?.all || 0) - (pick(a)?.all || 0));
  else if (by === "pos") list.sort((a, b) => spot(pick(a)) - spot(pick(b)));
  else if (slug) list.sort((a, b) => b.orgs.find(r => r.o === slug).all - a.orgs.find(r => r.o === slug).all);
  $("mt").innerHTML = list.slice(0, shownM).map(u => {
    const first = pick(u), rows = [first, ...u.orgs.filter(r => r !== first)].filter(Boolean).slice(0, 3), more = u.orgs.length - rows.length;
    return `<button class="m" data-m="${esc(u.l)}"><span class="who">${avatar(u, 44)}<span><b>${esc(u.n || u.l)}</b><small>${esc(u.l)}</small></span>${!first || first.at?.all ? tag(first ? first.band : "no") : ""}</span>
      ${rows.map(r => {
        const g = bySlug[r.o], a = r.at?.all ? r.at : null;
        return `<span class="in"><span class="top"><span><b>${esc(g.name)}</b><small>${r.all ? `<b>${r.all}</b> merged, target ${g.target}` : r.op ? `${plural(r.op, "open PR")}, none merged yet` : "None merged"}</small></span>
          ${a ? `<span class="rank"><b>${nth(a.rank)}</b><small>of ${num(ranks[a.repo].people)}</small></span>` : tag(r.band)}</span>
          ${r.all ? `<span class="bar"><i style="width:${Math.min(100, 100 * r.all / g.target)}%"></i></span>` : ""}</span>`;
      }).join("") || `<span class="in"><small>${plural(u.ext, "PR")} merged outside GSoC orgs</small></span>`}
      ${more > 0 || u.sel ? `<span class="foot">${more > 0 ? `<span>${plural(more, "more org")}</span>` : ""}${u.sel ? "<span>Selected in 2026</span>" : ""}</span>` : ""}</button>`;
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
    const people = here[o.slug] || [], any = o.vals.filter(Boolean).length;
    return `<article class="o"><div><h3>${esc(o.name)}</h3><p class="dim">${esc(o.tech.slice(0, 4).join(", "))}</p></div>
      <p class="big">${o.next === false ? `<b>Not in ${meta.year + 1}</b><span>It isn't on Google's list.</span>` : `<b>About ${plural(o.exp, "project")}</b><span>expected in ${meta.year + 1}, likely ${span(o)}</span>`}</p>
      ${orgChart(o)}
      <dl><div><dt>Average a year</dt><dd>${o.avg} <small>over ${plural(o.took, "year")}</small></dd></div>
        <div><dt>${o.next === null ? "Chance it returns" : `In GSoC ${meta.year + 1}`}</dt><dd>${o.next === null ? `${o.back}%` : o.next ? "Yes" : "No"}</dd></div>
        <div><dt>Merged PRs to aim for</dt><dd>${o.target} <small>${BASIS[o.basis]()}</small></dd></div></dl>
      <p class="note">${o.own ? `Target from ${o.vals.length} people selected ${o.basis === "last" ? `in ${meta.year}` : `from ${meta.years[0]} to ${meta.year}`}: ${any} had PRs merged that season, up to ${o.vals.at(-1)}.` : "Too few past contributors here to work out its own target."}</p>
      ${people.length ? `<div class="ppl">${people.slice(0, 5).map(u => `<button data-m="${esc(u.l)}">${esc(u.n || u.l)}</button>`).join("")}${people.length > 5 ? `<button data-org="${esc(o.slug)}">See all ${people.length}</button>` : ""}</div>` : ""}
      <div class="lnk">${[["Ideas", o.ideas], ["Guide", o.guide], ["AI policy", o.ai], ["Past projects", o.page]].filter(l => link(l[1])).map(l => `<a href="${link(l[1])}" target="_blank" rel="noopener">${l[0]}</a>`).join("")}</div></article>`;
  }).join("") || '<p class="dim">No orgs match.</p>';
  $("om").hidden = list.length <= shownO;
}

function scale(o, merged) {
  const max = Math.max(...o.vals, merged, o.target), at = v => 100 * Math.sqrt(v / max), x = at(merged);
  return `<div class="scale" role="img" aria-label="${merged} merged in total. Past selected contributors ranged from ${o.vals[0]} to ${o.vals.at(-1)}.">${o.vals.map(v => `<i style="left:${at(v)}%"></i>`).join("")}<b style="left:${x}%"></b><span style="${x > 55 ? `right:${100 - x}%` : `left:${x}%`}">Total: ${merged}</span></div>
    <p class="note">Each short mark is one person the org selected ${o.basis === "last" ? `in ${meta.year}` : `from ${meta.years[0]} to ${meta.year}`}, by PRs merged in their season (${o.vals[0]} to ${o.vals.at(-1)}).</p>`;
}

function place(r, u) {
  if (!r.at) return "";
  const a = r.at, s = ranks[a.repo], repo = `<a href="https://github.com/${esc(a.repo)}" target="_blank" rel="noopener">${esc(a.repo)}</a>`;
  if (!a.all) return `<h4>Position</h4><p>Not ranked yet. Nothing is merged in this org yet. ${num(s.people)} people are contributing to ${repo}.</p>`;
  const me = [a.rank, u.l, a.all, a.m, true], rows = s.top.filter(t => t[0] <= 3 && t[1] !== u.l);
  for (const n of [a.up, me, a.down]) if (n && !rows.some(t => t[1] && t[1] === n[1])) rows.push(n);
  rows.sort((x, y) => x[0] - y[0] || y[2] - x[2] || (y[4] || 0) - (x[4] || 0));
  const max = Math.max(...rows.map(t => t[2]), 1);
  return `<h4>Position</h4><div class="pos"><b>${nth(a.rank)}</b><span>of ${num(s.people)} contributors to ${repo}, by total merged PRs across the org</span></div>
    ${a.up ? `<p>${plural(a.up[2] - a.all, "more merged PR")} to reach ${nth(a.up[0])}.</p>` : ""}
    <ol class="ladder">${rows.map((t, i) => `${i && t[0] - rows[i - 1][0] > 1 ? '<li class="gap" aria-hidden="true"></li>' : ""}<li${t[4] ? ' class="me"' : ""}><b>${t[0]}</b><span>${!t[1] ? "Another contributor" : t[4] ? esc(u.n || u.l) : `<a href="https://github.com/${esc(t[1])}" target="_blank" rel="noopener">${esc(t[1])}</a>`}<i style="width:${Math.max(1, 100 * t[2] / max)}%"></i></span><b>${num(t[2])}</b></li>`).join("")}</ol>
    <p class="note">${a.m ? `On PRs merged since 1 September alone: ${nth(a.fresh)}, with ${a.m}.` : "Nothing merged since 1 September."} This compares everyone who opened a PR in that repo since ${day(s.since)}, without bots and known maintainers. For other repos or periods, use <a href="https://gsoc-spy.vercel.app/" target="_blank" rel="noopener">GSoC Spy</a>.</p>`;
}

function show(login) {
  const u = members.find(m => m.l.toLowerCase() === login.toLowerCase());
  if (!u) return;
  const facts = [u.loc, `on GitHub since ${u.j}`, plural(u.r, "original public repo"), plural(u.f, "follower"), u.lang.join(", "), `found as ${u.src.join(", ")}`].filter(Boolean);
  const rows = u.orgs.map(r => {
    const o = bySlug[r.o], p = o.projects;
    return `<section class="org"><h3>${esc(o.name)} ${tag(r.band)}</h3>${place(r, u)}<h4>Merged PRs</h4><p><b>${r.all} merged in total</b>, against a target of ${o.target} (${BASIS[o.basis]()}). ${r.m} of them since 1 September. ${r.op} open, ${r.cl} closed. Last PR ${day(r.last, true)}.</p>
      ${o.own ? scale(o, r.all) : `<p class="note">Too few past contributors to compare here, so the target is last year's average across all of GSoC.</p>`}
      <h4>Projects</h4>${orgChart(o)}<p>${o.next === false ? `Not on the ${meta.year + 1} list.` : `About <b>${o.exp}</b> expected in ${meta.year + 1}, likely ${span(o)}${o.next ? ". It's confirmed for that year." : `, if the org returns (${o.back}% chance).`}`} It had ${p.at(-1)} in 2026, and ${o.avg} a year on average over ${plural(o.took, "year")}.${link(o.page) ? ` <a href="${link(o.page)}" target="_blank" rel="noopener">See past projects</a>` : ""}</p>
      ${r.tips.length ? `<h4>How to improve</h4><ul>${r.tips.map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
      ${r.prs.length ? `<h4>Largest merged PRs</h4><ul>${r.prs.map(x => `<li><a href="${link(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a> <small>${plural(x.s, "line")}</small></li>`).join("")}</ul>` : ""}</section>`;
  }).join("");
  const start = u.orgs.some(r => r.all) ? "" : `<section class="org"><h3>${u.orgs.length ? "Nothing merged in a GSoC org yet" : "No GSoC org yet"}</h3>
    <p>${plural(u.ext, "PR")} merged outside GSoC orgs.</p><h4>How to start</h4><ul><li>Pick one org and get its project running on your computer this week.</li><li>Fix one small, confirmed issue first, then build up steadily until proposals close on ${day(meta.timeline.proposal_deadline)}.</li><li>Join the org's chat and read its ideas list early.</li></ul>
    ${u.sug.length ? `<h4>Orgs that match their languages</h4><ul>${u.sug.map(s => `<li><a href="${link(bySlug[s].ideas)}" target="_blank" rel="noopener">${esc(bySlug[s].name)}</a> <small>${plural(bySlug[s].projects.at(-1), "project")} in 2026, target ${bySlug[s].target}</small></li>`).join("")}</ul>` : ""}</section>`;
  $("in").innerHTML = `<header class="dh">${avatar(u, 60)}<div><h2 id="dn">${esc(u.n || u.l)}</h2><a href="https://github.com/${esc(u.l)}" target="_blank" rel="noopener">github.com/${esc(u.l)}</a></div><button id="x">Close</button></header>
    <p class="note">${facts.map(esc).join(" · ")}</p>
    ${u.sel ? `<p><b>Selected for GSoC 2026</b> with ${esc(u.sel.org)}: ${esc(u.sel.title)}. Check the GSoC rules before applying for another term.</p>` : ""}<section class="act" id="act"></section>${rows}${start}`;
  const drawAct = () => {
    $("act").innerHTML = activity(u);
    $("pper").onchange = e => { setPeriod(e.target.value); drawAct(); $("pper").focus(); };
    for (const id of ["pfrom", "pto"]) if ($(id)) $(id).onchange = () => { setPeriod("own", $("pfrom").value, $("pto").value); drawAct(); $(id).focus(); };
  };
  drawAct();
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
  $("years").innerHTML = chart(meta.totals, { exp: meta.expected }, "GSoC projects");
  $("pp").textContent = `GSoC completes ${num(meta.average)} projects a year on average. Expect about ${num(meta.expected)} in ${meta.year + 1}, the average of the last three years. Google hasn't announced a number.`;
  $("dates").innerHTML = [["Accepted orgs announced", t.org_announce_public], ["Proposals open", t.contributor_proposals_open], ["Proposal deadline", t.proposal_deadline], ["Selections announced", t.project_announce_public]]
    .map(d => `<li class="${new Date(d[1]) < Date.now() ? "past" : ""}"><span>${d[0]}</span><b>${day(d[1], true)}</b></li>`).join("");
  $("msum").textContent = "Found through the club's repos, forks, stars, issues and rosters, so some may not be club members. Select anyone for details and tips.";
  const c = {};
  members.forEach(u => { c[standing(u)] = (c[standing(u)] || 0) + 1; });
  $("fb").innerHTML = [["", "All"], ...Object.entries(BANDS)].map(([k, l]) => `<button data-b="${k}" aria-pressed="${k === band}">${l} ${k ? c[k] || 0 : members.length}</button>`).join("");
  const org = $("fo").value;
  $("fo").innerHTML = '<option value="">All orgs</option>' + orgs.filter(o => members.some(u => u.orgs.some(r => r.o === o.slug))).sort((a, b) => a.name.localeCompare(b.name)).map(o => `<option value="${esc(o.slug)}">${esc(o.name)}</option>`).join("");
  $("fo").value = org;
  $("miss").hidden = !meta.missing.length;
  $("miss").innerHTML = `<summary>${plural(meta.missing.length, "listed account")} no longer on GitHub</summary><p class="dim" style="margin-top:12px">Deleted or renamed, so their work can't be loaded.</p><ul>${meta.missing.map(m => `<li>${esc(m.login)}${m.name ? ` (${esc(m.name)})` : ""}</li>`).join("")}</ul>`;
  $("osum").textContent = `All ${orgs.length} orgs from ${meta.year}. ${meta.announced ? `The ${meta.year + 1} list is out, and each card says if the org is on it.` : `The ${meta.year + 1} list is announced on ${day(t.org_announce_public)}, so treat every org as likely, not certain.`}`;
  $("zero").textContent = `Of ${num(meta.measured)} past contributors measured, ${num(meta.measured - meta.active)} had no merged PR we could find in their org that season. The target is a goal to aim for, not a requirement.`;
  $("rets").textContent = `Based on who came back in 2025 and 2026: ${meta.back[3]}% of orgs with three or more years in a row returned, ${meta.back[2]}% with two, and ${meta.back[1]}% with one.`;
  $("upd").textContent = `Checked GitHub on ${new Date(meta.updated).toLocaleString("en-GB", { day: "numeric", month: "long", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true })}.`;
}

$("q").oninput = $("fo").onchange = $("so").onchange = () => { shownM = STEP; drawMembers(); };
$("per").innerHTML = periodOptions();
$("per").onchange = e => setPeriod(e.target.value);
$("from").onchange = $("to").onchange = () => setPeriod("own", $("from").value, $("to").value);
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

// The newest data is in the repo, refreshed by its GitHub Action. The copy deployed with the site is the backup.
const SOURCES = ["https://raw.githubusercontent.com/Sahitya0805/devforge-gsoc-tracker/main/public/data/site.json", "/data/site.json"];

async function load(url) {
  const r = await fetch(url, { cache: "no-cache", signal: AbortSignal.timeout(12000) });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  const d = await r.json();
  if (d.meta.v !== 2) throw new Error(`${url}: made for another version of this page`);
  return d;
}

function use(d) {
  ({ members, orgs, meta, standing: ranks } = d);
  bySlug = Object.fromEntries(orgs.map(g => [g.slug, g]));
  here = {};
  for (const u of members) for (const r of u.orgs) if (r.all || r.op) (here[r.o] ??= []).push(u);
  fill(); drawMembers(); drawOrgs();
}

// Pages left open pick up new data too, but never while someone is reading a profile.
let checked = Date.now();
async function recheck() {
  if (document.hidden || $("dlg").open || Date.now() - checked < 5 * 60e3) return;
  checked = Date.now();
  const d = await load(SOURCES[0]).catch(() => null);
  if (d && d.meta.updated > meta.updated && !$("dlg").open) use(d);
}

load(SOURCES[0]).catch(err => { console.warn(err); return load(SOURCES[1]); }).then(d => {
  use(d); route();
  setInterval(recheck, 60e3);
  document.addEventListener("visibilitychange", recheck);
}).catch(err => { console.error(err); $("mt").innerHTML = '<p>The data didn\'t load. Check your connection and reload the page.</p>'; });
