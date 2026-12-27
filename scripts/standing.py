"""Where each member stands among the people contributing to their main repo in an org.

The idea follows GSoC Spy (gsoc-spy.vercel.app): list a repo's recent PRs, leave out maintainers and
bots, and count per person. Anyone who merges other people's PRs counts as a maintainer too,
because GitHub hides many memberships. People are then ranked on total merged PRs in that repo."""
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
    """People who opened a PR since the season began: {login: {merged, opened, staff, known}} and the window start."""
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
            one = people.setdefault(p["author"]["login"], {"merged": 0, "opened": 0, "staff": False, "known": False})
            one["opened"] += 1
            one["merged"] += p["state"] == "MERGED"
            one["staff"] |= p["authorAssociation"] in STAFF
            one["known"] |= p["authorAssociation"] == "CONTRIBUTOR" or p["state"] == "MERGED"
        last = prs["nodes"][-1]["createdAt"][:10] if prs["nodes"] else ""
        if not prs["pageInfo"]["hasNextPage"] or last < season:
            break
        cursor = prs["pageInfo"]["endCursor"]
        if page == PAGES - 1:
            start = last
    for login in mergers & people.keys():
        people[login]["staff"] = True
    return people, start


def totals(repo, logins):
    """All-time merged PRs in the repo for each login."""
    out = {}
    for i in range(0, len(logins), 25):
        part = logins[i:i + 25]
        data = graphql("{" + " ".join(f'a{j}:search(type:ISSUE,query:"is:pr is:merged repo:{repo} author:{l}"){{issueCount}}' for j, l in enumerate(part)) + "}")
        out.update({l: data[f"a{j}"]["issueCount"] for j, l in enumerate(part)})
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


def measure(repo, club, season, landed):
    people, start = recent(repo, season)
    if people is None:
        return None
    lower = {l.lower(): l for l in people}
    for l in club:
        people.setdefault(lower.get(l.lower(), l), {"merged": 0, "opened": 0, "staff": False, "known": True})
    ours = {l.lower() for l in club}
    people = {l: r for l, r in people.items() if l.lower() in ours or not (r["staff"] or BOTS.search(l))}
    total = totals(repo, [l for l, r in people.items() if r["known"]])
    rows = {l: {"total": total.get(l, 0) + landed.get((l.lower(), repo), 0), "season": r["merged"]} for l, r in people.items()}
    return {"since": start, "rows": rows}


def main():
    people = json.loads((DATA / "cache" / "people.json").read_text())["people"]
    owners = json.loads((DATA / "owners.json").read_text())
    deadline = dt.date.fromisoformat(json.loads((DATA / "gsoc.json").read_text())["timeline"]["proposal_deadline"])
    season = f"{deadline.year - 1}-09-01"
    hidden = {l.strip().lower() for l in (DATA / "exclude.txt").read_text().splitlines() if l.strip() and l[0] != "#"}
    old = json.loads(FILE.read_text()) if FILE.exists() else {}
    picks, club = main_repos(people, owners), collections.defaultdict(list)
    for (key, _), repo in picks.items():
        club[repo].append(people[key]["login"])
    landed = collections.Counter((key, "/".join(p["url"].split("/")[3:5])) for key, u in people.items() for p in u["prs"] if p.get("hand"))

    def job(repo):
        try:
            return repo, measure(repo, club[repo], season, landed)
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
