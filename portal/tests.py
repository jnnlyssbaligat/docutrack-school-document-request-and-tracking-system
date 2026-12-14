import base64
import json
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import parse_qs
from unittest.mock import patch

from channels.layers import get_channel_layer
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.conf import settings
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import services
from .consumers import PortalUpdatesConsumer
from .mailgun_backend import MailgunDeliveryError, MailgunEmailBackend
from .models import DocumentRequest, DocumentType, PasswordResetOTP, PortalProfile
from .textbee import TextBeeDeliveryError, send_textbee_sms
from config.asgi import application as asgi_application


class PortalLoginTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="student-login-test",
            password="test-password-123",
            first_name="Test",
            last_name="Student",
        )
        self.user.groups.add(Group.objects.get_or_create(name="Students")[0])
        self.profile = PortalProfile.objects.create(
            user=self.user,
            role="student",
            name="Test Student",
            school_id="TEST-001",
            kind="Student",
            email="test.student@example.edu",
        )

    def test_student_login_reaches_dashboard_with_plural_group(self):
        response = self.client.post(
            reverse("login"),
            {"username": self.user.username, "password": "test-password-123"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn((reverse("student_dashboard"), 302), response.redirect_chain)
        self.assertEqual(response.wsgi_request.me["id"], str(self.profile.pk))
        self.assertContains(response, 'data-realtime-role="student"')
        self.assertContains(response, "/static/js/realtime.js")

    def test_staff_admin_can_sign_in_from_main_login(self):
        admin_user = get_user_model().objects.create_superuser(
            username="portal-admin-test",
            email="admin@example.edu",
            password="test-password-123",
        )
        document = DocumentType.objects.create(
            name="Admin dashboard test document",
            fee=150,
            expedited_fee=250,
            days=5,
        )
        DocumentRequest.objects.create(
            ref="REQ-ADMIN-DASHBOARD",
            user=self.profile,
            document=document,
            purpose="Dashboard test",
            status="Pending",
            fee=document.fee,
        )

        response = self.client.post(
            reverse("login"),
            {"username": admin_user.username, "password": "test-password-123"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn((reverse("admin:index"), 302), response.redirect_chain)
        self.assertTrue(response.wsgi_request.user.is_superuser)
        self.assertContains(response, "/static/admin/css/docutrack.css")
        self.assertContains(response, "Operations overview")
        self.assertContains(response, "Quick access")
        self.assertContains(response, "Your recent activity")
        metrics = {
            metric["label"]: metric["value"]
            for metric in response.context["admin_metrics"]
        }
        self.assertEqual(metrics["Needs review"], 1)

    def test_admin_user_form_uses_account_created_label(self):
        admin_user = get_user_model().objects.create_superuser(
            username="portal-admin-label-test",
            email="admin-label@example.edu",
            password="test-password-123",
        )
        self.client.force_login(admin_user)

        response = self.client.get(
            reverse("admin:auth_user_change", args=[admin_user.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Account created on")
        self.assertNotContains(response, "Date joined")

    def test_admin_logout_redirects_to_main_page(self):
        admin_user = get_user_model().objects.create_superuser(
            username="portal-admin-logout-test",
            email="admin-logout@example.edu",
            password="test-password-123",
        )
        self.client.force_login(admin_user)

        response = self.client.post(reverse("admin:logout"))

        self.assertRedirects(response, reverse("landing"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_student_can_update_mobile_from_profile(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("profile"), {"mobile": "0917 123 4567"})

        self.assertRedirects(response, reverse("profile"))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.mobile, "+639171234567")

    def test_profile_rejects_invalid_mobile_without_changing_saved_value(self):
        self.client.force_login(self.user)
        self.profile.mobile = "+639171234567"
        self.profile.save(update_fields=["mobile"])
        response = self.client.post(reverse("profile"), {"mobile": "not a phone"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a valid phone number")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.mobile, "+639171234567")


@override_settings(DEBUG=True)
class OverduePaymentSeedTests(TestCase):
    def setUp(self):
        self.document = DocumentType.objects.create(
            name="Overdue demo document",
            fee=150,
            expedited_fee=250,
            days=5,
        )

    def test_seeded_request_expires_and_can_be_rearmed(self):
        output = StringIO()
        call_command("seed_overdue_payment", stdout=output)

        user = get_user_model().objects.get(username="overdue_demo")
        profile = PortalProfile.objects.get(user=user)
        request = DocumentRequest.objects.get(pk="REQ-DEMO-OVERDUE")
        self.assertEqual(request.user_id, profile.pk)
        self.assertEqual(request.status, "To Pay")
        self.assertLessEqual(
            request.due,
            timezone.localdate() - timedelta(days=8),
        )
        temporary_password = output.getvalue().split(
            "Temporary password (shown only once): ", 1
        )[1].splitlines()[0]
        self.assertTrue(user.check_password(temporary_password))

        listed_requests = services.list_requests(profile.pk)
        request.refresh_from_db()
        self.assertEqual(request.status, "Cancelled")
        self.assertIsNone(request.due)
        self.assertIn("Not paid within", request.remarks)
        self.assertEqual(listed_requests[0]["status"], "Cancelled")

        call_command("seed_overdue_payment", "--reset", stdout=StringIO())
        request.refresh_from_db()
        self.assertEqual(request.status, "To Pay")
        self.assertLess(request.due, timezone.localdate())


class PortalRealtimeTests(TransactionTestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student_user = user_model.objects.create_user(
            username="realtime-student",
            password="test-password-123",
        )
        self.student_profile = PortalProfile.objects.create(
            user=self.student_user,
            role="student",
            name="Realtime Student",
            school_id="REALTIME-001",
            kind="Student",
        )
        self.other_student = user_model.objects.create_user(
            username="other-realtime-student",
            password="test-password-123",
        )
        self.other_student_profile = PortalProfile.objects.create(
            user=self.other_student,
            role="student",
            name="Other Realtime Student",
            school_id="REALTIME-002",
            kind="Student",
        )
        self.registrar_user = user_model.objects.create_user(
            username="realtime-registrar",
            password="test-password-123",
        )
        PortalProfile.objects.create(
            user=self.registrar_user,
            role="registrar",
            name="Realtime Registrar",
            kind="Staff",
        )
        document = DocumentType.objects.create(
            name="Realtime test document",
            fee=150,
            expedited_fee=100,
            days=7,
            requirements=[],
        )
        self.request = DocumentRequest.objects.create(
            ref="REQ-REALTIME-003",
            user=self.student_profile,
            document=document,
            purpose="Real-time test",
            status="Pending",
            fee=150,
        )
        self.client.force_login(self.student_user)
        session_id = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.websocket_headers = [
            (b"origin", b"http://localhost"),
            (
                b"cookie",
                f"{settings.SESSION_COOKIE_NAME}={session_id}".encode(),
            ),
        ]

    def test_registrar_dashboard_enables_live_updates(self):
        self.client.force_login(self.registrar_user)

        response = self.client.get(reverse("registrar_dashboard"))

        self.assertContains(response, 'data-realtime-role="registrar"')
        self.assertContains(response, "/static/js/realtime.js")

    async def test_students_receive_updates_only_from_their_private_group(self):
        communicator = WebsocketCommunicator(
            PortalUpdatesConsumer.as_asgi(),
            "/ws/portal/updates/",
        )
        communicator.scope["user"] = self.student_user
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        event = {
            "type": "request_update",
            "ref": "REQ-REALTIME-001",
            "status": "To Pay",
            "changed_at": "2026-12-10T01:00:00+08:00",
        }
        await get_channel_layer().group_send("registrar_updates", event)
        await get_channel_layer().group_send(
            f"student_{self.other_student_profile.pk}",
            event,
        )
        self.assertTrue(await communicator.receive_nothing(timeout=0.05))

        await get_channel_layer().group_send(
            f"student_{self.student_profile.pk}",
            event,
        )
        self.assertEqual(
            await communicator.receive_json_from(),
            {
                "event": "request.updated",
                "ref": "REQ-REALTIME-001",
                "status": "To Pay",
                "changed_at": "2026-12-10T01:00:00+08:00",
            },
        )
        await communicator.disconnect()

    async def test_registrars_receive_request_updates(self):
        communicator = WebsocketCommunicator(
            PortalUpdatesConsumer.as_asgi(),
            "/ws/portal/updates/",
        )
        communicator.scope["user"] = self.registrar_user
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        await get_channel_layer().group_send(
            "registrar_updates",
            {
                "type": "request_update",
                "ref": "REQ-REALTIME-002",
                "status": "Pending",
                "changed_at": "2026-12-10T01:00:00+08:00",
            },
        )
        update = await communicator.receive_json_from()
        self.assertEqual(update["event"], "request.updated")
        self.assertEqual(update["ref"], "REQ-REALTIME-002")
        await communicator.disconnect()

    async def test_committed_status_change_reaches_student_and_registrar(self):
        student = WebsocketCommunicator(
            PortalUpdatesConsumer.as_asgi(),
            "/ws/portal/updates/",
        )
        student.scope["user"] = self.student_user
        student_connected, _ = await student.connect()
        self.assertTrue(student_connected)

        registrar = WebsocketCommunicator(
            PortalUpdatesConsumer.as_asgi(),
            "/ws/portal/updates/",
        )
        registrar.scope["user"] = self.registrar_user
        registrar_connected, _ = await registrar.connect()
        self.assertTrue(registrar_connected)

        await database_sync_to_async(services.registrar_update)(
            self.request.ref,
            {"name": "Realtime Registrar"},
            "approve",
        )

        student_update = await student.receive_json_from()
        registrar_update = await registrar.receive_json_from()
        self.assertEqual(student_update["status"], "To Pay")
        self.assertEqual(registrar_update["status"], "To Pay")
        await student.disconnect()
        await registrar.disconnect()

    def _logged_in_communicator(self):
        return WebsocketCommunicator(
            asgi_application,
            "/ws/portal/updates/",
            headers=self.websocket_headers,
        )

    async def test_authenticated_session_connects_through_asgi_routing(self):
        communicator = self._logged_in_communicator()
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.disconnect()

    async def test_anonymous_websocket_connection_is_rejected(self):
        communicator = WebsocketCommunicator(
            asgi_application,
            "/ws/portal/updates/",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, _ = await communicator.connect()
        self.assertFalse(connected)


class DatabaseServiceTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        user = user_model.objects.create_user(username="student-services-test", password="test-password-123")
        self.profile = PortalProfile.objects.create(
            user=user,
            role="student",
            name="Service Test Student",
            school_id="TEST-002",
            kind="Student",
            program="BSIT",
            email="service.test@example.edu",
            mobile="0917 123 4567",
        )
        self.document = DocumentType.objects.create(
            name="Test Transcript",
            fee=150,
            expedited_fee=100,
            days=7,
            requirements=[{"name": "Valid ID"}],
        )
        self.request = DocumentRequest.objects.create(
            ref="REQ-2026-900001",
            user=self.profile,
            document=self.document,
            purpose="Testing",
            status="Pending",
            fee=150,
            filed_at=timezone.now(),
        )

    def test_list_requests_preserves_template_result_shape(self):
        rows = services.list_requests(str(self.profile.pk))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ref"], self.request.ref)
        self.assertEqual(rows[0]["doc"], self.document.name)
        self.assertEqual(rows[0]["user_id"], str(self.profile.pk))
        self.assertEqual(rows[0]["requirements"], ["Valid ID"])
        self.assertIsNone(rows[0]["payment"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    @patch("portal.services.publish_request_update")
    def test_request_updates_are_published_after_the_database_commit(self, publisher):
        with self.captureOnCommitCallbacks(execute=True):
            services.registrar_update(
                self.request.ref,
                {"name": "Registrar"},
                "needs",
                comment="Please upload a clearer ID.",
                flagged=["Valid ID"],
            )

        publisher.assert_called_once_with(
            self.request.ref,
            str(self.profile.pk),
            "Needs Additional Requirements",
        )

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_new_request_sends_textbee_confirmation_after_commit(self):
        uploaded_file = SimpleUploadedFile("valid-id.pdf", b"pdf", content_type="application/pdf")
        with TemporaryDirectory() as media_directory:
            with override_settings(MEDIA_ROOT=Path(media_directory)):
                with patch("portal.services.send_textbee_sms") as sms_sender:
                    with self.captureOnCommitCallbacks(execute=True):
                        ref = services.create_request(
                            self.profile.as_dict(),
                            self.document.pk,
                            "School application",
                            False,
                            {"Valid ID": uploaded_file},
                        )

        sms_sender.assert_called_once()
        phone_number, message = sms_sender.call_args.args
        self.assertEqual(phone_number, self.profile.mobile)
        self.assertIn(self.document.name, message)
        self.assertIn(ref, message)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_request_status_and_payment_transitions_persist(self):
        student = self.profile.as_dict()
        registrar = {"name": "Test Registrar", "role": "registrar"}

        with self.captureOnCommitCallbacks(execute=True):
            services.registrar_update(self.request.ref, registrar, "approve")
        self.request.refresh_from_db()
        self.assertEqual(self.request.status, "To Pay")

        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            services.pay(self.request.ref, student, "GCash")
        self.request.refresh_from_db()
        self.assertEqual(self.request.status, "Processing")
        self.assertEqual(self.request.payment.method, "GCash")
        self.assertEqual(len(mail.outbox), 2)
        receipt_email = next(message for message in mail.outbox if "receipt" in message.subject.lower())
        self.assertIn(self.request.payment.receipt, receipt_email.body)
        self.assertEqual(len(receipt_email.alternatives), 1)
        receipt_html = receipt_email.alternatives[0][0]
        self.assertIn("Official receipt", receipt_html)
        self.assertIn(self.request.payment.receipt, receipt_html)
        self.assertIn("PHP 150.00", receipt_html)
        self.assertIn("background:#fff7e8", receipt_html)

        with self.captureOnCommitCallbacks(execute=True):
            services.registrar_update(self.request.ref, registrar, "ready")
            services.release(self.request.ref, registrar)
        self.request.refresh_from_db()
        self.assertEqual(self.request.status, "Released")

    @override_settings(
        EMAIL_BACKEND="portal.mailgun_backend.MailgunEmailBackend",
        MAILGUN_API_KEY="",
        MAILGUN_DOMAIN="",
    )
    def test_otp_delivery_failure_is_shown_and_does_not_leave_an_active_code(self):
        with self.assertLogs("portal.notify", level="ERROR") as captured:
            with self.assertRaises(services.ServiceError):
                services.send_otp(self.profile.as_dict())

        self.assertFalse(PasswordResetOTP.objects.filter(profile=self.profile).exists())
        self.assertIn("Could not send password-reset OTP.", captured.output[0])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    @patch("portal.services.secrets.randbelow", return_value=123456)
    def test_otp_email_has_branded_html_and_plain_text(self, random_code):
        services.send_otp(self.profile.as_dict())

        self.assertEqual(len(mail.outbox), 1)
        otp_email = mail.outbox[0]
        self.assertIn("123456", otp_email.body)
        self.assertEqual(len(otp_email.alternatives), 1)
        self.assertIn("123456", otp_email.alternatives[0][0])
        self.assertIn("one-time code", otp_email.alternatives[0][0])


class PortalDataImportTests(TestCase):
    def test_import_command_is_idempotent(self):
        output = StringIO()
        call_command("import_portal_data", stdout=output)
        first_counts = (
            PortalProfile.objects.count(),
            DocumentType.objects.count(),
            DocumentRequest.objects.count(),
        )

        call_command("import_portal_data", stdout=output)
        second_counts = (
            PortalProfile.objects.count(),
            DocumentType.objects.count(),
            DocumentRequest.objects.count(),
        )

        self.assertEqual(first_counts, (10, 9, 17))
        self.assertEqual(second_counts, first_counts)


class MailgunBackendTests(TestCase):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b""

    @override_settings(
        MAILGUN_API_KEY="test-secret",
        MAILGUN_DOMAIN="mg.example.test",
        MAILGUN_REGION="eu",
        DEFAULT_FROM_EMAIL="DocuTrack <no-reply@mg.example.test>",
    )
    @patch("portal.mailgun_backend.urlopen")
    def test_sends_form_to_selected_mailgun_region(self, urlopen_mock):
        urlopen_mock.return_value = self.Response()
        message = EmailMultiAlternatives(
            "OTP subject",
            "OTP body",
            to=["student@example.test"],
        )
        message.attach_alternative("<p>OTP body</p>", "text/html")

        sent = MailgunEmailBackend().send_messages([message])

        request = urlopen_mock.call_args.args[0]
        fields = parse_qs(request.data.decode("utf-8"))
        authorization = request.get_header("Authorization")
        credentials = base64.b64decode(authorization.split(" ", 1)[1]).decode("utf-8")
        self.assertEqual(sent, 1)
        self.assertEqual(request.full_url, "https://api.eu.mailgun.net/v3/mg.example.test/messages")
        self.assertEqual(fields["subject"], ["OTP subject"])
        self.assertEqual(fields["text"], ["OTP body"])
        self.assertEqual(fields["html"], ["<p>OTP body</p>"])
        self.assertEqual(credentials, "api:test-secret")

    @override_settings(
        MAILGUN_API_KEY="test-secret",
        MAILGUN_DOMAIN="mg.example.test",
        DEFAULT_FROM_EMAIL="DocuTrack <no-reply@mg.example.test>",
    )
    @patch("portal.mailgun_backend.urlopen", side_effect=URLError("offline"))
    def test_api_connection_errors_are_reported(self, urlopen_mock):
        message = EmailMessage("subject", "body", to=["student@example.test"])

        with self.assertRaises(MailgunDeliveryError):
            MailgunEmailBackend().send_messages([message])

    @override_settings(MAILGUN_API_KEY="", MAILGUN_DOMAIN="")
    def test_missing_configuration_is_reported(self):
        message = EmailMessage("subject", "body", to=["student@example.test"])

        with self.assertRaises(ImproperlyConfigured):
            MailgunEmailBackend().send_messages([message])


class TextBeeTests(TestCase):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"smsBatchId":"batch-test","recipientCount":1}'

    @override_settings(TEXTBEE_API_KEY="test-textbee-key")
    @patch("portal.textbee.urlopen")
    def test_sends_sms_with_api_key_and_normalizes_philippine_mobile(self, urlopen_mock):
        urlopen_mock.return_value = self.Response()

        send_textbee_sms("0917 123 4567", "Test message")

        request = urlopen_mock.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.textbee.dev/api/v1/gateway/send-sms")
        self.assertEqual(request.headers["X-api-key"], "test-textbee-key")
        self.assertEqual(request.headers["User-agent"], "DocuTrack/1.0")
        self.assertEqual(
            json.loads(request.data.decode("utf-8")),
            {"recipients": ["+639171234567"], "message": "Test message"},
        )

    @override_settings(TEXTBEE_API_KEY="")
    def test_missing_api_key_is_reported(self):
        with self.assertRaises(ImproperlyConfigured):
            send_textbee_sms("+639171234567", "Test message")

    @override_settings(TEXTBEE_API_KEY="test-textbee-key")
    def test_invalid_mobile_number_is_reported(self):
        with self.assertRaises(TextBeeDeliveryError):
            send_textbee_sms("not-a-phone-number", "Test message")


