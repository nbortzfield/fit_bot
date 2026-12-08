"""/fit, /fits, /viewfit, and saving comments from each fit's thread."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import discord
from discord import app_commands
from discord.ext import commands

from ..embeds import ACCENT, fit_embed, jump_url
from ..views import fit_view, ratings_closed

if TYPE_CHECKING:
    from ..bot import FitBot

log = logging.getLogger(__name__)

IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/heic": ".heic",
}


def _extension(attachment: discord.Attachment) -> Optional[str]:
    content_type = (attachment.content_type or "").split(";")[0].strip().lower()
    if content_type in IMAGE_TYPES:
        return IMAGE_TYPES[content_type]
    suffix = Path(attachment.filename).suffix.lower()
    return ".jpg" if suffix == ".jpeg" else suffix if suffix in IMAGE_TYPES.values() else None


def _comment_text(message: discord.Message) -> str:
    parts = [message.content] if message.content else []
    parts += [f"[attachment: {a.filename}]" for a in message.attachments]
    return "\n".join(parts) or "[no text]"


class Fits(commands.Cog):
    def __init__(self, bot: "FitBot"):
        self.bot = bot

    # --- /fit ---------------------------------------------------------------
    @app_commands.command(name="fit", description="Post a fit for the gang to rate")
    @app_commands.describe(image="A photo of the fit", caption="Optional caption")
    async def fit(
        self, interaction: discord.Interaction, image: discord.Attachment, caption: Optional[str] = None
    ) -> None:
        cfg = self.bot.config
        if interaction.channel_id != cfg.fits_channel_id:
            await interaction.response.send_message(
                f"Post fits in <#{cfg.fits_channel_id}>.", ephemeral=True
            )
            return
        ext = _extension(image)
        if ext is None:
            await interaction.response.send_message(
                "That doesn't look like an image. Use a JPG, PNG, GIF, WEBP or HEIC.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        caption = caption.strip()[:1000] if caption and caption.strip() else None
        fit_id = self.bot.db.create_fit(interaction.user.id, interaction.channel_id, caption, int(time.time()))
        path = cfg.images_dir / f"fit_{fit_id}{ext}"
        try:
            # Keep our own copy: Discord's attachment links expire.
            cfg.images_dir.mkdir(parents=True, exist_ok=True)
            path.write_bytes(await image.read())
            self.bot.db.set_fit_image(fit_id, path.name)

            fit = self.bot.db.conn.execute("SELECT * FROM fits WHERE id = ?", (fit_id,)).fetchone()
            message = await interaction.channel.send(
                content=f"**Fit #{fit_id}** from {interaction.user.mention}",
                file=discord.File(path, filename=path.name),
                embed=fit_embed(fit, [], closed=False),
                view=fit_view(fit_id),
            )
        except Exception:
            log.exception("Posting fit #%s failed", fit_id)
            self.bot.db.discard_unposted_fit(fit_id)
            path.unlink(missing_ok=True)
            await interaction.followup.send("Something went wrong posting that fit. Try again?", ephemeral=True)
            return

        thread_id = None
        try:
            name = f"Fit #{fit_id} – {interaction.user.display_name}"[:100]
            thread = await message.create_thread(name=name, auto_archive_duration=10080)
            thread_id = thread.id
        except discord.HTTPException:
            log.exception("Couldn't open a comment thread for fit #%s", fit_id)
        self.bot.db.set_fit_message(fit_id, message.id, thread_id)

        await interaction.followup.send(f"Posted Fit #{fit_id}. No take-backs. 🫡", ephemeral=True)

    # --- /fits @user --------------------------------------------------------
    @app_commands.command(name="fits", description="See someone's fit history")
    @app_commands.describe(user="Whose fits to show (defaults to you)")
    async def fits(self, interaction: discord.Interaction, user: Optional[discord.Member] = None) -> None:
        target = user or interaction.user
        rows = self.bot.db.user_fits(target.id)
        if not rows:
            await interaction.response.send_message(f"{target.mention} hasn't posted any fits yet.", ephemeral=True)
            return

        rated = [r["avg_score"] for r in rows if r["rating_count"]]
        overall = f"**{sum(rated) / len(rated):.2f}** across {len(rated)} rated fits" if rated else "no ratings yet"
        lines = []
        for r in rows[:20]:
            when = f"<t:{r['posted_at']}:d>"
            score = f"**{r['avg_score']:.2f}** ({r['rating_count']})" if r["rating_count"] else "unrated"
            link = jump_url(self.bot.config.guild_id, r)
            lines.append(f"[Fit #{r['id']}]({link}) · {when} · {score}")
        if len(rows) > 20:
            lines.append(f"…and {len(rows) - 20} older fits")

        embed = discord.Embed(
            title=f"{target.display_name}'s fits",
            description=f"All-time average: {overall}\n\n" + "\n".join(lines),
            colour=ACCENT,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # --- /viewfit id --------------------------------------------------------
    @app_commands.command(name="viewfit", description="Look up a fit by its number")
    @app_commands.describe(fit_id="The fit number, e.g. 12")
    async def viewfit(self, interaction: discord.Interaction, fit_id: app_commands.Range[int, 1]) -> None:
        fit = self.bot.db.get_fit(fit_id)
        if fit is None:
            await interaction.response.send_message(f"There's no Fit #{fit_id}.", ephemeral=True)
            return
        embed = fit_embed(fit, self.bot.db.fit_ratings(fit_id), ratings_closed(self.bot, fit))
        embed.url = jump_url(self.bot.config.guild_id, fit)

        comments = self.bot.db.fit_comments(fit_id)
        if comments:
            shown = comments[-8:]
            text = "\n".join(f"<@{c['author_id']}>: {c['content'][:150]}" for c in shown)
            if len(comments) > len(shown):
                text = f"…{len(comments) - len(shown)} earlier\n" + text
            embed.add_field(name=f"Comments ({len(comments)})", value=text[:1024], inline=False)

        kwargs = {}
        path = self.bot.config.images_dir / (fit["image_path"] or "")
        if fit["image_path"] and path.is_file():
            kwargs["file"] = discord.File(path, filename=path.name)
            embed.set_image(url=f"attachment://{path.name}")
        await interaction.response.send_message(embed=embed, ephemeral=True, **kwargs)

    # --- comments -----------------------------------------------------------
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not isinstance(message.channel, discord.Thread):
            return
        fit = self.bot.db.get_fit_by_thread(message.channel.id)
        if fit is None:
            return
        self.bot.db.add_comment(
            fit["id"], message.id, message.author.id, _comment_text(message), int(message.created_at.timestamp())
        )

    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent) -> None:
        if "content" not in payload.data:
            return
        self.bot.db.edit_comment(payload.message_id, payload.data["content"] or "[no text]", int(time.time()))


async def setup(bot: "FitBot") -> None:
    await bot.add_cog(Fits(bot))
