"""Where each member stands in an org, among the people contributing to the same main repo.

The idea follows GSoC Spy (gsoc-spy.vercel.app): list a repo's recent PRs, leave out maintainers and
bots, and count per person. Anyone who merges other people's PRs counts as a maintainer too,
because GitHub hides many memberships. People are then ranked on total merged PRs across all of the org's repos.

Measuring every repo takes minutes, so each run does the ones measured longest ago. build.py ranks
members against the saved counts using their newest numbers. Use --all to measure everything."""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys

from common import DATA, gh, graphql

BATCH = 14         # repos measured per run
PAGES = 20         # newest 2,000 PRs per repo; the window start is saved when that cuts the season short
STAFF = {"OWNER", "MEMBER", "COLLABORATOR"}
BOTS = re.compile(r"bot$|^bot-|^miss-islington$", re.I)   # accounts GitHub lists as people
FILE = DATA / "standing.json"


def main_repos(people, owners):
    """{(login, org slug): repo} using the repo with most merged PRs, then most PRs."""
    by_owner, picks = {x: s for s, l in owners.items() for x in l}, {}
    for key, user in people.items():
        seen = collections.defaultdict(collections.Counter)
        for p in user["prs"]:
            if p["owner"] in by_owner and p["owner"] != key:
                seen[by_owner[p["owner"]]]["/".join(p["url"].split("/")[3:5])] += 10_000 * (p["state"] == "MERGED") + 1
        for slug, repos in seen.items():
            picks[key, slug] = max(sorted(repos), key=repos.get)
    return picks


def recent(repo, season):
    """People who opened a PR since the season began: {login: {staff, merged, before}} and the window start."""
    owner, name = repo.split("/")
    people, mergers, cursor, start = {}, set(), None, season
    for page in range(PAGES):
        data = graphql("""query($o:String!,$n:String!,$c:String){repository(owner:$o,name:$n){pullRequests(first:100,after:$c,orderBy:{field:CREATED_AT,direction:DESC}){
          pageInfo{hasNextPage endCursor} nodes{createdAt state authorAssociation mergedBy{login} author{__typename login}}}}}""", o=owner, n=name, c=cursor)["repository"]
        if not data:
            return None, None
        prs = data["pullRequests"]
        for p in prs["nodes"]:
            if p["createdAt"][:10] < season or not p["author"] or p["author"]["__typename"] != "User":
                continue
            if p["mergedBy"] and p["mergedBy"]["login"] != p["author"]["login"]:
                mergers.add(p["mergedBy"]["login"])
            one = people.setdefault(p["author"]["login"], {"staff": False, "merged": 0, "before": False})
            one["merged"] += p["state"] == "MERGED"
            one["before"] |= p["authorAssociation"] == "CONTRIBUTOR"   # has a commit in the repo already
            one["staff"] |= p["authorAssociation"] in STAFF
        last = prs["nodes"][-1]["createdAt"][:10] if prs["nodes"] else ""
        if not prs["pageInfo"]["hasNextPage"] or last < season:
            break
        cursor = prs["pageInfo"]["endCursor"]
        if page == PAGES - 1:
            start = last
    for login in mergers & people.keys():
        people[login]["staff"] = True
    return people, start


def totals(owners, logins, season):
    """Merged PRs across the whole org for each login: {login: {total, season}}."""
    where, out = " ".join(f"user:{o}" for o in owners), {}
    for i in range(0, len(logins), 15):
        part = logins[i:i + 15]
        data = graphql("{" + " ".join(
            f'{k}{j}:search(type:ISSUE,query:"is:pr is:merged is:public {where} author:{l}{extra}"){{issueCount}}'
            for j, l in enumerate(part) for k, extra in (("a", ""), ("s", f" merged:>={season}"))) + "}")
        out.update({l: {"total": data[f"a{j}"]["issueCount"], "season": data[f"s{j}"]["issueCount"]} for j, l in enumerate(part)})
    return out


def count_in_repo(login, repo, season):
    """Count from the repo's own list, for accounts that GitHub leaves out of search. Covers this repo only."""
    pages = gh(["--paginate", f"repos/{repo}/issues?state=closed&creator={login}&per_page=100", "--jq", ".[].pull_request.merged_at // empty"])
    dates = (pages or "").split()
    return {"total": len(dates), "season": sum(d[:10] >= season for d in dates)}


def measure(repo, owners, season):
    people, start = recent(repo, season)
    if people is None:
        return None
    people = {l: r for l, r in people.items() if not (r["staff"] or BOTS.search(l))}
    counts = totals(owners, list(people), season)
    for login, seen in people.items():
        if counts[login]["total"] < max(seen["merged"], seen["before"]):
            counts[login] = max(counts[login], count_in_repo(login, repo, season), key=lambda c: c["total"])
    return {"since": start, "rows": sorted([l, c["total"], c["season"]] for l, c in counts.items())}


def club_counts(people, owners, season):
    """{repo: {login: [login, total, season]}} for members, from the PRs already collected, and {repo: org slug}."""
    club, slugs = collections.defaultdict(dict), {}
    for (key, slug), repo in main_repos(people, owners).items():
        dates = [p["merged"][:10] for p in people[key]["prs"] if p["owner"] in owners[slug] and p["owner"] != key and p["state"] == "MERGED"]
        club[repo][key] = [people[key]["login"], len(dates), sum(d >= season for d in dates)]
        slugs[repo] = slug
    return club, slugs


def table(saved, club):
    """Rank members (newest counts) among everyone else (saved counts). Ties share a place."""
    rows = [r for r in saved["rows"] if r[0].lower() not in club] + list(club.values())
    rows.sort(key=lambda r: (-r[1], -r[2], r[0].lower()))
    place = lambda r, field=1: 1 + sum(x[field] > r[field] for x in rows)
    show = lambda r: [place(r), r[0] or None, r[1], r[2]]
    out = {}
    for i, r in enumerate(rows):
        if r[0].lower() in club:
            above = [x for x in rows[:i] if x[1] > r[1]]
            out[r[0].lower()] = [place(r), place(r, 2), r[1], r[2], show(above[-1]) if above else None, show(rows[i + 1]) if i + 1 < len(rows) else None]
    return {"since": saved["since"], "people": len(rows), "top": [show(r) for r in rows[:5] if r[0] and r[1]], "club": out}


def season_start():
    return f'{int(json.loads((DATA / "gsoc.json").read_text())["timeline"]["proposal_deadline"][:4]) - 1}-09-01'


def main():
    people = json.loads((DATA / "cache" / "people.json").read_text())["people"]
    owners = json.loads((DATA / "owners.json").read_text())
    hidden = {l.strip().lower() for l in (DATA / "exclude.txt").read_text().splitlines() if l.strip() and l[0] != "#"}
    season = season_start()
    _, slugs = club_counts(people, owners, season)
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    saved = {r: s for r, s in saved.items() if r in slugs and "rows" in s and s["since"] >= season}
    queue = sorted(slugs, key=lambda r: (saved.get(r, {}).get("at", ""), r))
    new = sum(r not in saved for r in slugs)
    queue = queue if "--all" in sys.argv else queue[:max(BATCH, new)]

    def job(repo):
        try:
            return repo, measure(repo, owners[slugs[repo]], season)
        except Exception as error:  # one busy repo must not lose the others; its saved counts stay
            print("kept old counts for", repo, str(error)[:120])
            return repo, None
    with cf.ThreadPoolExecutor(5) as pool:
        for repo, found in pool.map(job, queue):
            if found:
                found["rows"] = [["" if r[0].lower() in hidden else r[0], *r[1:]] for r in found["rows"]]
                saved[repo] = {**found, "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}
    FILE.write_text("{\n" + ",\n".join(f"{json.dumps(r)}: {json.dumps(saved[r])}" for r in sorted(saved)) + "\n}\n")
    print(len(queue), "repos measured,", len(saved), "saved,", sum(len(s["rows"]) for s in saved.values()), "people, oldest", min(s["at"] for s in saved.values()))


if __name__ == "__main__":
    main()
