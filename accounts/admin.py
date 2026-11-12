from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Absence, Coverage, Group, PreferredSubstitute, Room, Student, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ["username", "last_name", "first_name", "role", "is_active"]
    list_filter = ["role", "is_active"]
    fieldsets = (*(BaseUserAdmin.fieldsets or ()), ("SIPOP", {"fields": ["role"]}))
    add_fieldsets = (*BaseUserAdmin.add_fieldsets, ("SIPOP", {"fields": ["role"]}))


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ["name", "educator"]


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    search_fields = ["number"]


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["__str__", "group", "room"]
    list_filter = ["group"]
    search_fields = ["user__last_name", "user__first_name"]
    list_select_related = ["user", "group", "room"]


@admin.register(Coverage)
class CoverageAdmin(admin.ModelAdmin):
    list_display = ["group", "grantee", "valid_from", "valid_to", "source"]
    list_filter = ["source", "group"]


@admin.register(Absence)
class AbsenceAdmin(admin.ModelAdmin):
    list_display = ["educator", "start", "end", "created_by"]


@admin.register(PreferredSubstitute)
class PreferredSubstituteAdmin(admin.ModelAdmin):
    list_display = ["educator", "order", "substitute"]
