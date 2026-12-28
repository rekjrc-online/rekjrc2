from django.db import models
from django.conf import settings
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont
from rekjrc.base_models import BaseModel, Ownable
from devices.models import Device
from events.models import Event
from locations.models import Location
from teams.models import Team
from tracks.models import Track
import qrcode
import os

class Race(BaseModel, Ownable):
    RACE_TYPE_CHOICES = [
        ('Lap Race',        'Lap Race'),
        ('Crawler Comp',    'Crawler Comp'),
        ('Stopwatch Race',  'Stopwatch Race'),
        ('Long Jump',       'Long Jump'),
        ('Top Speed',       'Top Speed'),
        ('Rally',           'Rally'),
        ('Judged Event',    'Judged Event'),
        ('Drag Race',       'Drag Single Elimination'),
        ('Round Robin',     'Drag Round Robin'),
        ('Swiss System',    'Drag Swiss System'), ]
    race_type = models.CharField(
        max_length=30,
        choices=RACE_TYPE_CHOICES,
        default='Lap Race')
    ENTRY_TYPE_CHOICES = [
        ('Open', 'Open'),
        ('Invitational', 'Invitational') ]
    entry_type = models.CharField(
        max_length=20,
        choices=ENTRY_TYPE_CHOICES,
        default='Open',
        blank=True,
        null=True)
    event = models.ForeignKey(
        Event,
        on_delete=models.SET_NULL,
        related_name='races',
        null=True,
        blank=True)
    location = models.ForeignKey(
        Location,
        on_delete=models.SET_NULL,
        related_name='races',
        null=True,
        blank=True)
    track = models.ForeignKey(
        Track,
        on_delete=models.SET_NULL,
        related_name='races',
        null=True,
        blank=True)
    judge_team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        related_name='judge_races',
        null=True,
        blank=True)
    TRANSPONDER_CHOICES = [
        ('LapMonitor','LapMonitor'),
        ('MyLaps','MyLaps'),
        ('Easylap','Easylap'),
        ('Trackmate','Trackmate'),]
    transponder = models.CharField(max_length=10, choices=TRANSPONDER_CHOICES, blank=True, null=True)
    device = models.ForeignKey(
        Device,
        on_delete=models.SET_NULL,
        related_name='races',
        null=True,
        blank=True,
        help_text='Single device used for the whole race (e.g. radar gun for Top Speed)')
    entry_locked = models.BooleanField(default=False)
    race_finished = models.BooleanField(default=False)
    # The stage being run right now. Everyone runs stage 1, then the owner (or
    # a Universal) starts stage 2 for everyone, and so on -- see
    # races/stages.py. Always 1 for race types without stages.
    current_stage = models.PositiveSmallIntegerField(default=1, editable=False)

    # Race types that can have stages. Adding one here also needs a
    # stage_number on that type's run model (see StopwatchRun).
    STAGE_RACE_TYPES = ('Rally',)

    @property
    def supports_stages(self):
        return self.race_type in self.STAGE_RACE_TYPES

    def __str__(self):
        return self.display_name

    def get_absolute_url(self):
        return reverse("races:detail", kwargs={"uuid": self.uuid})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        qr_data = f"https://www.rekjrc.com/races/{self.uuid}/join".strip()
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=3)
        qr.add_data(qr_data)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        header_lines = [self.display_name, " "]
        font_path = os.path.join(settings.BASE_DIR, "assets", "fonts", "DejaVuSans.ttf")
        try:
            font = ImageFont.truetype(font_path, 36)
        except IOError:
            font = ImageFont.load_default()
        ascent, descent = font.getmetrics()
        line_widths = []
        line_heights = []
        for line in header_lines:
            bbox = font.getbbox(line)
            width = bbox[2] - bbox[0]
            height = ascent + descent
            line_widths.append(width)
            line_heights.append(height)
        text_width = max(line_widths)
        text_height_total = sum(line_heights) + (len(header_lines)-1) * 5
        line_sizes = [font.getbbox(line) for line in header_lines]
        line_widths = [bbox[2] - bbox[0] for bbox in line_sizes]
        line_heights = [bbox[3] - bbox[1] for bbox in line_sizes]
        text_width = max(line_widths)
        text_height_total = sum(line_heights) + (len(header_lines) - 1) * 5
        padding = 10
        total_width = max(qr_img.width, text_width + 2*padding)
        total_height = qr_img.height + text_height_total + 2*padding + 5
        final_img = Image.new("RGB", (total_width, total_height), "white")
        draw_final = ImageDraw.Draw(final_img)
        current_y = padding
        for i, line in enumerate(header_lines):
            line_width = line_widths[i]
            line_height = line_heights[i]
            text_x = (total_width - line_width) // 2
            draw_final.text((text_x, current_y), line, fill="black", font=font)
            current_y += line_height + 5
        qr_x = (total_width - qr_img.width) // 2
        qr_y = current_y
        final_img.paste(qr_img, (qr_x, qr_y))
        qr_folder = os.path.join(settings.MEDIA_ROOT, "qrcodes/races")
        os.makedirs(qr_folder, exist_ok=True)
        qr_path = os.path.join(qr_folder, f"{self.uuid}.png")
        final_img.save(qr_path)

    @classmethod
    def for_user(cls, user):
        from django.db.models import Q
        # distinct(): the judge_team__members join yields one row per team
        # member, so without it the owner of a race with 2+ judges got
        # duplicate rows and get_object_or_404() raised
        # MultipleObjectsReturned.
        return cls.objects.filter(
            Q(owner=user) | Q(judge_team__members__user=user)
        ).distinct()

class RaceClass(BaseModel):
    """
    A class (e.g. "Stock", "Modified", "Pro") within a race. A race has zero
    or more of these. When a race has at least one, drivers joining it must
    pick one (see races.views.Join_); when it has none, RaceDriver.race_class
    stays NULL and joining works exactly as before.
    """
    race = models.ForeignKey(
        Race,
        on_delete=models.CASCADE,
        related_name='race_classes')
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ['name']
        verbose_name = 'race class'
        verbose_name_plural = 'race classes'
        constraints = [
            models.UniqueConstraint(
                fields=['race', 'name'],
                name='unique_race_class_name')]

    def __str__(self):
        return self.name

class RaceDriver(BaseModel):
    race = models.ForeignKey(
        Race,
        on_delete=models.CASCADE,
        related_name='race_drivers')
    race_class = models.ForeignKey(
        RaceClass,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='race_drivers')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='race_drivers')
    build = models.ForeignKey(
        "builds.Build",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="race_entries")
    driver = models.ForeignKey(
        "drivers.Driver",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="race_entries")
    transponder = models.CharField(
        max_length=10,
        choices=[
            ('LapMonitor','LapMonitor'),
            ('MyLaps','MyLaps')],
        blank=True,
        null=True)
    finish_position = models.PositiveIntegerField(
        null=True,
        blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['race', 'driver', 'build', 'race_class'],
                name='unique_race_driver_build')]

    def __str__(self):
        return f"Driver: {self.driver or '-driver-'} - Build: {self.build or '-build-'}"

class RaceJudgeDevice(BaseModel):
    """
    Maps a device to a specific judge for a judged race.
    Each judge on the judge_team can have their own device.
    """
    race = models.ForeignKey(
        Race,
        on_delete=models.CASCADE,
        related_name='judge_devices')
    judge = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='judge_devices')
    device = models.ForeignKey(
        Device,
        on_delete=models.CASCADE,
        related_name='judge_assignments')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['race', 'judge'],
                name='unique_device_per_judge_per_race')
        ]

    def __str__(self):
        return f"{self.judge} → {self.device} @ {self.race}"
