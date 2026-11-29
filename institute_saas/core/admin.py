from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from core.models import Institute, InstituteMembership, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'is_platform_admin', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (
        ('SaaS Info', {'fields': ('phone', 'is_platform_admin')}),
    )


@admin.register(Institute)
class InstituteAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'institute_type', 'owner', 'onboarding_completed', 'is_active', 'created_at')
    search_fields = ('code', 'name', 'email')


@admin.register(InstituteMembership)
class InstituteMembershipAdmin(admin.ModelAdmin):
    list_display = ('institute', 'user', 'role', 'is_active', 'joined_at')
