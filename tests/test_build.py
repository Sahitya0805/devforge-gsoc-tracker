"""Checks on the scoring rules and on the published data files."""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402

load = lambda n: json.loads((ROOT / "public" / "data" / f"{n}.json").read_text())


class Rules(unittest.TestCase):
    def test_target_is_average_of_people_with_merges(self):
        self.assertEqual(build.target_of([0, 0, 1, 2, 5, 5, 12, 21]), 8)

    def test_target_caps_outliers(self):
        self.assertEqual(build.target_of([1, 419]), 51)

    def test_bands(self):
        org = {"target": 8, "low": 3, "own": True}
        self.assertEqual([build.band_of(m, o, org) for m, o in ((8, 0), (3, 0), (1, 0), (0, 2), (0, 0))],
                         ["strong", "track", "building", "open", "none"])

    def test_no_strong_without_org_data(self):
        self.assertEqual(build.band_of(99, 0, {"target": 8, "low": 3, "own": False}), "track")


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
        allowed = {"l", "n", "a", "loc", "j", "f", "r", "lang", "src", "ext", "orgs", "sug", "sel"}
        for m in load("members"):
            self.assertEqual(set(m), allowed)
            self.assertNotRegex(m["n"] + m["loc"], r"@\w+\.\w+")

    def test_histograms_add_up(self):
        meta = load("meta")
        self.assertEqual(sum(meta["early"]), meta["measuredLatest"])
        self.assertEqual(sum(meta["final"]), meta["measuredLatest"])


if __name__ == "__main__":
    unittest.main()
