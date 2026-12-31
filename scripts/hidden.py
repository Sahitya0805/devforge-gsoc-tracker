"""Pull requests of members whose account GitHub leaves out of search.

GitHub sometimes flags a real account. Its profile then lists no pull requests, although the repos still
show them. So look in the repos the person forked, was active in, or was found in before."""
import concurrent.futures as cf
import json
import subprocess

from common import DATA, gh, graphql

FILE = DATA / "hidden.json"   # {login: [repos with their pull requests]}


def is_hidden(login):
    """Search refuses a hidden author with HTTP 422, and answers 0 for someone who has no PRs."""
    run = subprocess.run(["gh", "api", "-X", "GET", "search/issues", "-f", f"q=is:pr author:{login}", "-f", "per_page=1"], capture_output=True, text=True, timeout=120)
    return "HTTP 422" in run.stderr


def places(login, before):
    """Repos worth looking in."""
    found, cursor = set(before), None
    while True:
        user = graphql("""query($l:String!,$c:String){user(login:$l){repositories(first:100,after:$c,isFork:true,ownerAffiliations:OWNER,privacy:PUBLIC){
          pageInfo{hasNextPage endCursor} nodes{parent{nameWithOwner}}}}}""", l=login, c=cursor)["user"]["repositories"]
        found |= {r["parent"]["nameWithOwner"] for r in user["nodes"] if r["parent"]}
        if not user["pageInfo"]["hasNextPage"]:
            break
        cursor = user["pageInfo"]["endCursor"]
    found |= set((gh(["--paginate", f"users/{login}/events/public?per_page=100", "--jq", ".[].repo.name"]) or "").split())
    return sorted(r for r in found if r.split("/")[0].lower() != login.lower())


def pull_requests(login, repos):
    """Return the GraphQL records of their PRs, and the repos that had any."""
    def ids(repo):
        return (gh(["--paginate", f"repos/{repo}/issues?state=all&creator={login}&per_page=100", "--jq", ".[] | select(.pull_request) | .node_id"]) or "").split()
    with cf.ThreadPoolExecutor(4) as pool:
        by_repo = dict(zip(repos, pool.map(ids, repos)))
    every, nodes = sorted({i for found in by_repo.values() for i in found}), []
    for i in range(0, len(every), 50):
        nodes += graphql("{nodes(ids:" + json.dumps(every[i:i + 50]) + "){... on PullRequest{state createdAt mergedAt title url additions deletions repository{isPrivate owner{login}}}}}")["nodes"]
    return [n for n in nodes if n], [r for r in repos if by_repo[r]]


def fill(people, shape):
    """Add the missing PRs, in place. shape turns a GraphQL record into the form the rest of the code uses."""
    left_out = {l.strip().lower() for l in (DATA / "exclude.txt").read_text().splitlines()}
    memory = json.loads(FILE.read_text()) if FILE.exists() else {}
    for key, user in people.items():
        if user["prs"] or not (key in memory or is_hidden(user["login"])):
            continue
        nodes, repos = pull_requests(user["login"], places(user["login"], memory.get(key, [])))
        user["prs"] = sorted((shape(n) for n in nodes if not n["repository"]["isPrivate"]), key=lambda p: p["created"], reverse=True)
        memory[key] = [r for r in repos if r.split("/")[0].lower() not in left_out]
        print("hidden by GitHub:", user["login"], len(user["prs"]), "PRs found in", len(repos), "repos")
    FILE.write_text(json.dumps({k: v for k, v in memory.items() if k in people}, indent=0, sort_keys=True) + "\n")
