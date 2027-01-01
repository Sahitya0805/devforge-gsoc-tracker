"""Checks on the scoring rules and on the published data files."""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import standing  # noqa: E402

load = json.loads((ROOT / "public" / "data" / "site.json").read_text()).__getitem__


class Rules(unittest.TestCase):
    def test_target_is_average_of_people_with_merges(self):
        self.assertEqual(build.target_of([0, 0, 1, 2, 5, 5, 12, 21]), 8)

    def test_target_caps_outliers(self):
        self.assertEqual(build.target_of([1, 419]), 51)

    def test_target_uses_last_year_when_it_can(self):
        self.assertEqual([build.basis_of([0, 1, 2, 3], [9] * 9), build.basis_of([0, 1, 2], [9] * 9), build.basis_of([4], [4, 5])], ["last", "all", "gsoc"])

    def test_bands(self):
        org = {"target": 8, "low": 3, "own": True}
        self.assertEqual([build.band_of(m, o, org) for m, o in ((8, 0), (3, 0), (1, 0), (0, 2), (0, 0))],
                         ["strong", "track", "building", "open", "none"])

    def test_no_strong_without_org_data(self):
        self.assertEqual(build.band_of(99, 0, {"target": 8, "low": 3, "own": False}), "track")


    def test_outlook(self):
        errors = [[-1, 2], [-2.6, 3], [-.4, .4]]
        self.assertEqual(build.outlook([1, 3, 5, 6], errors), {"avg": 3.8, "exp": 6, "span": [3, 9]})
        self.assertEqual(build.outlook([1], errors)["span"], [1, 3])
        self.assertEqual(build.outlook([10, 20], errors)["span"], [10, 22])


class Data(unittest.TestCase):
    def test_references_resolve(self):
        slugs = {o["slug"] for o in load("orgs")}
        for m in load("members"):
            self.assertTrue(all(r["o"] in slugs for r in m["orgs"]) and set(m["sug"]) <= slugs, m["l"])

    def test_no_duplicate_members(self):
        logins = [m["l"].lower() for m in load("members")]
        self.assertEqual(len(logins), len(set(logins)))
        self.assertGreater(len(logins), 100)

    def test_nothing_private(self):
        allowed = {"l", "n", "a", "loc", "j", "f", "r", "lang", "src", "ext", "extd", "orgs", "sug", "sel"}
        for m in load("members"):
            self.assertEqual(set(m), allowed)
            self.assertNotRegex(m["n"] + m["loc"], r"@\w+\.\w+")

    def test_excluded_people_are_gone(self):
        out = {l.strip().lower() for l in (ROOT / "data" / "exclude.txt").read_text().splitlines() if l and l[0] != "#"}
        published = "".join(p.read_text().lower() for p in (ROOT / "public" / "data").glob("*.json"))
        self.assertEqual([l for l in out if f'"{l}"' in published], [])

    def test_members_are_rated_on_total(self):
        orgs = {o["slug"]: o for o in load("orgs")}
        for m in load("members"):
            for r in m["orgs"]:
                self.assertEqual(r["band"], build.band_of(r["all"], r["op"], orgs[r["o"]]), m["l"])

    def test_season_never_exceeds_total(self):
        for m in load("members"):
            self.assertTrue(all(r["m"] <= r["all"] for r in m["orgs"]), m["l"])

    def test_targets_match_last_years_file(self):
        rows = json.loads((ROOT / "data" / "benchmark" / f"{load('meta')['year']}.json").read_text())["orgs"]
        last = [o for o in load("orgs") if o["basis"] == "last"]
        self.assertGreater(len(last), 50)
        for o in last:
            self.assertEqual(o["target"], build.target_of([len(r) for r in rows[o["slug"]]]), o["slug"])

    def test_every_org_has_an_outlook(self):
        for o in load("orgs"):
            self.assertTrue(o["took"] and o["span"][0] <= o["exp"] <= o["span"][1], o["slug"])

    def test_standings_make_sense(self):
        ranks, placed = load("standing"), 0
        for m in load("members"):
            for r in m["orgs"]:
                if "at" in r:
                    placed += 1
                    self.assertTrue(1 <= r["at"]["rank"] <= ranks[r["at"]["repo"]]["people"], m["l"])
                    self.assertEqual((r["at"]["all"], r["at"]["m"]), (r["all"], r["m"]), m["l"])
        self.assertGreater(placed, 50)

    def test_ranking_uses_newest_member_count(self):
        saved = {"since": "2026-09-01", "rows": [["a", 9, 1], ["Me", 2, 0], ["", 5, 5], ["b", 3, 0]]}
        t = standing.table(saved, {"me": ["Me", 5, 2]})
        self.assertEqual(t["people"], 4)
        self.assertEqual(t["club"]["me"], [2, 2, 5, 2, [1, "a", 9, 1], [4, "b", 3, 0]])
        self.assertEqual(t["top"], [[1, "a", 9, 1], [2, "Me", 5, 2], [4, "b", 3, 0]])

    def test_log_holds_every_pull_request(self):
        season = load("meta")["season"]
        for m in load("members"):
            self.assertEqual(len(m["extd"]), m["ext"], m["l"])
            for r in m["orgs"]:
                merged = [x[1] for x in r["log"] if x[1]]
                self.assertEqual((len(merged), sum(d >= season for d in merged), sum(x[2] == "O" for x in r["log"]), len(r["log"])),
                                 (r["all"], r["m"], r["op"], r["all"] + r["op"] + r["cl"]), m["l"])

    def test_histograms_add_up(self):
        meta = load("meta")
        self.assertEqual(sum(meta["early"]), meta["measuredLatest"])
        self.assertEqual(sum(meta["final"]), meta["measuredLatest"])


class Themes(unittest.TestCase):
    def test_every_theme_has_colours(self):
        listed = re.findall(r'\["(\w+)", "', (ROOT / "public" / "theme.js").read_text())
        styled = re.findall(r"^\[data-theme=(\w+)\]\{--ac-400", (ROOT / "public" / "styles.css").read_text(), re.M)
        self.assertEqual(sorted(listed), sorted(styled))
        self.assertEqual(len(listed), 13)


if __name__ == "__main__":
    unittest.main()
