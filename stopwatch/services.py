"""
Stopwatch / Rally result recording + ranking. (Rally races use the stopwatch
views -- see races.views.Start_.) Shared by the web views and (later) the
device-payload processor. Every submitted time is a new StopwatchRun; a
driver ranks on their fastest.

Rally stages: each run belongs to the stage that was open when it was recorded
(Race.current_stage). Once a race is past stage 1, a driver's result is the
total of their fastest run in each stage. Whoever has completed more stages
ranks ahead, then lowest total wins.
"""
import math
from dataclasses import dataclass, replace

from races.results import (
    Metric, class_suffix, entry_sections, finish_race, group_into_sections,
    has_ranked_entries, post_to_race, standings_text)
from races.templatetags.race_filters import format_seconds
from .models import StopwatchRun


METRIC = Metric(
    model=StopwatchRun,
    is_valid=lambda run: run.elapsed_time is not None and run.elapsed_time > 0,
    sort_key=lambda run: (run.elapsed_time,),   # lowest time first
    display=lambda run: format_seconds(run.elapsed_time),
)


def parse_seconds(raw):
    """'12.34' -> 12.34; None if missing/invalid/not positive."""
    try:
        secs = float(str(raw).strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(secs) or secs <= 0:
        return None
    return secs


def record_time(race, racedriver, seconds, device=None):
    """Create a new run for `racedriver` and post it to the race feed."""
    run = StopwatchRun.objects.create(
        race=race, racedriver=racedriver, elapsed_time=seconds,
        stage_number=race.current_stage)
    stage = f" - Stage {run.stage_number}" if race.current_stage > 1 else ""
    text = (f"{race} - Stopwatch Run Recorded{stage}{class_suffix(racedriver)}\r\n\r\n"
            f"{racedriver} - {seconds:.2f}s\r\n")
    if device is not None:
        text += f"📡 via {device.name}\r\n"
    post_to_race(race, text)
    return run


@dataclass
class StageTotal:
    elapsed_time: float   # sum of the fastest run in each completed stage
    completed: int        # stages with at least one time
    stages: int           # stages in the race so far

    @property
    def sort_key(self):
        return (-self.completed, self.elapsed_time)

    def __str__(self):
        text = f"{self.elapsed_time:.2f}s"
        if self.completed < self.stages:
            text += f" ({self.completed}/{self.stages} stages)"
        return text


def sections(race):
    """
    Per-class standings. In a race past stage 1, each row's .best is a
    StageTotal and .stage_displays holds the fastest time per stage.
    """
    secs = entry_sections(race, METRIC)
    if race.current_stage <= 1:
        return secs

    stages = range(1, race.current_stage + 1)
    rows = [row for section in secs for row in section.rows]
    for row in rows:
        best = {}
        for run in row.runs:
            n = run.stage_number
            best[n] = min(run.elapsed_time, best.get(n, run.elapsed_time))
        row.position = None
        row.best = StageTotal(sum(best.values()), len(best), race.current_stage) if best else None
        row.best_display = format_seconds(row.best.elapsed_time) if best else ""
        row.stage_displays = [format_seconds(best[n]) if n in best else "" for n in stages]
        row.run_displays = tuple(f"S{r.stage_number}: {METRIC.display(r)}" for r in row.runs)
    return group_into_sections(
        race, rows,
        row_class_id=lambda r: r.racedriver.race_class_id,
        sort_key=lambda r: r.best.sort_key if r.best else None)


def post_stage_results(race, stage_number):
    """
    Post the per-class standings of one stage on its own: each driver's
    fastest run in that stage. finish() posts the totals across stages.
    """
    metric = replace(METRIC, is_valid=lambda run: (
        METRIC.is_valid(run) and run.stage_number == stage_number))
    standings = standings_text(
        race, entry_sections(race, metric),
        display=lambda row: f"{row.best.elapsed_time:.2f}s")
    post_to_race(race, f"{race} - Stage {stage_number} Results\r\n\r\n{standings}")


def finish(race):
    """
    Post per-class standings and close the race. Unlike the other run-based
    types, a Stopwatch/Rally race may be finished with no times at all --
    see the note in views.Finish_.

    A race with stages first gets its last stage's results, as every earlier
    stage did when the next one started (skipped if that stage has no times).
    """
    if race.current_stage > 1 and any(
            METRIC.is_valid(run)
            for run in race.stopwatch_runs.filter(stage_number=race.current_stage)):
        post_stage_results(race, race.current_stage)
    secs = sections(race)
    if has_ranked_entries(secs):
        text = standings_text(race, secs, display=lambda row: (
            str(row.best) if isinstance(row.best, StageTotal) else f"{row.best.elapsed_time:.2f}s"))
    else:
        text = f"{race} - Race Finished\r\n\r\nNo stopwatch times recorded.\r\n"
    post_to_race(race, text)
    finish_race(race)
