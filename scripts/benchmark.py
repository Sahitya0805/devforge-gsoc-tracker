"""Yearly job: how many PRs did past GSoC contributors get merged in the season they applied?

A season runs from 1 September to the proposal deadline, so years of older work don't count.

  python3 scripts/benchmark.py orgs     refresh data/gsoc.json from the public GSoC API
  python3 scripts/benchmark.py 2025     measure one year into data/benchmark/2025.json

GSoC published GitHub usernames only from 2026. For earlier years the username is worked
out from final report links, then kept only if that person really worked in the org.
"""
import collections
import concurrent.futures as cf
import json
import re
import sys
import urllib.parse
import urllib.request

from common import DATA, graphql, norm

LATEST = 2026
YEARS = range(2022, LATEST + 1)
API = "https://summerofcode.withgoogle.com/api"
RENAMED = {"openms": "openms inc"}   # an org's earlier name: the name it uses now
NOT_USERS = {"about", "gist", "orgs", "search", "users", "topics", "pulls", "issues", "features", "notifications"}


def org_key(name):
    return RENAMED.get(norm(name), norm(name))


def get(path):
    cache = DATA / "cache" / (re.sub(r"\W+", "_", path) + ".json")
    if not cache.exists():
        with urllib.request.urlopen(f"{API}/{path}", timeout=90) as r:
            body = r.read()
        cache.parent.mkdir(exist_ok=True)
        cache.write_bytes(body)
    return json.loads(cache.read_text())


def projects(year):
    return get(f"projects/?program_slug={year}&page_size=100")["entities"]["projects"]


def milestones(year):
    return {m["name"]: m["datetime"][:10] for m in get(f"program/{year}/")["milestones"]}


def direct_username(p):
    """Usernames stated outright by the project page."""
    url = urllib.parse.unquote(p.get("project_code_url") or "")
    tests = [(p.get("github_username"), r"^@?(?:https?://github\.com/)?([A-Za-z0-9-]+)/?$"), (p.get("github_url"), r"github\.com/([A-Za-z0-9-]+)"),
             (url, r"gist\.github\.com/([A-Za-z0-9-]+)/"), (url, r"//([A-Za-z0-9-]+)\.github\.io"), (url, r"author:@?([A-Za-z0-9-]+)")]
    for text, rule in tests:
        m = re.search(rule, (text or "").strip())
        if m:
            return m.group(1)


def resolve(items):
    """Fill in usernames from PR links, personal report repos and username-like display names."""
    checks = []
    for t in items:
        url, name = urllib.parse.unquote(t["p"].get("project_code_url") or ""), t["p"]["contributor_name"].strip()
        pull = re.search(r"github\.com/([\w-]+)/([\w.-]+)/pull/(\d+)", url)
        repo = re.search(r"github\.com/([A-Za-z0-9-]+)/([\w.-]+)", url)
        if pull:
            checks.append((t, f'repository(owner:"{pull[1]}",name:"{pull[2]}"){{pullRequest(number:{pull[3]}){{author{{login}}}}}}', "pull", name, ""))
        elif repo and repo[1].lower() not in NOT_USERS:
            checks.append((t, f'repositoryOwner(login:"{repo[1]}"){{__typename login ... on User{{name}}}}', "owner", name, repo[2]))
        if re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", name) and len(name) > 4:
            checks.append((t, f'user(login:"{name}"){{login}}', "name", name, ""))

    def look(batch):
        data = graphql("{" + " ".join(f"a{i}:{c[1]}" for i, c in enumerate(batch)) + "}")
        for i, (t, _, kind, name, repo) in enumerate(batch):
            hit = data.get(f"a{i}")
            if not hit or t.get("u"):
                continue
            if kind == "pull":
                t["u"] = ((hit.get("pullRequest") or {}).get("author") or {}).get("login")
            elif kind == "owner" and hit["__typename"] == "User":
                same = norm(name) in (norm(hit["name"] or ""), norm(hit["login"]))
                if same or re.search(r"gsoc|summer.of.code", repo, re.I):
                    t["u"] = hit["login"]
            elif kind == "name":
                t["u"], t["guess"] = hit["login"], True
    with cf.ThreadPoolExecutor(2) as pool:
        list(pool.map(look, [checks[i:i + 30] for i in range(0, len(checks), 30)]))


def measure(batch, owners, year, deadline):
    window = f"{year}-05-01..{year}-09-30"
    seen = graphql("{" + " ".join(
        f'w{i}:search(type:ISSUE,first:40,query:"is:pr is:public author:{t["u"]} -user:{t["u"]} created:{window}")'
        "{nodes{... on PullRequest{repository{owner{login}}}}}" for i, t in enumerate(batch)) + "}")
    todo = []
    for i, t in enumerate(batch):
        count = collections.Counter(n["repository"]["owner"]["login"].lower() for n in seen[f"w{i}"]["nodes"] if n)
        home = [o for o, k in count.most_common(1) if k >= 2]
        in_org = any(o in count for o in owners[t["org"]])
        # A display name can belong to a stranger, so a guess counts only with real work in the org.
        if in_org or (home and not t.get("guess")):
            scope = " ".join("user:" + o for o in dict.fromkeys(owners[t["org"]] + home))
            todo.append((t, f"is:pr is:merged is:public author:{t['u']} {scope} merged:{year - 1}-09-01..{deadline}"))
    if not todo:
        return []
    ask = "search(type:ISSUE,first:100,query:%s,after:%s){issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{mergedAt}}}"
    first = graphql("{" + " ".join(f"m{i}:" + ask % (json.dumps(q), "null") for i, (_, q) in enumerate(todo)) + "}")
    rows = []
    for i, (t, q) in enumerate(todo):
        page = first[f"m{i}"]
        total, dates = page["issueCount"], [n["mergedAt"][:10] for n in page["nodes"] if n]
        while year == LATEST and page["pageInfo"]["hasNextPage"]:
            page = graphql("{r:" + ask % (json.dumps(q), json.dumps(page["pageInfo"]["endCursor"])) + "}")["r"]
            dates += [n["mergedAt"][:10] for n in page["nodes"] if n]
        rows.append((t["org"], sorted(dates) if year == LATEST else total))
    return rows


def year_job(year):
    owners = json.loads((DATA / "owners.json").read_text())
    slugs = {norm(o["name"]): o["slug"] for o in json.loads((DATA / "gsoc.json").read_text())["orgs"]}
    items = [{"p": p, "org": slugs[org_key(p["organization_name"])], "u": direct_username(p)}
             for p in projects(year) if org_key(p["organization_name"]) in slugs]
    direct = sum(bool(t["u"]) for t in items)
    resolve([t for t in items if not t["u"]])
    known = [t for t in items if t["u"]]
    deadline = milestones(year)["proposal_deadline"]
    result = collections.defaultdict(list)
    with cf.ThreadPoolExecutor(3) as pool:
        for rows in pool.map(lambda b: measure(b, owners, year, deadline), [known[i:i + 8] for i in range(0, len(known), 8)]):
            for org, value in rows:
                result[org].append(value)
    (DATA / "benchmark" / f"{year}.json").write_text(json.dumps({"deadline": deadline, "orgs": result}, sort_keys=True))
    count = lambda v: len(v) if isinstance(v, list) else v
    print(year, "projects", len(items), "direct", direct, "resolved", len(known), "measured", sum(map(len, result.values())),
          "| opensuse", sorted(map(count, result["opensuse-project"])), "| checkstyle", sorted(map(count, result["checkstyle"])))


def orgs_job():
    orgs = {y: get(f"program/{y}/organizations/") for y in YEARS}
    listing = {y: projects(y) for y in YEARS}
    counts = {y: collections.Counter(org_key(p["organization_name"]) for p in listing[y]) for y in YEARS}
    keep = [{"slug": o["slug"], "name": o["name"], "tech": o["tech_tags"][:6], "cat": o["categories"], "ideas": o["ideas_link"],
             "guide": o["contributor_guidance_url"], "ai": o["ai_policy_url"], "projects": [counts[y][norm(o["name"])] for y in YEARS]} for o in orgs[LATEST]]
    selected = {direct_username(p).lower(): {"org": p["organization_name"], "title": p["title"]}
                for p in listing[LATEST] if p.get("github_username") and direct_username(p)}
    (DATA / "gsoc.json").write_text(json.dumps({
        "year": LATEST, "years": list(YEARS), "listed": [len(listing[y]) for y in YEARS], "orgs": keep, "selected": selected,
        "names": {y: sorted({org_key(o["name"]) for o in orgs[y]}) for y in YEARS}, "timeline": milestones(LATEST + 1)}, ensure_ascii=False, indent=1) + "\n")
    print("orgs", len(keep), "listed", {y: len(listing[y]) for y in YEARS})


if __name__ == "__main__":
    orgs_job() if sys.argv[1] == "orgs" else year_job(int(sys.argv[1]))
