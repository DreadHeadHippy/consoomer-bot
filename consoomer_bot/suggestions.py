"""Suggestion flow: embed + up/down reactions + discussion thread + admin status buttons.

State lives in the embed footer, so nothing is stored and buttons survive restarts
(the view is persistent: timeout=None and fixed custom_ids, registered in setup_hook).
"""
import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

from . import config

log = logging.getLogger(__name__)

UP, DOWN = "\N{WHITE HEAVY CHECK MARK}", "\N{CROSS MARK}"

STATUSES = {
    "planned": ("Planned", discord.Color.green(), False),
    "maybe": ("Maybe", discord.Color.gold(), False),
    "no": ("Not planned", discord.Color.red(), True),
    "shipped": ("Shipped", discord.Color.blurple(), True),
}


SID_RE = re.compile(r"S-(\d+)")
OPEN_STATUSES = ("Open", "Planned", "Maybe")


def parse_footer(text: str) -> tuple[int | None, str]:
    """Split "S-12 | Planned | 3 yes | 1 no" into (12, "Planned"). Legacy footers have no ID."""
    parts = [p.strip() for p in (text or "").split("|")]
    sid = None
    if parts and (m := SID_RE.fullmatch(parts[0])):
        sid = int(m.group(1))
        parts = parts[1:]
    return sid, (parts[0] if parts else "")


def is_open(status: str) -> bool:
    return status.startswith(OPEN_STATUSES)


def is_final(status: str) -> bool:
    return status.startswith(("Shipped", "Not planned"))


def is_admin(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return member.guild_permissions.administrator or any(
        r.id == config.ADMIN_ROLE_ID for r in member.roles
    )


def votes(message: discord.Message) -> tuple[int, int]:
    up = down = 0
    for r in message.reactions:
        # subtract the bot's own seed reaction
        if str(r.emoji) == UP:
            up = max(r.count - 1, 0)
        elif str(r.emoji) == DOWN:
            down = max(r.count - 1, 0)
    return up, down


def build_embed(author: discord.abc.User, text: str, title: str | None = None,
                sid: int | None = None) -> discord.Embed:
    embed = discord.Embed(title=title, description=text, color=discord.Color.light_grey())
    embed.set_author(name=f"Suggested by {author.display_name}", icon_url=author.display_avatar.url)
    prefix = f"S-{sid} | " if sid else ""
    embed.set_footer(text=f"{prefix}Open | vote with the reactions below")
    return embed


async def post_suggestion(channel: discord.TextChannel, author, text: str, title: str | None = None):
    sid = config.next_id("suggestion")
    msg = await channel.send(embed=build_embed(author, text, title, sid), view=SuggestionView())
    await msg.add_reaction(UP)
    await msg.add_reaction(DOWN)
    await msg.create_thread(
        name=f"Discussion: {(title or text)[:60]}", auto_archive_duration=1440
    )
    return msg


async def _thread_of(msg: discord.Message):
    """The discussion thread (same ID as its starter message), even if not cached."""
    thread = msg.thread or (msg.guild.get_thread(msg.id) if msg.guild else None)
    if thread is None and msg.guild:
        try:
            thread = await msg.guild.fetch_channel(msg.id)
        except discord.HTTPException:
            return None
    return thread if isinstance(thread, discord.Thread) else None


async def apply_status(msg: discord.Message, key: str, version: str | None = None):
    """Set a suggestion's status from a message alone (used by buttons and release automation)."""
    label, color, lock = STATUSES[key]
    up, down = votes(msg)
    embed = msg.embeds[0]
    sid, _ = parse_footer(embed.footer.text or "")
    embed.color = color
    if key == "shipped" and version:
        label = f"Shipped in {version}"
    prefix = f"S-{sid} | " if sid else ""
    embed.set_footer(text=f"{prefix}{label} | {up} yes | {down} no")
    await msg.edit(embed=embed, view=None if lock else SuggestionView())
    if lock:
        thread = await _thread_of(msg)
        if thread:
            await thread.edit(locked=True)


async def set_status(interaction: discord.Interaction, key: str, version: str | None = None):
    await apply_status(interaction.message, key, version)


async def ship_by_ids(channel: discord.TextChannel, bot_id: int, ids, version: str, limit: int = 500) -> list[int]:
    """Mark suggestions S-<id> as shipped in `version`; skips ones already shipped or declined."""
    wanted = set(ids)
    shipped = []
    async for m in channel.history(limit=limit):
        if not wanted:
            break
        if m.author.id != bot_id or not m.embeds:
            continue
        sid, status = parse_footer(m.embeds[0].footer.text or "")
        if sid not in wanted:
            continue
        wanted.discard(sid)
        if is_final(status):
            continue
        try:
            await apply_status(m, "shipped", version)
            shipped.append(sid)
        except discord.HTTPException:
            log.exception("Could not mark S-%s as shipped", sid)
    return sorted(shipped)


class ShippedModal(discord.ui.Modal, title="Mark as shipped"):
    version = discord.ui.TextInput(label="Release version", placeholder="v0.11.0", max_length=20)

    async def on_submit(self, interaction: discord.Interaction):
        await set_status(interaction, "shipped", str(self.version))
        await interaction.response.send_message("Marked as shipped.", ephemeral=True)


class SuggestionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if is_admin(interaction.user):
            return True
        await interaction.response.send_message("Only the dev can set a status.", ephemeral=True)
        return False

    async def _set(self, interaction, key):
        await set_status(interaction, key)
        await interaction.response.send_message(f"Marked as {STATUSES[key][0].lower()}.", ephemeral=True)

    @discord.ui.button(label="Planned", style=discord.ButtonStyle.success, custom_id="sg:planned")
    async def planned(self, interaction, button):
        await self._set(interaction, "planned")

    @discord.ui.button(label="Maybe", style=discord.ButtonStyle.secondary, custom_id="sg:maybe")
    async def maybe(self, interaction, button):
        await self._set(interaction, "maybe")

    @discord.ui.button(label="No", style=discord.ButtonStyle.danger, custom_id="sg:no")
    async def no(self, interaction, button):
        await self._set(interaction, "no")

    @discord.ui.button(label="Shipped", style=discord.ButtonStyle.primary, custom_id="sg:shipped")
    async def shipped(self, interaction, button):
        await interaction.response.send_modal(ShippedModal())


class Suggestions(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="suggest", description="Suggest a feature for Consoomer")
    @app_commands.describe(title="Short title", details="What you'd like and why")
    async def suggest(self, interaction: discord.Interaction, title: str, details: str):
        channel = self.bot.get_channel(config.SUGGESTIONS_CHANNEL_ID)
        if channel is None:
            await interaction.response.send_message("Suggestions aren't set up yet. The owner needs to run /setup.", ephemeral=True)
            return
        await post_suggestion(channel, interaction.user, details, title[:200])
        await interaction.response.send_message("Posted in the suggestions channel.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        # Plain messages in the suggestions channel become suggestions (Pedro-style).
        if message.author.bot or message.channel.id != config.SUGGESTIONS_CHANNEL_ID:
            return
        if not message.content:
            return
        await post_suggestion(message.channel, message.author, message.content)
        await message.delete()

    @app_commands.command(name="top", description="Top open suggestions by votes")
    async def top(self, interaction: discord.Interaction):
        channel = self.bot.get_channel(config.SUGGESTIONS_CHANNEL_ID)
        if channel is None:
            await interaction.response.send_message("Suggestions aren't set up yet.", ephemeral=True)
            return
        rows = []
        async for m in channel.history(limit=200):
            if m.author.id != self.bot.user.id or not m.embeds:
                continue
            sid, status = parse_footer(m.embeds[0].footer.text or "")
            if not is_open(status):
                continue
            up, down = votes(m)
            rows.append((up - down, sid, m))
        rows.sort(key=lambda r: r[0], reverse=True)
        lines = [
            f"**{score:+}** {f'S-{sid} ' if sid else ''}[{(m.embeds[0].title or m.embeds[0].description)[:70]}]({m.jump_url})"
            for score, sid, m in rows[:10]
        ]
        await interaction.response.send_message("\n".join(lines) or "No open suggestions.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Suggestions(bot))
