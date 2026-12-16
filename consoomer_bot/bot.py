import discord
from discord.ext import commands

from . import config
from .suggestions import SuggestionView


class ConsoomerBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True  # enable "Message Content Intent" in the dev portal
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)

    async def setup_hook(self):
        self.add_view(SuggestionView())  # keeps old buttons working after restarts
        await self.load_extension("consoomer_bot.suggestions")
        await self.load_extension("consoomer_bot.server_setup")
        await self.load_extension("consoomer_bot.bugs")
        await self.load_extension("consoomer_bot.releases")
        guild = discord.Object(id=config.GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)


def main():
    ConsoomerBot().run(config.TOKEN)


if __name__ == "__main__":
    main()
