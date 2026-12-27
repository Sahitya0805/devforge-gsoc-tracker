# MergeBoard

A website showing the GitHub accounts linked to the [DevForge](https://github.com/NST-DEVFORGE) club, the Google Summer of Code orgs they contribute to, how they compare with people those orgs selected before, and what to improve.

## Run it locally

```bash
python3 -m http.server 8000 --directory public
```

Then open http://localhost:8000. There is nothing to install or build.

## Refresh the data

This needs Python 3.11+ and the [GitHub CLI](https://cli.github.com), signed in.

```bash
python3 scripts/collect.py   # find accounts and fetch their public PRs
python3 scripts/build.py     # write public/data
python3 -m unittest discover -s tests
```

A GitHub Action runs the same steps every day.

Once a season, after the previous programme ends, update the years in `scripts/benchmark.py` and run it with `orgs`, then once per year (`2022`, `2023`, and so on).

## How the target works

The target is last year's average: the PRs that people selected by an org for GSoC 2026 got merged there in the season they applied (1 September to the proposal deadline). Members are rated on their total merged PRs in the org, including older work. It counts people with at least one merged PR and caps each person at 100. Orgs with fewer than three such people last year use their 2022 to 2026 average, and if that is also too few, last year's GSoC-wide average. It's a goal, not a probability of selection.

## Leave someone out

Add their GitHub username to `data/exclude.txt` and refresh the data.
