"""Suggestion flow: embed + up/down reactions + discussion thread + admin status buttons.

State lives in the embed footer, so nothing is stored and buttons survive restarts
(the view is persistent: timeout=None and fixed custom_ids, registered in setup_hook).
"""
import discord
from discord import app_commands
from discord.ext import commands

from . import config

UP, DOWN = "\N{WHITE HEAVY CHECK MARK}", "\N{CROSS MARK}"

STATUSES = {
    "planned": ("Planned", discord.Color.green(), False),
    "maybe": ("Maybe", discord.Color.gold(), False),
    "no": ("Not planned", discord.Color.red(), True),
    "shipped": ("Shipped", discord.Color.blurple(), True),
}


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


def build_embed(author: discord.abc.User, text: str, title: str | None = None) -> discord.Embed:
    embed = discord.Embed(title=title, description=text, color=discord.Color.light_grey())
    embed.set_author(name=f"Suggested by {author.display_name}", icon_url=author.display_avatar.url)
    embed.set_footer(text="Open | vote with the reactions below")
    return embed


async def post_suggestion(channel: discord.TextChannel, author, text: str, title: str | None = None):
    msg = await channel.send(embed=build_embed(author, text, title), view=SuggestionView())
    await msg.add_reaction(UP)
    await msg.add_reaction(DOWN)
    await msg.create_thread(
        name=f"Discussion: {(title or text)[:60]}", auto_archive_duration=1440
    )
    return msg


async def set_status(interaction: discord.Interaction, key: str, version: str | None = None):
    label, color, lock = STATUSES[key]
    msg = interaction.message
    up, down = votes(msg)
    embed = msg.embeds[0]
    embed.color = color
    if key == "shipped" and version:
        label = f"Shipped in {version}"
    embed.set_footer(text=f"{label} | {up} yes | {down} no")
    await msg.edit(embed=embed, view=None if lock else SuggestionView())
    if lock and msg.thread:
        await msg.thread.edit(locked=True)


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
            if not (m.embeds[0].footer.text or "").startswith(("Open", "Planned", "Maybe")):
                continue
            up, down = votes(m)
            rows.append((up - down, m))
        rows.sort(key=lambda r: r[0], reverse=True)
        lines = [
            f"**{score:+}** [{(m.embeds[0].title or m.embeds[0].description)[:70]}]({m.jump_url})"
            for score, m in rows[:10]
        ]
        await interaction.response.send_message("\n".join(lines) or "No open suggestions.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Suggestions(bot))
