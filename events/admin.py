from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "kind", "date", "time", "place"]
    list_filter = ["kind"]
    filter_horizontal = ["groups"]
