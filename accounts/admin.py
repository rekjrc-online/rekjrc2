from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.timezone import localtime
from accounts.models import Follow, VerificationLog
from rekjrc.base_models import Ownable

User = get_user_model()

class UserAdmin(BaseUserAdmin):
    list_display = ("email", "first_name", "last_name", "is_staff", "is_verified")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Profile", {"fields": ("uuid", "phone_number", "is_verified", "sms_opt_in")}),
        ("Owned objects", {"fields": ("owned_objects",)}),
    )
    readonly_fields = ("uuid", "owned_objects")

    @admin.display(description="Objects")
    def owned_objects(self, user):
        """Every Ownable (active or not) owned by this user, linked to its
        admin page. New Ownable models are picked up automatically."""
        rows = []
        models = [m for m in apps.get_models() if issubclass(m, Ownable)]
        for model in sorted(models, key=lambda m: m._meta.verbose_name.lower()):
            opts = model._meta
            has_admin = self.admin_site.is_registered(model)
            for obj in model.objects.filter(owner=user).order_by("display_name", "pk"):
                name = obj.display_name or f"(unnamed #{obj.pk})"
                if has_admin:
                    url = reverse(
                        f"{self.admin_site.name}:{opts.app_label}_{opts.model_name}_change",
                        args=[obj.pk])
                    name = format_html('<a href="{}">{}</a>', url, name)
                rows.append((
                    opts.verbose_name.title(),
                    name,
                    "Yes" if obj.is_active else "No",
                    localtime(obj.created_at).strftime("%Y-%m-%d")))
        if not rows:
            return "None"
        return format_html(
            "<table><thead><tr><th>Type</th><th>Name</th><th>Active</th>"
            "<th>Created</th></tr></thead><tbody>{}</tbody></table>",
            format_html_join(
                "", "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>", rows))

admin.site.register(User, UserAdmin)

@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "object", "created_at")
    search_fields = ("follower__email",)

@admin.register(VerificationLog)
class VerificationLogAdmin(admin.ModelAdmin):
    # Read-only everywhere: rows are only ever created by
    # accounts.views.VerifyConfirmView, and VerificationLog.save()/delete()
    # already refuse edits/deletes at the model layer -- these admin
    # permission overrides just keep the admin UI from offering (and
    # erroring on) actions that would never succeed anyway.
    list_display = ("created_at", "verifier_email", "verified_email", "verifier", "verified_user")
    search_fields = ("verifier_email", "verified_email", "verifier_uuid", "verified_uuid")
    readonly_fields = [f.name for f in VerificationLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False