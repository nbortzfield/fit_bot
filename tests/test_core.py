from datetime import datetime
from zoneinfo import ZoneInfo

from fitbot.db import Database
from fitbot.periods import period_containing, previous_period, year_of
from fitbot.ranking import build_board

CT = ZoneInfo("America/Chicago")


# --- periods ---------------------------------------------------------------
def test_week_runs_monday_to_monday_central():
    p = period_containing("week", datetime(2026, 12, 6, 23, 59, tzinfo=CT), CT)  # a Sunday
    assert p.start == datetime(2026, 11, 30, tzinfo=CT)
    assert p.end == datetime(2026, 12, 7, tzinfo=CT)
    assert p.label == "Nov 30 – Dec 6, 2026"


def test_utc_moment_is_bucketed_in_central_time():
    # 03:00 UTC on Jan 1 is still Dec 31 in Chicago.
    utc_moment = datetime(2027, 1, 1, 3, 0, tzinfo=ZoneInfo("UTC"))
    assert period_containing("year", utc_moment, CT).key == "2026"
    assert year_of(int(utc_moment.timestamp()), CT) == 2026


def test_previous_periods():
    now = datetime(2027, 1, 1, 9, 0, tzinfo=CT)
    assert previous_period("month", now, CT).key == "2026-12"
    assert previous_period("year", now, CT).key == "2026"
    assert previous_period("week", now, CT).key == "2026-12-21"


def test_dst_week_boundaries():
    # Week containing the March 2027 DST switch is still exactly Monday-to-Monday.
    p = period_containing("week", datetime(2027, 3, 14, 12, tzinfo=CT), CT)
    assert p.start == datetime(2027, 3, 8, tzinfo=CT)
    assert p.end_ts - p.start_ts == 7 * 86400 - 3600


# --- ranking -----------------------------------------------------------------
def test_score_is_average_of_fit_averages():
    # User 1: fit 10 rated by 4 people (avg 9), fit 11 rated once (avg 5) -> 7.0
    # (averaging all ratings together would give 8.2)
    fits = [(10, 1), (11, 1), (12, 2)]
    ratings = [(10, 9)] * 4 + [(11, 5), (12, 8)]
    board = build_board(fits, ratings)
    assert [(s.user_id, round(s.score, 2)) for s in board.standings] == [(2, 8.0), (1, 7.0)]
    assert board.best_fit.fit_id == 10


def test_unrated_fits_are_ignored_and_listed():
    board = build_board([(1, 1), (2, 1), (3, 2)], [(1, 6)])
    assert board.standings[0].score == 6
    assert board.standings[0].fits_posted == 2
    assert board.unrated_user_ids == [2]


def test_ties_share_rank():
    board = build_board([(1, 1), (2, 2), (3, 3)], [(1, 7), (2, 7), (3, 5)])
    assert [s.rank for s in board.standings] == [1, 1, 3]


# --- database ------------------------------------------------------------------
def test_rating_upsert_and_year_close(tmp_path):
    db = Database(tmp_path / "t.db")
    fit_id = db.create_fit(1, 99, "fit", 1_700_000_000)
    db.set_fit_message(fit_id, 555, 777)
    db.upsert_rating(fit_id, 2, 4, 1)
    db.upsert_rating(fit_id, 2, 9, 2)  # changed their mind
    assert [tuple(r) for r in db.fit_ratings(fit_id)] == [(2, 9)]
    assert db.get_fit_by_thread(777)["id"] == fit_id

    assert not db.ratings_closed_for_year(2023)
    db.mark_board_posted("year", "2023", 3)
    assert db.ratings_closed_for_year(2023)


def test_unposted_fit_is_invisible(tmp_path):
    db = Database(tmp_path / "t.db")
    fit_id = db.create_fit(1, 99, None, 100)
    assert db.get_fit(fit_id) is None
    assert db.fits_between(0, 1000) == []
