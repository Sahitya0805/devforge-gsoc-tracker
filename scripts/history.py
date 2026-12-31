"""Project history per org from gsocorganizations.dev, and an estimate for the coming year. Asks that
site once a day, so an org is marked confirmed as soon as that site lists it for the new year."""
import datetime as dt
import json
import re
import statistics as st
import urllib.request

from common import DATA, norm

SITE = "https://www.gsocorganizations.dev"
API = "https://api.gsocorganizations.dev/organizations.json"
# Orgs that Google and gsocorganizations.dev spell differently.
OTHER_NAME = {"GNU Mailman": "GNU Mailman Project", "Ceph": "Ceph Foundation", "Apache Software Foundation": "The Apache Software Foundation",
              "OpenMS Inc": "OpenMS"}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; org-stats)"})
    with urllib.request.urlopen(request, timeout=90) as r:
        return r.read().decode()


def key(name):
    return re.sub(r"[\W_]", "", name.lower())


def estimate(counts):
    """60% last year, 40% the time before. counts are projects per year taken part, oldest first."""
    return counts[-1] if len(counts) == 1 else .6 * counts[-1] + .4 * counts[-2]


def size(expected):
    return 0 if expected < 4 else 1 if expected < 10 else 2


def past_errors(histories, years):
    """Actual minus estimated projects for orgs that came back, grouped by org size: [10th, 90th percentile]."""
    groups = [[], [], []]
    for year in years:
        for h in histories:
            before = [h[y] for y in sorted(h) if y < year and h[y]]
            if h.get(year) and h.get(year - 1):
                guess = estimate(before)
                groups[size(guess)].append((h[year] - guess) / (1 if size(guess) < 2 else guess))
    cuts = [st.quantiles(g, n=10) for g in groups]
    return [[round(c[0], 2), round(c[-1], 2)] for c in cuts]


def main():
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if (DATA / "history.json").exists() and json.loads((DATA / "history.json").read_text()).get("checked") == today:
        return print("already checked today")
    gsoc = json.loads((DATA / "gsoc.json").read_text())
    latest, coming = gsoc["year"], gsoc["year"] + 1
    listed = {key(o["name"]): {int(y): v["num_projects"] for y, v in o["years"].items()} for o in json.loads(fetch(API))}
    pages = {key(p): p for p in re.findall(r"/organization/([^/<]+)/", fetch(SITE + "/sitemap.xml"))}
    announced = sum(coming in h for h in listed.values()) > 50
    out, missing = {}, []
    for o in gsoc["orgs"]:
        k = key(OTHER_NAME.get(o["name"], o["name"]))
        theirs = listed.get(k)
        if theirs is None:
            missing.append(o["name"])
        years = {y: n for y, n in (theirs or {}).items() if y <= latest and n}
        # Google's own counts win for the years this project already holds.
        years.update({y: n for y, n in zip(gsoc["years"], o["projects"]) if n})
        out[o["slug"]] = {"years": dict(sorted(years.items())), "page": f"{SITE}/organization/{pages[k]}/" if k in pages else None,
                          "next": (coming in (theirs or {})) if announced and theirs else None}
    errors = past_errors(list(listed.values()), range(latest - 4, latest + 1))
    totals = {y: sum(h.get(y, 0) for h in listed.values()) for y in range(2016, latest + 1)}
    totals.update(zip(gsoc["years"], gsoc["listed"]))
    (DATA / "history.json").write_text(json.dumps({"checked": today, "coming": coming, "announced": announced, "errors": errors, "totals": totals, "orgs": out}, indent=0, sort_keys=True) + "\n")
    print(len(out), "orgs with history,", "no match:", missing, "| no page:", [s for s, o in out.items() if not o["page"]], "| errors", errors, "| totals", totals)


if __name__ == "__main__":
    main()
