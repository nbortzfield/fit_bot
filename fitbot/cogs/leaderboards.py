"""/leaderboard and the automatic weekly / monthly / yearly posts."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..embeds import board_embed
from ..periods import KINDS, Period, period_containing, previous_period
from ..ranking import build_board

if TYPE_CHECKING:
    from ..bot import FitBot

log = logging.getLogger(__name__)


class Leaderboards(commands.Cog):
    def __init__(self, bot: "FitBot"):
        self.bot = bot

    async def cog_load(self) -> None:
        self.post_due_boards.start()

    async def cog_unload(self) -> None:
        self.post_due_boards.cancel()

    def render(self, period: Period, final: bool) -> discord.Embed:
        db = self.bot.db
        board = build_board(
            db.fits_between(period.start_ts, period.end_ts),
            db.ratings_for_fits_between(period.start_ts, period.end_ts),
        )
        best_row = db.get_fit(board.best_fit.fit_id) if board.best_fit else None
        return board_embed(period, board, self.bot.config.guild_id, best_row, final)

    # --- /leaderboard -------------------------------------------------------
    @app_commands.command(name="leaderboard", description="Show the fit leaderboard")
    @app_commands.describe(period="Which leaderboard", which="This period so far, or the last finished one")
    @app_commands.choices(
        period=[
            app_commands.Choice(name="Week", value="week"),
            app_commands.Choice(name="Month", value="month"),
            app_commands.Choice(name="Year", value="year"),
        ],
        which=[
            app_commands.Choice(name="Current (so far)", value="current"),
            app_commands.Choice(name="Previous", value="previous"),
        ],
    )
    async def leaderboard(
        self,
        interaction: discord.Interaction,
        period: app_commands.Choice[str],
        which: str = "current",
    ) -> None:
        now = datetime.now(self.bot.config.tz)
        if which == "previous":
            p = previous_period(period.value, now, self.bot.config.tz)
        else:
            p = period_containing(period.value, now, self.bot.config.tz)
        await interaction.response.send_message(embed=self.render(p, final=which == "previous"))

    # --- scheduled posts ----------------------------------------------------
    @tasks.loop(minutes=5)
    async def post_due_boards(self) -> None:
        cfg, db = self.bot.config, self.bot.db
        now = datetime.now(cfg.tz)
        for kind in KINDS:  # year last, so it closes ratings after the other boards go out
            period = previous_period(kind, now, cfg.tz)
            if period.end_ts <= db.installed_at:
                continue  # ended before the bot existed
            if now < period.end + timedelta(hours=cfg.post_hour):
                continue
            if db.board_posted(kind, period.key):
                continue
            try:
                if db.fits_between(period.start_ts, period.end_ts):
                    channel = self.bot.get_channel(cfg.leaderboard_channel_id) or await self.bot.fetch_channel(
                        cfg.leaderboard_channel_id
                    )
                    await channel.send(embed=self.render(period, final=True))
                db.mark_board_posted(kind, period.key, int(time.time()))
                log.info("Posted %s leaderboard for %s", kind, period.key)
            except Exception:
                log.exception("Couldn't post the %s leaderboard for %s; will retry", kind, period.key)

    @post_due_boards.before_loop
    async def before_post(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: "FitBot") -> None:
    await bot.add_cog(Leaderboards(bot))
