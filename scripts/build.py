"""Turn collected data into the one JSON file the site loads. No network access."""
import collections
import datetime as dt
import hashlib
import json
import math
import statistics as st

from common import DATA, OUT, norm, write_site
from history import estimate, size
from standing import club_counts, main_repos, table

CAP = 100          # one veteran with 400 merged PRs must not set the target for everyone
MIN_PEOPLE = 3     # fewer people with merged PRs than this is too few for an average
RANK = {"strong": 4, "track": 3, "building": 2, "open": 1, "none": 0}
TAGS = {"Python": ["python"], "TypeScript": ["typescript", "javascript", "react", "node.js"], "JavaScript": ["javascript", "react", "node.js"],
        "Java": ["java"], "C++": ["c++", "c/c++"], "C": ["c", "c/c++"], "Rust": ["rust"], "Go": ["go", "golang"],
        "Jupyter Notebook": ["python", "machine learning"], "Kotlin": ["kotlin"], "Dart": ["dart", "flutter"], "HTML": ["javascript", "html"],
        "CSS": ["javascript", "css"], "PHP": ["php"], "Ruby": ["ruby"], "Swift": ["swift"]}


def target_of(counts):
    """Average merged PRs among selected people who had any, rounded up. Needs a non-empty list."""
    return math.ceil(st.mean(min(c, CAP) for c in counts if c))


def basis_of(last_year, every_year):
    """Which people set an org's target: last year's, else every year's, else everyone in GSoC last year."""
    enough = lambda counts: sum(c > 0 for c in counts) >= MIN_PEOPLE
    return "last" if enough(last_year) else "all" if enough(every_year) else "gsoc"


def range_start(counts):
    """Merged PRs at which someone is inside the range the org usually selects (lower quartile)."""
    active = sorted(c for c in counts if c)
    return max(2, math.ceil(st.quantiles(active, n=4, method="inclusive")[0]))


def band_of(merged, opened, org):
    """merged is everything the member ever got merged in this org."""
    if merged >= org["target"] and org["own"]:
        return "strong"
    if merged >= org["low"]:
        return "track"
    return "building" if merged else "open" if opened else "none"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def tips(org, merged, opened, closed, prs, now, deadline):
    out, gap = [], org["target"] - merged
    if gap > 0 and now.date() <= deadline:
        out.append(f"Get {plural(gap, 'more PR')} merged by {deadline.day} {deadline:%B} to reach the target of {org['target']}.")
    elif gap <= 0:
        out.append("Your merge count matches people this org selected. Put the effort into the proposal: pick an idea, talk to its mentor and ask for a draft review.")
    if len(closed) >= 3 and len(closed) >= merged:
        out.append(f"{len(closed)} PRs were closed without merging, against {merged} merged. Get a maintainer's OK on the issue before writing code, and keep each PR to one change.")
    stale = sum((now - when(p)).days > 30 for p in opened)
    if stale:
        out.append(f"{plural(stale, 'open PR')} {'has' if stale == 1 else 'have'} waited over 30 days. Rebase, answer review comments, then ask politely for a review.")
    idle = (now - max(map(when, prs))).days
    if idle > 45:
        out.append(f"No new PR here for {idle} days. Mentors notice steady activity before proposals open.")
    sizes = [p["size"] for p in prs if p["state"] == "MERGED"]
    if len(sizes) >= 2 and st.median(sizes) <= 15:
        out.append(f"Your typical merged PR changes {round(st.median(sizes))} lines. Take on a real bug or small feature to show you can handle a project.")
    if org["projects"][-1] <= 3:
        out.append(f"Only {plural(org['projects'][-1], 'project')} completed here in 2026. Prepare a second org as a backup.")
    if org["ai"]:
        out.append("This org has an AI policy. Read it before your next PR.")
    return out


def outlook(counts, errors):
    """Average projects per year, and the expected number next year with the range that held 8 times in 10."""
    if not counts:
        return {"avg": 0, "exp": None}
    expected = estimate(counts)
    low, high = errors[size(expected)]
    scale = expected if size(expected) == 2 else 1
    return {"avg": round(st.mean(counts), 1), "exp": max(1, round(expected)),
            "span": [max(1, round(expected + low * scale)), max(1, round(expected + high * scale))]}


def when(pr):
    return dt.datetime.fromisoformat(pr["created"].replace("Z", "+00:00"))


def load_orgs():
    gsoc = json.loads((DATA / "gsoc.json").read_text())
    owners = json.loads((DATA / "owners.json").read_text())
    names = {int(y): set(v) for y, v in gsoc["names"].items()}
    counts, latest, dates = collections.defaultdict(list), collections.defaultdict(list), []
    for year in gsoc["years"]:
        for slug, rows in json.loads((DATA / "benchmark" / f"{year}.json").read_text())["orgs"].items():
            counts[slug] += [len(r) if isinstance(r, list) else r for r in rows]
            if year == gsoc["year"]:
                dates += rows
                latest[slug] = [len(r) for r in rows]
    overall = [c for v in counts.values() for c in v]

    def streak(name, last):
        n = 0
        while name in names.get(last - n, ()):
            n += 1
        return min(n, 3)
    came = collections.defaultdict(lambda: [0, 0])
    for year in (2025, 2026):
        for name in names[year - 1]:
            k = streak(name, year - 1)
            came[k][0] += name in names[year]
            came[k][1] += 1
    back = {k: round(100 * a / b) for k, (a, b) in came.items()}
    orgs = {}
    for o in gsoc["orgs"]:
        slug = o["slug"]
        basis = basis_of(latest[slug], counts[slug])
        v = sorted(latest[slug] if basis == "last" else counts[slug])
        base, k = ([len(d) for d in dates] if basis == "gsoc" else v), streak(norm(o["name"]), gsoc["year"])
        orgs[o["slug"]] = {**o, "vals": v, "own": basis != "gsoc", "basis": basis, "target": target_of(base), "low": range_start(base), "streak": k, "back": back[k]}
    return gsoc, orgs, {x: s for s, l in owners.items() for x in l}, overall, dates, back


def suggest(user, orgs):
    def score(o):
        tech = {t.lower() for t in o["tech"]}
        return sum(3 - i for i, l in enumerate(user["langs"]) if tech & set(TAGS.get(l, [])))
    fit = [(score(o), hashlib.md5((user["login"] + s).encode()).hexdigest(), s) for s, o in orgs.items()
           if o["projects"][-1] >= 4 and o["streak"] >= 2 and score(o)]
    return [s for _, _, s in sorted(fit, reverse=True)[:3]]


def main(now=None):
    raw = json.loads((DATA / "cache" / "people.json").read_text())
    aliases = json.loads((DATA / "aliases.json").read_text())
    now = now or dt.datetime.now(dt.timezone.utc)
    gsoc, orgs, by_owner, overall, dates, back = load_orgs()
    past = json.loads((DATA / "history.json").read_text())
    owners = json.loads((DATA / "owners.json").read_text())
    repos = main_repos(raw["people"], owners)
    for slug, o in orgs.items():
        h = past["orgs"][slug]
        o.update(outlook(list(h["years"].values()), past["errors"]), took=len(h["years"]), first=min(h["years"], default=None), page=h["page"], next=h["next"],
                 hist=[h["years"].get(str(y)) for y in range(2016, gsoc["year"] + 1)])
    deadline = dt.date.fromisoformat(gsoc["timeline"]["proposal_deadline"])
    season = f"{deadline.year - 1}-09-01"
    club, saved = club_counts(raw["people"], owners, season)[0], json.loads((DATA / "standing.json").read_text())
    standing = {repo: table(saved[repo], who) for repo, who in club.items() if repo in saved}
    members = []
    for key, u in raw["people"].items():
        groups, elsewhere = collections.defaultdict(list), []
        for p in u["prs"]:
            if p["owner"] == key:
                continue
            if p["owner"] in by_owner:
                groups[by_owner[p["owner"]]].append(p)
            elif p["state"] == "MERGED":
                elsewhere.append(p["merged"][:10])
        rows = []
        for slug, prs in groups.items():
            split = {s: [p for p in prs if p["state"] == s] for s in ("MERGED", "OPEN", "CLOSED")}
            m, o, c = split["MERGED"], split["OPEN"], split["CLOSED"]
            fresh = sum(p["merged"][:10] >= season for p in m)
            rows.append({"o": slug, "m": fresh, "all": len(m), "op": len(o), "cl": len(c), "band": band_of(len(m), len(o), orgs[slug]),
                         "last": max(p["created"] for p in prs)[:10], "tips": tips(orgs[slug], len(m), o, c, prs, now, deadline),
                         # Every PR, newest first: [day opened, day merged or null, state, link after github.com/, title]
                         "log": [[p["created"][:10], (p["merged"] or "")[:10] or None, p["state"][0], p["url"].split("github.com/")[1], p["title"]]
                                 for p in sorted(prs, key=lambda p: p["created"], reverse=True)],
                         "prs": [{"t": p["title"], "u": p["url"], "s": p["size"]} for p in sorted(m, key=lambda p: -p["size"])[:3]]})
        for r in rows:
            repo = repos[key, r["o"]]
            place = standing.get(repo, {}).get("club", {}).get(key)
            if place:
                r["at"] = {"repo": repo, "rank": place[0], "fresh": place[1], "all": place[2], "m": place[3], "up": place[4], "down": place[5]}
        rows.sort(key=lambda r: (-RANK[r["band"]], -r["all"], -r["op"]))
        members.append({"l": u["login"], "n": u["name"] or u["roster"] or "", "a": u["avatar"], "loc": u["location"] or "", "j": u["created"][:4],
                        "f": u["followers"], "r": u["repos"], "lang": u["langs"], "src": u["src"], "ext": len(elsewhere), "extd": sorted(elsewhere, reverse=True), "orgs": rows,
                        "sug": [] if any(r["all"] for r in rows) else suggest(u, orgs), "sel": gsoc["selected"].get(key)})
    members.sort(key=lambda u: (-(RANK[u["orgs"][0]["band"]] if u["orgs"] else -1), -(u["orgs"][0]["all"] if u["orgs"] else 0), -u["ext"], u["l"].lower()))
    then = min(now.date().replace(year=now.year - 1, day=min(now.day, 28)) if now.month == 2 else now.date().replace(year=now.year - 1),
               dt.date.fromisoformat(json.loads((DATA / "benchmark" / f"{gsoc['year']}.json").read_text())["deadline"]))
    groups = lambda counts: [sum(a <= c <= b for c in counts) for a, b in ((0, 0), (1, 2), (3, 9), (10, 24), (25, 10**9))]
    early = [sum(d <= then.isoformat() for d in ds) for ds in dates]
    meta = {"v": 2, "updated": now.strftime("%Y-%m-%dT%H:%MZ"), "then": then.isoformat(), "year": gsoc["year"], "years": gsoc["years"], "listed": gsoc["listed"],
            "early": groups(early), "final": groups([len(d) for d in dates]), "measuredLatest": len(dates), "measured": len(overall),
            "active": sum(c > 0 for c in overall), "target": target_of([len(d) for d in dates]), "back": back, "timeline": gsoc["timeline"], "season": season, "announced": past["announced"],
            "expected": round(st.mean(gsoc["listed"][-3:]), -1), "average": round(st.mean(past["totals"].values())), "since": int(min(past["totals"])), "totals": list(past["totals"].values()),
            "missing": [m for m in raw["missing"] if m["login"].lower() not in aliases]}
    OUT.mkdir(parents=True, exist_ok=True)
    keep = ("slug", "name", "tech", "cat", "ideas", "guide", "ai", "projects", "vals", "own", "basis", "target", "low", "streak", "back", "avg", "exp", "span", "took", "first", "page", "next", "hist")
    # One file, so the page can never mix members from one update with rankings from another.
    write_site(OUT / "site.json", {"meta": meta, "standing": {r: {k: t[k] for k in ("since", "people", "top")} for r, t in standing.items()},
                                   "orgs": [{k: o[k] for k in keep} for o in orgs.values()], "members": members})
    print(len(members), "members,", len(orgs), "orgs,", dict(collections.Counter(u["orgs"][0]["band"] if u["orgs"] else "no org" for u in members)))


if __name__ == "__main__":
    main()
