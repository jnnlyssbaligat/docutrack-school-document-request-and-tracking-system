from django.conf import settings
from django.db import models
from django.utils import timezone


class PortalProfile(models.Model):
    ROLE_CHOICES = [
        ("student", "Student"),
        ("registrar", "Registrar"),
        ("admin", "Admin"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="portal_profile",
    )
    source_id = models.CharField(max_length=32, null=True, blank=True, unique=True)
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    name = models.CharField(max_length=200)
    school_id = models.CharField(max_length=80, blank=True)
    kind = models.CharField(max_length=40, blank=True)
    program = models.CharField(max_length=120, blank=True)
    last_school_year = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    mobile = models.CharField(max_length=40, blank=True)
    institution = models.CharField(max_length=160, blank=True)

    def as_dict(self):
        return {
            "id": str(self.pk),
            "username": self.user.username if self.user_id else "",
            "name": self.name,
            "school_id": self.school_id,
            "kind": self.kind,
            "program": self.program,
            "last_school_year": self.last_school_year,
            "email": self.email,
            "mobile": self.mobile,
            "institution": self.institution,
            "role": self.role,
        }

    def __str__(self):
        return self.name


class DocumentType(models.Model):
    name = models.CharField(max_length=200, unique=True)
    fee = models.PositiveIntegerField()
    expedited_fee = models.PositiveIntegerField()
    days = models.PositiveSmallIntegerField()
    desc = models.TextField(blank=True)
    requirements = models.JSONField(default=list)

    def as_dict(self):
        return {
            "id": self.pk,
            "name": self.name,
            "fee": self.fee,
            "expedited_fee": self.expedited_fee,
            "days": self.days,
            "desc": self.desc,
            "requirements": self.requirements,
        }

    def __str__(self):
        return self.name


class DocumentRequest(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Needs Additional Requirements", "Needs Additional Requirements"),
        ("To Pay", "To Pay"),
        ("Processing", "Processing"),
        ("Ready for Release", "Ready for Release"),
        ("Released", "Released"),
        ("Cancelled", "Cancelled"),
    ]

    ref = models.CharField(max_length=32, primary_key=True)
    user = models.ForeignKey(PortalProfile, on_delete=models.PROTECT, related_name="requests")
    document = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="requests")
    purpose = models.CharField(max_length=240)
    status = models.CharField(max_length=40, choices=STATUS_CHOICES)
    expedited = models.BooleanField(default=False)
    fee = models.PositiveIntegerField()
    filed_at = models.DateTimeField(default=timezone.now)
    due = models.DateField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    last_school_year = models.CharField(max_length=32, blank=True)
    program = models.CharField(max_length=120, blank=True)
    flagged = models.JSONField(default=list)

    class Meta:
        ordering = ["-filed_at"]

    def __str__(self):
        return self.ref


class RequestUpload(models.Model):
    request = models.ForeignKey(DocumentRequest, on_delete=models.CASCADE, related_name="uploads")
    requirement = models.CharField(max_length=240)
    filename = models.CharField(max_length=255)
    path = models.CharField(max_length=500)
    uploaded_at = models.DateTimeField(default=timezone.now)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["request", "order"], name="unique_request_upload_order"),
        ]


class Payment(models.Model):
    request = models.OneToOneField(DocumentRequest, on_delete=models.CASCADE, related_name="payment")
    receipt = models.CharField(max_length=40, unique=True)
    method = models.CharField(max_length=40)
    paid_at = models.DateTimeField(default=timezone.now)
    amount = models.PositiveIntegerField()


class AuditEvent(models.Model):
    request = models.ForeignKey(DocumentRequest, on_delete=models.CASCADE, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    actor = models.CharField(max_length=200)
    text = models.TextField()
    source_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["source_order", "at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["request", "source_order"], name="unique_request_event_order"),
        ]


class PasswordResetOTP(models.Model):
    profile = models.OneToOneField(PortalProfile, on_delete=models.CASCADE, related_name="otp")
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    sent_at = models.DateTimeField(default=timezone.now)


class PortalSequence(models.Model):
    name = models.CharField(max_length=24, unique=True)
    value = models.PositiveIntegerField(default=0)
