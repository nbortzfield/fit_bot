from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import List, Optional, Sequence

import discord

from .periods import KIND_TITLES, Period
from .ranking import Board

ACCENT = discord.Colour.from_rgb(201, 162, 39)
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


def jump_url(guild_id: int, fit: sqlite3.Row) -> str:
    return f"https://discord.com/channels/{guild_id}/{fit['channel_id']}/{fit['message_id']}"


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def fit_embed(fit: sqlite3.Row, ratings: Sequence[sqlite3.Row], closed: bool) -> discord.Embed:
    embed = discord.Embed(
        title=f"Fit #{fit['id']}",
        description=_clip(fit["caption"], 4000) if fit["caption"] else None,
        colour=ACCENT,
        timestamp=datetime.fromtimestamp(fit["posted_at"], timezone.utc),
    )
    embed.add_field(name="Posted by", value=f"<@{fit['user_id']}>", inline=True)
    if ratings:
        avg = sum(r["score"] for r in ratings) / len(ratings)
        noun = "rating" if len(ratings) == 1 else "ratings"
        # Scores are anonymous: show only the average and how many people rated.
        embed.add_field(name="Average", value=f"**{avg:.2f}** / 10 · {len(ratings)} {noun}", inline=True)
    else:
        embed.add_field(name="Average", value="No ratings yet", inline=True)
    footer = "Ratings closed — this year's leaderboard is final." if closed else "Hit Rate to score it 0–10 · comment in the thread"
    embed.set_footer(text=footer)
    return embed


def board_embed(period: Period, board: Board, guild_id: int, best_fit_row: Optional[sqlite3.Row], final: bool) -> discord.Embed:
    title = f"🏆 {KIND_TITLES[period.kind]} leaderboard — {period.label}"
    if not final:
        title += " (so far)"
    embed = discord.Embed(title=title, colour=ACCENT)

    if board.total_fits == 0:
        embed.description = "No fits posted in this period."
        return embed

    lines: List[str] = []
    for s in board.standings:
        medal = MEDALS.get(s.rank, f"`#{s.rank}`")
        fits_note = f"{s.fits_rated} fit" + ("" if s.fits_rated == 1 else "s")
        if s.fits_posted > s.fits_rated:
            fits_note += f", {s.fits_posted - s.fits_rated} unrated"
        lines.append(f"{medal} <@{s.user_id}> — **{s.score:.2f}** ({fits_note})")
    if board.unrated_user_ids:
        lines.append("")
        lines.append("Not rated yet: " + ", ".join(f"<@{u}>" for u in board.unrated_user_ids))
    embed.description = _clip("\n".join(lines), 4000)

    if board.best_fit and best_fit_row is not None:
        b = board.best_fit
        embed.add_field(
            name="Top fit",
            value=f"[Fit #{b.fit_id}]({jump_url(guild_id, best_fit_row)}) by <@{b.user_id}> — **{b.average:.2f}** ({b.ratings} ratings)",
            inline=False,
        )
    embed.set_footer(
        text=f"{board.total_fits} fits · score = average of each fit's average · fits count in the period they were posted"
    )
    return embed
