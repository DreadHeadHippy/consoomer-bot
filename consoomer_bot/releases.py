"""Announce releases dropped as <tag>.md files into RELEASE_INBOX, and auto-close what they mention.

Every 30 seconds the bot looks for new *.md files (file name = release tag, content = that
version's changelog section), posts each to the announcements channel, moves it to done/, then
marks suggestions mentioned as S-<n> Shipped and bugs mentioned as B-<n> Fixed.
"""
import logging
import re
import time
from pathlib import Path

import discord
from discord.ext import commands, tasks

from . import bugs, config, suggestions

log = logging.getLogger(__name__)

REF_RE = re.compile(r"(?<![\w-])([SB])-(\d+)\b")
BODY_LIMIT = 4000
SETTLE_SECONDS = 5
TAG_RE = re.compile(r"[\w][\w.+-]{0,49}")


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


def tag_of(path: Path) -> str | None:
    """Release tag from a file name (v0.11.0.md -> v0.11.0), or None if it is not a sane tag."""
    return path.stem if TAG_RE.fullmatch(path.stem) else None


def pending_files(inbox: Path, now: float | None = None) -> list[Path]:
    """Release note files ready to post, oldest first. Files touched in the last few seconds are
    skipped so a half-written file is never posted (writers should write .tmp, then rename)."""
    now = time.time() if now is None else now
    ready = []
    for f in inbox.glob("*.md"):
        try:
            st = f.stat()
        except OSError:
            continue
        if f.is_file() and now - st.st_mtime >= SETTLE_SECONDS:
            ready.append((st.st_mtime, f.name, f))
    return [f for _, _, f in sorted(ready)]


def archive(path: Path) -> Path:
    """Move a posted file to done/ so it is never posted twice."""
    done = path.parent / "done"
    done.mkdir(exist_ok=True)
    target = done / path.name
    if target.exists():
        target = done / f"{path.stem}.{int(time.time())}{path.suffix}"
    return path.replace(target)


def format_summary(version: str, shipped: list[int], fixed: list[int]) -> str:
    parts = []
    if shipped:
        parts.append("Shipped in {}: {}".format(version, ", ".join(f"S-{n}" for n in shipped)))
    if fixed:
        parts.append("Fixed in {}: {}".format(version, ", ".join(f"B-{n}" for n in fixed)))
    return "\n".join(parts)


def build_release_embed(tag: str, body: str) -> discord.Embed:
    return discord.Embed(title=tag, description=trim_body(body), color=discord.Color.blurple())


class Releases(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.poll.start()

    async def cog_unload(self):
        self.poll.cancel()

    @tasks.loop(seconds=30)
    async def poll(self):
        try:
            await self.check()
        except Exception:
            log.exception("Release inbox check failed")

    @poll.before_loop
    async def _before_poll(self):
        await self.bot.wait_until_ready()

    async def check(self):
        inbox = config.RELEASE_INBOX
        if not inbox.is_dir():
            return
        for path in pending_files(inbox):
            tag = tag_of(path)
            if tag is None:
                log.warning("Ignoring %s: file name is not a release tag", path.name)
                continue
            body = path.read_text(encoding="utf-8", errors="replace").strip()
            if not body:
                log.warning("Release file %s is empty; archiving without posting", path.name)
                archive(path)
                continue
            channel = self.bot.get_channel(config.ANNOUNCEMENTS_CHANNEL_ID)
            if channel is None:
                log.warning("Announcements channel is not set up; run /setup")
                return
            await channel.send(embed=build_release_embed(tag, body))
            archive(path)  # before the steps below, so a failure there can never repost
            await self.apply_refs(channel, tag, body)

    async def apply_refs(self, channel: discord.TextChannel, tag: str, body: str):
        s_ids, b_ids = extract_refs(body)
        shipped, fixed = [], []
        try:
            sugg = self.bot.get_channel(config.SUGGESTIONS_CHANNEL_ID)
            if s_ids and sugg:
                shipped = await suggestions.ship_by_ids(sugg, self.bot.user.id, s_ids, tag)
            if b_ids:
                fixed = await bugs.fix_bugs(self.bot, b_ids, tag)
        except Exception:
            log.exception("Could not apply release %s to suggestions/bugs", tag)
        summary = format_summary(tag, shipped, fixed)
        if summary:
            await channel.send(summary)


async def setup(bot: commands.Bot):
    await bot.add_cog(Releases(bot))
