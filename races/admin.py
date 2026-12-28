from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Q
from .models import Race, RaceClass, RaceDriver, RaceJudgeDevice

class RaceClassInline(admin.TabularInline):
    model = RaceClass
    extra = 1
    fields = ("name",)

class RaceDriverInline(admin.TabularInline):
    model = RaceDriver
    extra = 0
    readonly_fields = ("user", "driver", "build", "transponder")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Limit the class dropdown to the classes of the race being edited.
        if db_field.name == "race_class":
            race_id = request.resolver_match.kwargs.get("object_id") if request.resolver_match else None
            kwargs["queryset"] = RaceClass.objects.filter(race_id=race_id) if race_id else RaceClass.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

class RaceJudgeDeviceInline(admin.TabularInline):
    model = RaceJudgeDevice
    extra = 1

@admin.register(Race)
class RaceAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "race_type",
        "event",
        "location",
        "track",
        "device",
        "entry_locked",
        "race_finished",
    )
    list_filter = ("race_type", "entry_locked", "race_finished", "event", "location", "track")
    search_fields = ("display_name", "race_type")
    ordering = ("-created_at",)
    inlines = [RaceClassInline, RaceDriverInline, RaceJudgeDeviceInline]

@admin.register(RaceClass)
class RaceClassAdmin(admin.ModelAdmin):
    list_display = ("name", "race")
    list_filter = ("race",)
    search_fields = ("name", "race__display_name")

class RaceDriverAdminForm(forms.ModelForm):
    """Limits the build/driver dropdowns to those owned by the entry's user."""
    class Meta:
        model = RaceDriver
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Absent when the admin renders the page read-only (view permission only).
        if "user" not in self.fields:
            return
        # The submitted user if the form was posted, otherwise the saved one.
        try:
            user = self.fields["user"].clean(self["user"].value())
        except ValidationError:
            return  # no user picked yet (add page): leave the full lists
        for name in ("build", "driver"):
            if name not in self.fields:
                continue
            allowed = Q(owner=user)
            # Keep an existing mismatched pick selectable, so saving some other
            # field doesn't fail or blank it -- unless the user is being changed.
            current_id = getattr(self.instance, f"{name}_id")
            if current_id and self.instance.user_id == user.pk:
                allowed |= Q(pk=current_id)
            self.fields[name].queryset = self.fields[name].queryset.filter(allowed)

@admin.register(RaceDriver)
class RaceDriverAdmin(admin.ModelAdmin):
    form = RaceDriverAdminForm
    list_display = ("race", "race_class", "driver", "build", "user", "transponder")
    search_fields = ("driver__display_name", "build__display_name", "user__username")
    list_filter = ("race", "race_class")
    ordering = ("race__created_at",)

@admin.register(RaceJudgeDevice)
class RaceJudgeDeviceAdmin(admin.ModelAdmin):
    list_display = ("race", "judge", "device")
    list_filter = ("race",)
    search_fields = ("judge__username", "device__name", "device__mac")
