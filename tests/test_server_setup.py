import os
import unittest

os.environ.update(DISCORD_TOKEN="x", GUILD_ID="1", STATE_PATH="/nonexistent/none.json")

from consoomer_bot import server_setup  # noqa: E402


class LayoutTest(unittest.TestCase):
    def test_channel_names_unique(self):
        names = [c[0] for _, chans in server_setup.LAYOUT for c in chans]
        self.assertEqual(len(names), len(set(names)))

    def test_required_channels_exist(self):
        names = {c[0] for _, chans in server_setup.LAYOUT for c in chans}
        self.assertTrue({"rules", "welcome", "announcements", "suggestions"} <= names)

    def test_rules_ban_piracy(self):
        self.assertTrue(any("piracy" in r for r in server_setup.RULES))


if __name__ == "__main__":
    unittest.main()
