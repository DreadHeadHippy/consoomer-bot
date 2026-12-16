import os
import unittest
from types import SimpleNamespace

os.environ.update(
    DISCORD_TOKEN="x", GUILD_ID="1", SUGGESTIONS_CHANNEL_ID="2", ADMIN_ROLE_ID="3"
)

from consoomer_bot import suggestions  # noqa: E402


def reaction(emoji, count):
    return SimpleNamespace(emoji=emoji, count=count)


class VotesTest(unittest.TestCase):
    def test_excludes_bot_seed_reaction(self):
        msg = SimpleNamespace(reactions=[reaction(suggestions.UP, 4), reaction(suggestions.DOWN, 2)])
        self.assertEqual(suggestions.votes(msg), (3, 1))

    def test_no_reactions(self):
        self.assertEqual(suggestions.votes(SimpleNamespace(reactions=[])), (0, 0))

    def test_non_member_is_not_admin(self):
        self.assertFalse(suggestions.is_admin(SimpleNamespace()))


if __name__ == "__main__":
    unittest.main()
