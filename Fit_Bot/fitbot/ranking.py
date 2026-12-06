"""Leaderboard math.

A user's score is the average of their fits' averages (each fit counts once,
however many people rated it). Fits with no ratings yet don't count toward the
score, and a user whose fits are all unrated is listed separately.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple


@dataclass
class Standing:
    rank: int
    user_id: int
    score: float
    fits_rated: int
    fits_posted: int


@dataclass
class BestFit:
    fit_id: int
    user_id: int
    average: float
    ratings: int


@dataclass
class Board:
    standings: List[Standing]
    unrated_user_ids: List[int]
    best_fit: Optional[BestFit]
    total_fits: int


def fit_averages(ratings: Iterable[Tuple[int, int]]) -> Dict[int, Tuple[float, int]]:
    """(fit_id, score) pairs -> {fit_id: (average, count)}."""
    sums: Dict[int, List[int]] = defaultdict(list)
    for fit_id, score in ratings:
        sums[fit_id].append(score)
    return {fid: (sum(s) / len(s), len(s)) for fid, s in sums.items()}


def build_board(fits: Iterable[Tuple[int, int]], ratings: Iterable[Tuple[int, int]]) -> Board:
    """fits: (fit_id, user_id) pairs in the period; ratings: (fit_id, score) pairs for those fits."""
    fits = list(fits)
    averages = fit_averages(ratings)

    per_user: Dict[int, List[float]] = defaultdict(list)
    posted: Dict[int, int] = defaultdict(int)
    best: Optional[BestFit] = None
    for fit_id, user_id in fits:
        posted[user_id] += 1
        if fit_id not in averages:
            continue
        avg, count = averages[fit_id]
        per_user[user_id].append(avg)
        # Best fit: highest average; ties go to the fit with more ratings, then the earlier fit.
        if best is None or (avg, count, -fit_id) > (best.average, best.ratings, -best.fit_id):
            best = BestFit(fit_id, user_id, avg, count)

    rows = [
        (user_id, sum(avgs) / len(avgs), len(avgs), posted[user_id])
        for user_id, avgs in per_user.items()
    ]
    rows.sort(key=lambda r: (-r[1], -r[2], r[0]))

    standings: List[Standing] = []
    for i, (user_id, score, rated, total) in enumerate(rows):
        # Equal scores share a rank (1, 1, 3, ...).
        if standings and round(score, 6) == round(standings[-1].score, 6):
            rank = standings[-1].rank
        else:
            rank = i + 1
        standings.append(Standing(rank, user_id, score, rated, total))

    unrated = sorted(uid for uid in posted if uid not in per_user)
    return Board(standings, unrated, best, len(fits))
