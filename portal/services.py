"""
Database-backed service layer. Public function names and result shapes are kept
stable so the existing views and templates continue to work.
"""
import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth import authenticate as django_authenticate
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Max, Q
from django.template.loader import render_to_string
from django.utils import timezone

from .auth import role_for_user
from .models import (
    AuditEvent,
    DocumentRequest,
    DocumentType,
    Payment,
    PasswordResetOTP,
    PortalProfile,
    PortalSequence,
    RequestUpload,
)
from .mailgun_backend import MailgunDeliveryError
from .realtime import publish_request_update
from .textbee import TextBeeDeliveryError, send_textbee_sms

log = logging.getLogger("portal.notify")

STATUSES = [
    "Pending",
    "Needs Additional Requirements",
    "To Pay",
    "Processing",
    "Ready for Release",
    "Released",
    "Cancelled",
]
STEP = {
    "Pending": 1,
    "Needs Additional Requirements": 1,
    "To Pay": 2,
    "Processing": 3,
    "Ready for Release": 4,
    "Released": 5,
    "Cancelled": 0,
}
ACTIVE = ("Pending", "Needs Additional Requirements", "To Pay", "Processing", "Ready for Release")
PAYMENT_METHODS = ["GCash", "Maya", "Credit / Debit card", "Online banking"]


class ServiceError(Exception):
    """A rule was broken. The message is safe to show to the user."""


def now():
    return timezone.localtime().replace(second=0, microsecond=0)


def today():
    return now().date()


def _iso(value):
    return value.isoformat(timespec="minutes") if isinstance(value, datetime) else value


def fdate(value):
    if not value:
        return ""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    return parsed.strftime("%b %d, %Y")


def fdatetime(value):
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    return parsed.strftime("%b %d, %Y, ") + parsed.strftime("%I:%M %p").lstrip("0")


def _profile(uid):
    try:
        return PortalProfile.objects.filter(pk=uid).select_related("user").first()
    except (TypeError, ValueError):
        return PortalProfile.objects.filter(source_id=str(uid)).select_related("user").first()


def get_user(uid):
    profile = _profile(uid)
    return profile.as_dict() if profile else None


def authenticate(username, password):
    user = django_authenticate(username=username, password=password)
    if user is None or not user.is_active:
        return None

    profile = PortalProfile.objects.filter(user=user).first()
    if user.is_superuser or user.is_staff:
        role = "admin"
    elif profile:
        role = profile.role
    else:
        role = role_for_user(user)
    if not role:
        return None

    return {
        "id": str(user.pk),
        "username": user.username,
        "name": profile.name if profile else (user.get_full_name() or user.username),
        "email": profile.email if profile else user.email,
        "role": role,
    }


def find_user(identifier):
    ident = (identifier or "").strip()
    if not ident:
        return None
    profile = PortalProfile.objects.filter(
        Q(user__username__iexact=ident) | Q(email__iexact=ident) | Q(school_id__iexact=ident)
    ).select_related("user").first()
    return profile.as_dict() if profile else None


def update_mobile(user_id, mobile):
    profile = _profile(user_id)
    if not profile:
        raise ServiceError("Your profile could not be found.")
    value = (mobile or "").strip()
    if not value:
        profile.mobile = ""
        profile.save(update_fields=["mobile"])
        return ""

    compact = re.sub(r"[\s().-]", "", value)
    if re.fullmatch(r"09\d{9}", compact):
        compact = "+63" + compact[1:]
    elif re.fullmatch(r"639\d{9}", compact):
        compact = "+" + compact
    elif re.fullmatch(r"\+?[1-9]\d{7,14}", compact):
        if not compact.startswith("+"):
            compact = "+" + compact
    else:
        raise ServiceError("Enter a valid phone number, such as 0917 123 4567.")

    profile.mobile = compact
    profile.save(update_fields=["mobile"])
    return compact


def mask_email(email):
    name, _, host = email.partition("@")
    return name[:2] + "*" * max(len(name) - 2, 1) + "@" + host


def list_documents():
    return [document.as_dict() for document in DocumentType.objects.order_by("pk")]


def get_document(doc_id):
    try:
        document = DocumentType.objects.filter(pk=int(doc_id)).first()
    except (TypeError, ValueError):
        return None
    return document.as_dict() if document else None


def applicable_requirements(doc, kind):
    requirements = doc["requirements"] if isinstance(doc, dict) else doc.requirements
    return [
        requirement["name"]
        for requirement in requirements
        if not requirement.get("alumni_only") or kind == "Alumni"
    ]


def documents_for(user):
    documents = list_documents()
    return [
        {**document, "requirements": applicable_requirements(document, user["kind"])}
        for document in documents
    ]


def _present(request):
    profile = request.user
    document = request.document
    try:
        payment = request.payment
    except Payment.DoesNotExist:
        payment = None

    due = request.due
    return {
        "ref": request.ref,
        "doc": document.name,
        "doc_id": document.pk,
        "purpose": request.purpose,
        "filed": fdate(request.filed_at),
        "filed_iso": _iso(request.filed_at),
        "status": request.status,
        "step": STEP[request.status],
        "fee": request.fee,
        "expedited": request.expedited,
        "base_fee": document.fee,
        "expedited_fee": request.fee - document.fee,
        "due": fdate(due) if due and request.status == "To Pay" else None,
        "days_left": max((due - today()).days, 0) if due and request.status == "To Pay" else None,
        "who": profile.name,
        "who_id": profile.school_id,
        "kind": profile.kind,
        "program": request.program or profile.program,
        "last_school_year": request.last_school_year or "",
        "email": profile.email,
        "mobile": profile.mobile,
        "user_id": str(profile.pk),
        "remarks": request.remarks,
        "uploads": [
            {
                "req": upload.requirement,
                "filename": upload.filename,
                "path": upload.path,
                "uploaded_at": _iso(upload.uploaded_at),
                "idx": index,
            }
            for index, upload in enumerate(request.uploads.all())
        ],
        "requirements": applicable_requirements(document, profile.kind),
        "flagged": request.flagged,
        "events": [
            {"at": _iso(event.at), "actor": event.actor, "text": event.text, "when": fdatetime(event.at)}
            for event in request.events.all()
        ],
        "payment": (
            {
                "receipt": payment.receipt,
                "method": payment.method,
                "paid_at": _iso(payment.paid_at),
                "amount": payment.amount,
                "date": fdate(payment.paid_at),
            }
            if payment
            else None
        ),
    }


def _log(request, actor, text):
    order = request.events.aggregate(last=Max("source_order"))["last"]
    AuditEvent.objects.create(
        request=request,
        source_order=(order + 1) if order is not None else 0,
        at=now(),
        actor=actor,
        text=text,
    )


def _send_branded_email(subject, recipient, template_name, context, text_body):
    template_context = {
        "system_name": settings.SYSTEM_NAME,
        "institution_name": settings.INSTITUTION_NAME,
        "office_name": settings.CONTACT["office"],
        **context,
    }
    html_body = render_to_string(template_name, template_context)
    email = EmailMultiAlternatives(
        subject,
        text_body,
        settings.DEFAULT_FROM_EMAIL,
        [recipient],
    )
    email.attach_alternative(html_body, "text/html")
    email.send(fail_silently=False)


def notify(request, subject_status, message):
    profile = request.user
    transaction.on_commit(
        lambda: publish_request_update(
            request.ref,
            str(profile.pk),
            subject_status,
        ),
        robust=True,
    )
    body = (
        f"Hello {profile.name},\n\n{message}\n\nRequest status: {subject_status}\n"
        f"Reference number: {request.ref}\n\n"
        f"Sign in to {settings.SYSTEM_NAME} to view the latest details.\n"
    )
    if profile.email:
        subject = f"{settings.SYSTEM_NAME}: update on {request.ref}"
        recipient = profile.email
        transaction.on_commit(
            lambda: _send_branded_email(
                subject,
                recipient,
                "emails/notification.html",
                {
                    "recipient_name": profile.name,
                    "message": message,
                    "status": subject_status,
                    "request_ref": request.ref,
                },
                body,
            ),
            robust=True,
        )
    log.info(
        "SMS to %s: %s - %s is now %s. Log in for details.",
        profile.mobile,
        settings.SYSTEM_NAME,
        request.ref,
        subject_status,
    )


def expire_overdue():
    overdue_refs = list(
        DocumentRequest.objects.filter(status="To Pay", due__lt=today()).values_list("ref", flat=True)
    )
    for ref in overdue_refs:
        with transaction.atomic():
            request = DocumentRequest.objects.select_for_update().filter(
                pk=ref, status="To Pay", due__lt=today()
            ).select_related("user").first()
            if not request:
                continue
            request.status = "Cancelled"
            request.due = None
            request.remarks = "Not paid within %d days (automatic cancellation)." % settings.PAYMENT_WINDOW_DAYS
            request.save(update_fields=["status", "due", "remarks"])
            _log(request, "System", "Request cancelled. " + request.remarks)
            notify(request, "Cancelled", request.remarks)


def counts(rows):
    result = {}
    for row in rows:
        result[row["status"]] = result.get(row["status"], 0) + 1
    return result


def list_requests(user_id=None):
    expire_overdue()
    requests = DocumentRequest.objects.select_related("user", "document").prefetch_related(
        "uploads", "events", "payment"
    )
    if user_id is not None:
        requests = requests.filter(user_id=user_id)
    return [_present(request) for request in requests]


def get_request(ref, user_id=None):
    expire_overdue()
    request = DocumentRequest.objects.filter(pk=ref).select_related("user", "document").prefetch_related(
        "uploads", "events", "payment"
    ).first()
    if not request or (user_id is not None and str(request.user_id) != str(user_id)):
        return None
    return _present(request)


def similar_active_requests(user_id):
    result = {}
    for request in list_requests(user_id):
        if request["status"] in ACTIVE and request["doc_id"] not in result:
            result[request["doc_id"]] = {
                "ref": request["ref"],
                "doc": request["doc"],
                "filed": request["filed"],
                "status": request["status"],
            }
    return result


def list_payments(user_id=None):
    payments = Payment.objects.select_related("request__document", "request__user")
    if user_id is not None:
        payments = payments.filter(request__user_id=user_id)
    return [
        {
            "receipt": payment.receipt,
            "ref": payment.request_id,
            "doc": payment.request.document.name,
            "amount": payment.amount,
            "date": fdate(payment.paid_at),
            "method": payment.method,
            "paid_at": _iso(payment.paid_at),
            "who": payment.request.user.name,
        }
        for payment in payments.order_by("-paid_at")
    ]


def _save_files(request, files):
    folder = settings.MEDIA_ROOT / "uploads" / request.ref
    folder.mkdir(parents=True, exist_ok=True)
    for requirement, uploaded_file in files.items():
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", uploaded_file.name).strip("-")[-80:] or "file"
        relative_path = f"uploads/{request.ref}/{secrets.token_hex(3)}-{safe}"
        with open(settings.MEDIA_ROOT / relative_path, "wb") as output:
            for chunk in uploaded_file.chunks():
                output.write(chunk)
        upload = RequestUpload.objects.filter(request=request, requirement=requirement).first()
        if upload:
            upload.filename = uploaded_file.name
            upload.path = relative_path
            upload.uploaded_at = now()
            upload.save(update_fields=["filename", "path", "uploaded_at"])
        else:
            order = request.uploads.aggregate(last=Max("order"))["last"]
            RequestUpload.objects.create(
                request=request,
                requirement=requirement,
                filename=uploaded_file.name,
                path=relative_path,
                uploaded_at=now(),
                order=(order + 1) if order is not None else 0,
            )


def validate_file(uploaded_file):
    if not uploaded_file.name.lower().endswith(settings.UPLOAD_EXTENSIONS):
        return "Only PDF, JPG or PNG files are accepted."
    if uploaded_file.size > settings.UPLOAD_MAX_BYTES:
        return "Each file must be 5 MB or smaller."
    return None


def get_upload_path(ref, idx, user):
    request = DocumentRequest.objects.filter(pk=ref).prefetch_related("uploads").first()
    if not request or (user["role"] == "student" and str(request.user_id) != str(user["id"])):
        return None
    try:
        upload = list(request.uploads.all())[int(idx)]
    except (IndexError, TypeError, ValueError):
        return None
    path = settings.MEDIA_ROOT / upload.path
    return (path, upload.filename) if path.exists() else None


def _next_sequence(name):
    sequence, _ = PortalSequence.objects.select_for_update().get_or_create(name=name)
    sequence.value += 1
    sequence.save(update_fields=["value"])
    return sequence.value


def _send_request_confirmation_sms(phone_number, document_name, ref):
    message = (
        f"{settings.SYSTEM_NAME}: We received your request for {document_name}. "
        f"Reference no.: {ref}. The Registrar will review it shortly."
    )
    try:
        send_textbee_sms(phone_number, message)
    except (ImproperlyConfigured, TextBeeDeliveryError) as exc:
        log.error("Could not send request confirmation SMS for %s: %s", ref, exc)
    else:
        log.info("TextBee accepted request confirmation SMS for %s.", ref)


def create_request(user, doc_id, purpose, expedited, files, last_school_year="", program=""):
    try:
        document = DocumentType.objects.get(pk=int(doc_id))
    except (DocumentType.DoesNotExist, TypeError, ValueError):
        raise ServiceError("Please select a document.")
    purpose = (purpose or "").strip()
    if not purpose:
        raise ServiceError("Please state the purpose of the request.")
    needed = applicable_requirements(document, user["kind"])
    missing = [requirement for requirement in needed if requirement not in files]
    if missing:
        raise ServiceError("Please upload: " + "; ".join(missing) + ".")
    for uploaded_file in files.values():
        error = validate_file(uploaded_file)
        if error:
            raise ServiceError(error)
    profile = _profile(user["id"])
    if not profile:
        raise ServiceError("Your portal profile could not be found. Please contact the Registrar's Office.")

    with transaction.atomic():
        sequence = _next_sequence("request")
        ref = f"REQ-{today().year}-{sequence:06d}"
        request = DocumentRequest.objects.create(
            ref=ref,
            user=profile,
            document=document,
            purpose=purpose,
            status="Pending",
            expedited=bool(expedited),
            fee=document.fee + (document.expedited_fee if expedited else 0),
            filed_at=now(),
            last_school_year=last_school_year or profile.last_school_year,
            program=program or profile.program,
        )
        _save_files(request, {requirement: files[requirement] for requirement in needed})
        _log(request, profile.name, "Request submitted.")
        notify(request, "Pending", "We received your request. The Registrar will review it shortly.")
        if profile.mobile:
            phone_number = profile.mobile
            document_name = document.name
            transaction.on_commit(
                lambda: _send_request_confirmation_sms(phone_number, document_name, ref),
                robust=True,
            )
        else:
            log.warning(
                "Request confirmation SMS skipped for %s: profile has no mobile number.",
                ref,
            )
    return ref


def add_uploads(ref, user, files, note=""):
    request = DocumentRequest.objects.filter(pk=ref, user_id=user["id"]).select_related("user", "document").first()
    if not request:
        raise ServiceError("Request not found.")
    if request.status != "Needs Additional Requirements":
        raise ServiceError("This request does not need additional requirements.")
    wanted = request.flagged or applicable_requirements(request.document, request.user.kind)
    missing = [requirement for requirement in wanted if requirement not in files]
    if missing:
        raise ServiceError("Please upload: " + "; ".join(missing) + ".")
    for uploaded_file in files.values():
        error = validate_file(uploaded_file)
        if error:
            raise ServiceError(error)
    with transaction.atomic():
        _save_files(request, files)
        request.status = "Pending"
        request.flagged = []
        request.save(update_fields=["status", "flagged"])
        text = "Uploaded the requested requirements."
        if note.strip():
            text += f' Note: "{note.strip()}"'
        _log(request, user["name"], text)
        notify(request, "Pending", "We received your additional requirements. The Registrar will review them again.")


def cancel_request(ref, user, reason=""):
    request = DocumentRequest.objects.filter(pk=ref, user_id=user["id"]).select_related("user").first()
    if not request:
        raise ServiceError("Request not found.")
    if request.status not in ("Pending", "Needs Additional Requirements", "To Pay"):
        raise ServiceError("This request can no longer be cancelled.")
    with transaction.atomic():
        request.status = "Cancelled"
        request.due = None
        request.flagged = []
        request.remarks = "Cancelled by the requester."
        if reason.strip():
            request.remarks += f" Reason: {reason.strip()}"
        request.save(update_fields=["status", "due", "flagged", "remarks"])
        _log(request, user["name"], "Request cancelled. " + request.remarks)
        notify(request, "Cancelled", "Your request was cancelled as you asked.")


def pay(ref, user, method):
    request = DocumentRequest.objects.filter(pk=ref, user_id=user["id"]).select_related("user").first()
    if not request:
        raise ServiceError("Request not found.")
    if request.status != "To Pay":
        raise ServiceError("This request is not waiting for payment.")
    if method not in PAYMENT_METHODS:
        raise ServiceError("Please choose a payment method.")
    with transaction.atomic():
        sequence = _next_sequence("receipt")
        receipt = f"RCPT-{today().year}-{sequence:06d}"
        Payment.objects.create(
            request=request,
            receipt=receipt,
            method=method,
            paid_at=now(),
            amount=request.fee,
        )
        request.status = "Processing"
        request.due = None
        request.remarks = ""
        request.save(update_fields=["status", "due", "remarks"])
        _log(
            request,
            user["name"],
            f"Payment of PHP {request.fee}.00 received via {method}. Status changed to Processing.",
        )
        notify(request, "Processing", "We received your payment. Your document is now being prepared.")
        transaction.on_commit(lambda: _send_receipt_email(receipt), robust=True)


def _send_receipt_email(receipt):
    payment = Payment.objects.select_related("request__document", "request__user").get(receipt=receipt)
    profile = payment.request.user
    if not profile.email:
        log.error("Receipt %s could not be emailed because the requester has no email address.", receipt)
        return
    request = payment.request
    body = (
        f"OFFICIAL RECEIPT\n\n"
        f"Payment received for {request.ref}.\n"
        f"Receipt no.: {payment.receipt}\n"
        f"Date paid: {fdatetime(payment.paid_at)}\n"
        f"Received from: {profile.name} ({profile.school_id})\n"
        f"Document: {request.document.name}\n"
        f"Document fee: PHP {request.document.fee}.00\n"
        f"Expedited fee: PHP {request.fee - request.document.fee}.00\n"
        f"Total paid: PHP {payment.amount}.00\n"
        f"Method: {payment.method}\n"
        f"\nThis receipt was issued electronically by {settings.INSTITUTION_NAME}.\n"
    )
    _send_branded_email(
        f"{settings.SYSTEM_NAME}: receipt {payment.receipt}",
        profile.email,
        "emails/receipt.html",
        {
            "receipt": payment.receipt,
            "paid_date": fdatetime(payment.paid_at),
            "recipient_name": profile.name,
            "school_id": profile.school_id,
            "request_ref": request.ref,
            "document_name": request.document.name,
            "method": payment.method,
            "base_fee": request.document.fee,
            "expedited_fee": request.fee - request.document.fee,
            "amount": payment.amount,
        },
        body,
    )


def registrar_update(ref, staff, action, comment="", flagged=None):
    comment = (comment or "").strip()
    with transaction.atomic():
        request = DocumentRequest.objects.filter(pk=ref).select_related("user").first()
        if not request:
            raise ServiceError("Request not found.")
        if action == "approve" and request.status == "Pending":
            request.status = "To Pay"
            request.due = today() + timedelta(days=settings.PAYMENT_WINDOW_DAYS)
            request.remarks = comment or f"Approved. Please pay within {settings.PAYMENT_WINDOW_DAYS} days."
            request.flagged = []
            request.save(update_fields=["status", "due", "remarks", "flagged"])
            text = "Approved. Status changed to To Pay."
            if comment:
                text += f' Comment: "{comment}"'
            _log(request, staff["name"], text)
            notify(
                request,
                "To Pay",
                f"Your request was approved. Please pay PHP {request.fee}.00 within "
                f"{settings.PAYMENT_WINDOW_DAYS} days.",
            )
        elif action == "needs" and request.status == "Pending":
            if not comment:
                raise ServiceError("Please tell the requester what is missing.")
            request.status = "Needs Additional Requirements"
            request.remarks = comment
            request.flagged = list(flagged or [])
            request.save(update_fields=["status", "remarks", "flagged"])
            _log(request, staff["name"], f'Additional requirements requested: "{comment}"')
            notify(request, "Needs Additional Requirements", comment)
        elif action == "ready" and request.status == "Processing":
            request.status = "Ready for Release"
            request.remarks = comment or "Claim at the Registrar's Office. Bring your claim slip and a valid ID."
            request.save(update_fields=["status", "remarks"])
            _log(request, staff["name"], "Document ready. Status changed to Ready for Release.")
            notify(
                request,
                "Ready for Release",
                "Your document is ready. Present your claim slip and a valid ID at the Registrar's Office.",
            )
        else:
            raise ServiceError("That action is not available for a request with this status.")


def release(ref, staff):
    with transaction.atomic():
        request = DocumentRequest.objects.filter(pk=ref).select_related("user").first()
        if not request or request.status != "Ready for Release":
            raise ServiceError("This request is not ready for release.")
        request.status = "Released"
        request.remarks = ""
        request.save(update_fields=["status", "remarks"])
        _log(request, staff["name"], "Document released to the requester.")
        notify(request, "Released", "Your document was released. Thank you.")


def _otp_hash(uid, code):
    return hmac.new(settings.SECRET_KEY.encode(), f"{uid}:{code}".encode(), hashlib.sha256).hexdigest()


def send_otp(user):
    profile = _profile(user["id"])
    if not profile:
        raise ServiceError("Your account could not be found. Please contact the Registrar's Office.")
    if not profile.email:
        raise ServiceError("Your account does not have a registered email address.")
    code = f"{secrets.randbelow(10**6):06d}"
    sent_at = timezone.now()
    otp, _ = PasswordResetOTP.objects.update_or_create(
        profile=profile,
        defaults={
            "code_hash": _otp_hash(str(profile.pk), code),
            "attempts": 0,
            "expires_at": sent_at + timedelta(minutes=settings.OTP_MINUTES),
            "sent_at": sent_at,
        },
    )
    try:
        _send_branded_email(
            f"{settings.SYSTEM_NAME}: your one-time password",
            profile.email,
            "emails/otp.html",
            {
                "recipient_name": profile.name,
                "code": code,
                "expiry_minutes": settings.OTP_MINUTES,
            },
            f"Hello {profile.name},\n\nYour one-time password (OTP) is {code}.\n"
            f"It is valid for {settings.OTP_MINUTES} minutes and can be used once.\n"
            "If you did not ask for it, you can ignore this message.\n",
        )
    except (ImproperlyConfigured, MailgunDeliveryError) as exc:
        otp.delete()
        log.exception("Could not send password-reset OTP.")
        raise ServiceError("We could not send the verification code. Check the email configuration and try again.") from exc


def otp_cooldown(uid):
    profile = _profile(uid)
    if not profile:
        return 0
    otp = PasswordResetOTP.objects.filter(profile=profile).first()
    return max(0, int(30 - (timezone.now() - otp.sent_at).total_seconds())) if otp else 0


def verify_otp(uid, code):
    profile = _profile(uid)
    if not profile:
        raise ServiceError("That code has expired. Please request a new one.")
    valid = False
    with transaction.atomic():
        otp = PasswordResetOTP.objects.select_for_update().filter(profile=profile).first()
        if not otp or otp.expires_at < timezone.now():
            raise ServiceError("That code has expired. Please request a new one.")
        if otp.attempts >= 5:
            raise ServiceError("Too many wrong attempts. Please request a new code.")
        otp.attempts += 1
        valid = hmac.compare_digest(otp.code_hash, _otp_hash(str(profile.pk), (code or "").strip()))
        if valid:
            otp.delete()
        else:
            otp.save(update_fields=["attempts"])
    if not valid:
        raise ServiceError("That code is not correct.")


def set_password(uid, new, confirm):
    if len(new or "") < 8:
        raise ServiceError("Your new password must have at least 8 characters.")
    if new != confirm:
        raise ServiceError("The two passwords do not match.")
    profile = _profile(uid)
    if not profile or not profile.user_id:
        raise ServiceError("This account cannot change its password here. Please contact the Registrar's Office.")
    if check_password(new, profile.user.password):
        raise ServiceError("Please choose a password you have not used before.")
    profile.user.set_password(new)
    profile.user.save(update_fields=["password"])
