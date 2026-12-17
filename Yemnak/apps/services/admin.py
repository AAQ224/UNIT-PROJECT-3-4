
from django.contrib import admin

from .models import (
    Category,
    Service,
    ServiceAvailability,
    ServiceImage,
)


# ==========================================
# CATEGORY ADMIN
# ==========================================

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "slug",
        "is_active",
        "order",
    )

    list_editable = (
        "is_active",
        "order",
    )

    list_filter = (
        "is_active",
    )

    search_fields = (
        "name",
        "slug",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )


# ==========================================
# SERVICE IMAGE INLINE
# ==========================================

class ServiceImageInline(admin.TabularInline):

    model = ServiceImage

    extra = 0


# ==========================================
# SERVICE ADMIN
# ==========================================

@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "provider",
        "category",
        "base_price",
        "status",
        "moderation_status",
        "created_at",
    )

    list_filter = (
        "status",
        "moderation_status",
        "category",
    )

    search_fields = (
        "name",
        "provider__business_name",
    )

    readonly_fields = (
        "moderation_status",
        "moderation_reason",
        "moderated_at",
        "moderated_by",
        "created_at",
        "updated_at",
    )

    raw_id_fields = (
        "provider",
    )

    inlines = [
        ServiceImageInline,
    ]

    # Do not permit regular Django Admin edits
    # to overwrite administrative decisions.

    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        if not change:

            super().save_model(
                request,
                obj,
                form,
                change,
            )

            return

        editable_fields = {

            field.name

            for field in obj._meta.concrete_fields

            if field.editable
            and not field.primary_key

        }

        changed_fields = [

            field

            for field in form.changed_data

            if field in editable_fields

        ]

        if changed_fields:

            obj.save(
                update_fields=[
                    *changed_fields,
                    "updated_at",
                ],
            )

    # Administrative decisions must be
    # preserved for suspended services.

    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        if (
            obj is not None
            and obj.is_administratively_suspended
        ):

            return False

        return super().has_delete_permission(
            request,
            obj,
        )

    # Disable bulk deletion for services.
    # Individual deletion remains available
    # for eligible services.

    def get_actions(self, request):

        actions = super().get_actions(request)

        actions.pop(
            "delete_selected",
            None,
        )

        return actions


# ==========================================
# SERVICE AVAILABILITY ADMIN
# ==========================================

@admin.register(ServiceAvailability)
class ServiceAvailabilityAdmin(admin.ModelAdmin):

    list_display = (
        "service",
        "date",
        "state",
    )

    list_filter = (
        "state",
    )

    raw_id_fields = (
        "service",
    )
