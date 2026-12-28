"""
Leaderboard page data: standings and a raw result log for any race type, plus
ending a race whatever state it's in.

Everything is worked out from the recorded results each time it's asked for;
nothing is cached or stored. Run-based types reuse their own services.sections()
ranking, so the leaderboard always agrees with the Start page and Finish post.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .models import RaceDriver
from .results import (
    ClassSection, EntryRow, assign_positions, class_suffix, finish_race,
    group_into_sections, post_to_race)

RESULT_LABELS = {
    "Stopwatch Race": "Best Time",
    "Rally": "Best Time",          # "Total" once the race is past stage 1
    "Top Speed": "Top Speed",
    "Long Jump": "Longest Jump",
    "Crawler Comp": "Best Run",
    "Judged Event": "Best Score",
    "Drag Race": "Won–Lost",
    "Round Robin": "Won–Lost",
    "Swiss System": "Won–Lost",
}


@dataclass
class LogLine:
    text: str
    when: Optional[datetime] = None


@dataclass
class Board:
    sections: list                               # [results.ClassSection]
    result_label: str
    log: list = field(default_factory=list)      # [LogLine], newest first
    stages: list = field(default_factory=list)   # [1, 2, ...] when there are columns to show


def service_for(race_type):
    """The run-based race type's services module, or None."""
    # Imported lazily: these modules import races.results and races.models.
    match race_type:
        case "Stopwatch Race" | "Rally":
            from stopwatch import services
        case "Top Speed":
            from topspeed import services
        case "Long Jump":
            from longjump import services
        case "Crawler Comp":
            from crawler import services
        case "Judged Event":
            from judged import services
        case _:
            return None
    return services


def _name(racedriver):
    return f"{racedriver.driver or '-driver-'} ({racedriver.build or '-build-'})"


def build(race):
    label = RESULT_LABELS.get(race.race_type, "Result")
    service = service_for(race.race_type)
    if service is not None:
        board = Board(service.sections(race), label)
        if race.race_type == "Judged Event":
            board.log = _judged_log(race)
        else:
            board.log = _run_log(race, service.METRIC)
        if race.current_stage > 1:
            board.stages = list(range(1, race.current_stage + 1))
            board.result_label = "Total"
        return board

    matchups = _matchups(race)
    if matchups is not None:
        return Board(_matchup_sections(race, matchups), label, _matchup_log(race, matchups))

    # Lap Race: no lap results are recorded against entries yet.
    return Board(_position_sections(race), label)


# ── Run-based types ───────────────────────────────────────────────────────

def _run_log(race, metric):
    runs = (metric.model.objects.filter(race=race)
            .select_related('racedriver__driver', 'racedriver__build', 'racedriver__race_class')
            .order_by('-created_at', '-id'))
    lines = []
    for run in runs:
        if not metric.is_valid(run):
            continue
        stage = f"Stage {run.stage_number} | " if race.supports_stages else ""
        rd = run.racedriver
        lines.append(LogLine(
            f"{stage}{_name(rd)}{class_suffix(rd)} | {metric.display(run)}", run.created_at))
    return lines


def _judged_log(race):
    from judged.models import JudgedScore
    scores = (JudgedScore.objects.filter(race=race)
              .select_related('racedriver__driver', 'racedriver__build',
                              'racedriver__race_class')
              .order_by('-created_at', '-id'))
    # Judges aren't named: str(user) can be an email address, and a public
    # race's leaderboard is readable without logging in.
    return [LogLine(
        f"{_name(s.racedriver)}{class_suffix(s.racedriver)} | Run {s.run_number} | {s.score:.1f}",
        s.created_at) for s in scores]


# ── Head-to-head (drag) types ─────────────────────────────────────────────

def _matchups(race):
    """Every matchup of a drag race in the order run, or None for other types."""
    match race.race_type:
        case "Drag Race":
            from dragrace.models import DragRace as Matchup
        case "Round Robin":
            from roundrobin.models import RoundRobinRace as Matchup
        case "Swiss System":
            from swiss.models import SwissRace as Matchup
        case _:
            return None
    # id order is running order (Swiss's championship round is numbered 0).
    return list(Matchup.objects.filter(race=race)
                .select_related('model1__driver', 'model1__build',
                                'model2__driver', 'model2__build')
                .order_by('id'))


def _is_championship(race, matchup):
    return race.race_type == "Swiss System" and matchup.round_number == 0


def _matchup_sections(race, matchups):
    """
    Most wins first, then fewest losses. Swiss's championship round only breaks
    ties, as in swiss.views. Positions saved by the type's own Finish win over
    the tally. Brackets mix classes, so there's one section for the whole race.
    """
    wins, losses, champions = defaultdict(int), defaultdict(int), set()
    for m in matchups:
        if not m.winner_id:
            continue
        if _is_championship(race, m):
            champions.add(m.winner_id)
            continue
        wins[m.winner_id] += 1
        loser_id = m.model2_id if m.winner_id == m.model1_id else m.model1_id
        if loser_id:
            losses[loser_id] += 1

    rows = []
    for rd in _entries(race):
        played = wins[rd.id] + losses[rd.id] > 0
        rows.append(EntryRow(
            racedriver=rd, runs=[], position=None,
            best=(rd.finish_position is None, rd.finish_position or 0,
                  -wins[rd.id], losses[rd.id], rd.id not in champions) if played else None,
            best_display=f"{wins[rd.id]}–{losses[rd.id]}" if played else ""))
    return _single_section(rows)


def _single_section(rows):
    ranked = sorted((r for r in rows if r.best is not None), key=lambda r: r.best)
    for position, row in assign_positions(ranked, lambda r: r.best):
        row.position = position
    return [ClassSection(race_class=None, rows=ranked + [r for r in rows if r.best is None])]


def _matchup_log(race, matchups):
    lines = []
    for m in reversed(matchups):
        if not m.winner_id:
            continue
        if _is_championship(race, m):
            heading = "Championship | "
        else:
            number = getattr(m, 'round_number', None)
            heading = f"Round {number} | " if number else ""
        if m.model2 is None:
            lines.append(LogLine(f"{heading}{_name(m.model1)} had a bye"))
            continue
        winner, loser = ((m.model1, m.model2) if m.winner_id == m.model1_id
                         else (m.model2, m.model1))
        lines.append(LogLine(f"{heading}{_name(winner)} beat {_name(loser)}"))
    return lines


# ── Everything else ───────────────────────────────────────────────────────

def _entries(race):
    return (RaceDriver.objects.filter(race=race)
            .select_related('driver', 'build', 'race_class').order_by('id'))


def _position_sections(race):
    rows = [EntryRow(racedriver=rd, runs=[], best=rd.finish_position, position=None)
            for rd in _entries(race)]
    return group_into_sections(
        race, rows,
        row_class_id=lambda r: r.racedriver.race_class_id,
        sort_key=lambda r: r.best)


# ── Ending a race ─────────────────────────────────────────────────────────

def _bracket_finish_view(race_type):
    match race_type:
        case "Drag Race":
            from dragrace.views import Finish_
        case "Round Robin":
            from roundrobin.views import Finish_
        case "Swiss System":
            from swiss.views import Finish_
        case _:
            return None
    return Finish_.as_view()


def end_race(race, request):
    """
    Finish `race` for good. The type's own Finish runs first, so results are
    posted as usual; if it declines (nothing recorded, incomplete bracket) the
    race is closed anyway.
    """
    service = service_for(race.race_type)
    bracket_finish = _bracket_finish_view(race.race_type)
    if service is not None:
        service.finish(race)
    elif bracket_finish is not None:
        bracket_finish(request, race_uuid=race.uuid)
    race.refresh_from_db()
    if not race.race_finished:
        post_to_race(race, f"🏁 {race} - Race Finished 🏁")
        finish_race(race)
