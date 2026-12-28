"""
Race stages (Rally).

Unlike a real rally, every driver runs the same stage at the same time: they
all finish stage 1, then the organizer starts stage 2 for everyone, whenever
they like. There's no schedule. A race is in Race.current_stage, starting at 1,
and each run is stamped with the stage it was recorded in.

A new stage is started from the race's Start page (races.views.NewStage_) or
from a Universal, which sends a "newstage" payload (races/device_results.py).
Both come through start_new_stage().
"""
from django.db import transaction

from .models import Race
from .results import post_to_race


class StageError(Exception):
    """The new stage can't be started; the message says why."""


@transaction.atomic
def start_new_stage(race, device=None):
    """
    Post the current stage's leaderboard to the race feed, open the next stage
    and return its number. The race row is locked, and a
    stage with no times yet can't be closed, so a double click, a re-sent
    payload or two operators pressing New Stage together can't skip a stage.
    """
    from stopwatch import services

    current = Race.objects.select_for_update().get(pk=race.pk)
    if not current.supports_stages:
        raise StageError(f"a {current.race_type} race has no stages")
    if current.race_finished:
        raise StageError("race is already finished")
    if not any(services.METRIC.is_valid(run) for run in
               current.stopwatch_runs.filter(stage_number=current.current_stage)):
        raise StageError(f"stage {current.current_stage} has no times yet")

    services.post_stage_results(race, current.current_stage)
    number = current.current_stage + 1
    # update(), not save(): Race.save() also rewrites the QR code image.
    Race.objects.filter(pk=race.pk).update(current_stage=number)
    race.current_stage = number
    text = f"🏁 Stage {number} started 🏁"
    if device is not None:
        text += f"\r\n📡 via {device.name}"
    post_to_race(race, text)
    return number
