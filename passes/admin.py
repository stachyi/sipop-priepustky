from django.contrib import admin

from .models import HomeDeparture, Pass


@admin.register(Pass)
class PassAdmin(admin.ModelAdmin):
    list_display = ["student", "valid_from", "valid_to", "destination", "status", "decided_by"]
    list_filter = ["status"]
    search_fields = ["student__user__last_name", "destination"]
    list_select_related = ["student__user", "decided_by"]


@admin.register(HomeDeparture)
class HomeDepartureAdmin(admin.ModelAdmin):
    list_display = ["student", "leave_date", "return_date"]
    list_select_related = ["student__user"]
