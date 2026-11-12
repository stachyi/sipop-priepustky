from django.contrib import admin

from .models import AttendanceCheck, AttendanceEntry, StatusEvent


@admin.register(StatusEvent)
class StatusEventAdmin(admin.ModelAdmin):
    """História stavov je len na čítanie – stav sa mení iba cez services.change_status()."""

    list_display = ["created_at", "student", "status", "source", "created_by", "reason"]
    list_filter = ["status", "source"]
    list_select_related = ["student__user", "created_by"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AttendanceEntryInline(admin.TabularInline):
    model = AttendanceEntry
    extra = 0
    can_delete = False
    readonly_fields = ("student_name", "result", "pass_until", "reason")
    fields = ("student_name", "result", "pass_until", "reason")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(AttendanceCheck)
class AttendanceCheckAdmin(admin.ModelAdmin):
    list_display = ["date", "group", "submitted_by", "submitted_at"]
    inlines = [AttendanceEntryInline]
