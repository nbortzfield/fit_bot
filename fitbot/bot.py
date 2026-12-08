from __future__ import annotations

import logging

import discord
from discord.ext import commands

from .config import Config, load_config
from .db import Database
from .views import RateButton

log = logging.getLogger("fitbot")


class FitBot(commands.Bot):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        intents.message_content = True  # to save comment text from fit threads
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),  # show names, never ping
        )
        self.config = config
        self.db = Database(config.db_path)

    async def setup_hook(self) -> None:
        self.add_dynamic_items(RateButton)
        await self.load_extension("fitbot.cogs.fits")
        await self.load_extension("fitbot.cogs.leaderboards")
        guild = discord.Object(id=self.config.guild_id)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        log.info("Synced %d slash commands to the server", len(synced))

    async def on_ready(self) -> None:
        log.info("Logged in as %s", self.user)


def main() -> None:
    config = load_config()
    bot = FitBot(config)
    bot.run(config.token, root_logger=True)
