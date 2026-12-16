"""Bug tracking IDs: every new thread in #bug-reports gets "Tracking as B-<n>".

The B-n -> thread map lives in data/state.json so releases that mention B-<n> can mark the
thread fixed (forum tag "fixed", "open"/"confirmed" removed) and post "Fixed in <version>".
"""
import logging

import discord
from discord.ext import commands

from . import config

log = logging.getLogger(__name__)

BUG_FORUM = "bug-reports"
REPLACED_TAGS = ("open", "confirmed")


class Bugs(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread):
        if not isinstance(thread.parent, discord.ForumChannel) or thread.parent.name != BUG_FORUM:
            return
        n = config.next_id("bug")
        bugs = config.get_state("bugs", {})
        bugs[str(n)] = thread.id
        config.set_state(bugs=bugs)
        try:
            await thread.send(f"Tracking as B-{n}")
        except discord.HTTPException:
            log.exception("Could not post tracking ID in thread %s", thread.id)


async def fix_bugs(bot: commands.Bot, ids, version: str) -> list[int]:
    """Mark bugs B-<id> fixed in `version`; returns the IDs that were updated."""
    bugs = config.get_state("bugs", {})
    fixed = []
    for n in sorted(set(ids)):
        tid = bugs.get(str(n))
        if not tid:
            continue
        try:
            thread = bot.get_channel(tid) or await bot.fetch_channel(tid)
            if not isinstance(thread, discord.Thread) or not isinstance(thread.parent, discord.ForumChannel):
                continue
            tags = {t.name: t for t in thread.parent.available_tags}
            fixed_tag = tags.get("fixed")
            applied = list(thread.applied_tags)
            if fixed_tag and fixed_tag in applied:
                continue  # already fixed
            new_tags = [t for t in applied if t.name not in REPLACED_TAGS]
            if fixed_tag:
                new_tags.append(fixed_tag)
            await thread.edit(applied_tags=new_tags)
            await thread.send(f"Fixed in {version}")
            fixed.append(n)
        except discord.HTTPException:
            log.exception("Could not mark B-%s as fixed", n)
    return fixed


async def setup(bot: commands.Bot):
    await bot.add_cog(Bugs(bot))
