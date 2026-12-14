import json
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from portal.auth import role_for_user
from portal.models import (
    AuditEvent,
    DocumentRequest,
    DocumentType,
    Payment,
    PasswordResetOTP,
    PortalProfile,
    PortalSequence,
    RequestUpload,
)


def _datetime(value):
    parsed = datetime.fromisoformat(value) if value else timezone.now()
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _full_name_parts(name):
    parts = (name or "").strip().split(maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


class Command(BaseCommand):
    help = "Import the existing JSON portal data into Django's database."

    def handle(self, *args, **options):
        source = Path(settings.BASE_DIR) / "data" / "store.json"
        if not source.exists():
            raise CommandError("The JSON data file was not found: %s" % source)
        try:
            with source.open(encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError("Could not read the JSON data file: %s" % exc) from exc

        with transaction.atomic():
            profiles = self._import_profiles(data.get("users", {}))
            documents = self._import_documents(data.get("documents", []))
            request_count = self._import_requests(data.get("requests", {}), profiles, documents)
            self._import_otps(data.get("otps", {}), profiles)
            self._create_profiles_for_existing_accounts()
            self._set_sequences(data)

        self.stdout.write(self.style.SUCCESS(
            "Imported %d profiles, %d document types, and %d requests."
            % (len(profiles), len(documents), request_count)
        ))

    def _import_profiles(self, source_users):
        User = get_user_model()
        groups = {
            "student": Group.objects.get_or_create(name="Students")[0],
            "registrar": Group.objects.get_or_create(name="Staff")[0],
            "admin": Group.objects.get_or_create(name="Admin")[0],
        }
        profiles = {}

        for source_id, source_user in source_users.items():
            role = source_user["role"]
            defaults = {
                "role": role,
                "name": source_user.get("name") or source_user.get("username") or source_id,
                "school_id": source_user.get("school_id") or "",
                "kind": source_user.get("kind") or "",
                "program": source_user.get("program") or "",
                "last_school_year": source_user.get("last_school_year") or "",
                "email": source_user.get("email") or "",
                "mobile": source_user.get("mobile") or "",
                "institution": source_user.get("institution") or settings.INSTITUTION_NAME,
            }
            auth_user = None
            username = source_user.get("username")
            if username:
                auth_user = User.objects.filter(username=username).first()
                if auth_user and source_user.get("email") and auth_user.email:
                    if auth_user.email.casefold() != source_user["email"].casefold():
                        raise CommandError(
                            "Username %r is already associated with a different email address."
                            % username
                        )
                if auth_user is None:
                    first_name, last_name = _full_name_parts(defaults["name"])
                    auth_user = User(username=username, email=defaults["email"],
                                     first_name=first_name, last_name=last_name, is_active=True)
                    password = source_user.get("password")
                    if password:
                        auth_user.password = password
                    else:
                        auth_user.set_unusable_password()
                    auth_user.save()
                auth_user.groups.add(groups[role])

            profile, _ = PortalProfile.objects.get_or_create(
                source_id=source_id,
                defaults={**defaults, "user": auth_user},
            )
            if auth_user:
                if profile.user_id not in (None, auth_user.pk):
                    raise CommandError("Portal profile %r is linked to another account." % source_id)
                linked_profile = PortalProfile.objects.filter(user=auth_user).exclude(pk=profile.pk).first()
                if linked_profile:
                    raise CommandError("Account %r is already linked to another portal profile." % username)
                if profile.user_id is None:
                    profile.user = auth_user
                    profile.save(update_fields=["user"])
            profiles[source_id] = profile

        return profiles

    def _import_documents(self, source_documents):
        documents = {}
        for source_document in source_documents:
            document, _ = DocumentType.objects.get_or_create(
                pk=source_document["id"],
                defaults={
                    "name": source_document["name"],
                    "fee": source_document["fee"],
                    "expedited_fee": source_document["expedited_fee"],
                    "days": source_document["days"],
                    "desc": source_document.get("desc", ""),
                    "requirements": source_document.get("requirements", []),
                },
            )
            documents[source_document["id"]] = document
        return documents

    def _import_requests(self, source_requests, profiles, documents):
        imported = 0
        for ref, source_request in source_requests.items():
            profile = profiles.get(source_request["user_id"])
            document = documents.get(source_request["doc_id"])
            if profile is None or document is None:
                raise CommandError("Request %s refers to a missing user or document." % ref)
            request, created = DocumentRequest.objects.get_or_create(
                ref=ref,
                defaults={
                    "user": profile,
                    "document": document,
                    "purpose": source_request["purpose"],
                    "status": source_request["status"],
                    "expedited": source_request["expedited"],
                    "fee": source_request["fee"],
                    "filed_at": _datetime(source_request["filed_at"]),
                    "due": date.fromisoformat(source_request["due"]) if source_request.get("due") else None,
                    "remarks": source_request.get("remarks", ""),
                    "last_school_year": source_request.get("last_school_year", ""),
                    "program": source_request.get("program", ""),
                    "flagged": source_request.get("flagged", []),
                },
            )
            if not created:
                continue
            imported += 1
            for index, upload in enumerate(source_request.get("uploads", [])):
                RequestUpload.objects.get_or_create(
                    request=request,
                    order=index,
                    defaults={
                        "requirement": upload["req"],
                        "filename": upload["filename"],
                        "path": upload["path"],
                        "uploaded_at": _datetime(upload.get("uploaded_at")),
                    },
                )
            for index, event in enumerate(source_request.get("events", [])):
                AuditEvent.objects.get_or_create(
                    request=request,
                    source_order=index,
                    defaults={
                        "at": _datetime(event["at"]),
                        "actor": event["actor"],
                        "text": event["text"],
                    },
                )
            payment = source_request.get("payment")
            if payment:
                Payment.objects.get_or_create(
                    request=request,
                    defaults={
                        "receipt": payment["receipt"],
                        "method": payment["method"],
                        "paid_at": _datetime(payment["paid_at"]),
                        "amount": payment["amount"],
                    },
                )
        return imported

    def _import_otps(self, source_otps, profiles):
        for source_id, source_otp in source_otps.items():
            profile = profiles.get(source_id)
            if profile is None:
                continue
            sent_at = datetime.fromtimestamp(
                source_otp.get("sent_at", timezone.now().timestamp()),
                tz=timezone.get_current_timezone(),
            )
            PasswordResetOTP.objects.get_or_create(
                profile=profile,
                defaults={
                    "code_hash": source_otp["hash"],
                    "attempts": source_otp.get("attempts", 0),
                    "expires_at": _datetime(source_otp["expires"]),
                    "sent_at": sent_at,
                },
            )

    def _create_profiles_for_existing_accounts(self):
        User = get_user_model()
        for user in User.objects.all().iterator():
            if PortalProfile.objects.filter(user=user).exists():
                continue
            role = role_for_user(user)
            if not role:
                continue
            PortalProfile.objects.create(
                user=user,
                role=role,
                name=user.get_full_name() or user.username,
                school_id=user.username,
                kind={"student": "Student", "registrar": "Staff", "admin": "Admin"}[role],
                email=user.email,
                institution=settings.INSTITUTION_NAME,
            )

    def _set_sequences(self, data):
        request_max = max(
            (int(ref.rsplit("-", 1)[-1]) for ref in data.get("requests", {})),
            default=data.get("meta", {}).get("req_seq", 0),
        )
        receipt_max = max(
            (
                int(request["payment"]["receipt"].rsplit("-", 1)[-1])
                for request in data.get("requests", {}).values()
                if request.get("payment")
            ),
            default=data.get("meta", {}).get("rcpt_seq", 0),
        )
        for name, value in (("request", request_max), ("receipt", receipt_max)):
            sequence, _ = PortalSequence.objects.get_or_create(name=name, defaults={"value": value})
            if sequence.value < value:
                sequence.value = value
                sequence.save(update_fields=["value"])
