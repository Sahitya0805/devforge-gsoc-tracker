"""Shared helpers: GitHub API access through the gh CLI, and paths."""
import json
import pathlib
import re
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "public" / "data"
CLUB_ORG = "NST-DEVFORGE"
MAIN_REPO = f"{CLUB_ORG}/DevForge"
IGNORED = {"cursoragent", "ghost"}


def norm(text):
    return re.sub(r"\W+", " ", text.lower()).strip()


def run_gh(args):
    """Run gh once. A request that hangs comes back as a failure, so callers retry it."""
    try:
        return subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 1, "", "timed out")


def gh(args, tries=4):
    """Run gh api and return stdout. Raises when it keeps failing."""
    for attempt in range(tries):
        run = run_gh(args)
        if run.returncode == 0:
            return run.stdout
        if "HTTP 404" in run.stderr:
            return None
        if "not accessible by integration" in run.stderr:
            print("skipped, this token can't read", args[-3] if "--jq" in args else args[0])
            return None
        time.sleep(4 * (attempt + 1))
    raise RuntimeError(f"gh api {args[:2]} failed: {run.stderr[:300]}")


def graphql(query, tries=5, partial=False, **variables):
    """Run a GraphQL query. NOT_FOUND nodes come back as null; other errors are retried."""
    args = ["graphql", "-f", "query=" + query]
    for key, value in variables.items():
        if value is not None:
            args += ["-f", f"{key}={value}"]
    last = ""
    for attempt in range(tries):
        run = run_gh(args)
        last = run.stdout[:300] + run.stderr[:300]
        try:
            body = json.loads(run.stdout)
        except ValueError:
            body = {}
        errors = body.get("errors") or []
        if body.get("data") and all(e.get("type") == "NOT_FOUND" or (partial and "nodes" in e.get("path", [])) for e in errors):
            return body["data"]
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("GraphQL failed: " + last)


def write_site(path, parts):
    """Write one JSON object. Lists go one record per line, so diffs stay readable."""
    dump = lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True)
    body = lambda v: "[\n" + ",\n".join(map(dump, v)) + "\n]" if isinstance(v, list) else dump(v)
    path.write_text("{" + ",\n".join(f"{dump(k)}: {body(v)}" for k, v in parts.items()) + "}\n", encoding="utf-8")
