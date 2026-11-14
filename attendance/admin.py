from django.contrib import admin

from .models import AttendanceCheck, AttendanceEntry, StatusEvent


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StatusEvent)
class StatusEventAdmin(ReadOnlyAdmin):
    """Stav sa meni iba cez services.change_status()."""

    list_display = ["created_at", "student", "status", "source", "created_by", "reason"]
    list_filter = ["status", "source"]
    list_select_related = ["student__user", "created_by"]


class AttendanceEntryInline(admin.TabularInline):
    model = AttendanceEntry
    extra = 0
    can_delete = False
    readonly_fields = ("student_name", "result", "pass_until", "reason")
    fields = ("student_name", "result", "pass_until", "reason")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(AttendanceCheck)
class AttendanceCheckAdmin(ReadOnlyAdmin):
    list_display = ["date", "group", "submitted_by", "submitted_at"]
    list_select_related = ["group", "submitted_by"]
    inlines = [AttendanceEntryInline]
