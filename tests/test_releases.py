import os
import tempfile
import unittest
from pathlib import Path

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


class TagTest(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(releases.tag_of(Path("v0.11.0.md")), "v0.11.0")
        self.assertEqual(releases.tag_of(Path("v1.0.0-beta.1.md")), "v1.0.0-beta.1")
        self.assertIsNone(releases.tag_of(Path("bad tag.md")))
        self.assertIsNone(releases.tag_of(Path(".md")))


class InboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, mtime):
        p = self.dir / name
        p.write_text("notes")
        os.utime(p, (mtime, mtime))
        return p

    def test_oldest_first_and_only_md(self):
        self.write("v2.md", 2000)
        self.write("v1.md", 1000)
        self.write("notes.txt", 500)
        self.write("v3.md.tmp", 500)
        (self.dir / "done").mkdir()
        got = [p.name for p in releases.pending_files(self.dir, now=10_000)]
        self.assertEqual(got, ["v1.md", "v2.md"])

    def test_skips_files_still_being_written(self):
        self.write("v1.md", 9999)
        self.assertEqual(releases.pending_files(self.dir, now=10_000), [])

    def test_archive_moves_to_done_and_never_overwrites(self):
        p = self.write("v1.md", 1000)
        releases.archive(p)
        self.assertFalse(p.exists())
        self.assertTrue((self.dir / "done" / "v1.md").exists())
        p = self.write("v1.md", 1000)  # same tag dropped again
        releases.archive(p)
        self.assertEqual(len(list((self.dir / "done").iterdir())), 2)
        self.assertEqual(releases.pending_files(self.dir, now=10_000), [])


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
