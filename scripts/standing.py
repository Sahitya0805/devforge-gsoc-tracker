"""Where each member stands in an org, among the people contributing to the same main repo.

The idea follows GSoC Spy (gsoc-spy.vercel.app): list a repo's recent PRs, leave out maintainers and
bots, and count per person. Anyone who merges other people's PRs counts as a maintainer too,
because GitHub hides many memberships. People are then ranked on total merged PRs across all of the org's repos."""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import re

from common import DATA, graphql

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
    """People who opened a PR since the season began: {login: {staff}} and the window start."""
    owner, name = repo.split("/")
    people, mergers, cursor, start = {}, set(), None, season
    for page in range(PAGES):
        data = graphql("""query($o:String!,$n:String!,$c:String){repository(owner:$o,name:$n){pullRequests(first:100,after:$c,orderBy:{field:CREATED_AT,direction:DESC}){
          pageInfo{hasNextPage endCursor} nodes{createdAt authorAssociation mergedBy{login} author{__typename login}}}}}""", o=owner, n=name, c=cursor)["repository"]
        if not data:
            return None, None
        prs = data["pullRequests"]
        for p in prs["nodes"]:
            if p["createdAt"][:10] < season or not p["author"] or p["author"]["__typename"] != "User":
                continue
            if p["mergedBy"] and p["mergedBy"]["login"] != p["author"]["login"]:
                mergers.add(p["mergedBy"]["login"])
            one = people.setdefault(p["author"]["login"], {"staff": False})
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


def rank(rows, login, field):
    """1 + how many people have more. Ties share a place."""
    mine = rows[login][field]
    return 1 + sum(r[field] > mine for r in rows.values())


def neighbours(rows, order, login, hidden):
    """The closest person with more merged PRs, and the next one down: [rank, login, total, season]."""
    show = lambda l: [rank(rows, l, "total"), None if l.lower() in hidden else l, rows[l]["total"], rows[l]["season"]]
    i = order.index(login)
    above = [l for l in order[:i] if rows[l]["total"] > rows[login]["total"]]
    return [show(above[-1]) if above else None, show(order[i + 1]) if i + 1 < len(order) else None]


def measure(repo, club, owners, season):
    """club is {login: {total, season}}, counted from the PRs we already hold so it matches the profile."""
    people, start = recent(repo, season)
    if people is None:
        return None
    ours = {l.lower() for l in club}
    others = [l for l, r in people.items() if l.lower() not in ours and not (r["staff"] or BOTS.search(l))]
    return {"since": start, "rows": {**totals(owners, others, season), **club}}


def main():
    people = json.loads((DATA / "cache" / "people.json").read_text())["people"]
    owners = json.loads((DATA / "owners.json").read_text())
    deadline = dt.date.fromisoformat(json.loads((DATA / "gsoc.json").read_text())["timeline"]["proposal_deadline"])
    season = f"{deadline.year - 1}-09-01"
    hidden = {l.strip().lower() for l in (DATA / "exclude.txt").read_text().splitlines() if l.strip() and l[0] != "#"}
    old = json.loads(FILE.read_text()) if FILE.exists() else {}
    picks, club = main_repos(people, owners), collections.defaultdict(dict)
    slugs = {}
    for (key, slug), repo in picks.items():
        mine = [p for p in people[key]["prs"] if p["owner"] in owners[slug] and p["owner"] != key and p["state"] == "MERGED"]
        club[repo][people[key]["login"]] = {"total": len(mine), "season": sum(p["merged"][:10] >= season for p in mine)}
        slugs[repo] = slug

    def job(repo):
        try:
            return repo, measure(repo, club[repo], owners[slugs[repo]], season)
        except Exception as error:  # one busy repo must not lose the others; yesterday's ranking stays
            print("kept old ranking for", repo, str(error)[:120])
            return repo, None
    with cf.ThreadPoolExecutor(5) as pool:
        result = dict(pool.map(job, sorted(club)))
    out = {}
    for repo, found in result.items():
        if not found:
            if repo in old:
                out[repo] = old[repo]
            continue
        rows = found["rows"]
        top = sorted(rows, key=lambda l: (-rows[l]["total"], -rows[l]["season"], l.lower()))
        out[repo] = {"since": found["since"], "people": len(rows),
                     "top": [[rank(rows, l, "total"), l, rows[l]["total"], rows[l]["season"]] for l in top[:5] if l.lower() not in hidden and rows[l]["total"]],
                     "club": {l.lower(): [rank(rows, l, "total"), rank(rows, l, "season"), rows[l]["total"], rows[l]["season"], *neighbours(rows, top, l, hidden)]
                              for l in rows if l.lower() in {c.lower() for c in club[repo]}}}
    FILE.write_text(json.dumps(out, indent=0, sort_keys=True) + "\n")
    print(len(out), "repos ranked,", sum(r["people"] for r in out.values()), "people compared,", sum(r["since"] > season for r in out.values()), "with a shorter window")


if __name__ == "__main__":
    main()
