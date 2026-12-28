from django.db import models
from rekjrc.base_models import BaseModel
from races.models import Race, RaceDriver


class StopwatchRun(BaseModel):
    race = models.ForeignKey(Race, on_delete=models.CASCADE, related_name='stopwatch_runs')
    racedriver = models.ForeignKey(RaceDriver, on_delete=models.CASCADE, related_name='stopwatch_runs')
    elapsed_time = models.FloatField(null=True, blank=True)
    # Race.current_stage when the run was recorded (Rally). Always 1 for
    # Stopwatch races and for runs from before stages existed.
    stage_number = models.PositiveSmallIntegerField(default=1)

    def __str__(self):
        if self.elapsed_time is not None:
            return f"{self.racedriver} - {self.elapsed_time:.2f}s"
        return f"{self.racedriver} - No time recorded"
