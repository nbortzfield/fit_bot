"""The Rate button on each fit, and the 0-10 picker it opens."""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Optional

import discord

from .embeds import fit_embed
from .periods import year_of

if TYPE_CHECKING:
    from .bot import FitBot

log = logging.getLogger(__name__)


def ratings_closed(bot: "FitBot", fit) -> bool:
    return bot.db.ratings_closed_for_year(year_of(fit["posted_at"], bot.config.tz))


def fit_view(fit_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(RateButton(fit_id))
    return view


async def refresh_fit_message(bot: "FitBot", fit_id: int) -> None:
    """Re-render the ratings shown on a fit's message."""
    fit = bot.db.get_fit(fit_id)
    if fit is None:
        return
    channel = bot.get_channel(fit["channel_id"]) or await bot.fetch_channel(fit["channel_id"])
    embed = fit_embed(fit, bot.db.fit_ratings(fit_id), ratings_closed(bot, fit))
    try:
        await channel.get_partial_message(fit["message_id"]).edit(embed=embed, view=fit_view(fit_id))
    except discord.HTTPException:
        log.exception("Couldn't update the message for fit #%s", fit_id)


class RateButton(discord.ui.DynamicItem[discord.ui.Button], template=r"fit:rate:(?P<fit_id>\d+)"):
    """Persistent button: keeps working after the bot restarts."""

    def __init__(self, fit_id: int):
        super().__init__(
            discord.ui.Button(
                label="Rate", emoji="⭐", style=discord.ButtonStyle.primary, custom_id=f"fit:rate:{fit_id}"
            )
        )
        self.fit_id = fit_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["fit_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        bot: "FitBot" = interaction.client  # type: ignore[assignment]
        fit = bot.db.get_fit(self.fit_id)
        if fit is None:
            await interaction.response.send_message("I can't find that fit.", ephemeral=True)
            return
        if fit["user_id"] == interaction.user.id:
            await interaction.response.send_message("You can't rate your own fit. 😤", ephemeral=True)
            return
        if ratings_closed(bot, fit):
            await interaction.response.send_message(
                "Ratings for this fit are closed — its yearly leaderboard has been posted.", ephemeral=True
            )
            return
        current = bot.db.get_rating(self.fit_id, interaction.user.id)
        prompt = f"Rate **Fit #{self.fit_id}** by <@{fit['user_id']}>"
        if current is not None:
            prompt += f" (you gave it **{current}** — pick again to change it)"
        await interaction.response.send_message(
            prompt, view=ScorePicker(self.fit_id, current), ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class ScorePicker(discord.ui.View):
    def __init__(self, fit_id: int, current: Optional[int]):
        super().__init__(timeout=300)
        self.fit_id = fit_id
        select = discord.ui.Select(
            placeholder="Pick a score from 0 to 10",
            options=[
                discord.SelectOption(label=str(n), value=str(n), default=(n == current))
                for n in range(10, -1, -1)
            ],
        )
        select.callback = self.on_pick
        self.select = select
        self.add_item(select)

    async def on_pick(self, interaction: discord.Interaction) -> None:
        bot: "FitBot" = interaction.client  # type: ignore[assignment]
        score = int(self.select.values[0])
        fit = bot.db.get_fit(self.fit_id)
        if fit is None or fit["user_id"] == interaction.user.id or ratings_closed(bot, fit):
            await interaction.response.edit_message(content="You can't rate this fit.", view=None)
            return
        bot.db.upsert_rating(self.fit_id, interaction.user.id, score, int(time.time()))
        await interaction.response.edit_message(
            content=f"You rated **Fit #{self.fit_id}** a **{score}**/10. ✅", view=None
        )
        await refresh_fit_message(bot, self.fit_id)
