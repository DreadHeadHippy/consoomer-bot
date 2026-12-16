"""/setup: builds the community server layout in one go. Owner only, safe to re-run.

Anything that already exists (matched by name) is skipped, never edited or deleted.
Rules and welcome posts are only posted if the bot hasn't posted in that channel yet.
"""
import os

import discord
from discord import app_commands
from discord.ext import commands

from . import config

ROLES = [
    # name, color, hoist, permissions
    ("Dev", discord.Color.blurple(), True,
     discord.Permissions(manage_messages=True, manage_threads=True)),
    ("Supporter", discord.Color.gold(), True, discord.Permissions.none()),
    ("Beta", discord.Color.green(), False, discord.Permissions.none()),
]

BUG_TEMPLATE = (
    "Please include:\n"
    "- Consoomer version (Settings > About)\n"
    "- Platform (web browser, Android phone or TV, Docker/Unraid)\n"
    "- Steps to reproduce\n"
    "- What you expected vs. what happened\n"
    "- Relevant logs (remove anything private)"
)
SUPPORT_TEMPLATE = (
    "One problem per post. Include your Consoomer version and platform, "
    "and say what you already tried."
)

# (category, [(channel name, kind, topic, tags, readonly)])
# kind: text | forum. readonly: only the Dev role and the bot can post.
# tags: [(name, moderated)] - moderated tags can only be applied by the Dev role.
LAYOUT = [
    ("INFO", [
        ("welcome", "text", "What Consoomer is and where to start", [], True),
        ("rules", "text", "Server rules", [], True),
        ("announcements", "text", "Releases and changelogs", [], True),
    ]),
    ("HELP", [
        ("install-help", "text", "Docker, Unraid and remote access", [], False),
        ("support", "forum", SUPPORT_TEMPLATE,
         [("web", False), ("android", False), ("libraries", False), ("metadata", False), ("licensing", False)], False),
        ("bug-reports", "forum", BUG_TEMPLATE,
         [("open", True), ("confirmed", True), ("fixed", True), ("web", False), ("android", False), ("server", False)], False),
    ]),
    ("COMMUNITY", [
        ("suggestions", "text", "Post an idea or use /suggest. Vote with the reactions.", [], False),
        ("show-your-setup", "text", "Screenshots of your libraries and servers", [], False),
        ("plugins", "text", "Plugins and the plugin catalog", [], False),
        ("general", "text", "Everything else Consoomer", [], False),
    ]),
]

RULES = [
    "**Be decent.** No harassment or hate.",
    "**No piracy talk.** Nobody asks for or shares media, sources or cracked keys. Consoomer plays media you own.",
    "**Keep the Adult library SFW.** Discussing the feature is fine, but no explicit images, even in screenshots.",
    "**Don't share or resell license keys.**",
    "**One problem per support post,** with your version and platform.",
    "**No DM-ing the dev for support.** Post it so others can find the answer.",
]


def welcome_text() -> str:
    lines = [
        "**Consoomer** is a self-hosted media server for your own video, music, podcasts, books and comics, "
        "with web and Android apps. Pay once, run it on your own hardware.",
        "",
        "**Where to go**",
        "#install-help for Docker, Unraid and remote access",
        "#support for problems, #bug-reports for bugs",
        "#suggestions for ideas, #show-your-setup to show off your library",
    ]
    site, docs = os.getenv("SITE_URL"), os.getenv("DOCS_URL")
    if site:
        lines += ["", f"Website: {site}"]
    if docs:
        lines += [f"Docs: {docs}"]
    return "\n".join(lines)


class ServerSetup(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="setup", description="Build the Consoomer server layout (owner only, safe to re-run)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    async def setup(self, interaction: discord.Interaction):
        guild = interaction.guild
        if interaction.user.id != guild.owner_id:
            await interaction.response.send_message("Only the server owner can run this.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        made, skipped = [], []

        # --- roles ---
        roles = {}
        for name, color, hoist, perms in ROLES:
            role = discord.utils.get(guild.roles, name=name)
            if role:
                skipped.append(f"role {name}")
            else:
                role = await guild.create_role(name=name, color=color, hoist=hoist, permissions=perms,
                                               reason="Consoomer /setup")
                made.append(f"role {name}")
            roles[name] = role
        dev, me, everyone = roles["Dev"], guild.me, guild.default_role

        def overwrites(readonly: bool, name: str):
            ow = {me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_messages=True, embed_links=True,
                add_reactions=True, create_public_threads=True, send_messages_in_threads=True,
                manage_threads=True)}
            if readonly:
                ow[everyone] = discord.PermissionOverwrite(send_messages=False, create_public_threads=False)
                ow[dev] = discord.PermissionOverwrite(send_messages=True)
            if name == "suggestions":
                # members post plain messages; the bot turns them into suggestions and threads
                ow[everyone] = discord.PermissionOverwrite(send_messages=True, create_public_threads=False,
                                                           send_messages_in_threads=True)
            return ow

        # --- categories and channels ---
        channels = {}
        for cat_name, chans in LAYOUT:
            category = discord.utils.get(guild.categories, name=cat_name)
            if category:
                skipped.append(f"category {cat_name}")
            else:
                category = await guild.create_category(cat_name, reason="Consoomer /setup")
                made.append(f"category {cat_name}")
            for name, kind, topic, tags, readonly in chans:
                existing = discord.utils.get(guild.channels, name=name)
                if existing:
                    skipped.append(f"#{name}")
                    channels[name] = (existing, False)
                    continue
                ow = overwrites(readonly, name)
                if kind == "forum":
                    ch = await guild.create_forum(
                        name, category=category, topic=topic, overwrites=ow, reason="Consoomer /setup",
                        available_tags=[discord.ForumTag(name=t, moderated=m) for t, m in tags])
                else:
                    ch = await guild.create_text_channel(
                        name, category=category, topic=topic, overwrites=ow, reason="Consoomer /setup")
                made.append(f"#{name}")
                channels[name] = (ch, True)

        # --- rules and welcome posts (only where the bot hasn't posted yet) ---
        for name, title, body in (
            ("rules", "Server rules", "\n\n".join(f"{i}. {r}" for i, r in enumerate(RULES, 1))),
            ("welcome", "Welcome to Consoomer", welcome_text()),
        ):
            ch = channels[name][0]
            if not isinstance(ch, discord.TextChannel):
                continue
            if any([True async for m in ch.history(limit=20) if m.author.id == me.id]):
                continue
            msg = await ch.send(embed=discord.Embed(title=title, description=body, color=discord.Color.blurple()))
            made.append(f"{name} post")
            if name == "rules":
                try:
                    await msg.pin()
                except discord.HTTPException:
                    pass

        # --- save IDs the bot needs ---
        config.save_state(
            SUGGESTIONS_CHANNEL_ID=channels["suggestions"][0].id,
            ANNOUNCEMENTS_CHANNEL_ID=channels["announcements"][0].id,
            ADMIN_ROLE_ID=dev.id,
        )
        made.append("saved channel and role IDs")

        summary = "**Created:** " + (", ".join(made) or "nothing") + "\n**Already existed:** " + (
            ", ".join(skipped) or "nothing")
        await interaction.followup.send(summary[:1900], ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ServerSetup(bot))
