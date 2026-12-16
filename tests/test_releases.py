import os
import unittest

os.environ.update(DISCORD_TOKEN="x", GUILD_ID="1")

from consoomer_bot import releases, suggestions  # noqa: E402


def rel(id_, **kw):
    return {"id": id_, "tag_name": f"v{id_}", "draft": False, "prerelease": False, **kw}


class RefsTest(unittest.TestCase):
    def test_extracts_unique_sorted(self):
        body = "Fixes S-12, S-3 and B-7. Also S-12 again, (B-9)."
        self.assertEqual(releases.extract_refs(body), ([3, 12], [7, 9]))

    def test_ignores_lookalikes(self):
        self.assertEqual(releases.extract_refs("WS-5 PS-2 S-x B- 4 s-1 TRANS-9"), ([], []))

    def test_empty(self):
        self.assertEqual(releases.extract_refs(None), ([], []))


class TrimTest(unittest.TestCase):
    def test_short_unchanged(self):
        self.assertEqual(releases.trim_body("  hello \n"), "hello")

    def test_long_is_trimmed_to_limit(self):
        out = releases.trim_body("a" * 5000)
        self.assertEqual(len(out), releases.BODY_LIMIT)
        self.assertTrue(out.endswith("\N{HORIZONTAL ELLIPSIS}"))

    def test_none(self):
        self.assertEqual(releases.trim_body(None), "")


class PlanTest(unittest.TestCase):
    def test_first_run_records_without_posting(self):
        post, newest = releases.plan_releases([rel(3), rel(2), rel(1)], None, False)
        self.assertEqual((post, newest), ([], 3))

    def test_first_run_no_releases(self):
        self.assertEqual(releases.plan_releases([], None, False), ([], 0))

    def test_posts_new_oldest_first(self):
        post, newest = releases.plan_releases([rel(5), rel(4), rel(3)], 3, False)
        self.assertEqual([r["id"] for r in post], [4, 5])
        self.assertEqual(newest, 5)

    def test_prereleases_skipped_but_seen(self):
        post, newest = releases.plan_releases([rel(5, prerelease=True), rel(4)], 3, False)
        self.assertEqual([r["id"] for r in post], [4])
        self.assertEqual(newest, 5)
        post, _ = releases.plan_releases([rel(5, prerelease=True)], 3, True)
        self.assertEqual([r["id"] for r in post], [5])

    def test_drafts_ignored(self):
        post, newest = releases.plan_releases([rel(9, draft=True)], 3, True)
        self.assertEqual((post, newest), ([], 3))


class SummaryTest(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(
            releases.format_summary("v1", [1, 2], [4]), "Shipped in v1: S-1, S-2\nFixed in v1: B-4")
        self.assertEqual(releases.format_summary("v1", [], []), "")


class FooterTest(unittest.TestCase):
    def test_with_id(self):
        self.assertEqual(suggestions.parse_footer("S-12 | Planned | 3 yes | 1 no"), (12, "Planned"))

    def test_legacy_footer(self):
        self.assertEqual(suggestions.parse_footer("Open | vote with the reactions below"), (None, "Open"))

    def test_status_helpers(self):
        self.assertTrue(suggestions.is_open("Maybe"))
        self.assertFalse(suggestions.is_open("Shipped in v1"))
        self.assertTrue(suggestions.is_final("Shipped in v1"))
        self.assertTrue(suggestions.is_final("Not planned"))
        self.assertFalse(suggestions.is_final("Planned"))


if __name__ == "__main__":
    unittest.main()
