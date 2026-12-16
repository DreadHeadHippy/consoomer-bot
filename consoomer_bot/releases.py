"""Announce GitHub releases and auto-close the suggestions/bugs they mention.

Every 10 minutes the bot polls the repo's releases (read-only token in GITHUB_TOKEN). New
releases are posted to the announcements channel; S-<n> / B-<n> tokens in the release notes
mark suggestions Shipped and bugs Fixed. The first run only records the latest release.
"""
import logging
import re

import aiohttp
import discord
from discord.ext import commands, tasks

from . import bugs, config, suggestions

log = logging.getLogger(__name__)

REF_RE = re.compile(r"(?<![\w-])([SB])-(\d+)\b")
BODY_LIMIT = 4000


def extract_refs(body: str) -> tuple[list[int], list[int]]:
    """Return sorted unique (suggestion IDs, bug IDs) mentioned as S-<n> / B-<n>."""
    s, b = set(), set()
    for kind, num in REF_RE.findall(body or ""):
        (s if kind == "S" else b).add(int(num))
    return sorted(s), sorted(b)


def trim_body(body: str | None, limit: int = BODY_LIMIT) -> str:
    body = (body or "").strip()
    if len(body) <= limit:
        return body
    return body[: limit - 1].rstrip() + "\N{HORIZONTAL ELLIPSIS}"


def plan_releases(releases: list[dict], last_id: int | None, include_prereleases: bool):
    """Decide what to post. Returns (releases to announce oldest-first, new last-seen ID).

    last_id None means first run: record the newest release as seen and announce nothing.
    """
    visible = [r for r in releases if not r.get("draft")]
    newest = max([r["id"] for r in visible] + [last_id or 0])
    if last_id is None:
        return [], newest
    fresh = [r for r in visible if r["id"] > last_id and (include_prereleases or not r.get("prerelease"))]
    fresh.sort(key=lambda r: r["id"])
    return fresh, newest


def format_summary(version: str, shipped: list[int], fixed: list[int]) -> str:
    parts = []
    if shipped:
        parts.append("Shipped in {}: {}".format(version, ", ".join(f"S-{n}" for n in shipped)))
    if fixed:
        parts.append("Fixed in {}: {}".format(version, ", ".join(f"B-{n}" for n in fixed)))
    return "\n".join(parts)


def build_release_embed(rel: dict) -> discord.Embed:
    embed = discord.Embed(
        title=(rel.get("name") or rel["tag_name"])[:256],
        description=trim_body(rel.get("body")),
        url=rel.get("html_url"),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text=rel["tag_name"])
    return embed


class Releases(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.session: aiohttp.ClientSession | None = None
        self._warned = False

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))
        self.poll.start()

    async def cog_unload(self):
        self.poll.cancel()
        if self.session:
            await self.session.close()

    @tasks.loop(minutes=10)
    async def poll(self):
        try:
            await self.check()
        except Exception:
            log.exception("Release check failed")

    @poll.before_loop
    async def _before_poll(self):
        await self.bot.wait_until_ready()

    async def fetch_releases(self) -> list[dict] | None:
        headers = {
            "Authorization": f"Bearer {config.GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "consoomer-bot",
        }
        url = f"https://api.github.com/repos/{config.GITHUB_REPO}/releases?per_page=30"
        async with self.session.get(url, headers=headers) as resp:
            if resp.status != 200:
                log.warning("GitHub releases request returned HTTP %s", resp.status)
                return None
            return await resp.json()

    async def check(self):
        if not config.GITHUB_TOKEN:
            if not self._warned:
                log.warning("GITHUB_TOKEN is not set; release announcements are disabled")
                self._warned = True
            return
        releases = await self.fetch_releases()
        if releases is None:
            return
        last = config.get_state("last_release_id")
        to_post, newest = plan_releases(releases, last, config.ANNOUNCE_PRERELEASES)
        if last is None:
            config.set_state(last_release_id=newest)
            log.info("First release check: recorded release id %s without posting", newest)
            return
        for rel in to_post:
            channel = self.bot.get_channel(config.ANNOUNCEMENTS_CHANNEL_ID)
            if channel is None:
                log.warning("Announcements channel is not set up; run /setup")
                return
            await self.announce(channel, rel)
        if newest > last:  # also skips past prereleases and drafts that were not announced
            config.set_state(last_release_id=newest)

    async def announce(self, channel: discord.TextChannel, rel: dict):
        await channel.send(embed=build_release_embed(rel))
        config.set_state(last_release_id=rel["id"])  # never re-post, even if the steps below fail
        version = rel["tag_name"]
        s_ids, b_ids = extract_refs(rel.get("body"))
        shipped, fixed = [], []
        try:
            sugg = self.bot.get_channel(config.SUGGESTIONS_CHANNEL_ID)
            if s_ids and sugg:
                shipped = await suggestions.ship_by_ids(sugg, self.bot.user.id, s_ids, version)
            if b_ids:
                fixed = await bugs.fix_bugs(self.bot, b_ids, version)
        except Exception:
            log.exception("Could not apply release %s to suggestions/bugs", version)
        summary = format_summary(version, shipped, fixed)
        if summary:
            await channel.send(summary)


async def setup(bot: commands.Bot):
    await bot.add_cog(Releases(bot))
