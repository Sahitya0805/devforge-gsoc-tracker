"""Find PRs that GitHub shows as closed although a maintainer landed the code by hand."""
import collections
import concurrent.futures as cf
import datetime as dt
import json

from common import DATA, gh

FILE = DATA / "landed.json"   # {pull request url: [landing date or null, day checked]}


def landed(login, repo, prs):
    """Return {pull request url: landing date} for one person's closed PRs in one repo."""
    def get(path):
        return json.loads(gh([path]) or "[]")

    def headline(commit):
        return commit["commit"]["message"].split("\n")[0].strip().lower()
    since = min(p["created"] for p in prs)
    commits, found = get(f"repos/{repo}/commits?author={login}&since={since}&per_page=100"), {}
    for p in prs if commits else []:
        number = p["url"].rsplit("/", 1)[1]
        own = {headline(c) for c in get(f"repos/{repo}/pulls/{number}/commits?per_page=100")} | {p["title"].strip().lower()}
        for c in commits:
            if headline(c) in own or f"(#{number})" in c["commit"]["message"]:
                # The same commit may belong to a second PR that was merged normally and is already counted.
                if not any(pull["merged_at"] for pull in get(f"repos/{repo}/commits/{c['sha']}/pulls")):
                    found[p["url"]] = c["commit"]["committer"]["date"]
                    break
    return found


def mark(people, owners):
    """Turn hand-landed PRs into merged ones, in place. A PR is looked up at most once a day, and never again once it is found."""
    memory, today = json.loads(FILE.read_text()) if FILE.exists() else {}, dt.datetime.now(dt.timezone.utc).date().isoformat()
    closed, jobs = [], collections.defaultdict(list)
    for key, user in people.items():
        for p in user["prs"]:
            if p["state"] == "CLOSED" and p["owner"] in owners and p["owner"] != key:
                closed.append(p)
                date, checked = memory.get(p["url"], [None, ""])
                if not date and checked != today:
                    jobs[user["login"], "/".join(p["url"].split("/")[3:5])].append(p)
    with cf.ThreadPoolExecutor(4) as pool:
        for prs, dates in zip(jobs.values(), pool.map(lambda j: landed(*j[0], j[1]), jobs.items())):
            memory.update({p["url"]: [dates.get(p["url"]), today] for p in prs})
    memory = {p["url"]: memory[p["url"]] for p in closed}
    for p in closed:
        if memory[p["url"]][0]:
            p["state"], p["merged"], p["hand"] = "MERGED", memory[p["url"]][0], True
            print("landed by hand:", p["url"])
    FILE.write_text(json.dumps(memory, indent=0, sort_keys=True) + "\n")
    print(len(closed), "closed PRs,", sum(map(len, jobs.values())), "checked now")
