from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db.models import Count, Q
from django.urls import reverse

from .models import (
    AuditEvent,
    DocumentRequest,
    DocumentType,
    Payment,
    PasswordResetOTP,
    PortalProfile,
    RequestUpload,
)


class DocuTrackAdminSite(admin.AdminSite):
    site_header = "DocuTrack Administration"
    site_title = "DocuTrack Admin"
    index_title = "Operations overview"

    def index(self, request, extra_context=None):
        metrics = []
        if request.user.has_perm("portal.view_documentrequest"):
            totals = DocumentRequest.objects.aggregate(
                total=Count("pk"),
                review=Count(
                    "pk",
                    filter=Q(status__in=("Pending", "Needs Additional Requirements")),
                ),
                progress=Count("pk", filter=Q(status__in=("To Pay", "Processing"))),
                ready=Count("pk", filter=Q(status="Ready for Release")),
            )
            metrics.extend([
                {
                    "label": "Total requests",
                    "value": totals["total"],
                    "note": "Across all request statuses",
                },
                {
                    "label": "Needs review",
                    "value": totals["review"],
                    "note": "Pending or awaiting requirements",
                },
                {
                    "label": "In progress",
                    "value": totals["progress"],
                    "note": "Awaiting payment or preparation",
                },
                {
                    "label": "Ready for release",
                    "value": totals["ready"],
                    "note": "Ready for student collection",
                },
            ])
        if request.user.has_perm("portal.view_portalprofile"):
            metrics.append({
                "label": "Portal accounts",
                "value": PortalProfile.objects.count(),
                "note": "Students and staff profiles",
            })

        shortcuts = [
            {
                "permission": "portal.view_documentrequest",
                "model": "portal_documentrequest",
                "label": "Document requests",
                "description": "Review submissions and follow each request through to release.",
                "icon": "01",
            },
            {
                "permission": "portal.view_portalprofile",
                "model": "portal_portalprofile",
                "label": "People & accounts",
                "description": "Find student, registrar, and administrator profiles.",
                "icon": "02",
            },
            {
                "permission": "portal.view_documenttype",
                "model": "portal_documenttype",
                "label": "Document catalog",
                "description": "Manage document types, fees, requirements, and turnaround times.",
                "icon": "03",
            },
            {
                "permission": "portal.view_payment",
                "model": "portal_payment",
                "label": "Payments",
                "description": "Review payment methods, amounts, and receipt records.",
                "icon": "04",
            },
            {
                "permission": "auth.view_user",
                "model": "auth_user",
                "label": "Login accounts",
                "description": "Manage Django usernames, passwords, and staff access.",
                "icon": "05",
            },
        ]
        visible_shortcuts = [
            {
                **shortcut,
                "url": reverse(f"{self.name}:{shortcut['model']}_changelist"),
            }
            for shortcut in shortcuts
            if request.user.has_perm(shortcut["permission"])
        ]

        context = {
            "admin_metrics": metrics,
            "admin_shortcuts": visible_shortcuts,
        }
        context.update(extra_context or {})
        return super().index(request, context)


class DocuTrackUserAdmin(UserAdmin):
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "date_joined":
            kwargs["label"] = "Account created on"
        return super().formfield_for_dbfield(db_field, request, **kwargs)


admin_site = DocuTrackAdminSite(name="admin")
admin_site.register(get_user_model(), DocuTrackUserAdmin)
admin_site.register(Group, GroupAdmin)


@admin.register(PortalProfile, site=admin_site)
class PortalProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "school_id", "role", "kind", "email", "user")
    list_filter = ("role", "kind", "institution")
    search_fields = ("name", "school_id", "email", "user__username")


@admin.register(DocumentType, site=admin_site)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "fee", "expedited_fee", "days")
    search_fields = ("name",)


class RequestUploadInline(admin.TabularInline):
    model = RequestUpload
    extra = 0


class AuditEventInline(admin.TabularInline):
    model = AuditEvent
    extra = 0
    readonly_fields = ("at", "actor", "text")


@admin.register(DocumentRequest, site=admin_site)
class DocumentRequestAdmin(admin.ModelAdmin):
    list_display = ("ref", "user", "document", "status", "filed_at", "due")
    list_filter = ("status", "document")
    search_fields = ("ref", "user__name", "user__school_id", "purpose")
    inlines = (RequestUploadInline, AuditEventInline)


@admin.register(Payment, site=admin_site)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("receipt", "request", "method", "paid_at", "amount")
    search_fields = ("receipt", "request__ref")


@admin.register(PasswordResetOTP, site=admin_site)
class PasswordResetOTPAdmin(admin.ModelAdmin):
    list_display = ("profile", "attempts", "expires_at", "sent_at")
    readonly_fields = ("profile", "code_hash", "attempts", "expires_at", "sent_at")
