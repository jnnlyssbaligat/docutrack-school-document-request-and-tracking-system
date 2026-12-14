from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.crypto import get_random_string

from portal.models import AuditEvent, DocumentRequest, DocumentType, Payment, PortalProfile


USERNAME = "overdue_demo"
SCHOOL_ID = "DEMO-OVERDUE"
REQUEST_REF = "REQ-DEMO-OVERDUE"


class Command(BaseCommand):
    help = "Create a development student with a request past its payment deadline."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Re-arm the existing demo request after it has expired.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This demo seed is available only when DEBUG is enabled.")

        document = DocumentType.objects.order_by("pk").first()
        if not document:
            raise CommandError("No document types found. Import portal data first.")

        today = timezone.localdate()
        due = today - timedelta(days=8)
        approved_at = timezone.now() - timedelta(days=15)
        filed_at = approved_at - timedelta(days=1)
        password = None

        with transaction.atomic():
            User = get_user_model()
            user = User.objects.filter(username=USERNAME).first()
            if user is None:
                password = get_random_string(20)
                user = User.objects.create_user(
                    username=USERNAME,
                    password=password,
                    first_name="Overdue",
                    last_name="Demo",
                )
                profile = PortalProfile.objects.create(
                    user=user,
                    role="student",
                    name="Overdue Payment Demo",
                    school_id=SCHOOL_ID,
                    kind="Student",
                    institution=settings.INSTITUTION_NAME,
                )
            else:
                profile = PortalProfile.objects.filter(user=user).first()
                if not profile or profile.school_id != SCHOOL_ID or profile.role != "student":
                    raise CommandError(
                        "The reserved demo username already belongs to another account."
                    )

            user.groups.add(Group.objects.get_or_create(name="Students")[0])
            request = DocumentRequest.objects.filter(pk=REQUEST_REF).first()
            if request and request.user_id != profile.pk:
                raise CommandError("The reserved demo request reference is already in use.")

            if request and not options["reset"]:
                self.stdout.write(
                    "The demo request already exists with status %s. Use --reset to re-arm it."
                    % request.status
                )
                return

            if request and Payment.objects.filter(request=request).exists():
                raise CommandError(
                    "The demo request has a payment record and cannot be reset."
                )

            if request is None:
                request = DocumentRequest.objects.create(
                    ref=REQUEST_REF,
                    user=profile,
                    document=document,
                    purpose="Overdue payment test",
                    status="To Pay",
                    fee=document.fee,
                    filed_at=filed_at,
                    due=due,
                    remarks="Approved 15 days ago. Payment was due within 7 days.",
                )
                AuditEvent.objects.bulk_create([
                    AuditEvent(
                        request=request,
                        source_order=0,
                        at=filed_at,
                        actor=profile.name,
                        text="Request submitted.",
                    ),
                    AuditEvent(
                        request=request,
                        source_order=1,
                        at=approved_at,
                        actor="Demo Registrar",
                        text="Approved. Status changed to To Pay.",
                    ),
                ])
            else:
                request.status = "To Pay"
                request.due = due
                request.remarks = "Re-armed for the overdue payment test."
                request.save(update_fields=["status", "due", "remarks"])
                last_order = request.events.aggregate(last=Max("source_order"))["last"]
                AuditEvent.objects.create(
                    request=request,
                    source_order=(last_order + 1) if last_order is not None else 0,
                    at=timezone.now(),
                    actor="Demo Seed",
                    text="Request re-armed for the overdue payment test.",
                )

        self.stdout.write(self.style.SUCCESS(
            "Overdue-payment demo is ready. Request %s has a payment deadline of %s."
            % (REQUEST_REF, due.isoformat())
        ))
        self.stdout.write("Log in with username: %s" % USERNAME)
        if password:
            self.stdout.write(self.style.WARNING(
                "Temporary password (shown only once): %s" % password
            ))
        else:
            self.stdout.write("Existing demo password was left unchanged.")
        self.stdout.write(
            "Open the student dashboard or My Requests to trigger automatic cancellation."
        )
