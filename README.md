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
python3 scripts/history.py   # projects per year from gsocorganizations.dev
python3 scripts/standing.py  # count people in the 14 repos counted longest ago, or --all
python3 scripts/build.py     # write public/data
python3 -m unittest discover -s tests
```

## How the site stays up to date

A GitHub Action runs these steps about every 35 minutes and commits the result to `public/data/site.json`. The site reads that file straight from this repo, so new data needs no deploy, and pages left open pick it up too. If the repo can't be reached, the site uses the copy from its last deploy.

Each run starts the next one, and the 30 minute wait timer of the `refresh` environment (repo Settings, Environments) spaces them. A schedule every 4 hours restarts the chain if it ever breaks. To stop it, disable the workflow in the Actions tab.

Every run fetches all PRs of all members. Other people in the rankings are counted in rotation, a few repos per run, so their numbers can be several hours old. Only changes to the page itself need a deploy: `npx vercel deploy --prod`.

## Once a season

After the previous programme ends, update the years in `scripts/benchmark.py` and run it with `orgs`, then once per year (`2022`, `2023`, and so on).

## How the target works

The target is last year's average: the PRs that people selected by an org for GSoC 2026 got merged there in the season they applied (1 September to the proposal deadline). Members are rated on their total merged PRs in the org, including older work. It counts people with at least one merged PR and caps each person at 100. Orgs with fewer than three such people last year use their 2022 to 2026 average, and if that is also too few, last year's GSoC-wide average. It's a goal, not a probability of selection.

## Expected projects

Past project counts come from Google and the [GSoC Organizations](https://www.gsocorganizations.dev) API. The estimate for next year is 60% of an org's latest year plus 40% of the time before. The likely range covers 8 in 10 past results.

## Where members stand

Each member is compared with everyone who opened a PR this season in the repo of that org where the member has done most. The ranking uses total merged PRs across all of the org's repos. Bots and known maintainers are left out. The idea comes from [GSoC Spy](https://gsoc-spy.vercel.app).

## Leave someone out

Add their GitHub username to `data/exclude.txt` and refresh the data.
