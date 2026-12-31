"""Find every GitHub account linked to the club and fetch its public pull requests."""
import collections
import concurrent.futures as cf
import json
import re

from common import CLUB_ORG, DATA, IGNORED, MAIN_REPO, gh, graphql
from hidden import fill
from landed import mark

ROSTERS = ["members", "first-year-roster", "gssoc-members", "council", "students"]
PROFILE = """query($l:String!,$c:String){user(login:$l){login name avatarUrl(size:96) createdAt location
followers{totalCount} repositories(privacy:PUBLIC,ownerAffiliations:OWNER,first:30,isFork:false,orderBy:{field:PUSHED_AT,direction:DESC}){totalCount nodes{primaryLanguage{name}}}
pullRequests(first:SIZE,after:$c,orderBy:{field:CREATED_AT,direction:DESC}){pageInfo{hasNextPage endCursor}
nodes{state createdAt mergedAt title url additions deletions repository{isPrivate owner{login}}}}}}"""


def sources():
    """Yield (login, how it was found, name)."""
    listing = json.loads(gh([f"orgs/{CLUB_ORG}/repos?per_page=100"]))
    repos = [r["full_name"] for r in listing if not r["private"]]
    jobs = []
    for repo in repos:
        jobs += [
            (f"repos/{repo}/contributors?per_page=100", ".[].login", "contributor"),
            (f"repos/{repo}/forks?per_page=100", ".[].owner.login", "fork"),
            (f"repos/{repo}/stargazers?per_page=100", ".[].login", "star"),
            (f"repos/{repo}/issues?state=all&per_page=100", ".[]|.user.login,.assignees[]?.login", "issue or PR"),
            (f"repos/{repo}/issues/comments?per_page=100", ".[].user.login", "comment"),
            (f"repos/{repo}/commits?per_page=100", ".[]|.author.login // empty", "contributor"),
        ]
    jobs.append((f"orgs/{CLUB_ORG}/public_members?per_page=100", ".[].login", "org member"))
    with cf.ThreadPoolExecutor(6) as pool:
        for (_, _, label), text in zip(jobs, pool.map(lambda j: gh(["--paginate", j[0], "--jq", j[1]]), jobs)):
            for login in (text or "").split():
                yield login, label, None
        raw = ["-H", "Accept: application/vnd.github.raw"]
        rosters = pool.map(lambda f: gh([f"repos/{MAIN_REPO}/contents/data/{f}.ts", *raw]), ROSTERS)
        entry = re.compile(r'(?:name:\s*"([^"]*)"[^{}]*?)?github(?:Url)?:\s*["\'](?:https?://(?:www\.)?github\.com/)?([A-Za-z0-9-]+)/?["\']')
        for text in rosters:
            for name, login in entry.findall(text or ""):
                yield login, "club roster", name or None
        snapshot = gh([f"repos/{MAIN_REPO}/contents/data/oss-snapshot-first-year.json", *raw])
        for m in json.loads(snapshot)["members"] if snapshot else []:
            yield m["github"], "club roster", m.get("name")


def page_of(login, cursor):
    """Large profiles can time out on GitHub's side, so retry with smaller pages."""
    for size in (50, 20):
        try:
            return graphql(PROFILE.replace("SIZE", str(size)), tries=2, l=login, c=cursor)["user"]
        except RuntimeError:
            continue
    # One broken pull request record can fail a page for good. Skip that record, not the person.
    return graphql(PROFILE.replace("SIZE", "50"), partial=True, l=login, c=cursor)["user"]


def shape(p):
    return {"state": p["state"], "created": p["createdAt"], "merged": p["mergedAt"], "title": p["title"], "url": p["url"],
            "size": p["additions"] + p["deletions"], "owner": p["repository"]["owner"]["login"].lower()}


def fetch(login):
    user, prs, cursor = None, [], None
    while True:
        page = page_of(login, cursor)
        if page is None:
            return None
        user = user or page
        prs += [p for p in page["pullRequests"]["nodes"] if p]
        info = page["pullRequests"]["pageInfo"]
        if not info["hasNextPage"]:
            break
        cursor = info["endCursor"]
    langs = collections.Counter(n["primaryLanguage"]["name"] for n in user["repositories"]["nodes"] if n["primaryLanguage"])
    return {
        "login": user["login"], "name": user["name"], "avatar": user["avatarUrl"], "created": user["createdAt"],
        "location": user["location"], "followers": user["followers"]["totalCount"],
        "repos": user["repositories"]["totalCount"], "langs": [l for l, _ in langs.most_common(3)],
        "prs": [shape(p) for p in prs if not p["repository"]["isPrivate"]],
    }


def main():
    excluded = {l.strip().lower() for l in (DATA / "exclude.txt").read_text().splitlines() if l.strip() and l[0] != "#"}
    # Everyone found before stays, even when a source (such as star lists) can't be read this time.
    known = DATA / "known.json"
    found = {k: {**v, "src": set(v["src"])} for k, v in json.loads(known.read_text()).items() if k not in excluded} if known.exists() else {}
    for login, label, name in sources():
        key = login.lower()
        if "[bot]" in key or key in IGNORED or key in excluded:
            continue
        item = found.setdefault(key, {"login": login, "src": set(), "name": None})
        item["src"].add(label)
        item["name"] = item["name"] or name
    print(len(found), "accounts found")
    people, missing = {}, []
    with cf.ThreadPoolExecutor(8) as pool:
        for key, user in zip(found, pool.map(lambda k: fetch(found[k]["login"]), found)):
            if user is None:
                missing.append({"login": found[key]["login"], "name": found[key]["name"]})
                continue
            user["src"], user["roster"] = sorted(found[key]["src"]), found[key]["name"]
            people[user["login"].lower()] = user
    if len(people) < 100:
        raise SystemExit(f"Only {len(people)} accounts loaded; refusing to replace good data")
    fill(people, shape)
    mark(people, {o for owners in json.loads((DATA / "owners.json").read_text()).values() for o in owners})
    known.write_text(json.dumps({k: {**v, "src": sorted(v["src"])} for k, v in sorted(found.items())}, ensure_ascii=False, indent=1) + "\n")
    (DATA / "cache").mkdir(exist_ok=True)
    (DATA / "cache" / "people.json").write_text(json.dumps({"people": people, "missing": missing}))
    print(len(people), "loaded;", len(missing), "not on GitHub:", [m["login"] for m in missing])


if __name__ == "__main__":
    main()
